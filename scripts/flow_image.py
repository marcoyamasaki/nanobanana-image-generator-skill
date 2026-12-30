#!/usr/bin/env python3
"""Safe CLI wrapper around gflow-cli for Google Flow Nano Banana image tasks.

Enforces:
- Blocks retired models (e.g., nano-pro retired 2026-12-22).
- Checks local rolling 24h daily quota BEFORE invoking gflow.
- Supports --dry-run (0 quota, validates args + shows exact gflow command).
- Never auto-retries ambiguous failures (respects gflow error envelope).
- Records successful generations into assets/quota_state.json (failed/filtered
  generations are NOT counted, matching Google Flow's official policy).

Uses only Python stdlib.
"""

from __future__ import annotations

import argparse
import json
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import characters as chars_mod  # noqa: E402
import instructions as instr_mod  # noqa: E402
import quota as quota_mod  # noqa: E402


def _resolve_pool(refs: dict, model: str, resolution: str) -> str:
    retired = {m["alias"]: m for m in refs.get("retired_models", [])}
    if model in retired:
        info = retired[model]
        raise ValueError(
            f"O modelo '{model}' ({info['name']}) foi aposentado do Google Flow em "
            f"{info['retired_on']}. Use 'nano3', 'nano2' ou 'nano2-lite'."
        )
    alias_map = refs["model_alias_map"]
    if model not in alias_map:
        raise ValueError(f"Modelo inválido '{model}'. Use: {', '.join(alias_map)}")
    model_info = alias_map[model]
    if resolution not in model_info["supported_resolutions"]:
        supported = ", ".join(model_info["supported_resolutions"])
        raise ValueError(
            f"Resolução '{resolution}' não suportada por '{model}'. Suportadas: {supported}"
        )
    return model_info["pool_by_resolution"][resolution]


def _check_quota_or_exit(refs: dict, state: dict, profile: str, pool: str, count: int) -> dict | None:
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc)
    if quota_mod._refresh_all(state, now):
        quota_mod.save_state(state)
    pdata = quota_mod.get_profile_state(state, profile)
    plan = pdata.get("plan", "free")
    snap = quota_mod.get_pool_snapshot(refs, pdata, pool, plan, now)
    acct = f" ({pdata['account']})" if pdata.get("account") else ""
    if not snap["available"]:
        print(
            f"[BLOQUEADO] [{profile}{acct}] '{snap['display_name']}' não está disponível no plano '{plan}'. "
            f"{snap['shared_note']}",
            file=sys.stderr,
        )
        return None
    if snap["used"] + count > snap["limit"]:
        print(
            f"[BLOQUEADO] [{profile}{acct}] Cota diária insuficiente em '{snap['display_name']}': "
            f"solicitado={count}, usado={snap['used']}/{snap['limit']}, restante={snap['remaining']}. "
            f"Reset: {snap['reset_display']}",
            file=sys.stderr,
        )
        return None
    snap["profile"] = profile
    snap["account"] = pdata.get("account")
    return snap


def _select_quality_first_model(
    refs: dict, pdata: dict, plan: str, count: int, resolution: str, now
) -> tuple[str, str] | tuple[None, None]:
    """Pick the highest-quality model with enough remaining daily quota."""
    if resolution == "2k":
        snap = quota_mod.get_pool_snapshot(refs, pdata, "nano3_2k", plan, now)
        if snap["available"] and snap["used"] + count <= snap["limit"]:
            return "nano3", "nano3_2k"
        return None, None
    for step in refs.get("quality_rotation_order", []):
        m = step["model"]
        pid = step["pool"]
        snap = quota_mod.get_pool_snapshot(refs, pdata, pid, plan, now)
        if snap["available"] and snap["used"] + count <= snap["limit"]:
            return m, pid
    return None, None


def _extract_media_ids(parsed: dict | None) -> list[str]:
    """Best-effort extraction of generated media IDs from gflow JSON output."""
    if not isinstance(parsed, dict):
        return []
    ids: list[str] = []
    candidates = [parsed]
    data_node = parsed.get("data")
    if isinstance(data_node, dict):
        candidates.append(data_node)
    for node in candidates:
        for key in ("media_ids", "mediaIds"):
            val = node.get(key)
            if isinstance(val, list):
                ids.extend(str(x) for x in val if x)
        for key in ("results", "items", "images", "outputs"):
            val = node.get(key)
            if isinstance(val, list):
                for item in val:
                    if isinstance(item, dict):
                        mid = item.get("media_id") or item.get("mediaId") or item.get("id")
                        if mid:
                            ids.append(str(mid))
        mid = node.get("media_id") or node.get("mediaId")
        if mid:
            ids.append(str(mid))
    # Preserve order while deduplicating
    seen: set[str] = set()
    uniq: list[str] = []
    for mid in ids:
        if mid not in seen:
            seen.add(mid)
            uniq.append(mid)
    return uniq


def _model_slug(model: str, resolution: str, upscale_scale: str | None = None) -> str:
    base = f"{model.strip().lower()}-{resolution.strip().lower()}"
    if upscale_scale:
        return f"{base}-up{upscale_scale.strip().lower()}"
    return base


def _prompt_slug(prompt: str, max_len: int = 40) -> str:
    import re

    clean = re.sub(r"[^a-zA-Z0-9]+", "_", prompt.strip().lower()).strip("_")
    return (clean[:max_len].rstrip("_")) or "image"


def _tag_output_path(path_str: str, model_tag: str) -> str:
    p = Path(path_str)
    suffix = p.suffix or ".png"
    stem = p.stem
    if model_tag.lower() in stem.lower():
        return str(p)
    return str(p.with_name(f"{stem}__{model_tag}{suffix}"))


def _extract_file_paths(parsed: dict | None) -> list[str]:
    if not isinstance(parsed, dict):
        return []
    paths: list[str] = []
    nodes = [parsed]
    if isinstance(parsed.get("data"), dict):
        nodes.append(parsed["data"])
    for node in nodes:
        for key in ("files", "outputs", "paths"):
            val = node.get(key)
            if isinstance(val, list):
                for item in val:
                    if isinstance(item, str):
                        paths.append(item)
                    elif isinstance(item, dict):
                        fp = item.get("path") or item.get("file") or item.get("output_path")
                        if fp:
                            paths.append(str(fp))
        for key in ("output_path", "file", "path"):
            val = node.get(key)
            if isinstance(val, str) and val:
                paths.append(val)
    seen: set[str] = set()
    uniq: list[str] = []
    for p in paths:
        if p not in seen:
            seen.add(p)
            uniq.append(p)
    return uniq


def _rename_tagged_files(paths: list[str], model_tag: str) -> list[str]:
    updated: list[str] = []
    for raw in paths:
        p = Path(raw)
        if not p.exists():
            updated.append(raw)
            continue
        tagged = Path(_tag_output_path(str(p), model_tag))
        if tagged != p and not tagged.exists():
            p.rename(tagged)
            updated.append(str(tagged))
        else:
            updated.append(str(p))
    return updated


def _run_gflow(cmd: list[str], dry_run: bool) -> tuple[int, dict | None, str, str]:
    import os

    if dry_run:
        print(f"[DRY-RUN] env GFLOW_CLI_MAX_CREDITS=0 | Comando: {shlex.join(cmd)}")
        return 0, None, "", ""
    gflow = shutil.which("gflow")
    if not gflow:
        print(
            "Erro: comando 'gflow' não encontrado no PATH.\n"
            "Instale com versão fixada: uv tool install gflow-cli==0.124.0 && gflow auth login --browser chrome",
            file=sys.stderr,
        )
        return 127, None, "", "gflow not found"
    env = os.environ.copy()
    # Security default: hard-block accidental Flow video credit spending.
    env.setdefault("GFLOW_CLI_MAX_CREDITS", "0")
    full_cmd = [gflow, *cmd[1:]]
    proc = subprocess.run(full_cmd, capture_output=True, text=True, check=False, env=env)
    stdout = (proc.stdout or "").strip()
    stderr = (proc.stderr or "").strip()
    parsed = None
    if stdout:
        try:
            parsed = json.loads(stdout)
        except json.JSONDecodeError:
            pass
    return proc.returncode, parsed, stdout, stderr


def _print_failure_guidance(rc: int, parsed: dict | None, stdout: str, stderr: str) -> None:
    print(f"[FALHA] gflow saiu com código {rc}.", file=sys.stderr)
    err = None
    if isinstance(parsed, dict):
        err = parsed.get("error") if isinstance(parsed.get("error"), dict) else parsed
    if isinstance(err, dict):
        charged = err.get("charged")
        next_action = err.get("next_action")
        hint = err.get("remediation_hint") or err.get("detail") or err.get("title")
        if hint:
            print(f"  Detalhe: {hint}", file=sys.stderr)
        if charged in ("maybe", "yes"):
            print(
                f"  ATENÇÃO (charged={charged}): NÃO reenvie automaticamente! "
                "Verifique seu projeto no Flow (ou 'gflow data list') antes de gerar novamente.",
                file=sys.stderr,
            )
        if next_action:
            print(f"  Próxima ação sugerida: {next_action}", file=sys.stderr)
    else:
        snippet = (stderr or stdout)[:400]
        if snippet:
            print(f"  Saída: {snippet}", file=sys.stderr)


def cmd_models(args: argparse.Namespace) -> int:
    refs = quota_mod.load_refs()
    state = quota_mod.load_state()
    profile = quota_mod.resolve_profile_name(state, args.profile)
    pdata = quota_mod.get_profile_state(state, profile)
    plan = pdata.get("plan", "free")
    acct = f" | Conta: {pdata['account']}" if pdata.get("account") else ""
    print(f"=== Modelos Nano Banana no Google Flow (profile: {profile}{acct} | plano: {refs['plans'][plan]['label']}) ===")
    for alias, info in refs["model_alias_map"].items():
        res_limits = []
        for res in info["supported_resolutions"]:
            pid = info["pool_by_resolution"][res]
            lim = refs["pools"][pid]["limits"][plan]
            res_limits.append(f"{res}:{lim}/dia")
        print(f"  {alias:12s} | {info['name']:22s} | {', '.join(res_limits)}")
        print(f"               {info['best_for']}")
    print()
    print("Modelos aposentados (não utilizar):")
    for m in refs.get("retired_models", []):
        print(f"  - {m['alias']} ({m['name']}) — aposentado em {m['retired_on']}")
    return 0


def cmd_generate(args: argparse.Namespace) -> int:
    refs = quota_mod.load_refs()
    state = quota_mod.load_state()
    profile = quota_mod.resolve_profile_name(state, args.profile)

    card = None
    if args.card:
        card = instr_mod.get_card(args.card)
        if not card:
            print(f"Erro: cartão de instrução '{args.card}' não encontrado.", file=sys.stderr)
            return 2

    from datetime import datetime, timezone

    now = datetime.now(timezone.utc)
    if quota_mod._refresh_all(state, now):
        quota_mod.save_state(state)
    pdata = quota_mod.get_profile_state(state, profile)
    plan = pdata.get("plan", "free")

    requested_model = args.model or (card.get("default_model") if card else None) or "auto"
    aspect = args.aspect or (card.get("default_aspect") if card else None) or "1:1"
    if requested_model == "auto":
        chosen_model, chosen_pool = _select_quality_first_model(refs, pdata, plan, args.count, args.resolution, now)
        if not chosen_model:
            print(
                f"[BLOQUEADO] [{profile}] Nenhum modelo disponível com cota para {args.count} imagem(ns) "
                f"em '{args.resolution}' no plano '{plan}'.",
                file=sys.stderr,
            )
            return 2
        model = chosen_model
        pool = chosen_pool
    else:
        model = requested_model
        try:
            pool = _resolve_pool(refs, model, args.resolution)
        except ValueError as exc:
            print(f"Erro: {exc}", file=sys.stderr)
            return 2

    project = args.project
    extra_refs: list[str] = list(args.ref or [])
    entity_pairs: list[tuple[str, str]] = []
    resolved_chars: list[dict] = []

    for ident in args.character or []:
        _alias, entry = chars_mod.resolve_character(ident)
        if not entry:
            print(
                f"Erro: personagem '{ident}' não encontrado em references/characters_registry.json.",
                file=sys.stderr,
            )
            return 2
        resolved_chars.append(entry)
        if not project and entry.get("project_id"):
            project = entry["project_id"]
        if entry.get("entity_id"):
            # On flow.google.com, entity_id MUST be paired 1-to-1 with display_name.
            entity_pairs.append((entry["entity_id"], entry["display_name"]))
        elif entry.get("local_image"):
            img_ref = Path(entry["local_image"])
            if not img_ref.is_absolute():
                img_ref = chars_mod.SKILL_DIR / img_ref
            extra_refs.append(str(img_ref))

    final_prompt = args.prompt.strip()
    if card:
        primary_char = resolved_chars[0] if resolved_chars else None
        final_prompt = instr_mod.render_prompt_with_card(final_prompt, card, primary_char)
        for extra_char in resolved_chars[1:]:
            ename = str(extra_char.get("display_name", "")).strip()
            if ename and f"@{ename}" not in final_prompt:
                final_prompt = f"@{ename} {final_prompt}"
            traits = ", ".join(
                x for x in (extra_char.get("description", ""), extra_char.get("consistency_notes", "")) if x
            )
            if traits:
                final_prompt = f"{final_prompt} Consistência ({ename}): {traits}."
    elif resolved_chars:
        for ch in resolved_chars:
            cname = str(ch.get("display_name", "")).strip()
            if cname and f"@{cname}" not in final_prompt:
                final_prompt = f"@{cname} {final_prompt}"
            traits = ", ".join(x for x in (ch.get("description", ""), ch.get("consistency_notes", "")) if x)
            if traits:
                final_prompt = f"{final_prompt} Consistência ({cname}): {traits}."

    want_upscale = (args.upscale == "2k") and (args.resolution == "1k") and (not args.no_upscale)

    if not args.skip_quota_check:
        snap = _check_quota_or_exit(refs, state, profile, pool, args.count)
        if snap is None:
            return 2
        acct = f" ({snap['account']})" if snap.get("account") else ""
        origin_tag = " [rotação qualidade]" if requested_model == "auto" else ""
        print(
            f"[COTA OK] [{profile}{acct}] {snap['display_name']}{origin_tag}: {args.count} imagem(ns) "
            f"(uso atual: {snap['used']}/{snap['limit']}, restarão: {snap['remaining'] - args.count})"
        )
        if want_upscale:
            up_snap = quota_mod.get_pool_snapshot(refs, pdata, "upscale_2k", plan, now)
            if not up_snap["available"] or up_snap["used"] + args.count > up_snap["limit"]:
                print(
                    f"[AVISO] Cota upscale_2k insuficiente ({up_snap['used']}/{up_snap['limit']}); "
                    "a imagem será gerada em 1K sem upscale 2K.",
                    file=sys.stderr,
                )
                want_upscale = False
            else:
                print(
                    f"[UPSCALE 2K OK] [{profile}{acct}] {up_snap['display_name']}: {args.count} upscale(s) "
                    f"(uso atual: {up_snap['used']}/{up_snap['limit']}, restarão: {up_snap['remaining'] - args.count})"
                )

    gen_tag = _model_slug(model, args.resolution)
    up_tag = _model_slug(model, args.resolution, "2k") if want_upscale else None
    resolved_out_file = None
    if args.out_file:
        resolved_out_file = _tag_output_path(args.out_file, gen_tag)
    elif args.out_dir and args.count == 1:
        ts_label = now.strftime("%Y%m%d_%H%M%S")
        slug = _prompt_slug(args.prompt)
        resolved_out_file = str(Path(args.out_dir) / f"{ts_label}_{slug}__{gen_tag}.png")

    subverb = "i2i" if (extra_refs or entity_pairs) else "t2i"
    cmd = ["gflow", "image", subverb, final_prompt, "--model", model, "--aspect", aspect, "-n", str(args.count)]
    if args.resolution == "2k":
        cmd += ["--resolution", "2k"]
    for ref in extra_refs:
        cmd += ["--ref", ref]
    for eid, ename in entity_pairs:
        cmd += ["--reference-entity", eid, "--reference-entity-name", ename]
    if args.profile or profile != "default":
        cmd += ["--profile", profile]
    if project:
        cmd += ["--project", project]
    if args.thinking_level:
        cmd += ["--thinking-level", args.thinking_level]
    if resolved_out_file:
        cmd += ["--out-file", resolved_out_file]
    elif args.out_dir:
        cmd += ["--out-dir", args.out_dir]
    cmd.append("--json")

    if args.dry_run:
        print(f"[NOME] Modelo no arquivo: __{gen_tag}.png" + (f" | Upscale 2K: __{up_tag}.png" if up_tag else ""))
        print("[STEP 1/2] Geração:" if want_upscale else "[STEP 1/1] Geração:")
        _run_gflow(cmd, True)
        if want_upscale:
            up_cmd = ["gflow", "image", "upscale", "<media_id_gerado>", "--scale", "2k"]
            if args.profile or profile != "default":
                up_cmd += ["--profile", profile]
            if project:
                up_cmd += ["--project", project]
            if args.out_dir:
                up_cmd += ["--out-dir", args.out_dir]
            up_cmd.append("--json")
            print(f"[STEP 2/2] Upscale 2K solicitado (0 créditos de vídeo; arquivo final inclui '__{up_tag}'):")
            _run_gflow(up_cmd, True)
        return 0

    rc, parsed, stdout, stderr = _run_gflow(cmd, False)

    if rc == 0:
        extracted_files = _extract_file_paths(parsed)
        if extracted_files:
            tagged_files = _rename_tagged_files(extracted_files, gen_tag)
            out_desc = ", ".join(tagged_files)
        else:
            out_desc = resolved_out_file or args.out_dir or ""
        note_parts = [f"aspect={aspect}", f"res={args.resolution}", f"tag={gen_tag}"]
        if requested_model == "auto":
            note_parts.append("policy=quality_first")
        if args.card:
            note_parts.append(f"card={args.card}")
        if args.character:
            note_parts.append(f"chars={','.join(args.character)}")
        ns = argparse.Namespace(
            pool=pool,
            count=args.count,
            profile=profile,
            model=model,
            prompt=final_prompt,
            out=out_desc,
            note=" ".join(note_parts),
            json=False,
        )
        quota_mod.cmd_record(ns)
        if stdout:
            print(stdout)

        if want_upscale:
            media_ids = _extract_media_ids(parsed)
            if not media_ids:
                print(
                    "[AVISO] Upscale 2K pulado: nenhum media_id encontrado na saída JSON do gflow. "
                    "Rode manualmente: python3 scripts/flow_image.py upscale --media-id <UUID> --scale 2k",
                    file=sys.stderr,
                )
            else:
                for mid in media_ids:
                    up_cmd = ["gflow", "image", "upscale", mid, "--scale", "2k"]
                    if args.profile or profile != "default":
                        up_cmd += ["--profile", profile]
                    if project:
                        up_cmd += ["--project", project]
                    if args.out_dir:
                        up_cmd += ["--out-dir", args.out_dir]
                    up_cmd.append("--json")
                    u_rc, u_parsed, u_out, u_err = _run_gflow(up_cmd, False)
                    if u_rc == 0:
                        u_files = _extract_file_paths(u_parsed)
                        if u_files and up_tag:
                            u_tagged = _rename_tagged_files(u_files, up_tag)
                            u_out_desc = ", ".join(u_tagged)
                        else:
                            u_out_desc = args.out_dir or ""
                        u_ns = argparse.Namespace(
                            pool="upscale_2k",
                            count=1,
                            profile=profile,
                            model="upscale-2k",
                            prompt=f"media_id={mid}",
                            out=u_out_desc,
                            note=f"auto_from={model} tag={up_tag or 'up2k'}",
                            json=False,
                        )
                        quota_mod.cmd_record(u_ns)
                        if u_out:
                            print(u_out)
                    else:
                        _print_failure_guidance(u_rc, u_parsed, u_out, u_err)
        return 0

    if rc == 80 and isinstance(parsed, dict):
        # Partial save: record only what actually landed on disk if detectable.
        missing = parsed.get("missing_media_ids") or []
        saved_count = max(0, args.count - len(missing))
        if saved_count > 0:
            ns = argparse.Namespace(
                pool=pool,
                count=saved_count,
                profile=profile,
                model=model,
                prompt=final_prompt,
                out=args.out_file or args.out_dir or "",
                note=f"partial_save missing={len(missing)}",
                json=False,
            )
            quota_mod.cmd_record(ns)
        print(
            f"[PARCIAL] Exit 80: {saved_count}/{args.count} salva(s). "
            f"Faltando media_ids: {missing}. Recupere manualmente no projeto do Flow.",
            file=sys.stderr,
        )
        return rc

    _print_failure_guidance(rc, parsed, stdout, stderr)
    print("Obs: falhas e bloqueios de segurança NÃO descontam da cota diária do Flow.", file=sys.stderr)
    return rc


def cmd_upscale(args: argparse.Namespace) -> int:
    refs = quota_mod.load_refs()
    state = quota_mod.load_state()
    profile = quota_mod.resolve_profile_name(state, args.profile)
    pool = f"upscale_{args.scale}"
    if not args.skip_quota_check:
        snap = _check_quota_or_exit(refs, state, profile, pool, 1)
        if snap is None:
            return 2
        acct = f" ({snap['account']})" if snap.get("account") else ""
        print(f"[COTA OK] [{profile}{acct}] {snap['display_name']}: uso atual {snap['used']}/{snap['limit']}")

    cmd = ["gflow", "image", "upscale", args.media_id, "--scale", args.scale]
    if args.profile or profile != "default":
        cmd += ["--profile", profile]
    if args.project:
        cmd += ["--project", args.project]
    if args.out_dir:
        cmd += ["--out-dir", args.out_dir]
    cmd.append("--json")

    rc, parsed, stdout, stderr = _run_gflow(cmd, args.dry_run)
    if args.dry_run:
        return 0
    if rc == 0:
        ns = argparse.Namespace(
            pool=pool,
            count=1,
            profile=profile,
            model=f"upscale-{args.scale}",
            prompt=f"media_id={args.media_id}",
            out=args.out_dir or "",
            note="",
            json=False,
        )
        quota_mod.cmd_record(ns)
        if stdout:
            print(stdout)
        return 0
    _print_failure_guidance(rc, parsed, stdout, stderr)
    return rc


def cmd_tool(args: argparse.Namespace) -> int:
    refs = quota_mod.load_refs()
    state = quota_mod.load_state()
    profile = quota_mod.resolve_profile_name(state, args.profile)
    pool = "tool_image_extract" if args.tool_name == "layers" else "tool_svg_editor"
    if not args.skip_quota_check:
        snap = _check_quota_or_exit(refs, state, profile, pool, 1)
        if snap is None:
            return 2
        acct = f" ({snap['account']})" if snap.get("account") else ""
        print(f"[COTA OK] [{profile}{acct}] {snap['display_name']}: uso atual {snap['used']}/{snap['limit']}")

    if args.tool_name == "layers":
        cmd = ["gflow", "image", "layers", args.source]
    else:
        cmd = ["gflow", "image", "svg", args.source, "--aspect", args.aspect]
    if args.profile or profile != "default":
        cmd += ["--profile", profile]
    if args.project:
        cmd += ["--project", args.project]
    if args.out_dir:
        cmd += ["--out-dir", args.out_dir]
    cmd.append("--json")

    rc, parsed, stdout, stderr = _run_gflow(cmd, args.dry_run)
    if args.dry_run:
        return 0
    if rc == 0:
        ns = argparse.Namespace(
            pool=pool,
            count=1,
            profile=profile,
            model=f"nano3-{args.tool_name}",
            prompt=args.source[:120],
            out=args.out_dir or "",
            note="",
            json=False,
        )
        quota_mod.cmd_record(ns)
        if stdout:
            print(stdout)
        return 0
    _print_failure_guidance(rc, parsed, stdout, stderr)
    return rc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Wrapper seguro do gflow-cli para imagens Nano Banana.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_models = sub.add_parser("models", help="Lista modelos Nano Banana ativos e cotas do plano.")
    p_models.add_argument("--profile", default=None, help="Profile gflow (padrão: ativo).")
    p_models.set_defaults(func=cmd_models)

    p_gen = sub.add_parser("generate", help="Gera imagens (t2i ou i2i com --ref/--character) respeitando a cota.")
    p_gen.add_argument("--prompt", required=True)
    p_gen.add_argument("--profile", default=None, help="Profile gflow / conta Google (padrão: ativo).")
    p_gen.add_argument(
        "--model",
        default=None,
        help="auto (padrão: nano3 1K -> nano2 1K -> nano2-lite 1K) | nano3 | nano2 | nano2-lite",
    )
    p_gen.add_argument("--aspect", choices=["1:1", "9:16", "16:9", "4:3", "3:4"], default=None)
    p_gen.add_argument("--count", type=int, choices=[1, 2, 3, 4], default=1)
    p_gen.add_argument("--resolution", choices=["1k", "2k"], default="1k")
    p_gen.add_argument(
        "--upscale",
        choices=["2k", "none"],
        default="none",
        help="Opcional: passe '--upscale 2k' para ampliar após gerar (NÃO roda automaticamente; usa cota upscale_2k).",
    )
    p_gen.add_argument("--no-upscale", action="store_true", help="Mantido por compatibilidade (upscale já é desativado por padrão).")
    p_gen.add_argument("--ref", action="append", help="Imagem local ou UUID Flow (pode repetir).")
    p_gen.add_argument(
        "--character",
        action="append",
        help="Alias, nome ou entity_id de personagem salvo (pode repetir).",
    )
    p_gen.add_argument(
        "--card",
        default=None,
        help="ID do cartão de instrução persistente (references/instruction_cards.json).",
    )
    p_gen.add_argument("--project", default=None)
    p_gen.add_argument("--thinking-level", choices=["low", "medium", "high"], default=None)
    p_gen.add_argument("--out-file", default=None)
    p_gen.add_argument("--out-dir", default=None)
    p_gen.add_argument("--dry-run", action="store_true")
    p_gen.add_argument("--skip-quota-check", action="store_true")
    p_gen.set_defaults(func=cmd_generate)

    p_up = sub.add_parser("upscale", help="Faz upscale de imagem gerada no Flow.")
    p_up.add_argument("--media-id", required=True)
    p_up.add_argument("--profile", default=None, help="Profile gflow / conta Google (padrão: ativo).")
    p_up.add_argument("--scale", choices=["2k", "4k", "8k"], default="2k")
    p_up.add_argument("--project", default=None)
    p_up.add_argument("--out-dir", default=None)
    p_up.add_argument("--dry-run", action="store_true")
    p_up.add_argument("--skip-quota-check", action="store_true")
    p_up.set_defaults(func=cmd_upscale)

    p_tool = sub.add_parser("tool", help="Executa Flow Tool NB3 (layers ou svg; planos pagos).")
    p_tool.add_argument("tool_name", choices=["layers", "svg"])
    p_tool.add_argument("--source", required=True, help="Caminho/UUID (layers) ou prompt (svg).")
    p_tool.add_argument("--profile", default=None, help="Profile gflow / conta Google (padrão: ativo).")
    p_tool.add_argument("--aspect", choices=["1:1", "9:16", "16:9", "4:3", "3:4"], default="1:1")
    p_tool.add_argument("--project", default=None)
    p_tool.add_argument("--out-dir", default=None)
    p_tool.add_argument("--dry-run", action="store_true")
    p_tool.add_argument("--skip-quota-check", action="store_true")
    p_tool.set_defaults(func=cmd_tool)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

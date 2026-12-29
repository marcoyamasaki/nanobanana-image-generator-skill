#!/usr/bin/env python3
"""Persistent character manager for Google Flow Nano Banana images.

Combines:
1. A portable local registry (references/characters_registry.json + optional
   reference portraits inside assets/characters/).
2. Direct integration with Google Flow's native CHARACTER entities via gflow-cli
   (list / show / create --image, which spends 0 Flow video credits).

Note on credit safety:
- Creating a Flow Character from an existing image (--image) costs 0 Flow credits.
- Creating via --face-prompt spends Flow credits (warned explicitly).
- Attaching a Flow Character on flow.google.com ALWAYS pairs entity_id with its
  exact display_name (--reference-entity + --reference-entity-name).

Uses only Python stdlib.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
REGISTRY_FILE = SKILL_DIR / "references" / "characters_registry.json"
CHAR_ASSETS_DIR = SKILL_DIR / "assets" / "characters"


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", value.strip().lower()).strip("_")
    return slug or "personagem"


def load_registry() -> dict:
    if not REGISTRY_FILE.exists():
        return {"schema_version": 1, "characters": {}}
    try:
        data = json.loads(REGISTRY_FILE.read_text(encoding="utf-8"))
        data.setdefault("characters", {})
        return data
    except json.JSONDecodeError:
        return {"schema_version": 1, "characters": {}}


def save_registry(data: dict) -> None:
    REGISTRY_FILE.parent.mkdir(parents=True, exist_ok=True)
    REGISTRY_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def resolve_character(identifier: str) -> tuple[str, dict] | tuple[None, None]:
    """Find character by registry alias, display_name (case-insensitive), or entity_id."""
    reg = load_registry()
    chars = reg.get("characters", {})
    if identifier in chars:
        return identifier, chars[identifier]
    low = identifier.strip().lower()
    for alias, entry in chars.items():
        if str(entry.get("display_name", "")).strip().lower() == low:
            return alias, entry
        if entry.get("entity_id") and str(entry.get("entity_id")).strip().lower() == low:
            return alias, entry
    return None, None


def _run_gflow(cmd: list[str]) -> tuple[int, dict | None, str, str]:
    gflow = shutil.which("gflow")
    if not gflow:
        print(
            "Erro: 'gflow' não encontrado no PATH. "
            "Instale com: uv tool install gflow-cli && gflow auth login --browser chrome",
            file=sys.stderr,
        )
        return 127, None, "", "gflow not found"
    proc = subprocess.run([gflow, *cmd], capture_output=True, text=True, check=False)
    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    parsed = None
    if out:
        try:
            parsed = json.loads(out)
        except json.JSONDecodeError:
            pass
    return proc.returncode, parsed, out, err


def cmd_list(args: argparse.Namespace) -> int:
    reg = load_registry()
    chars = reg.get("characters", {})
    if args.json:
        print(json.dumps(chars, indent=2, ensure_ascii=False))
        return 0
    if not chars:
        print("Nenhum personagem persistente salvo localmente ainda.")
        print("Dica: gere um retrato base na cota grátis e registre com:")
        print("  python3 scripts/characters.py register --alias luna --name \"Luna\" --image retrato.png --description \"...\"")
        return 0
    print("=== Personagens Persistentes (registro local) ===")
    for alias, c in chars.items():
        eid = c.get("entity_id") or "(apenas ref local)"
        proj = c.get("project_id") or "-"
        print(f"  {alias:16s} | nome={c.get('display_name')} | entity_id={eid} | project={proj}")
        if c.get("local_image"):
            print(f"                   ref_local={c['local_image']}")
        if c.get("description"):
            print(f"                   desc={c['description']}")
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    alias, entry = resolve_character(args.identifier)
    if not entry:
        print(f"Erro: personagem '{args.identifier}' não encontrado no registro local.", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"alias": alias, **entry}, indent=2, ensure_ascii=False))
    else:
        print(f"Alias:        {alias}")
        print(f"Nome (@):     @{entry.get('display_name')}")
        print(f"Entity ID:    {entry.get('entity_id') or '(não vinculado ao Flow ainda)'}")
        print(f"Project ID:   {entry.get('project_id') or '-'}")
        print(f"Imagem local: {entry.get('local_image') or '-'}")
        print(f"Descrição:    {entry.get('description') or '-'}")
        print(f"Estilo/Nota:  {entry.get('consistency_notes') or '-'}")
    return 0


def cmd_register(args: argparse.Namespace) -> int:
    alias = _slugify(args.alias or args.name)
    reg = load_registry()
    local_image_rel = ""
    if args.image:
        src = Path(args.image).expanduser().resolve()
        if not src.exists():
            print(f"Erro: imagem '{src}' não encontrada.", file=sys.stderr)
            return 2
        if args.no_copy:
            local_image_rel = str(src)
        else:
            CHAR_ASSETS_DIR.mkdir(parents=True, exist_ok=True)
            ext = src.suffix.lower() or ".png"
            dst = CHAR_ASSETS_DIR / f"{alias}{ext}"
            shutil.copy2(src, dst)
            local_image_rel = str(dst.relative_to(SKILL_DIR))

    entry = {
        "display_name": args.name.strip(),
        "entity_id": (args.entity_id or "").strip() or None,
        "project_id": (args.project or "").strip() or None,
        "local_image": local_image_rel or None,
        "description": (args.description or "").strip(),
        "consistency_notes": (args.notes or "").strip(),
        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    reg["characters"][alias] = entry
    save_registry(reg)
    if args.json:
        print(json.dumps({"status": "ok", "alias": alias, "character": entry}, indent=2, ensure_ascii=False))
    else:
        print(f"[OK] Personagem '{alias}' (@{entry['display_name']}) salvo em {REGISTRY_FILE}")
        if local_image_rel:
            print(f"     Referência portátil: {SKILL_DIR / local_image_rel if not args.no_copy else local_image_rel}")
    return 0


def cmd_remove(args: argparse.Namespace) -> int:
    alias, entry = resolve_character(args.identifier)
    if not entry:
        print(f"Erro: personagem '{args.identifier}' não encontrado.", file=sys.stderr)
        return 2
    reg = load_registry()
    del reg["characters"][alias]
    save_registry(reg)
    print(f"[OK] Personagem '{alias}' removido do registro local (não apaga no Google Flow).")
    return 0


def cmd_flow_list(args: argparse.Namespace) -> int:
    cmd = ["character", "list"]
    if args.project:
        cmd += ["--project", args.project]
    cmd.append("--json")
    rc, _parsed, out, err = _run_gflow(cmd)
    if out:
        print(out)
    if rc != 0 and err:
        print(err, file=sys.stderr)
    return rc


def cmd_create_flow(args: argparse.Namespace) -> int:
    """Create a persistent Flow CHARACTER entity (prefers --image = 0 credits)."""
    if not args.image and not args.face_prompt:
        print("Erro: informe --image (recomendado, 0 créditos) ou --face-prompt.", file=sys.stderr)
        return 2
    if args.image and args.face_prompt:
        print("Erro: passe apenas --image OU --face-prompt (nunca os dois).", file=sys.stderr)
        return 2
    if args.face_prompt and not args.confirm_credit_spend:
        print(
            "[BLOQUEADO] '--face-prompt' consome créditos de vídeo do Flow!\n"
            "Recomendação (0 créditos): gere primeiro o retrato na cota grátis de imagens\n"
            "(nano2/nano3) e use '--image <arquivo.png>'.\n"
            "Se quiser gastar créditos mesmo assim, passe --confirm-credit-spend.",
            file=sys.stderr,
        )
        return 2

    cmd = ["character", "create", "--name", args.name]
    if args.project:
        cmd += ["--project", args.project]
    if args.image:
        img_path = Path(args.image).expanduser().resolve()
        if not args.dry_run and not img_path.exists():
            print(f"Erro: imagem '{img_path}' não encontrada.", file=sys.stderr)
            return 2
        cmd += ["--image", str(img_path)]
    if args.body_image:
        cmd += ["--body-image", str(Path(args.body_image).expanduser().resolve())]
    if args.face_prompt:
        cmd += ["--face-prompt", args.face_prompt]
    if args.body_prompt:
        cmd += ["--body-prompt", args.body_prompt]
    if args.personality:
        cmd += ["--personality", args.personality]
    cmd.append("--json")

    if args.dry_run:
        import shlex

        print("[DRY-RUN] Comando:", shlex.join(["gflow", *cmd]))
        return 0

    rc, parsed, out, err = _run_gflow(cmd)
    if rc != 0:
        print(f"[FALHA] gflow character create saiu com código {rc}: {err or out}", file=sys.stderr)
        return rc

    entity_id = None
    if isinstance(parsed, dict):
        entity_id = (
            parsed.get("entity_id")
            or parsed.get("data", {}).get("entity_id")
            or parsed.get("id")
        )
    if entity_id:
        ns = argparse.Namespace(
            alias=args.alias or args.name,
            name=args.name,
            entity_id=entity_id,
            project=args.project,
            image=args.image,
            no_copy=False,
            description=args.description or "",
            notes=args.personality or "",
            json=False,
        )
        cmd_register(ns)
    if out:
        print(out)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Gerencia personagens persistentes (local + Google Flow).")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list", help="Lista personagens salvos localmente.")
    p_list.add_argument("--json", action="store_true")
    p_list.set_defaults(func=cmd_list)

    p_show = sub.add_parser("show", help="Exibe detalhes de um personagem.")
    p_show.add_argument("identifier", help="Alias, display_name ou entity_id.")
    p_show.add_argument("--json", action="store_true")
    p_show.set_defaults(func=cmd_show)

    p_reg = sub.add_parser("register", help="Salva/atualiza um personagem no registro local.")
    p_reg.add_argument("--alias", default=None)
    p_reg.add_argument("--name", required=True, help="Nome de exibição no Flow (usado em @Name).")
    p_reg.add_argument("--entity-id", default=None, help="UUID da entidade CHARACTER no Flow.")
    p_reg.add_argument("--project", default=None, help="Project ID no Flow.")
    p_reg.add_argument("--image", default=None, help="Retrato base local (copiado para assets/characters/).")
    p_reg.add_argument("--no-copy", action="store_true", help="Apenas referencia o caminho sem copiar.")
    p_reg.add_argument("--description", default="", help="Descrição física fixa para reforço no prompt.")
    p_reg.add_argument("--notes", default="", help="Notas extras de consistência (roupa, traços, idade).")
    p_reg.add_argument("--json", action="store_true")
    p_reg.set_defaults(func=cmd_register)

    p_rm = sub.add_parser("remove", help="Remove personagem do registro local.")
    p_rm.add_argument("identifier")
    p_rm.set_defaults(func=cmd_remove)

    p_fl = sub.add_parser("flow-list", help="Lista personagens salvos no projeto do Google Flow (0 créditos).")
    p_fl.add_argument("--project", default=None)
    p_fl.set_defaults(func=cmd_flow_list)

    p_cf = sub.add_parser("create-flow", help="Cria entidade CHARACTER no Flow (prefira --image = 0 créditos).")
    p_cf.add_argument("--alias", default=None)
    p_cf.add_argument("--name", required=True)
    p_cf.add_argument("--project", default=None)
    p_cf.add_argument("--image", default=None, help="Imagem base local (0 créditos de vídeo).")
    p_cf.add_argument("--body-image", default=None)
    p_cf.add_argument("--face-prompt", default=None, help="Gera rosto do zero (GASTA créditos!).")
    p_cf.add_argument("--body-prompt", default=None)
    p_cf.add_argument("--personality", default=None)
    p_cf.add_argument("--description", default="")
    p_cf.add_argument("--confirm-credit-spend", action="store_true")
    p_cf.add_argument("--dry-run", action="store_true")
    p_cf.set_defaults(func=cmd_create_flow)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

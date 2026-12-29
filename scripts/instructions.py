#!/usr/bin/env python3
"""Persistent instruction cards (style/direction brief cards) for Google Flow.

Dual-mode design:
1. Local prompt injection (works on EVERY host — flow.google.com and labs.google):
   Saves reusable art-direction cards in references/instruction_cards.json and
   composes consistent prompts (usable by both CLI wrapper and MCP tool calls).
2. Optional native Flow sync (gflow instructions apply brief.toml --project <id>):
   Exports standard TOML and attempts sync. On accounts served flow.google.com,
   gflow currently exits with code 36 (agentic instructions not ported yet);
   this script handles exit 36 gracefully and keeps local injection active.

Uses only Python stdlib.
"""

from __future__ import annotations

import argparse
import json
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
CARDS_FILE = SKILL_DIR / "references" / "instruction_cards.json"


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", value.strip().lower()).strip("_")
    return slug or "card"


def load_cards() -> dict:
    if not CARDS_FILE.exists():
        return {"schema_version": 1, "cards": {}}
    try:
        data = json.loads(CARDS_FILE.read_text(encoding="utf-8"))
        data.setdefault("cards", {})
        return data
    except json.JSONDecodeError:
        return {"schema_version": 1, "cards": {}}


def save_cards(data: dict) -> None:
    CARDS_FILE.parent.mkdir(parents=True, exist_ok=True)
    CARDS_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def get_card(card_id: str) -> dict | None:
    return load_cards().get("cards", {}).get(card_id)


def render_prompt_with_card(base_prompt: str, card: dict, character: dict | None = None) -> str:
    """Compose a consistent prompt combining user prompt, optional character, and brief card."""
    parts: list[str] = []
    clean_base = base_prompt.strip()

    if character:
        name = str(character.get("display_name", "")).strip()
        if name and f"@{name}" not in clean_base:
            parts.append(f"@{name}")
        parts.append(clean_base)
        desc = str(character.get("description", "")).strip()
        notes = str(character.get("consistency_notes", "")).strip()
        char_traits = ", ".join(x for x in (desc, notes) if x)
        if char_traits:
            parts.append(f"Consistência do personagem ({name}): {char_traits}.")
    else:
        parts.append(clean_base)

    card_bits = []
    for label, key in (
        ("Estilo", "style"),
        ("Iluminação", "lighting"),
        ("Paleta", "palette"),
        ("Composição", "composition"),
        ("Evitar", "avoid"),
    ):
        val = str(card.get(key, "")).strip()
        if val:
            card_bits.append(f"{label}: {val}")
    if card_bits:
        parts.append(" | ".join(card_bits) + ".")

    return " ".join(p for p in parts if p).strip()


def _toml_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def build_brief_toml(card_id: str, card: dict) -> str:
    lines = [
        f"# Brief card exportado de google-flow-nano-banana ({card_id})",
        "[[cards]]",
        f'title = "{_toml_escape(card.get("title", card_id))}"',
        f'enabled = {"true" if card.get("enabled", True) else "false"}',
    ]
    body_parts = []
    for label, key in (
        ("Estilo", "style"),
        ("Iluminação", "lighting"),
        ("Paleta", "palette"),
        ("Composição", "composition"),
        ("Evitar", "avoid"),
    ):
        val = str(card.get(key, "")).strip()
        if val:
            body_parts.append(f"{label}: {val}")
    lines.append(f'body = "{_toml_escape(" | ".join(body_parts))}"')
    return "\n".join(lines) + "\n"


def cmd_list(args: argparse.Namespace) -> int:
    cards = load_cards().get("cards", {})
    if args.json:
        print(json.dumps(cards, indent=2, ensure_ascii=False))
        return 0
    if not cards:
        print("Nenhum cartão de instrução salvo.")
        return 0
    print("=== Cartões de Instrução Persistentes ===")
    for cid, c in cards.items():
        status = "ativo" if c.get("enabled", True) else "inativo"
        model = c.get("default_model", "-")
        aspect = c.get("default_aspect", "-")
        print(f"  {cid:28s} | {c.get('title', cid)} ({status}, default: {model} {aspect})")
        if c.get("style"):
            print(f"                               Estilo: {c['style']}")
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    card = get_card(args.card_id)
    if not card:
        print(f"Erro: cartão '{args.card_id}' não encontrado.", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"id": args.card_id, **card}, indent=2, ensure_ascii=False))
    else:
        print(f"ID:         {args.card_id}")
        print(f"Título:     {card.get('title', '-')}")
        print(f"Estilo:     {card.get('style', '-')}")
        print(f"Iluminação: {card.get('lighting', '-')}")
        print(f"Paleta:     {card.get('palette', '-')}")
        print(f"Composição: {card.get('composition', '-')}")
        print(f"Evitar:     {card.get('avoid', '-')}")
        print(f"Padrões:    model={card.get('default_model', '-')} aspect={card.get('default_aspect', '-')}")
    return 0


def cmd_add(args: argparse.Namespace) -> int:
    cid = _slugify(args.card_id)
    data = load_cards()
    entry = {
        "title": (args.title or cid).strip(),
        "style": (args.style or "").strip(),
        "lighting": (args.lighting or "").strip(),
        "palette": (args.palette or "").strip(),
        "composition": (args.composition or "").strip(),
        "avoid": (args.avoid or "").strip(),
        "default_aspect": args.default_aspect,
        "default_model": args.default_model,
        "enabled": True,
    }
    data["cards"][cid] = entry
    save_cards(data)
    print(f"[OK] Cartão '{cid}' ({entry['title']}) salvo em {CARDS_FILE}.")
    return 0


def cmd_remove(args: argparse.Namespace) -> int:
    data = load_cards()
    if args.card_id not in data.get("cards", {}):
        print(f"Erro: cartão '{args.card_id}' não encontrado.", file=sys.stderr)
        return 2
    del data["cards"][args.card_id]
    save_cards(data)
    print(f"[OK] Cartão '{args.card_id}' removido.")
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    card = get_card(args.card_id)
    if not card:
        print(f"Erro: cartão '{args.card_id}' não encontrado.", file=sys.stderr)
        return 2
    char_entry = None
    if args.character:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import characters as chars_mod

        _alias, char_entry = chars_mod.resolve_character(args.character)
        if not char_entry:
            print(f"Erro: personagem '{args.character}' não encontrado.", file=sys.stderr)
            return 2
    rendered = render_prompt_with_card(args.prompt, card, char_entry)
    print(rendered)
    return 0


def cmd_export_toml(args: argparse.Namespace) -> int:
    card = get_card(args.card_id)
    if not card:
        print(f"Erro: cartão '{args.card_id}' não encontrado.", file=sys.stderr)
        return 2
    toml_text = build_brief_toml(args.card_id, card)
    if args.out:
        out_path = Path(args.out).expanduser().resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(toml_text, encoding="utf-8")
        print(f"[OK] brief.toml exportado em {out_path}")
    else:
        print(toml_text, end="")
    return 0


def cmd_sync_flow(args: argparse.Namespace) -> int:
    card = get_card(args.card_id)
    if not card:
        print(f"Erro: cartão '{args.card_id}' não encontrado.", file=sys.stderr)
        return 2
    toml_text = build_brief_toml(args.card_id, card)
    if args.dry_run:
        print(f"[DRY-RUN] Comando: gflow instructions apply <brief.toml> --project {shlex.quote(args.project)}")
        print(f"[DRY-RUN] Comando: gflow instructions toggle-mode --on --project {shlex.quote(args.project)}")
        print("--- brief.toml ---")
        print(toml_text, end="")
        return 0

    gflow = shutil.which("gflow")
    if not gflow:
        print("Erro: 'gflow' não encontrado no PATH.", file=sys.stderr)
        return 127

    with tempfile.NamedTemporaryFile("w", suffix=".toml", encoding="utf-8", delete=False) as tmp:
        tmp.write(toml_text)
        tmp_path = Path(tmp.name)
    try:
        proc = subprocess.run(
            [gflow, "instructions", "apply", str(tmp_path), "--project", args.project],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 36:
            print(
                "[AVISO] Exit 36: sua conta usa flow.google.com, onde 'gflow instructions' nativo "
                "ainda não foi portado pelo gflow-cli.\n"
                "Continue usando '--card "
                f"{args.card_id}' no flow_image.py (ou 'instructions.py render') para injeção "
                "direta e portátil no prompt — funciona imediatamente em qualquer host!",
                file=sys.stderr,
            )
            return 36
        if proc.returncode != 0:
            print(f"[FALHA] Exit {proc.returncode}: {(proc.stderr or proc.stdout).strip()}", file=sys.stderr)
            return proc.returncode
        print("[OK] Cartão sincronizado no projeto do Flow.")
        if proc.stdout.strip():
            print(proc.stdout.strip())
        # Attempt to enable Agent Mode switch (0 credits)
        subprocess.run(
            [gflow, "instructions", "toggle-mode", "--on", "--project", args.project],
            capture_output=True,
            text=True,
            check=False,
        )
        return 0
    finally:
        tmp_path.unlink(missing_ok=True)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Gerencia cartões de instrução persistentes.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list", help="Lista cartões salvos.")
    p_list.add_argument("--json", action="store_true")
    p_list.set_defaults(func=cmd_list)

    p_show = sub.add_parser("show", help="Mostra um cartão.")
    p_show.add_argument("card_id")
    p_show.add_argument("--json", action="store_true")
    p_show.set_defaults(func=cmd_show)

    p_add = sub.add_parser("add", help="Cria ou atualiza um cartão.")
    p_add.add_argument("--card-id", required=True)
    p_add.add_argument("--title", default=None)
    p_add.add_argument("--style", required=True)
    p_add.add_argument("--lighting", default="")
    p_add.add_argument("--palette", default="")
    p_add.add_argument("--composition", default="")
    p_add.add_argument("--avoid", default="")
    p_add.add_argument("--default-aspect", choices=["1:1", "9:16", "16:9", "4:3", "3:4"], default="16:9")
    p_add.add_argument("--default-model", choices=["auto", "nano3", "nano2", "nano2-lite"], default="auto")
    p_add.set_defaults(func=cmd_add)

    p_rm = sub.add_parser("remove", help="Remove um cartão local.")
    p_rm.add_argument("card_id")
    p_rm.set_defaults(func=cmd_remove)

    p_render = sub.add_parser("render", help="Gera o prompt final combinando cartão e personagem (para MCP).")
    p_render.add_argument("--card-id", required=True)
    p_render.add_argument("--prompt", required=True)
    p_render.add_argument("--character", default=None)
    p_render.set_defaults(func=cmd_render)

    p_exp = sub.add_parser("export-toml", help="Exporta cartão em formato brief.toml do gflow.")
    p_exp.add_argument("card_id")
    p_exp.add_argument("--out", default=None)
    p_exp.set_defaults(func=cmd_export_toml)

    p_sync = sub.add_parser("sync-flow", help="Tenta sincronizar cartão nativo no Flow (fallback gracioso em exit 36).")
    p_sync.add_argument("card_id")
    p_sync.add_argument("--project", required=True)
    p_sync.add_argument("--dry-run", action="store_true")
    p_sync.set_defaults(func=cmd_sync_flow)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

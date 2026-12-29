#!/usr/bin/env python3
"""Rolling 24-hour daily quota tracker (per profile/account) for Google Flow.

Matches Google Flow's official rule:
- Images & upscales cost 0 Flow video credits.
- Each model/pool has its own daily limit that resets 24 hours after the
  FIRST generation inside that pool (not midnight Pacific Time).
- Failed or safety-filtered generations do NOT count toward the daily limit.
- Nano Banana 2.1 and Nano Banana 2 Lite share a single combined pool.
- Nano Banana Pro was retired on 2026-12-22 and is excluded from charts.
- Tracks quotas per gflow profile (e.g. 'default', 'trabalho') so the bar
  chart always displays which account generated the images.

Uses only Python stdlib.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

SKILL_DIR = Path(__file__).resolve().parent.parent
REFS_FILE = SKILL_DIR / "references" / "models_and_quotas.json"
STATE_FILE = SKILL_DIR / "assets" / "quota_state.json"

BRT = ZoneInfo("America/Sao_Paulo")
ROLLING_WINDOW = timedelta(hours=24)
MAX_HISTORY = 200
BAR_WIDTH = 20


def load_refs() -> dict:
    return json.loads(REFS_FILE.read_text(encoding="utf-8"))


def _default_profile(plan: str = "free", account: str | None = None) -> dict:
    return {
        "account": account,
        "plan": plan,
        "pools": {},
        "history": [],
    }


def load_state() -> dict:
    if not STATE_FILE.exists():
        return {
            "schema_version": 2,
            "active_profile": "default",
            "profiles": {"default": _default_profile()},
        }
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {
            "schema_version": 2,
            "active_profile": "default",
            "profiles": {"default": _default_profile()},
        }

    # Seamless auto-migration from v1 (single flat plan/pools/history) to v2.
    if "profiles" not in data:
        migrated = {
            "schema_version": 2,
            "active_profile": "default",
            "profiles": {
                "default": {
                    "account": data.get("account"),
                    "plan": data.get("plan", "free"),
                    "pools": data.get("pools", {}),
                    "history": data.get("history", []),
                }
            },
        }
        return migrated

    data.setdefault("schema_version", 2)
    data.setdefault("profiles", {})
    if not data["profiles"]:
        data["profiles"]["default"] = _default_profile()
    active = data.get("active_profile") or "default"
    if active not in data["profiles"]:
        data["active_profile"] = next(iter(data["profiles"]))
    else:
        data["active_profile"] = active
    return data


def save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def resolve_profile_name(state: dict, requested: str | None) -> str:
    return (requested or state.get("active_profile") or "default").strip()


def get_profile_state(state: dict, profile: str, create: bool = True) -> dict:
    profiles = state.setdefault("profiles", {})
    if profile not in profiles:
        if not create:
            raise KeyError(profile)
        profiles[profile] = _default_profile()
    pdata = profiles[profile]
    pdata.setdefault("account", None)
    pdata.setdefault("plan", "free")
    pdata.setdefault("pools", {})
    pdata.setdefault("history", [])
    return pdata


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    dt = datetime.fromisoformat(ts)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _refresh_pool(pool_state: dict | None, now: datetime) -> dict:
    if not pool_state:
        return {"used": 0, "first_used_at": None}
    first = _parse_iso(pool_state.get("first_used_at"))
    used = int(pool_state.get("used", 0))
    if first is None or now >= first + ROLLING_WINDOW:
        return {"used": 0, "first_used_at": None}
    return {"used": max(0, used), "first_used_at": first.isoformat()}


def _refresh_profile(pdata: dict, now: datetime) -> bool:
    changed = False
    pools = pdata.setdefault("pools", {})
    for key in list(pools.keys()):
        before = pools[key]
        after = _refresh_pool(before, now)
        if after != before:
            pools[key] = after
            changed = True
    return changed


def _refresh_all(state: dict, now: datetime) -> bool:
    changed = False
    for pdata in state.get("profiles", {}).values():
        if _refresh_profile(pdata, now):
            changed = True
    return changed


def _bar(used: int, limit: int, width: int = BAR_WIDTH) -> str:
    if limit <= 0:
        return "─" * width
    ratio = min(1.0, max(0.0, used / limit))
    filled = int(round(ratio * width))
    return "█" * filled + "░" * (width - filled)


def _format_countdown(delta: timedelta) -> str:
    total_sec = max(0, int(delta.total_seconds()))
    hours, rem = divmod(total_sec, 3600)
    minutes = rem // 60
    return f"{hours:02d}h {minutes:02d}m"


def get_pool_snapshot(refs: dict, pdata: dict, pool_id: str, plan: str, now: datetime) -> dict:
    pool_meta = refs["pools"][pool_id]
    limit = int(pool_meta["limits"][plan])
    pstate = _refresh_pool(pdata.get("pools", {}).get(pool_id), now)
    used = int(pstate["used"])
    remaining = max(0, limit - used) if limit > 0 else 0
    first = _parse_iso(pstate.get("first_used_at"))
    if first and used > 0:
        reset_utc = first + ROLLING_WINDOW
        reset_brt = reset_utc.astimezone(BRT)
        countdown = _format_countdown(reset_utc - now)
        reset_str = f"{reset_brt.strftime('%d/%m %H:%M BRT')} (em {countdown})"
        reset_iso = reset_utc.isoformat()
    else:
        reset_str = "Pronto (janela de 24h inicia na 1ª geração)"
        reset_iso = None
        countdown = None
    return {
        "pool_id": pool_id,
        "display_name": pool_meta["display_name"],
        "category": pool_meta["category"],
        "used": used,
        "limit": limit,
        "remaining": remaining,
        "available": limit > 0,
        "reset_at_utc": reset_iso,
        "reset_display": reset_str,
        "countdown": countdown,
        "shared_note": pool_meta.get("shared_note", ""),
    }


def _print_profile_chart(refs: dict, profile: str, pdata: dict, plan: str, now: datetime, is_active: bool) -> None:
    account_label = pdata.get("account") or "(e-mail não definido — use: quota.py set-account)"
    active_tag = " [ATIVO]" if is_active else ""
    now_brt = now.astimezone(BRT).strftime("%d/%m/%Y %H:%M BRT")

    print(f"=== Cotas Diárias Google Flow — Nano Banana ===")
    print(f"Profile: {profile}{active_tag} | Conta: {account_label}")
    print(f"Plano: {refs['plans'][plan]['label']} | Atualizado em: {now_brt}")
    print("Custo em créditos de vídeo: 0 | Registro local sincronizado a cada geração.")
    print()

    snapshots = [get_pool_snapshot(refs, pdata, pid, plan, now) for pid in refs["pools"]]
    available_snaps = [s for s in snapshots if s["available"]]
    unavailable_snaps = [s for s in snapshots if not s["available"]]

    for s in available_snaps:
        bar = _bar(s["used"], s["limit"])
        print(f"  {s['display_name']}")
        print(f"    [{bar}] {s['used']:>4}/{s['limit']:<4}  (restam: {s['remaining']})")
        print(f"    Reset: {s['reset_display']}")

    if unavailable_snaps:
        print()
        print("  Indisponíveis neste plano:")
        for s in unavailable_snaps:
            print(f"    - {s['display_name']} ({s['shared_note']})")


def cmd_status(args: argparse.Namespace) -> int:
    refs = load_refs()
    state = load_state()
    now = datetime.now(timezone.utc)
    if _refresh_all(state, now):
        save_state(state)

    if args.all_profiles:
        profile_names = list(state.get("profiles", {}).keys())
    else:
        profile_names = [resolve_profile_name(state, args.profile)]

    if args.json:
        out_profiles = {}
        for pname in profile_names:
            pdata = get_profile_state(state, pname)
            plan = args.plan or pdata.get("plan", "free")
            if plan not in refs["plans"]:
                print(f"Erro: plano inválido '{plan}'.", file=sys.stderr)
                return 2
            out_profiles[pname] = {
                "profile": pname,
                "active": pname == state.get("active_profile"),
                "account": pdata.get("account"),
                "plan": plan,
                "plan_label": refs["plans"][plan]["label"],
                "pools": [get_pool_snapshot(refs, pdata, pid, plan, now) for pid in refs["pools"]],
            }
        payload = {
            "active_profile": state.get("active_profile"),
            "checked_at_brt": now.astimezone(BRT).strftime("%Y-%m-%d %H:%M:%S BRT"),
            "video_credits_note": "Imagens e upscales custam 0 créditos de vídeo.",
            "retired_excluded": [m["alias"] for m in refs.get("retired_models", [])],
        }
        if args.all_profiles:
            payload["profiles"] = out_profiles
        else:
            only = out_profiles[profile_names[0]]
            payload.update(only)
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    for idx, pname in enumerate(profile_names):
        if idx > 0:
            print("\n" + "-" * 64 + "\n")
        pdata = get_profile_state(state, pname)
        plan = args.plan or pdata.get("plan", "free")
        if plan not in refs["plans"]:
            print(f"Erro: plano inválido '{plan}'. Use: {', '.join(refs['plans'])}", file=sys.stderr)
            return 2
        _print_profile_chart(refs, pname, pdata, plan, now, pname == state.get("active_profile"))

    print()
    print("Dica de economia: use 'nano2' / 'nano2-lite' (pool de 400/dia grátis) para rascunhos")
    print("e reserve 'nano3' (20/dia grátis) para imagens finais, texto, transparência e referências.")
    return 0


def cmd_profiles(args: argparse.Namespace) -> int:
    refs = load_refs()
    state = load_state()
    now = datetime.now(timezone.utc)
    if _refresh_all(state, now):
        save_state(state)

    rows = []
    for pname, pdata in state.get("profiles", {}).items():
        plan = pdata.get("plan", "free")
        nb3 = get_pool_snapshot(refs, pdata, "nano3_1k", plan, now)
        nb2 = get_pool_snapshot(refs, pdata, "nano2_pool", plan, now)
        rows.append(
            {
                "profile": pname,
                "active": pname == state.get("active_profile"),
                "account": pdata.get("account"),
                "plan": plan,
                "nano3_1k": f"{nb3['used']}/{nb3['limit']}",
                "nano2_pool": f"{nb2['used']}/{nb2['limit']}",
            }
        )
    if args.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return 0
    print("=== Profiles cadastrados no rastreador local ===")
    for r in rows:
        mark = "*" if r["active"] else " "
        acct = r["account"] or "(e-mail não definido)"
        print(
            f"  {mark} {r['profile']:16s} | conta={acct:28s} | plano={r['plan']:8s} "
            f"| NB3={r['nano3_1k']} | NB2={r['nano2_pool']}"
        )
    return 0


def cmd_use_profile(args: argparse.Namespace) -> int:
    refs = load_refs()
    state = load_state()
    pdata = get_profile_state(state, args.profile)
    if args.account is not None:
        pdata["account"] = args.account.strip() or None
    if args.plan:
        if args.plan not in refs["plans"]:
            print(f"Erro: plano inválido '{args.plan}'.", file=sys.stderr)
            return 2
        pdata["plan"] = args.plan
    state["active_profile"] = args.profile.strip()
    save_state(state)
    acct = pdata.get("account") or "(e-mail não definido)"
    print(f"[OK] Profile ativo alterado para '{state['active_profile']}' | Conta: {acct} | Plano: {pdata['plan']}")
    return 0


def cmd_set_account(args: argparse.Namespace) -> int:
    state = load_state()
    profile = resolve_profile_name(state, args.profile)
    pdata = get_profile_state(state, profile)
    pdata["account"] = args.account.strip()
    save_state(state)
    print(f"[OK] Conta vinculada ao profile '{profile}': {pdata['account']}")
    return 0


def cmd_set_plan(args: argparse.Namespace) -> int:
    refs = load_refs()
    if args.plan not in refs["plans"]:
        print(f"Erro: plano inválido '{args.plan}'.", file=sys.stderr)
        return 2
    state = load_state()
    profile = resolve_profile_name(state, args.profile)
    pdata = get_profile_state(state, profile)
    pdata["plan"] = args.plan
    save_state(state)
    print(f"[OK] Plano do profile '{profile}' atualizado para '{args.plan}' ({refs['plans'][args.plan]['label']}).")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    refs = load_refs()
    if args.pool not in refs["pools"]:
        print(f"Erro: pool inválido '{args.pool}'. Válidos: {', '.join(refs['pools'])}", file=sys.stderr)
        return 2
    state = load_state()
    now = datetime.now(timezone.utc)
    if _refresh_all(state, now):
        save_state(state)
    profile = resolve_profile_name(state, args.profile)
    pdata = get_profile_state(state, profile)
    plan = args.plan or pdata.get("plan", "free")
    snap = get_pool_snapshot(refs, pdata, args.pool, plan, now)
    ok = snap["available"] and (snap["used"] + args.count <= snap["limit"])
    payload = {
        "ok": ok,
        "profile": profile,
        "account": pdata.get("account"),
        "requested": args.count,
        "plan": plan,
        **snap,
    }
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        acct = f" ({pdata['account']})" if pdata.get("account") else ""
        if not snap["available"]:
            print(f"[BLOQUEADO] [{profile}{acct}] '{snap['display_name']}' não está disponível no plano '{plan}'.")
        elif ok:
            print(
                f"[OK] [{profile}{acct}] {snap['display_name']}: {args.count} solicitada(s) "
                f"| uso {snap['used']}/{snap['limit']} (ficarão {snap['remaining'] - args.count} restantes)."
            )
        else:
            print(
                f"[BLOQUEADO] [{profile}{acct}] Cota insuficiente em {snap['display_name']}: "
                f"pediu {args.count}, restam {snap['remaining']}/{snap['limit']}. Reset: {snap['reset_display']}"
            )
    return 0 if ok else 2


def cmd_record(args: argparse.Namespace) -> int:
    refs = load_refs()
    if args.pool not in refs["pools"]:
        print(f"Erro: pool inválido '{args.pool}'.", file=sys.stderr)
        return 2
    if args.count < 0:
        print("Erro: --count deve ser >= 0.", file=sys.stderr)
        return 2
    state = load_state()
    now = datetime.now(timezone.utc)
    _refresh_all(state, now)
    profile = resolve_profile_name(state, args.profile)
    pdata = get_profile_state(state, profile)
    pools = pdata.setdefault("pools", {})
    pstate = _refresh_pool(pools.get(args.pool), now)
    if args.count > 0:
        if not pstate.get("first_used_at"):
            pstate["first_used_at"] = now.isoformat()
        pstate["used"] = int(pstate.get("used", 0)) + args.count
    pools[args.pool] = pstate

    entry = {
        "timestamp_utc": now.isoformat(),
        "profile": profile,
        "account": pdata.get("account"),
        "pool": args.pool,
        "count": args.count,
        "model": args.model or "",
        "prompt": (args.prompt or "")[:180],
        "out": args.out or "",
        "note": args.note or "",
    }
    pdata.setdefault("history", []).append(entry)
    pdata["history"] = pdata["history"][-MAX_HISTORY:]
    save_state(state)

    plan = pdata.get("plan", "free")
    snap = get_pool_snapshot(refs, pdata, args.pool, plan, now)
    if args.json:
        print(json.dumps({"profile": profile, "recorded": entry, "pool_status": snap}, indent=2, ensure_ascii=False))
    else:
        acct = f" ({pdata['account']})" if pdata.get("account") else ""
        print(
            f"[REGISTRADO] [{profile}{acct}] +{args.count} em {snap['display_name']} "
            f"-> {snap['used']}/{snap['limit']} (restam {snap['remaining']}) | Reset: {snap['reset_display']}"
        )
    return 0


def cmd_set_used(args: argparse.Namespace) -> int:
    refs = load_refs()
    if args.pool not in refs["pools"]:
        print(f"Erro: pool inválido '{args.pool}'.", file=sys.stderr)
        return 2
    state = load_state()
    now = datetime.now(timezone.utc)
    profile = resolve_profile_name(state, args.profile)
    pdata = get_profile_state(state, profile)
    if args.used <= 0:
        pdata.setdefault("pools", {})[args.pool] = {"used": 0, "first_used_at": None}
    else:
        hours_left = args.reset_in_hours if args.reset_in_hours is not None else 24.0
        first_used = now - (ROLLING_WINDOW - timedelta(hours=hours_left))
        pdata.setdefault("pools", {})[args.pool] = {
            "used": int(args.used),
            "first_used_at": first_used.isoformat(),
        }
    save_state(state)
    snap = get_pool_snapshot(refs, pdata, args.pool, pdata.get("plan", "free"), now)
    acct = f" ({pdata['account']})" if pdata.get("account") else ""
    print(f"[OK] [{profile}{acct}] Reconciliado {snap['display_name']}: {snap['used']}/{snap['limit']} | Reset: {snap['reset_display']}")
    return 0


def cmd_reset(args: argparse.Namespace) -> int:
    refs = load_refs()
    state = load_state()
    if args.all_profiles:
        for pdata in state.get("profiles", {}).values():
            if args.pool == "all":
                pdata["pools"] = {}
            elif args.pool in refs["pools"]:
                pdata.setdefault("pools", {})[args.pool] = {"used": 0, "first_used_at": None}
            else:
                print(f"Erro: pool inválido '{args.pool}'.", file=sys.stderr)
                return 2
        save_state(state)
        print(f"[OK] Reset ('{args.pool}') aplicado em todos os profiles.")
        return 0

    profile = resolve_profile_name(state, args.profile)
    pdata = get_profile_state(state, profile)
    if args.pool == "all":
        pdata["pools"] = {}
        msg = f"Todos os pools locais do profile '{profile}' foram zerados."
    elif args.pool in refs["pools"]:
        pdata.setdefault("pools", {})[args.pool] = {"used": 0, "first_used_at": None}
        msg = f"Pool '{args.pool}' do profile '{profile}' zerado localmente."
    else:
        print(f"Erro: pool inválido '{args.pool}'. Use 'all' ou um pool válido.", file=sys.stderr)
        return 2
    save_state(state)
    print(f"[OK] {msg}")
    return 0


def cmd_history(args: argparse.Namespace) -> int:
    state = load_state()
    profile = resolve_profile_name(state, args.profile)
    pdata = get_profile_state(state, profile)
    items = pdata.get("history", [])[-args.limit :]
    if args.json:
        print(json.dumps({"profile": profile, "account": pdata.get("account"), "history": items}, indent=2, ensure_ascii=False))
        return 0
    acct = f" ({pdata['account']})" if pdata.get("account") else ""
    print(f"=== Histórico — profile: {profile}{acct} ===")
    if not items:
        print("Nenhuma geração registrada ainda neste profile.")
        return 0
    for item in items:
        dt = _parse_iso(item.get("timestamp_utc"))
        ts = dt.astimezone(BRT).strftime("%d/%m %H:%M") if dt else "?"
        print(
            f"  [{ts}] pool={item.get('pool')} (+{item.get('count')}) "
            f"model={item.get('model') or '-'} out={item.get('out') or '-'} "
            f"prompt={item.get('prompt') or '-'}"
        )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Rastreador de cotas diárias por profile/conta no Google Flow.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_status = sub.add_parser("status", help="Exibe gráfico de barras das cotas diárias por profile.")
    p_status.add_argument("--profile", default=None)
    p_status.add_argument("--all-profiles", action="store_true")
    p_status.add_argument("--plan", choices=["free", "plus_pro", "ultra"], default=None)
    p_status.add_argument("--json", action="store_true")
    p_status.set_defaults(func=cmd_status)

    p_profs = sub.add_parser("profiles", help="Lista todos os profiles e contas cadastrados.")
    p_profs.add_argument("--json", action="store_true")
    p_profs.set_defaults(func=cmd_profiles)

    p_use = sub.add_parser("use-profile", help="Define/cria o profile ativo e opcionalmente vincula o e-mail.")
    p_use.add_argument("profile")
    p_use.add_argument("--account", default=None, help="E-mail Google exibido no gráfico.")
    p_use.add_argument("--plan", choices=["free", "plus_pro", "ultra"], default=None)
    p_use.set_defaults(func=cmd_use_profile)

    p_acct = sub.add_parser("set-account", help="Define o e-mail Google exibido para um profile.")
    p_acct.add_argument("account")
    p_acct.add_argument("--profile", default=None)
    p_acct.set_defaults(func=cmd_set_account)

    p_plan = sub.add_parser("set-plan", help="Define o plano Google AI de um profile.")
    p_plan.add_argument("plan", choices=["free", "plus_pro", "ultra"])
    p_plan.add_argument("--profile", default=None)
    p_plan.set_defaults(func=cmd_set_plan)

    p_check = sub.add_parser("check", help="Verifica se há cota disponível antes de gerar.")
    p_check.add_argument("--pool", required=True)
    p_check.add_argument("--count", type=int, default=1)
    p_check.add_argument("--profile", default=None)
    p_check.add_argument("--plan", choices=["free", "plus_pro", "ultra"], default=None)
    p_check.add_argument("--json", action="store_true")
    p_check.set_defaults(func=cmd_check)

    p_rec = sub.add_parser("record", help="Registra geração bem-sucedida na cota do profile.")
    p_rec.add_argument("--pool", required=True)
    p_rec.add_argument("--count", type=int, default=1)
    p_rec.add_argument("--profile", default=None)
    p_rec.add_argument("--model", default="")
    p_rec.add_argument("--prompt", default="")
    p_rec.add_argument("--out", default="")
    p_rec.add_argument("--note", default="")
    p_rec.add_argument("--json", action="store_true")
    p_rec.set_defaults(func=cmd_record)

    p_set = sub.add_parser("set-used", help="Reconcilia manualmente o uso local com a UI do Flow.")
    p_set.add_argument("--pool", required=True)
    p_set.add_argument("--used", type=int, required=True)
    p_set.add_argument("--profile", default=None)
    p_set.add_argument("--reset-in-hours", type=float, default=None)
    p_set.set_defaults(func=cmd_set_used)

    p_reset = sub.add_parser("reset", help="Zera o contador local (um pool ou 'all').")
    p_reset.add_argument("--pool", required=True)
    p_reset.add_argument("--profile", default=None)
    p_reset.add_argument("--all-profiles", action="store_true")
    p_reset.set_defaults(func=cmd_reset)

    p_hist = sub.add_parser("history", help="Exibe histórico recente de gerações do profile.")
    p_hist.add_argument("--profile", default=None)
    p_hist.add_argument("--limit", type=int, default=20)
    p_hist.add_argument("--json", action="store_true")
    p_hist.set_defaults(func=cmd_history)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

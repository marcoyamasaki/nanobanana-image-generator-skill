#!/usr/bin/env python3
"""First-run setup and environment checker for google-flow-nano-banana.

Strictly isolates instructions by host (--host antigravity or --host claude)
so each environment only sees its own config files, paths, and commands.
Uses only Python stdlib.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = SKILL_DIR / "assets"
SETUP_STATE_FILE = ASSETS_DIR / "setup_state.json"
QUOTA_STATE_FILE = ASSETS_DIR / "quota_state.json"

ANTIGRAVITY_MCP_CONFIG = Path.home() / ".gemini" / "config" / "mcp_config.json"
CLAUDE_CONFIG_CANDIDATES = [
    Path.home() / ".claude.json",
    Path.home() / ".claude" / "settings.json",
]


def _check_python() -> dict:
    ok = sys.version_info >= (3, 10)
    return {
        "name": "python",
        "ok": ok,
        "detail": f"Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "fix": None if ok else "Instale Python 3.10 ou superior.",
    }


def _check_binary(name: str, candidates: list[str], fix: str) -> dict:
    found = None
    for cand in candidates:
        path = shutil.which(cand)
        if path:
            found = path
            break
    return {
        "name": name,
        "ok": found is not None,
        "detail": found or "não encontrado no PATH",
        "fix": None if found else fix,
    }


def _check_assets_writable() -> dict:
    try:
        ASSETS_DIR.mkdir(parents=True, exist_ok=True)
        probe = ASSETS_DIR / ".write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return {
            "name": "assets_writable",
            "ok": True,
            "detail": str(ASSETS_DIR),
            "fix": None,
        }
    except OSError as exc:
        return {
            "name": "assets_writable",
            "ok": False,
            "detail": f"sem permissão de escrita em {ASSETS_DIR}: {exc}",
            "fix": f"Conceda permissão de escrita para a pasta {ASSETS_DIR}.",
        }


def _check_gflow_auth(gflow_path: str | None, profile: str | None = None) -> dict:
    prof_flag = ["--profile", profile] if profile and profile != "default" else []
    login_hint = f"gflow auth login --browser chrome{' --profile ' + profile if profile and profile != 'default' else ''}"
    if not gflow_path:
        return {
            "name": "gflow_auth",
            "ok": False,
            "detail": "pulado (gflow não instalado)",
            "fix": f"Instale gflow-cli e execute: {login_hint}",
        }
    try:
        proc = subprocess.run(
            [gflow_path, "auth", "status", *prof_flag, "--json"],
            capture_output=True,
            text=True,
            timeout=25,
            check=False,
        )
        stdout = (proc.stdout or "").strip()
        if proc.returncode == 0:
            detail = "Sessão Google Flow verificada"
            try:
                data = json.loads(stdout)
                acct = data.get("account") or data.get("email") or data.get("data", {}).get("account")
                if acct:
                    detail = f"Sessão verificada ({acct})"
            except json.JSONDecodeError:
                pass
            return {"name": "gflow_auth", "ok": True, "detail": detail, "fix": None}
        return {
            "name": "gflow_auth",
            "ok": False,
            "detail": f"não autenticado (exit {proc.returncode}): {(stdout or proc.stderr or 'sessão não autenticada')[:160]}",
            "fix": f"Execute com janela gráfica local: {login_hint}",
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "name": "gflow_auth",
            "ok": False,
            "detail": f"falha ao verificar: {exc}",
            "fix": "Execute manualmente: gflow auth status",
        }


def _check_mcp_config(host: str) -> dict:
    if host == "antigravity":
        cfg = ANTIGRAVITY_MCP_CONFIG
        if cfg.exists():
            try:
                data = json.loads(cfg.read_text(encoding="utf-8"))
                servers = data.get("mcpServers", {})
                if "gflow" in servers:
                    return {
                        "name": "mcp_gflow",
                        "ok": True,
                        "detail": f"gflow configurado em {cfg}",
                        "fix": None,
                    }
            except (json.JSONDecodeError, OSError):
                pass
        return {
            "name": "mcp_gflow",
            "ok": False,
            "detail": f"entrada 'gflow' não encontrada em {cfg}",
            "fix": (
                "No terminal: agy mcp add gflow gflow mcp run\n"
                f"Ou adicione em {cfg}:\n"
                '  { "mcpServers": { "gflow": { "command": "gflow", "args": ["mcp", "run"] } } }'
            ),
        }

    # host == "claude"
    for cfg in CLAUDE_CONFIG_CANDIDATES:
        if cfg.exists():
            try:
                data = json.loads(cfg.read_text(encoding="utf-8"))
                servers = data.get("mcpServers", {})
                if "gflow" in servers:
                    return {
                        "name": "mcp_gflow",
                        "ok": True,
                        "detail": f"gflow configurado em {cfg}",
                        "fix": None,
                    }
            except (json.JSONDecodeError, OSError):
                pass
    return {
        "name": "mcp_gflow",
        "ok": False,
        "detail": "entrada 'gflow' não encontrada nas configs do Claude Code",
        "fix": (
            "Opção A (somente MCP): gflow mcp setup --target claude-code && claude mcp list\n"
            "Opção B (plugin + skills): claude plugin marketplace add ffroliva/gflow-cli && "
            "claude plugin install gflow@gflow-cli && claude plugin enable gflow@gflow-cli"
        ),
    }


def _host_instructions(host: str) -> str:
    if host == "antigravity":
        return (
            "Guia de conexão segura (Antigravity):\n"
            "  1. Atualize o uv (>= 0.13.10, corrige CVE-2026-149508) e instale gflow-cli fixado:\n"
            "       uv self update\n"
            "       uv tool install gflow-cli==0.124.0\n"
            "       uv tool run --from gflow-cli playwright install chromium\n"
            "  2. Autentique uma vez no navegador Chrome (requer interface gráfica local):\n"
            "       gflow auth login --browser chrome\n"
            "  3. Registre o servidor MCP (stdio, sem porta aberta) no Antigravity:\n"
            "       CLI: agy mcp add gflow gflow mcp run && agy mcp list\n"
            "       App: Plugins > Installed > MCP Servers > Copy Config File Path\n"
            "       IDE: menu '...' do painel do agente > MCP Servers > Manage > View raw config\n"
            '       JSON (trava gasto de vídeo com GFLOW_CLI_MAX_CREDITS=0):\n'
            '         { "mcpServers": { "gflow": { "command": "gflow", "args": ["mcp", "run"], "env": { "GFLOW_CLI_MAX_CREDITS": "0" } } } }\n'
            "  4. Skill local esperada em:\n"
            "       .agents/skills/google-flow-nano-banana/  ou  ~/.gemini/config/skills/google-flow-nano-banana/\n"
            "  5. Nota: nenhuma chave GEMINI_API_KEY é necessária para cotas gratuitas do Flow."
        )
    return (
        "Guia de conexão segura (Claude Code):\n"
        "  1. Atualize o uv (>= 0.13.10, corrige CVE-2026-149508) e instale gflow-cli fixado:\n"
        "       uv self update\n"
        "       uv tool install gflow-cli==0.124.0\n"
        "       uv tool run --from gflow-cli playwright install chromium\n"
        "  2. Autentique uma vez no navegador Chrome (requer interface gráfica local):\n"
        "       gflow auth login --browser chrome\n"
        "  3. Registre no Claude Code (Opção A, stdio, sem porta aberta):\n"
        "       gflow mcp setup --target claude-code && claude mcp list\n"
        '       (Recomendado adicionar env "GFLOW_CLI_MAX_CREDITS": "0" para travar gasto de vídeo.)\n'
        "  4. Permissões sugeridas em ~/.claude/settings.json:\n"
        '       "Bash(python3 *google-flow-nano-banana/scripts/*)"\n'
        "  5. Skill local esperada em:\n"
        "       .claude/skills/google-flow-nano-banana/  ou  ~/.claude/skills/google-flow-nano-banana/\n"
        "  6. Nota: nenhuma chave GEMINI_API_KEY é necessária para cotas gratuitas do Flow."
    )


def _check_uv_security() -> dict:
    import re

    uv_path = shutil.which("uv")
    if not uv_path:
        return {
            "name": "uv",
            "ok": False,
            "detail": "não encontrado no PATH",
            "fix": "Instale o uv (>= 0.13.10): https://docs.astral.sh/uv/",
        }
    try:
        proc = subprocess.run([uv_path, "--version"], capture_output=True, text=True, timeout=10, check=False)
        ver_str = (proc.stdout or proc.stderr or "").strip()
        m = re.search(r"(\d+)\.(\d+)\.(\d+)", ver_str)
        if m:
            ver = tuple(int(x) for x in m.groups())
            if ver < (0, 13, 10):
                return {
                    "name": "uv",
                    "ok": False,
                    "detail": f"{ver_str} (vulnerável a CVE-2026-149508, fix em >= 0.13.10)",
                    "fix": "Atualize com: uv self update (ou pelo gerenciador de pacotes para >= 0.13.10)",
                }
        return {"name": "uv", "ok": True, "detail": f"{uv_path} ({ver_str})", "fix": None}
    except Exception as exc:  # noqa: BLE001
        return {"name": "uv", "ok": True, "detail": f"{uv_path} (versão não verificada: {exc})", "fix": None}


def _save_setup_state(host: str, plan: str | None, profile: str | None, account: str | None) -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    prof = (profile or "default").strip()
    state = {
        "completed": True,
        "host": host,
        "profile": prof,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    if plan:
        state["plan"] = plan
    if account:
        state["account"] = account.strip()
    SETUP_STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if plan or profile or account:
        sys.path.insert(0, str(SKILL_DIR / "scripts"))
        import quota as quota_mod

        qdata = quota_mod.load_state()
        pdata = quota_mod.get_profile_state(qdata, prof)
        if plan:
            pdata["plan"] = plan
        if account:
            pdata["account"] = account.strip()
        qdata["active_profile"] = prof
        quota_mod.save_state(qdata)


def _check_playwright_security() -> dict:
    import re

    uv_path = shutil.which("uv")
    if not uv_path or not shutil.which("gflow"):
        return {
            "name": "playwright_sec",
            "ok": True,
            "detail": "verificação pendente (gflow não instalado ainda)",
            "fix": None,
        }
    try:
        proc = subprocess.run(
            [uv_path, "tool", "run", "--from", "gflow-cli", "python", "-c",
             "import importlib.metadata as m; print(m.version('playwright'))"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        ver_str = (proc.stdout or "").strip()
        m = re.search(r"(\d+)\.(\d+)\.(\d+)", ver_str)
        if m:
            ver = tuple(int(x) for x in m.groups())
            if ver < (1, 55, 1):
                return {
                    "name": "playwright_sec",
                    "ok": False,
                    "detail": f"playwright {ver_str} (vulnerável a CVE-2025-59288, fix em >= 1.55.1)",
                    "fix": "Atualize gflow-cli/playwright: uv tool install --force gflow-cli==0.124.0",
                }
            return {"name": "playwright_sec", "ok": True, "detail": f"playwright {ver_str} (>= 1.55.1)", "fix": None}
    except Exception:  # noqa: BLE001
        pass
    return {"name": "playwright_sec", "ok": True, "detail": "versão não consultada", "fix": None}


def _check_profile_permissions() -> dict:
    if os.name != "posix":
        return {"name": "profile_perms", "ok": True, "detail": "Windows ACLs (verifique manualmente se necessário)", "fix": None}
    candidates = [
        Path.home() / ".local" / "share" / "gflow-cli",
        Path.home() / "Library" / "Application Support" / "gflow-cli",
    ]
    insecure: list[str] = []
    checked = 0
    for base in candidates:
        if not base.exists():
            continue
        for pdir in base.glob("profile_*"):
            if pdir.is_dir():
                checked += 1
                mode = pdir.stat().st_mode & 0o777
                if mode & 0o077:
                    insecure.append(f"{pdir} ({oct(mode)})")
    if insecure:
        fix_cmds = "\n".join(f"chmod 700 '{item.split(' (')[0]}'" for item in insecure)
        return {
            "name": "profile_perms",
            "ok": False,
            "detail": f"permissão aberta em cookies de sessão: {', '.join(insecure)}",
            "fix": fix_cmds,
        }
    return {
        "name": "profile_perms",
        "ok": True,
        "detail": f"{checked} profile(s) verificado(s) (0700 ok)" if checked else "nenhum profile salvo ainda",
        "fix": None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Verifica ambiente e conexão MCP/CLI do Google Flow.")
    parser.add_argument("--host", choices=["antigravity", "claude"], required=True)
    parser.add_argument("--plan", choices=["free", "plus_pro", "ultra"], default=None)
    parser.add_argument("--profile", default=None, help="Nome do profile gflow (padrão: default).")
    parser.add_argument("--account", default=None, help="E-mail Google exibido no gráfico de cotas.")
    parser.add_argument("--mark-done", action="store_true", help="Marca o setup inicial como concluído.")
    parser.add_argument("--json", action="store_true", help="Saída em JSON.")
    args = parser.parse_args()

    if args.mark_done:
        _save_setup_state(args.host, args.plan, args.profile, args.account)
        payload = {
            "status": "ok",
            "setup_state": str(SETUP_STATE_FILE),
            "host": args.host,
            "profile": args.profile or "default",
        }
        if args.json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            print(f"[OK] Setup marcado como concluído para host '{args.host}' em {SETUP_STATE_FILE}")
        return 0

    gflow_path = shutil.which("gflow")
    checks = [
        _check_python(),
        _check_uv_security(),
        _check_binary("gflow", ["gflow"], "Instale versão fixada: uv tool install gflow-cli==0.124.0"),
        _check_playwright_security(),
        _check_profile_permissions(),
        _check_binary(
            "chrome",
            ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"],
            "Instale o Google Chrome ou rode: uv tool run --from gflow-cli playwright install chromium",
        ),
        _check_assets_writable(),
        _check_mcp_config(args.host),
        _check_gflow_auth(gflow_path, args.profile),
    ]

    auth_check = checks[-1]
    login_required = not auth_check["ok"]
    prof_flag = f" --profile {args.profile}" if args.profile and args.profile != "default" else ""
    login_cmd = f"gflow auth login --browser chrome{prof_flag}"
    login_prompt = (
        f"Você ainda não está logado no Google Flow (profile: {args.profile or 'default'}). "
        f"Posso executar '{login_cmd}' para abrir o Chrome e você escolher a conta Google?"
        if login_required
        else None
    )

    all_ok = all(c["ok"] for c in checks)
    upscale_2k_info = (
        "O upscale 2K NÃO é executado automaticamente. Quando quiser maior resolução, "
        "peça explicitamente (ex.: '--upscale 2k' ou 'flow_image.py upscale --scale 2k') — "
        "usa a cota separada upscale_2k (200/dia Free, 500/dia Plus/Pro/Ultra, 0 créditos de vídeo)."
    )
    multi_account_warning = (
        "É tecnicamente possível usar vários profiles/contas Google separadas para acompanhar cotas individuais, "
        "mas isso fica por conta e risco do usuário. Pelos Termos de Uso e Política de Uso Proibido de IA Generativa "
        "do Google, contornar limites/cotas com múltiplas contas ou automação pode causar bloqueio 'atividade incomum' "
        "(horas/dias), limitação de taxa e até suspensão da conta e de contas relacionadas (mesmo IP/dispositivo/recuperação)."
    )
    result = {
        "host": args.host,
        "profile": args.profile or "default",
        "all_ok": all_ok,
        "login_required": login_required,
        "login_prompt": login_prompt,
        "upscale_2k_info": upscale_2k_info,
        "multi_account_warning": multi_account_warning,
        "setup_done_flag": SETUP_STATE_FILE.exists(),
        "checks": checks,
        "account_safety_warning": (
            "Google Flow não possui API pública nem servidor MCP oficial. "
            "O gflow-cli é um projeto independente (MIT) que automatiza sua própria sessão "
            "logada no Chrome. Use por sua conta e risco (evite lotes agressivos)."
        ),
    }

    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(f"=== Diagnóstico google-flow-nano-banana ({args.host}) ===")
        for c in checks:
            icon = "[OK]" if c["ok"] else "[PENDENTE]"
            print(f"  {icon:10s} {c['name']:16s} -> {c['detail']}")
            if not c["ok"] and c["fix"]:
                for line in c["fix"].splitlines():
                    print(f"             Correção: {line}")
        if login_required and login_prompt:
            print()
            print("Ação necessária (Login Google Flow):")
            print(f"  {login_prompt}")
        print()
        print("Dica de 1º uso — Upscale 2K opcional:")
        print(f"  {upscale_2k_info}")
        print()
        print("Aviso de Segurança / Termos de Uso (automação e múltiplas contas):")
        print(f"  {result['account_safety_warning']}")
        print(f"  {multi_account_warning}")
        if not all_ok:
            print()
            print(_host_instructions(args.host))
        elif not SETUP_STATE_FILE.exists():
            print()
            print(
                f"Tudo pronto! Após confirmar o plano e o aviso acima, rode:\n"
                f"  python3 {Path(__file__).resolve()} --host {args.host} --plan free --mark-done"
            )

    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

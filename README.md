# Google Flow — Nano Banana Skill (Opção A com MCP)

Skill portátil para **Antigravity** e **Claude Code** que conecta ao **Google Flow** via servidor MCP [`gflow-cli`](https://github.com/ffroliva/gflow-cli) para gerar e ampliar imagens com os modelos **Nano Banana 3, 2.1 e 2 Lite** usando as **cotas gratuitas diárias** (sem necessidade de `GEMINI_API_KEY` paga).

## Recursos

- **Controle de cotas gratuitas diárias (24h móveis):** gráfico de barras horizontal com contagem regressiva em **BRT**, bloqueio de `nano-pro` (aposentado em 22/12/2026) e registro apenas de gerações bem-sucedidas.
- **Personagens persistentes (`scripts/characters.py`):** registro portátil em `references/characters_registry.json` + integração com entidades `CHARACTER` nativas do Flow (`create-flow --image`, 0 créditos de vídeo) e fallback automático para `--ref` local.
- **Cartões de instrução persistentes (`scripts/instructions.py`):** modo duplo — injeção direta no prompt (funciona em qualquer host, incluindo `flow.google.com`) + exportação TOML / sincronização opcional (`sync-flow`).
- **Ordem de qualidade e upscale 2K opcional:** consome `nano3` 1K → `nano2` 1K → `nano2-lite` 1K por padrão; **não faz upscale 2K automaticamente** (informa no 1º uso e executa sob solicitação com `--upscale 2k`, usando a cota separada `upscale_2k`).
- **Cotas por profile (`scripts/quota.py`):** acompanhe contas/profiles separados no gráfico de cotas (ex.: pessoal e trabalho) com e-mail exibido.
- **Wrapper seguro (`scripts/flow_image.py`):** `--dry-run`, validação prévia de cota, `--character`, `--card`, nome do modelo no arquivo gerado, `GFLOW_CLI_MAX_CREDITS=0` e proteção contra reenvio automático em falhas ambíguas.
- **Diagnóstico isolado por host (`scripts/setup_check.py`):** `--host antigravity` ou `--host claude`.

## Instalação Rápida

Clone diretamente na pasta de skills do seu cliente:

```bash
# Antigravity (global)
git clone https://github.com/marcoyamasaki/nanobanana-image-generator-skill.git ~/.gemini/config/skills/google-flow-nano-banana

# Claude Code (global)
git clone https://github.com/marcoyamasaki/nanobanana-image-generator-skill.git ~/.claude/skills/google-flow-nano-banana
```

Siga o passo a passo completo em **[README_PRIMEIRO_USO.md](./README_PRIMEIRO_USO.md)** para instalar o `gflow-cli`, fazer login no Chrome e registrar o servidor MCP (`gflow mcp run`).

> **Aviso — automação e múltiplas contas (conta e risco do usuário):**
> - O Google Flow não possui API pública nem servidor MCP oficial. O `gflow-cli` é um projeto independente (MIT) que automatiza sua própria sessão logada no Chrome.
> - É tecnicamente possível configurar **várias contas Google separadas** (profiles distintos) para acompanhar as cotas individuais de cada conta, mas **isso fica por conta e risco do usuário**.
> - Pelos [Termos de Uso do Google](https://policies.google.com/terms) (vigência 30/07/2026) e pela [Política de Uso Proibido de IA Generativa](https://policies.google.com/terms/generative-ai/use-policy) (atualização anunciada para 05/01/2027), contornar limites/cotas com múltiplas contas ou automação pode acionar bloqueios de **"atividade incomum" / Erro 403** (horas ou dias), limitação de taxa e **risco de suspensão da conta e de contas relacionadas** (mesmo IP, dispositivo, cookies, telefone/e-mail de recuperação ou perfil de pagamento — podendo afetar Gmail, Drive, Fotos e YouTube). Veja os detalhes em [README_PRIMEIRO_USO.md](./README_PRIMEIRO_USO.md#alerta-sobre-m%C3%BAltiplas-contas-e-regras-do-google).

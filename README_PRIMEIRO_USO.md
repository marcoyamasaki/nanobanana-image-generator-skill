# Guia de Primeiro Uso — Google Flow (Nano Banana · Opção A com MCP)

Esta skill conecta o **Antigravity** ou o **Claude Code** à sua conta do **Google Flow** pela **Opção A (servidor MCP `gflow mcp run` + esta skill)** para:
- gerar e ampliar imagens com **Nano Banana 3, 2.1 e 2 Lite** usando as **cotas gratuitas diárias**;
- manter **personagens consistentes** em várias imagens (registro portátil + entidades `CHARACTER` nativas do Flow com **0 créditos de vídeo**);
- aplicar **cartões de instrução persistentes** (estilo, luz, paleta, composição e o que evitar) em qualquer projeto.

---

## 1. Por que usar o Google Flow (e a Opção A)?

- Na **Gemini API (Google AI Studio)**, **nenhum modelo Nano Banana possui Free Tier** — todos exigem conta paga.
- No **Google Flow (`flow.google.com`)**, **todas as imagens e upscales custam 0 créditos de vídeo** e têm cota diária própria.
- Como o Flow não tem API pública nem MCP oficial, a ponte é feita pelo projeto open-source (MIT) **`gflow-cli`** (`github.com/ffroliva/gflow-cli`).
- Na **Opção A**, o `gflow` fornece apenas o **servidor MCP** (execução) e esta skill cuida das **cotas, consistência de personagens e cartões de instrução**, sem duplicar ferramentas e funcionando igual no Antigravity e no Claude Code.

> **Aviso de segurança / Termos de Uso:**
> O `gflow-cli` é independente e não afiliado ao Google. Ele automatiza sua própria sessão logada no Chrome. Use com moderação, sem VPN/proxy suspeito e sem rajadas rápidas.

---

## 2. Cotas Diárias Oficiais do Google Flow (verificado em 29/12/2026)

| Modelo / Recurso | Alias (`gflow`) | Free | Plus / Pro | Ultra |
| :--- | :--- | :---: | :---: | :---: |
| **Nano Banana 3** (1K nativo) | `nano3` | **20 / dia** | 150 / dia | 600 / dia |
| **Nano Banana 2.1 + 2 Lite** (pool compartilhado, 1K) | `nano2`, `nano2-lite` | **400 / dia** | 1.000 / dia | 1.000 / dia |
| **Nano Banana 3** (2K nativo) | `nano3` (`2k`) | Indisponível | 75 / dia | 300 / dia |
| **Upscale 2K** (todos os modelos) | `upscale --scale 2k` | **200 / dia** | 500 / dia | 500 / dia |
| **Upscale 4K / 8K** | `4k` / `8k` | Indisponível | Indisponível | 200 / 50 dia |
| **Flow Tools NB3** (`layers` / `svg`) | `layers` / `svg` | Indisponível | 30 / 15 dia | 120 / 60 dia |

- **Reset:** janela móvel de **24h após a 1ª geração** de cada pool. Falhas/bloqueios de segurança **não** descontam.
- **Modelo aposentado:** `nano-pro` (Nano Banana Pro) foi aposentado em **22/12/2026** e é bloqueado pelos scripts.

---

## 3. Instalação Única (no seu computador local)

```bash
# Garanta uv >= 0.13.10 (corrige CVE-2026-149508)
uv self update
uv --version

# Instale gflow-cli com versão fixada + navegador
uv tool install gflow-cli==0.124.0
uv tool run --from gflow-cli playwright install chromium

# Login único no Chrome e verificação
gflow auth login --browser chrome
gflow auth status
```

*(Política padrão da skill: gerar pela **ordem de qualidade primeiro** — `nano3` 1K → `nano2` 1K → `nano2-lite` 1K — com `GFLOW_CLI_MAX_CREDITS=0` para travar gasto de vídeo. O **upscale 2K NÃO é automático**: ele é opcional e informado no primeiro uso — use `--upscale 2k` quando quiser ampliar usando a cota separada `upscale_2k`.)*

---

## 4. Conectar o Servidor MCP (Opção A)

### No Antigravity
```bash
agy mcp add gflow gflow mcp run
agy mcp list
```
*(No App/IDE, também pode ser adicionado em `mcp_config.json` como `{ "mcpServers": { "gflow": { "command": "gflow", "args": ["mcp", "run"] } } }`.)*

Pasta da skill: `~/.gemini/config/skills/google-flow-nano-banana/` (ou `.agents/skills/...`).
Checagem:
```bash
python3 scripts/setup_check.py --host antigravity
```

### No Claude Code
```bash
gflow mcp setup --target claude-code
claude mcp list
```
*(Use apenas a Opção A — não instale o plugin `gflow@gflow-cli` ao mesmo tempo para não duplicar as tools.)*

Pasta da skill: `~/.claude/skills/google-flow-nano-banana/` (ou `.claude/skills/...`).
Checagem:
```bash
python3 scripts/setup_check.py --host claude
```

---

## 5. Personagens Persistentes (consistência entre várias imagens)

**Fluxo econômico (0 créditos de vídeo):**
1. Gere o retrato base usando a cota gratuita de imagens (`nano2` ou `nano3`).
2. Registre o personagem localmente (copia o retrato para `assets/characters/` para ficar portátil):
   ```bash
   python3 scripts/characters.py register \
     --alias luna --name "Luna" \
     --image ./luna_base.png \
     --project <project_id> \
     --description "menina de 8 anos, cabelo cacheado castanho, óculos redondos azuis, camiseta amarela"
   ```
3. *(Opcional, recomendado no Flow)* Promova a imagem para uma entidade `CHARACTER` nativa (**0 créditos** usando `--image`!):
   ```bash
   python3 scripts/characters.py create-flow \
     --alias luna --name "Luna" \
     --project <project_id> \
     --image ./assets/characters/luna.png
   ```
   *(O script bloqueia `--face-prompt` sem `--confirm-credit-spend` porque gerar rosto por texto gasta créditos de vídeo.)*
4. Gere quantas cenas quiser mantendo a mesma identidade:
   ```bash
   python3 scripts/flow_image.py generate \
     --character luna \
     --prompt "segurando uma lanterna em uma biblioteca antiga" \
     --aspect 16:9
   ```
   *(Se o personagem tiver `entity_id`, o script envia `--reference-entity` e `--reference-entity-name` pareados 1-para-1 como o `flow.google.com` exige. Se ainda for só local, usa automaticamente `--ref` + descrição fixa + `@Name`.)*

---

## 6. Cartões de Instrução Persistentes (direção de arte fixa)

Já vêm 3 cartões prontos em `references/instruction_cards.json`:
- `ilustracao_infantil`
- `documentario_cinematografico`
- `thumbnail_youtube`

```bash
# Listar e inspecionar
python3 scripts/instructions.py list
python3 scripts/instructions.py show ilustracao_infantil

# Criar um cartão personalizado
python3 scripts/instructions.py add \
  --card-id meu_canal \
  --title "Meu Canal" \
  --style "ilustração editorial clean com traço fino" \
  --lighting "luz natural suave da manhã" \
  --palette "azul marinho, creme e laranja queimado" \
  --composition "enquadramento amplo com respiro lateral" \
  --avoid "sem texto aleatório, sem excesso de ruído" \
  --default-model nano2 --default-aspect 16:9

# Usar combinado com personagem no dry-run / geração real
python3 scripts/flow_image.py generate \
  --character luna \
  --card ilustracao_infantil \
  --prompt "brincando com um barco de papel na chuva" \
  --dry-run
```

> **Sobre sincronização nativa no Flow (`sync-flow`):**
> O `gflow instructions` nativo ainda retorna **exit 36** em contas atendidas por `flow.google.com` (ainda não portado pelo `gflow-cli`). Por isso esta skill usa **injeção direta no prompt** por padrão (funciona 100% hoje em qualquer conta) e mantém `instructions.py sync-flow` como opção para contas `labs.google` ou versões futuras.

---

## 7. Cotas por Profile / Conta Google

O gráfico de cotas mostra sempre **qual profile e e-mail** estão sendo contabilizados:

```bash
# Definir e-mail exibido no profile padrão
python3 scripts/quota.py set-account pessoal@gmail.com --profile default

# Criar/alternar para outro profile (ex.: trabalho)
python3 scripts/quota.py use-profile trabalho --account trabalho@gmail.com --plan free

# Listar todos os profiles ou exibir todos os gráficos
python3 scripts/quota.py profiles
python3 scripts/quota.py status --all-profiles

# Reconciliar contador local de um profile específico com a UI do Flow
python3 scripts/quota.py set-used --profile default --pool nano3_1k --used 5 --reset-in-hours 18
```

> Lembre-se de autenticar o profile correspondente no `gflow`: `gflow auth login --profile trabalho --browser chrome`.

### Alerta sobre múltiplas contas e regras do Google

É tecnicamente possível usar **várias contas Google separadas** (profiles distintos) para acompanhar as cotas individuais de cada conta, mas **isso fica por conta e risco do usuário** e há **risco real de bloqueio ou suspensão pelo Google**:

- **O que dizem as políticas oficiais do Google:**
  - **[Termos de Uso do Google](https://policies.google.com/terms) (vigência 30/07/2026):** proíbem abusar/interferir nos serviços, *"contornar nossos sistemas ou medidas de proteção"*, ocultar/falsificar identidade para violar os termos e acesso automatizado não autorizado que contrarie as instruções do serviço.
  - **[Política de Uso Proibido de IA Generativa](https://policies.google.com/terms/generative-ai/use-policy) (atualização anunciada para 05/01/2027):** proíbe explicitamente **"contornar proteções contra abuso ou filtros de segurança"** e autoriza o Google a **bloquear, limitar, suspender ou encerrar o acesso** em caso de violação.
  - **Cláusulas de múltiplas contas:** em diversos produtos Google, ter contas legítimas separadas (ex.: pessoal e trabalho) é permitido por si só, **mas criar, alternar ou automatizar várias contas para contornar limites, cotas ou restrições** viola as políticas.
- **Riscos observados na prática no Google Flow:**
  - **Limitação de taxa imediata:** erro *"You're requesting generations too quickly"* (mais rígido em modelos gratuitos após alto volume diário).
  - **Bloqueio por "atividade incomum" / Erro 403:** pode durar de **horas a dias**, inclusive em planos pagos (Pro/Ultra); limpar cache ou usar guia anônima não resolve.
  - **Detecção de rotação na mesma máquina/IP:** sistemas automatizados antiabuso podem interpretar múltiplas contas rodando no mesmo host como *account pooling*/rotação, gerando até falsos positivos ao alternar contas no mesmo computador.
  - **Risco de suspensão em cascata:** violações graves ou repetidas podem suspender a conta **e contas relacionadas** (vinculadas por IP, dispositivo, cookies, telefone/e-mail de recuperação ou perfil de pagamento) — colocando em risco **Gmail, Drive, Fotos e YouTube** daquela conta Google. Recursos via `accounts.google.com` (*Start Appeal*) não garantem reativação.

---

## 8. Auditoria Rápida de Segurança (verificado em 29/12/2026)

| Ferramenta | Principais achados | Como mitigar |
| :--- | :--- | :--- |
| **`uv`** | **CVE-2026-149508** (alta, CVSS 8.8, dez/2026) em `uv 0.1.29–0.13.9` (ofuscação de ZIP em pacote malicioso). **CVE-2026-104843** (Windows, fix `>= 0.12.18`). | Atualize com `uv self update` e confirme `uv --version` **`>= 0.13.10`** (`setup_check.py` alerta automaticamente). |
| **`playwright` / Chromium** | **CVE-2025-59288** (scripts macOS sem validação TLS, fix `>= 1.55.1`). CVEs antigos de Chromium se o navegador estiver desatualizado. | Mantenha o **Google Chrome do sistema atualizado** (o `gflow` usa `channel=chrome` com sandbox nativo) e Playwright atualizado via PyPI. |
| **`gflow-cli`** | Sem CVEs públicos conhecidos; código aberto MIT com `gitleaks`, SonarCloud e OpenSSF Scorecard. **Riscos reais de design:** (1) cookies de sessão Google salvos em disco; (2) automação não-oficial sujeita aos Termos de Uso do Google; (3) cadeia de suprimentos (mantenedor único). | (1) Ative criptografia de disco (BitLocker / FileVault / LUKS) e nunca suba pastas de profile no Git; (2) use uma conta dedicada se quiser reduzir impacto; (3) fixe versão (`uv tool install gflow-cli==0.124.0`) e prefira `stdio` (`gflow mcp run`) em vez de `gflow serve`; (4) opcionalmente defina `GFLOW_CLI_MAX_CREDITS=0` para travar gasto de créditos de vídeo mantendo imagens. |

---

## 9. Dicas Rápidas

- **Nome do modelo no arquivo:** toda imagem gerada inclui o modelo/resolução no nome automaticamente (ex.: `saturno__nano3-1k.png`, `saturno__nano3-1k-up2k.png`, `cena__nano2-1k-up2k.png`).
- **Cota compartilhada entre Antigravity e Claude Code:** se usar os dois no mesmo PC, crie um link simbólico (symlink) de uma pasta da skill para a outra (ou para um diretório comum) para ambos atualizarem o mesmo `assets/quota_state.json`, `characters_registry.json` e `instruction_cards.json`.
- **Um processo por profile por vez:** evite disparar gerações simultâneas no mesmo profile (o `gflow` bloqueia com `ProfileLockedError`).

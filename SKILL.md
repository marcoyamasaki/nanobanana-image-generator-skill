---
name: google-flow-nano-banana
description: Generate and upscale images using Google Flow's Nano Banana models (Nano Banana 3, Nano Banana 2.1, Nano Banana 2 Lite) via Option A (gflow-cli MCP server or CLI) with daily free rolling 24h quota tracking in BRT, persistent characters (Flow CHARACTER entities + portable local refs), and persistent instruction cards (style/direction brief cards). Works in Antigravity and Claude Code.
---

# Google Flow — Nano Banana (Option A: MCP + Daily Free Quotas)

Use this skill to generate, edit (image-to-image / references), and upscale images using **Google Flow**'s Nano Banana models (`nano3`, `nano2`, `nano2-lite`) while protecting your **daily free image quotas**, keeping **persistent characters consistent across images**, and reusing **persistent instruction cards** for art direction.

## Important Constraints & Safety

1. **No official Google Flow API or MCP server:** Google Flow (`flow.google.com`) is a web app only. On the Gemini API (AI Studio), **none of the Nano Banana models offer a Free Tier** — all require Paid Tier billing.
2. **How connection works (Option A — recommended):** Connect via the open-source, unofficial [`gflow-cli`](https://github.com/ffroliva/gflow-cli) MCP server (`gflow mcp run`, stdio), which uses your **own signed-in Google Chrome session** locally. Automating Flow carries **account / Terms of Service risk** — warn the user on first use, avoid aggressive bursts, and keep pacing reasonable.
3. **Zero API key required:** No `GEMINI_API_KEY` is needed to consume Google Flow's daily image quotas.
4. **Context hygiene:** Do **not** inline/load generated PNGs into context unless the user explicitly asks to inspect them. Print clickable `file://` links to output files/folders instead.
5. **Retired model blocked:** `nano-pro` (**Nano Banana Pro**) was retired from Google Flow on **2026-12-22**. Never use or recommend it.

## Official Daily Image Quotas (0 Flow Video Credits)

Images and upscales in Google Flow currently cost **0 video credits** (the 50 free daily Flow credits apply only to video models). Each pool resets **24 hours after the first generation** inside that pool (rolling window, **not** midnight PT). Failed or safety-filtered generations do **not** count.

| Pool / Model | Alias (`gflow`) | Free | Plus / Pro | Ultra |
| :--- | :--- | :---: | :---: | :---: |
| Nano Banana 3 (1K nativo) | `nano3` | **20 / dia** | 150 / dia | 600 / dia |
| Nano Banana 2.1 + 2 Lite (pool compartilhado, 1K) | `nano2`, `nano2-lite` | **400 / dia** | 1.000 / dia | 1.000 / dia |
| Nano Banana 3 (2K nativo) | `nano3` (`--resolution 2k`) | Indisponível | 75 / dia | 300 / dia |
| Upscale 2K (todos os modelos) | `upscale --scale 2k` | **200 / dia** | 500 / dia | 500 / dia |
| Upscale 4K / 8K | `4k` / `8k` | Indisponível | Indisponível | 200 / 50 dia |
| Flow Tools NB3 (Image Extract / SVG Editor) | `layers` / `svg` | Indisponível | 30 / 15 dia | 120 / 60 dia |

> `gflow-cli` cannot read daily image quotas directly from Flow (`gflow_get_credits` only reads video credits). This skill tracks image pools locally in `assets/quota_state.json` via `scripts/quota.py`.

## Step 0: First-Run Setup Check (Mandatory on First Use)

Before generating anything on first use (or whenever `assets/setup_state.json` does not exist), run:

```bash
# In Antigravity:
python3 scripts/setup_check.py --host antigravity

# In Claude Code:
python3 scripts/setup_check.py --host claude
```

**Strict host isolation rule:**
- When running in **Antigravity**: show **only** Antigravity commands/paths (`agy mcp add gflow gflow mcp run`, `~/.gemini/config/mcp_config.json`, `.agents/skills/google-flow-nano-banana/`). Do **not** mention Claude Code.
- When running in **Claude Code**: show **only** Claude Code commands/paths (`gflow mcp setup --target claude-code`, `~/.claude/settings.json`, `.claude/skills/google-flow-nano-banana/`). Do **not** mention Antigravity.

Once confirmed, mark setup done (optionally linking profile and account email shown in the quota chart):
```bash
python3 scripts/setup_check.py --host <active-host> --profile <default|name> --account <email> --plan <free|plus_pro|ultra> --mark-done
```

**Security hygiene checklist (verified Dec 29, 2026):**
- Keep **`uv >= 0.13.10`** (`uv self update`) — fixes **CVE-2026-149508** (ZIP payload obfuscation).
- Pin `gflow-cli` on install (`uv tool install gflow-cli==0.124.0`) and review release notes before upgrading.
- Keep **Google Chrome** updated (`gflow` uses system Chrome with OS sandbox, and PyPI `gflow-cli` bounds Playwright well above **CVE-2025-59288** fixed in `1.55.1`).
- Prefer **`stdio` (`gflow mcp run`)** over exposing `gflow serve` on the network.
- Profile dirs store Google session cookies on disk (`0700` POSIX / ACLs on Windows) — never commit them to Git and keep full-disk encryption enabled.

## Persistent Characters (Consistency Across Multiple Images)

Use whenever the user asks to keep the same character across multiple images.

- **Local portable registry:** `references/characters_registry.json` (+ portraits saved in `assets/characters/`).
- **Zero-credit creation rule:** ALWAYS generate the base portrait first on the **free daily image quota** (`nano2` or `nano3`), then create the Flow `CHARACTER` entity from `--image` (MCP `gflow_character_create(image=...)` costs **0 Flow video credits**). Avoid `face_prompt` unless the user explicitly approves spending video credits!
- **1-to-1 pairing rule on `flow.google.com`:** Whenever attaching a saved Flow Character, **always** pass `reference_entities` (entity UUID) paired **1-to-1** with `reference_entity_names` (exact display name) — plus `@Name` in the prompt. Passing an ID without its matching name fails with exit `36`.

```bash
# List local characters / Flow characters in project (0 credits)
python3 scripts/characters.py list
python3 scripts/characters.py flow-list --project <project_id>

# Save local reference portrait (portable, works even before Flow entity creation)
python3 scripts/characters.py register \
  --alias luna --name "Luna" \
  --image ./luna_base.png \
  --project <project_id> \
  --description "menina de 8 anos, cabelo cacheado castanho, óculos redondos azuis, camiseta amarela"

# Promote portrait to native Flow CHARACTER entity (0 video credits!)
python3 scripts/characters.py create-flow \
  --alias luna --name "Luna" \
  --project <project_id> \
  --image ./assets/characters/luna.png
```
*(Via MCP when connected: `gflow_character_list`, `gflow_character_show`, `gflow_character_create(image=...)` — then mirror the returned `entity_id` into `characters.py register --entity-id ...`.)*

## Persistent Instruction Cards (Art Direction & Style Briefs)

Use whenever the user wants a repeatable visual style, palette, lighting, composition, or negative constraints across multiple generations.

- **Dual-mode design (`references/instruction_cards.json`):**
  1. **Local prompt injection (works on ALL hosts — `flow.google.com` and `labs.google`):** Built-in cards (`ilustracao_infantil`, `documentario_cinematografico`, `thumbnail_youtube`) plus any custom cards you add are injected deterministically into the final prompt (zero extra quota!).
  2. **Optional native Flow sync (`sync-flow`):** Exports `brief.toml` and calls `gflow instructions apply` + `toggle-mode --on`. Note: on accounts served `flow.google.com`, native `gflow instructions` currently returns **exit 36** (not yet ported by `gflow-cli`); `instructions.py sync-flow` handles exit `36` gracefully and tells you to keep using `--card` / `render`.

```bash
# List / inspect / add custom card
python3 scripts/instructions.py list
python3 scripts/instructions.py show ilustracao_infantil
python3 scripts/instructions.py add \
  --card-id meu_canal \
  --title "Meu Canal" \
  --style "..." --lighting "..." --palette "..." --composition "..." --avoid "..." \
  --default-model nano2 --default-aspect 16:9

# Render combined prompt for MCP gflow_generate_image call:
python3 scripts/instructions.py render --card-id ilustracao_infantil --character luna --prompt "lendo um livro no parque"

# Optional native Flow sync (graceful fallback on exit 36):
python3 scripts/instructions.py sync-flow ilustracao_infantil --project <project_id>
```

## Mandatory Interactive Workflow

Always follow these steps in order before generating images:

### Step 1: ALWAYS show daily quota bar chart (with profile + account email)
```bash
# Active profile:
python3 scripts/quota.py status

# All profiles side-by-side:
python3 scripts/quota.py status --all-profiles
python3 scripts/quota.py profiles

# Switch active profile and link account email label:
python3 scripts/quota.py use-profile trabalho --account trabalho@gmail.com --plan free
python3 scripts/quota.py set-account pessoal@gmail.com --profile default
```
Always display **which profile & email** is active alongside the bar chart. If the user says their real counter in the Flow UI differs, reconcile with:
```bash
python3 scripts/quota.py set-used --profile <name> --pool <nano3_1k|nano2_pool|upscale_2k> --used N --reset-in-hours H
```

### Step 2: Check session (0 credits / 0 image quota)
- **MCP (preferred):** call `gflow_auth_status(profile=<name>)`.
- **CLI:** run `gflow auth status --profile <name> --json`.
- If an account email is returned and missing from `quota.py`, save it with `python3 scripts/quota.py set-account <email> --profile <name>`.

### Step 3: Confirm parameters (only ask what is missing)
1. **Profile / conta:** confirm which saved profile will be used (if more than one exists).
2. **Modelo:** default `nano2` / `nano2-lite` (pool **400/dia grátis**) for drafts/batches; reserve `nano3` (**20/dia grátis**) for hero shots, crisp text, transparency, or multi-reference composition.
3. **Proporção (`aspect`):** `1:1`, `9:16`, `16:9`, `4:3`, or `3:4`.
4. **Quantidade (`count`):** `1`–`4`.
5. **Consistência (se solicitado):** qual personagem (`--character`) e/ou cartão de instrução (`--card`).

### Step 4: Pre-flight quota check / dry-run
```bash
python3 scripts/flow_image.py generate \
  --profile <name> \
  --prompt "lendo um livro no parque" \
  --character luna \
  --card ilustracao_infantil \
  --count 1 \
  --dry-run
```
Or, for direct MCP calls: run `python3 scripts/quota.py check --profile <name> --pool <pool> --count <N>`.

### Step 5: Generate (prefer MCP tool when connected)
- **Via MCP (preferred when connected):**
  1. If using a card/character, call `python3 scripts/instructions.py render ...` (or compose with the character's `@Name` + fixed description).
  2. Call `gflow_generate_image(prompt=..., model=..., aspect=..., count=..., profile=..., reference_entities=[entity_id], reference_entity_names=[display_name], reference_images=[...], project=..., out_file=...)`.
     *(Only pass `reference_entities` + `reference_entity_names` together as a 1-to-1 pair!)*
  3. **Only on success**, record usage under that exact profile:
     ```bash
     python3 scripts/quota.py record --profile <name> --pool <pool> --count <saved_count> --model <model> --prompt "<short>" --out "<path>"
     ```
- **Via CLI wrapper (`scripts/flow_image.py`):**
  ```bash
  python3 scripts/flow_image.py generate \
    --profile <name> \
    --prompt "lendo um livro no parque" \
    --character luna \
    --card ilustracao_infantil \
    --count 1 \
    --out-dir ./saida_flow
  ```
- **Upscale (0 video credits, separate daily pool):**
  - MCP: `gflow_upscale_image(media_id=..., scale="2k", profile=...)`
  - CLI: `python3 scripts/flow_image.py upscale --profile <name> --media-id <uuid> --scale 2k`

### Step 6: Golden Rule on Errors & Post-Run Report
- **Never auto-resend ambiguous failures.** If an error reports `charged: "maybe"` or `"yes"`, tell the user to inspect their Flow project (`gflow data list` or Flow UI) before regenerating.
- Failed or safety-filtered generations do **not** consume daily Flow quota — do **not** run `quota.py record`.
- On partial multi-image saves (exit `80`), record only the saved images and list `missing_media_ids`.
- After success, print clickable `file://` links to the saved image(s) and re-run `python3 scripts/quota.py status`.

See [README_PRIMEIRO_USO.md](./README_PRIMEIRO_USO.md) for full Portuguese setup and usage instructions.

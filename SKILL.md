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
6. **STRICT — Nano Banana ONLY (ask before fallback previews):** While Google Flow Nano Banana quotas are available, **NEVER** generate images (not even previews or mockups) using any other built-in or external image generator. **Only when no Nano Banana quota is available** (all daily pools exhausted, showing the next BRT reset time) — or when `gflow` is unavailable in the environment — **stop and ask the user first** whether they want to use another available tool solely for a **preview or mockup**. Never invoke another image generator silently, and if approved, clearly label the output as coming from that other tool (not Nano Banana / Google Flow).
7. **Model name in every generated filename (mandatory):** Always include the exact model/resolution slug in the output filename using `__<slug>`:
   - `nano3` 1K → `<name>__nano3-1k.png` (if user requests 2K upscale → `<name>__nano3-1k-up2k.png`)
   - `nano2` 1K → `<name>__nano2-1k.png` (if user requests 2K upscale → `<name>__nano2-1k-up2k.png`)
   - `nano2-lite` 1K → `<name>__nano2-lite-1k.png` (if user requests 2K upscale → `<name>__nano2-lite-1k-up2k.png`)
   - `nano3` 2K native → `<name>__nano3-2k.png`
   - Approved non-Nano-Banana preview/mockup fallback → `<name>__<tool>-preview.png`
   `flow_image.py` enforces this automatically for `--out-file`, `--out-dir`, multi-image outputs, and requested 2K upscales. When calling MCP `gflow_generate_image` directly, pass `out_file="<slug>__<model>-1k.png"` and rename any upscaled file with `__<model>-1k-up2k`.
8. **NO automatic 2K upscale (inform on first use):** Do **NOT** run 2K upscale automatically after generating an image. On the **first use**, explicitly inform the user that optional **2K upscale** is available (`--upscale 2k` / `flow_image.py upscale --scale 2k` / MCP `gflow_upscale_image`, consuming the separate `upscale_2k` pool: **200/dia** Free, **500/dia** Plus/Pro/Ultra, **0 Flow video credits**).
9. **Multi-account / separate accounts warning (at user's own risk):** This skill supports isolated profiles (`quota.py use-profile` / `gflow --profile`) to track quotas per legitimate account separately (e.g., personal vs. work). **Using multiple Google accounts or rotating profiles to bypass daily quotas/limits is at the user's own risk and may trigger blocking or suspension by Google:**
   - **Google Terms of Service** (`https://policies.google.com/terms`, effective July 30, 2026) prohibit bypassing systems/protective measures, hiding/misrepresenting identity to violate terms, and unauthorized automated access.
   - **Generative AI Prohibited Use Policy** (`https://policies.google.com/terms/generative-ai/use-policy`, update announced Jan 5, 2027) prohibits circumventing abuse protections and authorizes Google to limit, block, suspend, or terminate access.
   - **Anti-abuse enforcement in Google Flow:** running multiple accounts on the same machine/IP can look like account pooling/rotation to automated anti-abuse systems, triggering short-term rate limits (*"You're requesting generations too quickly"*), **"unusual activity" / Error 403** lockouts lasting hours to days (even on paid Pro/Ultra plans), and **cascading suspension risk** across related accounts linked by IP, device, cookies, recovery phone/email, or payment profile (potentially affecting Gmail, Drive, Photos, YouTube). Appeals via `accounts.google.com` (*Start Appeal*) have no guarantee of reinstatement.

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

**First-use & unauthenticated login rule (mandatory):**
- Always execute `setup_check.py` (security rules included) automatically on first use or when `gflow_auth` is missing/expired.
- If the user is **not logged in** (`login_required: true`), explicitly inform them and **ask permission before running** `gflow auth login --browser chrome` (mentioning they can pick any Google account/email inside the Chrome window).
  - Once approved **on a local desktop with GUI**: run `gflow auth login --browser chrome` (or `--profile <name>`), then re-check `gflow auth status` and save the email with `quota.py set-account`.
  - If running in a **headless remote VM** where the user cannot interact with a Chrome login window, explain that interactive login cannot be completed remotely and show the exact command for their local machine.
- On **first use**, also explicitly inform the user about:
  1. **Optional 2K upscale (NOT automatic):** they can request 2K upscale when desired (`--upscale 2k` or `flow_image.py upscale --scale 2k` / MCP `gflow_upscale_image`), consuming the separate `upscale_2k` pool (`200/dia` Free, `500/dia` Plus/Pro/Ultra, 0 Flow video credits).
  2. **Automation & multi-account risk:** using multiple separate Google accounts/profiles to extend or bypass quotas is **at the user's own risk** and may trigger rate limits, *"unusual activity"* lockouts, or suspension of the account and related accounts under Google's Terms of Service and Generative AI Prohibited Use Policy.

**Security hardening enforced by the skill layer (verified Dec 29, 2026):**
- `setup_check.py` checks **`uv >= 0.13.10`** (**CVE-2026-149508** / **CVE-2026-104843**), **`playwright >= 1.55.1`** (**CVE-2025-59288**), and **POSIX `0700` permissions** on `profile_*` session cookie dirs.
- Install commands pin **`gflow-cli==0.124.0`** (review release diffs before upgrading).
- `flow_image.py` sets **`GFLOW_CLI_MAX_CREDITS=0`** by default in subprocess `env` (hard-blocks accidental video credit spend while still generating images and upscales!). Also add `"env": { "GFLOW_CLI_MAX_CREDITS": "0" }` to the MCP `gflow` entry in `mcp_config.json`.
- Keep **Google Chrome** updated (`gflow` uses system Chrome with OS sandbox) and prefer **`stdio` (`gflow mcp run`)** over exposing `gflow serve` on the network.

## Quality-First Model Rotation & Optional 2K Upscale

Always consume daily image quotas in **highest-quality order first** (1K native by default; **do NOT upscale to 2K automatically**):

1. **`nano3` (Nano Banana 3, 1K nativo)** — `nano3_1k` (`20/dia` Free, `150/dia` Plus/Pro, `600/dia` Ultra) — **START HERE!**
2. **`nano2` (Nano Banana 2.1, 1K)** — `nano2_pool` (`400/dia` Free, `1.000/dia` Plus/Pro/Ultra) — **auto-fallback when `nano3_1k` runs out.**
3. **`nano2-lite` (Nano Banana 2 Lite, 1K)** — shares `nano2_pool` — ultra-fast fallback / explicit draft mode.
4. **Optional 2K Upscale (opt-in only, `--upscale 2k`):** **NOT** executed automatically. On first use, inform the user that it is available. Only when the user explicitly requests 2K upscale, run `gflow image upscale <media_id> --scale 2k` (or pass `--upscale 2k` to `flow_image.py generate`, or MCP `gflow_upscale_image(media_id=..., scale="2k", profile=...)`) using the separate `upscale_2k` pool (`200/dia` Free, `500/dia` Plus/Pro/Ultra, 0 Flow video credits).

## Persistent Characters (Consistency Across Multiple Images)

Use whenever the user asks to keep the same character across multiple images.

- **Local portable registry:** `references/characters_registry.json` (+ portraits saved in `assets/characters/`).
- **Zero-credit creation rule:** ALWAYS generate the base portrait first on the **free daily image quota** (`nano3` 1K → `nano2` 1K), then create the Flow `CHARACTER` entity from `--image` (MCP `gflow_character_create(image=...)` costs **0 Flow video credits**). Avoid `face_prompt` unless the user explicitly approves spending video credits!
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
  1. **Local prompt injection (works on ALL hosts — `flow.google.com` and `labs.google`):** Built-in cards (`ilustracao_infantil`, `documentario_cinematografico`, `thumbnail_youtube`) plus any custom cards you add are injected deterministically into the final prompt (zero extra quota!). All presets use `default_model: "auto"` (quality-first rotation).
  2. **Optional native Flow sync (`sync-flow`):** Exports `brief.toml` and calls `gflow instructions apply` + `toggle-mode --on`. Note: on accounts served `flow.google.com`, native `gflow instructions` currently returns **exit 36** (not yet ported by `gflow-cli`); `instructions.py sync-flow` handles exit `36` gracefully and tells you to keep using `--card` / `render`.

```bash
# List / inspect / add custom card
python3 scripts/instructions.py list
python3 scripts/instructions.py show ilustracao_infantil
python3 scripts/instructions.py add \
  --card-id meu_canal \
  --title "Meu Canal" \
  --style "..." --lighting "..." --palette "..." --composition "..." --avoid "..." \
  --default-model auto --default-aspect 16:9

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
2. **Modelo (padrão `auto` = ordem de qualidade):** **`nano3` 1K** primeiro → **`nano2` 1K** → **`nano2-lite` 1K**, salvo se o usuário pedir outro modelo explicitamente.
3. **Upscale (padrão: `none` — opcional `2k`):** **NÃO** rode upscale 2K automaticamente; informe no primeiro uso que `--upscale 2k` existe (cota `upscale_2k`, 0 créditos de vídeo) e só execute se o usuário solicitar.
4. **Proporção (`aspect`):** `1:1`, `9:16`, `16:9`, `4:3`, or `3:4`.
5. **Quantidade (`count`):** `1`–`4`.
6. **Consistência (se solicitado):** qual personagem (`--character`) e/ou cartão de instrução (`--card`).

### Step 4: Pre-flight quota check / dry-run (`[STEP 1/1]` default; `[STEP 1/2]` + `[STEP 2/2]` only with `--upscale 2k`)
```bash
python3 scripts/flow_image.py generate \
  --profile <name> \
  --prompt "lendo um livro no parque" \
  --character luna \
  --card ilustracao_infantil \
  --count 1 \
  --dry-run
```
Or, for direct MCP calls: check generation pool (and check `upscale_2k` only if the user requested 2K upscale):
```bash
python3 scripts/quota.py check --profile <name> --pool <nano3_1k|nano2_pool> --count <N>
# Only when user explicitly requested 2K upscale:
python3 scripts/quota.py check --profile <name> --pool upscale_2k --count <N>
```

### Step 5: Generate (prefer MCP tool when connected; upscale 2K ONLY if requested)
- **Via MCP (preferred when connected):**
  1. If using a card/character, call `python3 scripts/instructions.py render ...` (or compose with the character's `@Name` + fixed description).
  2. Call `gflow_generate_image(prompt=..., model=<best_available: nano3 then nano2>, aspect=..., count=..., profile=..., reference_entities=[entity_id], reference_entity_names=[display_name], reference_images=[...], project=..., out_file=...)`.
  3. **Only on success**, record usage:
     ```bash
     python3 scripts/quota.py record --profile <name> --pool <pool> --count <saved_count> --model <model> --prompt "<short>" --out "<path>"
     ```
  4. **Only if the user explicitly requested 2K upscale** (and `upscale_2k` quota is available): call **`gflow_upscale_image(media_id=<returned_id>, scale="2k", profile=<name>)`**, rename output with `__<model>-1k-up2k`, and record `upscale_2k` on success.
- **Via CLI wrapper (`scripts/flow_image.py` — defaults to 1K with no upscale + `GFLOW_CLI_MAX_CREDITS=0`):**
  ```bash
  python3 scripts/flow_image.py generate \
    --profile <name> \
    --prompt "lendo um livro no parque" \
    --character luna \
    --card ilustracao_infantil \
    --count 1 \
    --out-dir ./saida_flow
  # Add --upscale 2k ONLY when the user requests 2K upscale.
  ```

### Step 6: Golden Rule on Errors & Post-Run Report
- **Never auto-resend ambiguous failures.** If an error reports `charged: "maybe"` or `"yes"`, tell the user to inspect their Flow project (`gflow data list` or Flow UI) before regenerating.
- Failed or safety-filtered generations do **not** consume daily Flow quota — do **not** run `quota.py record`.
- On partial multi-image saves (exit `80`), record only the saved images and list `missing_media_ids`.
- After success, print clickable `file://` links to the saved image(s) and re-run `python3 scripts/quota.py status`.

See [README_PRIMEIRO_USO.md](./README_PRIMEIRO_USO.md) for full Portuguese setup and usage instructions.

# Dispensa 🫙

A personal recipe library and Mediterranean-diet weekly meal planner.
~1,180 recipes extracted from saved Instagram posts (mostly Italian) plus, eventually,
manually added recipes. The signature feature: a **live, colour-coded weekly balance
panel** tracking 8 protein categories against Mediterranean targets — adding or
removing a recipe from the week moves the bars in real time and suggests gap-fillers.

ADHD-friendly, warm, editorial, accessible. Simple, readable, robust over clever.

> The working directory is `foodiegram` (historical); the Python package is `dispensa`.
> See [docs/PLAN.md](docs/PLAN.md) for the roadmap.

---

## Pipeline overview

Instagram extraction is **one ingestion source**, not the product. The pipeline runs
locally (~monthly) and pushes structured recipes into **local Postgres — the source of
truth**. Neon (prod) is downstream; it never runs extraction or embedding itself.

Extraction is **append-only and asynchronous**: `extract` submits an OpenAI Batch job
and returns immediately; `apply` — once the batch completes — records each LLM result
as an immutable `extractions` row and never touches `recipes`. A separate `promote`
step merges the latest extraction into each recipe and **always preserves fields the
user has edited**. Semantic search (RAG) needs its own step too: `embed` re-embeds only
recipes whose extracted content actually changed.

```
Instagram app (browse & save — keeps the account warm)
  ↓ IGbulkCollector (browser ext) → export post list
  ↓ IGbulkDL --dry-run                     → food.json (captions + CDN URLs)
  ↓ dispensa sync ingest food.json       → recipe stubs + Cloudinary thumbnails
  ↓ dispensa sync extract                → submits an OpenAI Batch (async)
  ↓ dispensa sync status   (optional)    → poll batch completion
  ↓ dispensa sync apply                  → extractions rows (immutable history)
  ↓ dispensa sync promote --apply        → merge into recipes (user edits preserved)
  ↓ dispensa sync embed --changed        → re-embed recipes whose document changed

Web app: browse · search (keyword + AI/semantic) · plan weeks · edit · add manual recipes
```

`dispensa sync backfill-images` is a separate maintenance command: it scans every
recipe already in the DB (not just the recipes in one `food.json` batch) and re-uploads
a Cloudinary image for any that are missing one — useful for recipes ingested before
Cloudinary upload was wired in, or whose upload failed the first time.

---

## Quick start (dev)

```bash
cp .env.example .env
uv sync
uv run dispensa db create-database         # working DB
uv run dispensa db create-database --test  # test DB (pytest only ever uses this one)
uv run dispensa db create-tables
uv run uvicorn dispensa.api:app --reload --port 8000
```

`DATABASE_URL` defaults to local Postgres (`postgresql+psycopg2://dispensa:dispensa@
localhost:5432/dispensa`) — see `.env.example`. Serving the app needs only
`DATABASE_URL` (+ `BASIC_AUTH_*` in prod); the OpenAI/Cloudinary/Instagram secrets are
used solely by the local ingestion pipeline below.

---

## Project layout

```
src/dispensa/
  domain/        Pure models, enums, errors + pure logic (planning, pantry, shopping,
                 promote()/diff, synonyms) — no I/O, no SDKs
  storage/       Postgres-backed repositories (SQLModel rows never leave this package):
                 db.py · _tables.py · recipes_db.py · extractions_db.py ·
                 plans_db.py · pantry_db.py · targets_db.py · user_state_db.py ·
                 maintenance.py (dump/restore/reset)
  ai/            OpenAI: batch.py (Batch API submit/status/apply), embeddings.py (RAG),
                 repair.py (pydantic-ai interactive re-extraction), prompts/*.txt
  images/        Cloudinary adapter: upload_thumbnail + is_valid_image_ref
  instagram/     instagrapi adapter, cache, auth (flagged/frozen — see below)
  app/           Use-cases, one concern per module: ingest, extraction, backfill_images,
                 promotion, embed, diff_batch, review_categories, plan_week, export,
                 import_json, search_recipes, sync_all
  routers/       FastAPI routers: recipes, plans, pantry, targets, meta
  api.py         create_app() factory: Basic auth, gzip, CORS, serves the SPA
  mcp_server.py  MCP server exposing recipes/planning to Claude (OAuth-gated /mcp)
  asgi.py        Composition root mounting api + mcp_server (what FastAPI Cloud serves)
  cli.py         Typer CLI: `dispensa db …` (maintenance) and `dispensa sync …`
                 (the ingestion pipeline) — the primary way to run everything below
  settings.py    pydantic-settings (reads .env); DATABASE_URL, OpenAI, Cloudinary, auth
frontend/        SPA (no-build ES modules): css/ tokens+base+ui+components, js/ views+components;
                 /ui.html shows every shared component
scripts/         Legacy thin argparse wrappers predating the typer CLI — export.py and
                 import_json.py are still the only way to run those two use-cases (see
                 "Promoting to prod" below); most others are superseded by `sync …`.
tests/
docs/PLAN.md     Full roadmap, architecture decisions, all specs
```

Dependencies point inward only (`cli → app → storage | ai | images | instagram →
domain`), enforced by import-linter (`uv run lint-imports`). The ORM never leaks
outside `storage/`.

---

## The sync pipeline

Everything below is `uv run dispensa sync <command>`. Writes (`ingest`, `apply`,
`promote --apply`, `embed`, `backfill-images`) print the target database and refuse a
production-looking host (`neon.tech`/`neon.build`) unless you pass `--yes` — this
pipeline is meant to run against **local** Postgres.

| Command | What it does |
|---|---|
| `dedupe-links <links.txt>` | Drop duplicate and already-known shortcodes from an IGbulkCollector links file before feeding it to IGbulkDL. |
| `ingest <food.json> --yes` | Per shortcode: new? / caption changed? / image missing or broken? Creates recipe stubs and uploads Cloudinary thumbnails **immediately** — Instagram's CDN URLs expire. |
| `backfill-images [--dry-run] --yes` | Scans every recipe in the DB (not just one `food.json`) and re-uploads a durable image for any still missing one. Recovers from a per-recipe upload failure (e.g. a deleted Instagram post) and reports it rather than aborting the whole run. |
| `extract [--limit N] [--all] [--codes …] [--dry-run]` | Submits an OpenAI Batch job for recipes needing extraction at the current `PROMPT_VERSION`. **Async** — returns immediately; the batch completes later. |
| `status [--batch id]` | Polls an OpenAI batch and prints its completion counts. Optional — just a convenience while waiting. Defaults to the last submitted batch. |
| `apply [--batch id] --yes` | Once the batch is `completed`, downloads its output and appends `extractions` rows. **Never touches `recipes`.** Required before `promote` — skipping this leaves `promote` with nothing to promote (`considered=0`). |
| `promote [--version V] [--batch id] [--apply] --yes` | Merges the latest extraction at a prompt version into each recipe. Dry-run by default; `--apply` writes. Always preserves fields the user has edited. |
| `embed [--force] [--codes …] [--dry-run] --yes` | Re-embeds recipes whose `recipe_document()` changed since their last embed (or that have no embedding yet). `--force` re-embeds everything. |
| `all <food.json> [--dry-run] --yes` | Runs `ingest → extract → promote → embed --changed` in order, stopping on first error. **Does not** poll `status` or run `apply` — `extract` is async, so `all` can't wait out a batch; run `status`/`apply`/`promote` by hand once it completes. |

**A full sync, start to finish:**

```bash
# 1. Browse/save on the phone as normal (keeps the account warm).
# 2. IGbulkCollector (browser ext) → export post list.
# 3. IGbulkDL --dry-run → food.json (captions + CDN URLs; no media downloads).

uv run dispensa sync ingest data/food.json --yes
uv run dispensa sync extract --limit 300         # or omit --limit for everything eligible

# … wait for the OpenAI batch to complete …
uv run dispensa sync status --batch <batch_id>   # optional, poll until "completed"
uv run dispensa sync apply --batch <batch_id> --yes

uv run dispensa sync promote --apply --yes
uv run dispensa sync embed --changed --yes
```

Submitting produces one batch per call; if you have several outstanding, apply each
archived batch (`data/batch_inputs/*.jsonl`) before promoting:

```fish
for f in data/batch_inputs/*.jsonl
    set batch (basename $f .jsonl)
    uv run dispensa sync apply --batch $batch --yes
end
uv run dispensa sync promote --apply --yes
```

**Changing the prompt or model:**

```bash
# Bump PROMPT_VERSION in src/dispensa/ai/batch.py first (e.g. 2 → 3).
uv run dispensa sync extract --all --yes    # re-submit every captioned recipe
# … status / apply as above …
uv run dispensa sync promote --version 3 --apply --yes   # user edits are never at risk
uv run dispensa sync embed --changed --yes
```

**Instagram account note:** the instagrapi login is currently flagged/frozen; nothing
in `sync` depends on it — it only ever reads a `food.json` that already exists. Never
run Instagram-facing code on the server.

---

## Database maintenance

```bash
uv run dispensa db ping                   # connect and report success
uv run dispensa db create-database        # create $DATABASE_URL if missing
uv run dispensa db create-tables          # create any missing tables
uv run dispensa db dump [--output PATH]   # pg_dump -Fc → backups/dispensa-<ts>.dump
uv run dispensa db restore <dump> --yes   # pg_restore --clean into the working DB
uv run dispensa db reset --yes            # drop + recreate every table (local only)
```

`dump`/`restore` shell out to `pg_dump`/`pg_restore`, which must be the **same major
version as the Postgres server** (they refuse to talk to a newer server than
themselves). If your server is newer than the `pg_dump` on `PATH` — e.g. Postgres.app
running Postgres 18 while your system package manager only has 17 — run the command
through a matching version instead of installing over your `PATH`:

```bash
nix shell nixpkgs#postgresql_18 -c uv run dispensa db dump
```

`restore`/`reset` refuse a production-looking host (`neon.tech`/`neon.build`) even with
`--yes` passed through the normal guard — they're wholesale, destructive, whole-DB
operations meant for the **local working database only**, never Neon. See "Promoting to
prod" below for how data actually reaches Neon.

---

## Promoting to prod (Neon)

Neon (prod) is the source of truth for everything **you** write — plans, pantry,
targets, favourites, notes and hand-written recipes (D35). Local Postgres is the
**ingest/extraction workshop**: Instagram recipes are ingested, extracted and
promoted there, and only recipe improvements move to Neon.

**Extraction never runs against Neon** — `extract`/`apply`/`promote`/`embed`/
`backfill-images` all run locally; only the *result* is pushed, so nothing gets
re-extracted or re-uploaded to Cloudinary on the way.

Promote local recipe work to Neon with `sync push` — dry run first, then apply:

```bash
uv run dispensa sync push --target '<neon-pooled-url>'            # dry run
uv run dispensa sync push --target '<neon-pooled-url>' --apply --yes
```

`sync push` **inserts** Instagram recipes Neon lacks and **updates only fields Neon
has not edited** (`edited_fields`). It never deletes, and never touches plans,
pantry, notes or manual recipes — so a push can't undo anything you did on the web
or through Claude. Take a backup first (the weekly Neon dump in `cookstagram-data`).

`import_json` is for an **initial load or disaster recovery into a local/empty
database only**; it refuses a production-looking host. `export.py` still writes one
sorted-key JSON file per recipe if you want a readable copy.

**Embeddings** are not carried by a push (the RAG vectors are recomputable). After a
push that added or changed recipes, re-embed on Neon:

```bash
DATABASE_URL='<neon-pooled-url>' uv run dispensa sync embed --changed --yes
```

That is an OpenAI embedding call per changed recipe (cheap — nothing like extraction
cost), real recomputation rather than a copy.

---

## Deploy (FastAPI Cloud + Neon)

One `fastapi deploy` ships the API, the SPA, and the OAuth-protected MCP endpoint
together (D1). The served app is the composition root `dispensa.asgi:app`
(declared under `[tool.fastapi]` in `pyproject.toml`), which mounts the
Basic-authed API at `/` and the MCP transport at `/mcp` behind OAuth 2.1. The
deploy artifact is **code only** — data reaches prod via the export/import flow
above (D2), and the filesystem is ephemeral (nothing mutable on disk in prod).

The MCP endpoint is served at the exact path `https://<host>/mcp` (no trailing
slash — give clients that URL verbatim to avoid a redirect that would drop the
`Authorization` header). It runs stateless with single-shot JSON responses, so it
survives autoscaling. Auth is bearer-JWT: an unauthenticated request gets a `401`
with `WWW-Authenticate: Bearer resource_metadata="…"`, and the protected-resource
metadata is published at `https://<host>/.well-known/oauth-protected-resource/mcp`
(naming the IdP). Tokens must carry the `/mcp` URL as their audience (RFC 8707).

### What is WorkOS? (the IdP behind `/mcp`)

**WorkOS** is the external identity provider (IdP) that logs Claude in and mints
the OAuth 2.1 tokens the `/mcp` endpoint checks. It is the *only* thing
`MCP_OAUTH_*` refers to; it does **not** touch the website's Basic-auth login
today (that stays the shared username/password until Phase 18 / D29 replaces it).
If you ever forget what WorkOS is for: it is the lock on the door Claude uses, and
nothing else.

The deploy vars map onto one WorkOS **environment** (pick Production in the WorkOS
dashboard, top-left):

| Variable | What it is in WorkOS |
|---|---|
| `MCP_OAUTH_ISSUER` | the environment's issuer URL (its "Authorized" / API keys area) |
| `MCP_OAUTH_JWKS_URI` | where WorkOS publishes the public keys that verify a token's signature |
| `MCP_OAUTH_RESOURCE_URL` | **your** `https://<host>/mcp` URL — the token's audience, not a WorkOS value |
| `MCP_OAUTH_ALLOWED_SUBJECTS` | the WorkOS **user id(s)** (`user_…`) allowed to use `/mcp` |

`MCP_OAUTH_ALLOWED_SUBJECTS` is **not a token you generate** — it is the `sub`
claim already inside the token WorkOS issues. Two ways to find your id:

- **Dashboard:** Users → your row → the id starting `user_`.
- **From the app (exact):** set the var to a placeholder (e.g. `pending`) so the
  app boots, connect Claude once, let the call be refused, then read the log line
  `Rejected MCP token: subject 'user_…' is not allowed` and paste that id in. This
  shows precisely what the verifier compares, which the AuthKit flow does not
  always make the bare dashboard id.

**Invite-only.** Keep sign-up closed so only people you add can get a token:
WorkOS dashboard → (Production) → Authentication → turn **Sign up** off; add people
under Users → Invites. A validly signed token whose `sub` is not in
`MCP_OAUTH_ALLOWED_SUBJECTS` is refused regardless, so the allow-list is the
backstop if sign-up is ever left open.

**Prerequisites**
- The app serves fine with only `DATABASE_URL` set; ingestion secrets are optional.
- FastAPI Cloud supports Python 3.14 (matches `requires-python`); pin `==3.14.*` only
  if a dependency later forces it.
- Tables + default targets are created automatically on first boot (`init_db`), so a
  fresh Neon database is fine — but load the recipe data before/right after first deploy
  (see "Promoting to prod" above).

**Steps**

```bash
# 1. Provision a Neon Postgres database; copy its POOLED connection string.
# 2. Load your data into Neon from your laptop (data never rides in the artifact) —
#    see "Promoting to prod" above.

# 3. Deploy the code (from the repo root):
uvx fastapi deploy        # or: fastapi deploy

# 4. In the FastAPI Cloud dashboard, set env vars:
#      DATABASE_URL          = <neon-pooled-url>
#      BASIC_AUTH_USERNAME   = <you>
#      BASIC_AUTH_PASSWORD   = <strong-password>
#      CAPTURE_TOKEN         = <32+ random chars>         # optional: the share Shortcut
#      VAPID_PRIVATE_KEY     = <from `dispensa push-key`>  # optional: timer pushes
#      VAPID_SUBJECT         = mailto:<you>
#      PUSH_CRON_TOKEN       = <32+ random chars>         # optional: the minute ping
#      MCP_OAUTH_ISSUER      = <idp-issuer-url>            # gates /mcp; boot fails if any unset
#      MCP_OAUTH_JWKS_URI    = <idp-jwks-uri>
#      MCP_OAUTH_RESOURCE_URL= https://<host>/mcp         # token audience (RFC 8707)
#      MCP_OAUTH_ALLOWED_SUBJECTS = <your-idp-user-id>  # only these token subjects may use /mcp
#      CORS_ALLOW_ORIGINS    = (leave empty — the SPA is same-origin)
```

### Share sheet: the iOS Shortcut (D63)

Sharing an Instagram post to Dispensa from the phone is an iOS Shortcut, not a
native app. It sends the link with the **capture token**, a second credential that
can only add to the queue (`POST /api/instagram/queue`). It cannot read the queue,
start an extraction, or open any other page, and it never signs anyone in.

1. Make a token and set it in the FastAPI Cloud dashboard as `CAPTURE_TOKEN`
   (at least 32 characters; a shorter one stops the app from booting):

   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

2. On the iPhone, open Shortcuts and make a new shortcut called "Dispensa":
   - In its details (the (i) button), turn on **Show in Share Sheet** and set the
     accepted types to **URLs** only.
   - **Get URLs from Input** (Shortcut Input).
   - **Get Contents of URL**: URL `https://<host>/api/instagram/queue`, Method
     **POST**, Header `Authorization` = `Bearer <your token>`, Request Body
     **JSON** with one Text field `url` set to the **URLs** variable.
   - **Get Dictionary Value**: `status` from Contents of URL.
   - **If** Dictionary Value **has any value**: **Show Notification** "Queued
     (Dictionary Value)". **Otherwise**: **Get Dictionary Value** `detail` from
     Contents of URL, then **Show Notification** with it.

3. In Instagram, tap Share on a post or reel, then **Dispensa**. "Queued (ready)"
   means the caption was read; "Queued (new)" means it waits for a paste on the
   queue page; a post already in the library comes back as "already in the library".

To revoke the Shortcut, change or empty `CAPTURE_TOKEN` and redeploy.

### "Timer done" notifications: Web Push (D63)

A cooking timer can ring the phone while Dispensa is closed or the phone is
locked. The browser cannot schedule a notification itself, so the app tells the
server when each timer ends and the server sends a Web Push at that moment. On
iPhone this works only for the app added to the Home Screen (iOS 16.4 or later).

1. Make a VAPID key, then set both variables in the FastAPI Cloud dashboard:

   ```bash
   uv run dispensa push-key       # prints VAPID_PRIVATE_KEY=...
   ```

   - `VAPID_PRIVATE_KEY`: the printed value.
   - `VAPID_SUBJECT`: a contact for push services, e.g. `mailto:you@example.com`.

   Changing the key later means every phone has to subscribe again (it happens by
   itself on the next timer).

2. The server sends each alert on time from memory, but FastAPI Cloud may put an
   idle app to sleep. A free ping every minute sends anything that was missed:
   - Set `PUSH_CRON_TOKEN` (32+ random characters, same command as the capture
     token).
   - On [cron-job.org](https://cron-job.org), add a job: every minute, `POST
     https://<host>/api/push/send-due`, header `Authorization: Bearer <token>`.
     The token can only trigger that send; it reads nothing.

3. On the phone, start a timer in cooking mode and allow notifications when asked.
   Pausing or removing a timer cancels its alert; an alert more than 10 minutes
   late is dropped rather than sent.

### Exercise nudges (D64)

With the Web Push setup above done, open **More → Quick exercise** in the installed
app and tap **Turn on nudges**. Nudges need the minute ping: unlike timers, the server
does not wake itself for them. They go to one device, the last one that turned them on.

**Smoke test after deploy:** open the URL (expect a Basic-auth prompt), load a recipe,
then edit something and redeploy — the edit must survive (proves the DB, not the
ephemeral disk, is the source of truth).

> Auth is enforced on the **API** whenever `BASIC_AUTH_USERNAME` is set; leave it empty
> only for local dev. The static pages (the SPA shell and the two forwarding pages) are public by design
> so a shared recipe link can open; only `/api/*` calls demand the password.
>
> **Staying logged in.** After one valid Basic login the API also sets a signed
> `dispensa_session` cookie (HttpOnly, SameSite=Strict, `Secure` behind HTTPS, 30 days).
> Phones drop cached Basic credentials between visits, so without it every reload
> re-prompts; with it you sign in about once a month. The signing key is derived from the
> username and password, so changing `BASIC_AUTH_PASSWORD` logs every browser out. Static
> files are sent with `Cache-Control: no-cache`: the browser keeps a copy but revalidates
> it by ETag on each use, so a deploy is never masked by a stale page.

---

## Environment

Copy `.env.example` and fill in the required variables. See the file for
descriptions of each group (Runtime, OpenAI, Cloudinary, Instagram).

---

## Testing & the green gate

```bash
uv run ruff check --fix . && uv run ruff format . && uv run mypy src && uv run pytest -q && uv run lint-imports
```

Also available as the `/green` skill. Tests never touch the working database — only
`DATABASE_URL_TEST` (create it once with `uv run dispensa db create-database --test`).

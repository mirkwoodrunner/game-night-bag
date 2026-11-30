# Decisions

## 2026-11-30 Sync public Commander decks instead of the EDH folder

**Choice.** The bookmarklet syncs every public deck by `mirkwoodrunner` whose format is `commander`. It does not read the private EDH folder.

**Why.** Chris keeps exactly his EDH folder decks public, and every other deck is either not Commander or unlisted. Public deck data needs no Moxfield login, so the bookmarklet never touches his session or auth token. That is simpler and less fragile than replaying the logged-in folder requests.

**Alternatives considered.**
- Read the EDH folder with Chris's logged-in session. Matches the folder exactly, but depends on auth headers and private endpoints we never captured.
- Have the server fetch public decks directly. Rejected. Moxfield's Cloudflare returned 403 to a plain request from a server, and getting around that is off limits.

**Known gaps.** A deck put in EDH but left private or unlisted will not sync. A public Commander deck outside EDH will. Both show up in the import report. At discovery time the folder held 48 decks. The capture showed 42 public Commander decks across 89 of 101 public decks, with page 1 (12 decks) not captured, so the counts are consistent but not yet confirmed.

## 2026-11-30 Moxfield endpoints (phase 0 discovery)

Found by recording moxfield.com network traffic in a private browser window, logged out. All requests go to `https://api2.moxfield.com`, send `Accept: application/json, text/plain, */*` and an `x-moxfield-version` header holding a build string (for example `2026.11.29.2`). No cookies or `Authorization` header. api2 answers CORS only for `Origin: https://moxfield.com`, so these calls must run on a moxfield.com page.

### Deck list

`GET /v2/decks/search-sfw?showIllegal=true&authorUserNames=mirkwoodrunner&pageNumber={n}&pageSize=12&sortType=updated&sortDirection=descending&board=mainboard`

Response top level is `pageNumber`, `pageSize`, `totalResults`, `totalPages`, `data`. Each item in `data` has, among others, `id`, `publicId`, `publicUrl`, `name`, `format`, `visibility`, `commanders`, `lastUpdatedAtUtc`, `mainboardCount`.

Only public decks appear. Formats seen were `commander`, `pauper`, `none`, `dandan` and `valueVintage`.

### Deck detail

`GET /v3/decks/all/{publicId}`

Useful fields
- `publicId`, `name`, `format`, `publicUrl`, `lastUpdatedAtUtc`
- `boards.commanders.cards` and `boards.mainboard.cards`. Each is a dict keyed by an internal id. Each value has `quantity` and `card`. `card` has `name` (double-faced cards use `A // B`), `scryfall_id`, `set`, `cn`, `layout`, `type_line`.
- `boards` also has `sideboard`, `maybeboard`, `companions` and others. The app ignores `maybeboard`.
- `tokens`, `cardsToTokens`, `tokensToCards` hold Moxfield's own token list. The app does not use these. Token extraction stays on Scryfall `all_parts` as CLAUDE.md says.

`card.scryfall_id` lets the app resolve cards with Scryfall `/cards/collection` by id instead of by name.

### Browser test results (2026-11-30)

Run in the DevTools console on a moxfield.com page.
- `GET /v3/decks/all/{publicId}` with no `x-moxfield-version` header returned 200. The header is not required. The bookmarklet does not send it.
- A cross-origin `fetch` to an outside site from a moxfield.com page was allowed. moxfield.com's Content Security Policy does not block the bookmarklet from POSTing to this app.

### Open questions

- Whether `pageSize` can be larger than 12. Not needed, since the bookmarklet can page through results.

## 2026-11-30 Base app choices

- **SQLite path.** The local URL is `sqlite:///local.db`, not `sqlite:///instance/local.db`. Flask-SQLAlchemy 3 already resolves relative SQLite paths inside `instance/`, so the longer form would land in `instance/instance/local.db`.
- **No server-side prepared statements on Postgres.** psycopg 3 prepares statements after five runs by default. Neon's pooler runs in transaction mode, where prepared statements can fail. Setting `prepare_threshold=None` avoids the issue for a tiny speed cost. Alternative was to trust Neon's pooler support for prepared statements, but that adds a failure mode for no real gain at this scale.
- **`pool_recycle=300` and `pool_pre_ping`.** Neon suspends idle computes, so pooled connections go stale. Pre-ping checks each connection before use.
- **No CSRF tokens yet.** The session cookie is `SameSite=Lax`, so browsers don't send it on cross-site POSTs. That covers the one-user threat model without a CSRF library. Revisit if the app ever needs cross-site form posts.
- **Migrations in the start command.** Render's docs couldn't be reached to confirm whether pre-deploy commands work on the free tier. Running `db upgrade` before gunicorn works on any plan. The cost is slightly slower starts.
- **`render.yaml` is unverified.** Written from memory of Render's Blueprint format, because render.com was unreachable. Check it on the first Blueprint deploy.
- **One gunicorn worker.** The default. The login lockout counter is in memory, so more workers would each keep their own count.
- **pytest in `requirements.txt`.** Keeps one install command, as CLAUDE.md lists. It adds a few MB to the Render build.

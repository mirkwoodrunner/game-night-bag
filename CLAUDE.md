# Game Night Bag

Personal web app for one user (Chris). Tracks which Commander decks are packed for game night, which tokens those decks need, and game results per deck.

## Stack

- Python 3.12, Flask, Jinja templates, small vanilla JS. No frontend framework.
- SQLAlchemy 2.x with Flask-Migrate (Alembic) for schema changes.
- Postgres on Neon in production (`DATABASE_URL`, pooled `-pooler` host, `sslmode=require`).
- SQLite file for local dev when `DATABASE_URL` is unset. The URL is `sqlite:///local.db`, which Flask-SQLAlchemy places at `instance/local.db`. Do not use Postgres-only features. Use SQLAlchemy `JSON` columns, not `JSONB`.
- `psycopg[binary]` v3 driver. Normalize `postgres://` and `postgresql://` URLs to `postgresql+psycopg://`.
- gunicorn on Render free tier, one worker (the login lockout lives in memory). Expect cold starts of 30 to 60 seconds.
- Engine options. `pool_pre_ping` always. For Postgres also `pool_recycle=300` and psycopg `prepare_threshold=None` so the Neon pooler never sees server-side prepared statements.
- Session cookie is `Secure` when the `RENDER` env var is set (Render sets it), always `HttpOnly` and `SameSite=Lax`.
- pytest for tests. Network calls are always mocked in tests.

## Environment variables

| Name | Purpose |
|---|---|
| `DATABASE_URL` | Neon pooled connection string. Unset locally to use SQLite. |
| `SECRET_KEY` | Flask session signing. Long random string. |
| `APP_PASSWORD` | The single login password. |
| `SCRYFALL_CONTACT` | Email used in the Scryfall User-Agent header. |
| `IMPORT_KEY` | Shared secret the Moxfield sync bookmarklet sends to the import endpoint. |

Never commit secrets. Keep `.env` in `.gitignore`. Provide `.env.example` with placeholder values.

## Auth

Single user. One login page that checks `APP_PASSWORD` with `hmac.compare_digest`. Store a signed session flag. Every route except `/login`, `/healthz`, the manifest, the favicon, static files and the key-protected import API requires login. Add a simple lockout after 10 failed attempts in 15 minutes (in-memory is fine).

## Data model

- `Deck` id, name, commander (text), moxfield_id (nullable, unique, Moxfield `publicId`), moxfield_url (nullable), last_synced_at (nullable), moxfield_updated_at (nullable, Moxfield's `lastUpdatedAtUtc`, used to skip unchanged decks), moxfield_missing_at (nullable, set when a synced deck is gone from the sync), decklist_text, created_at, updated_at
- `DeckCard` id, deck_id, name, quantity, oracle_id (nullable until resolved), is_commander
- `Card` oracle_id (pk), name, lookup_key (front face, lowercased, accents removed, indexed), type_line, related_tokens (JSON list of token oracle_ids), fetched_at. Cache of Scryfall lookups.
- `Token` oracle_id (pk), label (readable, like "1/1 white Soldier"), name, type_line, power, toughness, colors, oracle_text, image_url, creates (nullable JSON list of token oracle_ids this token makes, NULL until checked)
- `DeckToken` deck_id, token_oracle_id, source_cards (JSON list of card names). A deck's tokens are exactly what its cards make.
- `BagDeck` deck_id (pk), added_at. The bag is one permanent list of decks, not tied to a game night.
- `Game` id, date, deck_id, result (win, loss, draw), pod_size, turn_count (nullable), winner_note, notes, created_at

## Scryfall rules

- Base URL `https://api.scryfall.com`. Send `User-Agent: GameNightBag/0.1 ({SCRYFALL_CONTACT})` and `Accept: application/json` on every request.
- Resolve deck cards with `POST /cards/collection`, at most 75 identifiers per request, and wait at least 100 ms between requests.
- Cache results in `Card` and `Token`. Only refetch a card older than 30 days.
- Look cards up by name using only the front face (text before `/` or `//`). Scryfall's collection endpoint does not find `A // B` or `A/B` names, but finds `A` for split and double-faced cards. Name matching is case- and accent-insensitive (`app/names.py`).
- Token extraction comes from each card's `all_parts`, skipping the card's own entry. Include a part when `component == "token"`, or its `type_line` contains "Emblem" or "Dungeon", or its name is a helper card (`The Monarch`, `Day // Night`, `Experience`). The Initiative comes in as `Undercity // The Initiative` (a Dungeon) and the Ring as `The Ring // The Ring Tempts You` (an Emblem). Helpers must be matched by name because Scryfall gives them the type "Card", the same as checklist cards, which must be excluded. Verified against fixtures in `tests/fixtures/scryfall/`.
- Tokens that make tokens. A token, dungeon or helper also brings in the tokens it makes, like Treasure and a 4/1 Skeleton from The Initiative. Follow a token's own `all_parts`, but only parts its rules text names, because `all_parts` has no direction (Treasure lists Goblin Shaman, which makes Treasure). Follow at most 3 levels. Store the result in `Token.creates`. Tokens cached before this was added are looked up once by `oracle_id` on the next re-lookup. The source reads "Seasoned Dungeoneer (via The Initiative)", using the part after `//` of the maker's name. If this extra lookup fails, the re-lookup still finishes without those tokens.
- Group identical tokens by token `oracle_id`. Build the label from power/toughness, colors and name, and include short ability text when two tokens share a label. If the token has no rules text, use its card type instead.
- Tokens are not edited by hand. No hiding and no hand-added tokens. A re-lookup removes tokens no card makes any more.

## Decklist parsing

Accept Moxfield plain text and MTGO export. Handle these:
- `1 Sol Ring`, `1x Sol Ring`
- Set and collector info, like `1 Sol Ring (CMM) 400 *F*`
- Split and double-faced names like `Fable of the Mirror-Breaker // Reflection of Kiki-Jiki`, and the single-slash form `Bottomless Pool/Locker Room`
- Section headers like `Commander`, `COMMANDER:`, `SIDEBOARD:`, and blank lines between sections. A blank line ends a section. Cards under a commander header get `is_commander = true`. When a list has no headers at all, a final block after a blank line with one or two single copies is the commander (MTGO style). Sideboard, maybeboard, considering and tokens sections are skipped. The Moxfield import also uses only the `commanders` and `mainboard` boards.
- Report unresolved names to the user instead of dropping them silently. They stay on the deck with no `oracle_id` and show on the deck page.

## Moxfield deck sync (critical feature)

This is the most important feature. Feasibility is proven in phase 0 before other work. If a later change could break the sync, say so before making it.

Goal: pull every public Commander-format deck by Moxfield user `mirkwoodrunner` into the app, and keep it in sync. Chris keeps exactly his EDH folder decks public, so this set stands in for the folder. See DECISIONS.md for why the folder itself is not used.

Approach: a bookmarklet that Chris runs on moxfield.com. No Moxfield login is needed. The app builds the bookmarklet on the `/sync` page from `app/templates/sync/bookmarklet.js`, with the app's address and `IMPORT_KEY` filled in.
1. It calls `POST /api/import/moxfield/ping` until the app answers, to ride out Render cold starts (up to 2 minutes).
2. It lists his public decks with `GET https://api2.moxfield.com/v2/decks/search-sfw`, page by page.
3. It posts the list to `POST /api/import/moxfield/check`. The app keeps `format == "commander"` decks and answers which are new or changed, by comparing `lastUpdatedAtUtc` with `Deck.moxfield_updated_at`.
4. For each of those it fetches `GET https://api2.moxfield.com/v3/decks/all/{publicId}` and posts it to `POST /api/import/moxfield/deck`, one deck per request, so each request stays well under gunicorn's 30 second timeout. A failed deck is reported and the rest continue.
5. It posts every seen public id to `POST /api/import/moxfield/finish`. Synced decks not in that list get `moxfield_missing_at` set and are flagged for Chris on the deck page and the Sync page, where he picks "Delete deck" or "Keep, stop syncing". Never deleted automatically.

The deck endpoint upserts by Moxfield public id. A pasted deck with no Moxfield id and the same name (case-insensitive) is linked instead of duplicated. It replaces the card list (commanders and mainboard only), rebuilds `decklist_text`, and re-runs token lookup. If Scryfall fails, the cards are still saved and a warning is returned.

Endpoint details and response shapes are in DECISIONS.md.

Rules:
- Moxfield has no official public API. The endpoints above are undocumented and may change. Document any change in DECISIONS.md.
- The server never logs in to Moxfield, never calls Moxfield, and never stores Moxfield passwords, cookies or tokens. Moxfield's Cloudflare returns 403 to server requests anyway.
- The import endpoints (`/api/import/moxfield/*`) check the `X-Import-Key` header against `IMPORT_KEY` with `hmac.compare_digest`, not the login session. They return 503 when `IMPORT_KEY` is unset. Allow CORS only from `https://moxfield.com` and `https://www.moxfield.com`, only on those endpoints. Preflight `OPTIONS` needs no key.
- Keep Moxfield parsing in `app/importers/moxfield.py`. If the payload shape changes, fail with a clear message, and pasted decklists still work.
- Throttle requests in the bookmarklet (at least 500 ms between deck fetches).
- If any step would require getting around Cloudflare or bot protection, stop and ask Chris.
- Store each deck's Moxfield URL and `last_synced_at`.

## UI

- Phone-first. 44 px tap targets, 16 px inputs, works one-handed at a game table.
- Styles. The look is "Ink and stamp": bone on near-black, Instrument Serif headings and names, IBM Plex Mono for labels and tabs (section headings have no numbers), Figtree for body text, square corners, thin rules, results as tilted outlined stamps. Colors, fonts, spacing, tap size and thumbnail size are CSS variables at the top of `app/static/style.css`. Vermilion is the main action color. Crimson is for errors, losses and delete only, and delete buttons are outlined. Warnings are gold. Fonts are stored in `app/static/fonts` with their OFL license files, never loaded from Google. Digits and `/` in serif text use the mono font, because Instrument Serif's 1 looks like l.
- Shared page scripts in `base.html`. A form with `data-busy="…"` shows that text and disables its button while submitting (use it on anything that calls Scryfall). An input with `data-filter="<list selector>"` filters that list's `data-search` rows. Decks and the bag picker use it.
- Navigation is a fixed bottom tab bar (Bag, Decks, Games, Sync) with the current tab marked by `aria-current`. Log out is at the bottom of the Sync page.
- Pages: Bag (decks in the bag, tokens needed, each with the decks that need it), Decks (list, add by pasting, delete, re-lookup tokens). No edit page, since the next sync overwrites a synced deck., Deck detail (cards, tokens, record, sync status), Sync (bookmarklet, synced and missing decks, Re-lookup all decks), Games (log form, history, records per deck).
- A deck can be deleted only if it has no logged games.
- Re-lookup all decks. A button on `/sync` runs a re-lookup for every deck, one `POST /decks/<id>/relookup.json` per deck from the browser, so each request stays under gunicorn's 30 second timeout. It shows progress, lists failed decks and decks with unfound cards, and can be run again to retry.
- Bag. There are no game nights. `/bag` shows the decks in the bag as a row of links, an Edit link to the picker (`/bag/decks`, checkboxes with a filter box, the only place decks are added or removed), and the token list. It lists each token needed by any deck in the bag once, with the decks that need it, sorted by token name (then label). No ticking.
- Token lists (bag, deck detail) show the Scryfall `small` image from `Token.image_url` as a 48 px thumbnail (`_thumb.html`). Tapping it shows the `normal` image in a dialog from `base.html`.
- Deck detail. Name, commander, W/L/D record, Moxfield-missing and not-found notices, then section tabs (Tokens, Cards, Sync) that show one section at a time. The tab is kept in the URL hash (`#tokens`, `#cards`, `#sync`). Without JS all three sections show. Tokens has Re-lookup by the heading and is sorted by token name, then label. Cards are grouped by type of the front face (Commander, Creature, Planeswalker, Battle, Instant, Sorcery, Artifact, Enchantment, Land, Other, Not found), each group folded, cards sorted by name and linked to Scryfall (`oracleid:` search, or exact name when not found). Sync shows the Moxfield link and last sync date, and Delete deck when the deck has no games.
- Games. `/games` has the log form (deck, with decks in the bag listed first; win, loss or draw as big buttons; players as buttons 3 to 6 plus Other for 2 to 10, default 4; under a "More" toggle the date, which defaults to the phone's date, optional turns 1 to 99, who won and notes), a records table per deck (W, L, D, win %, most played first) and the history (newest first, latest 100) with Edit and Delete on each game. After logging, the form keeps that date for the next game.
- Add a web app manifest so the site can be added to a phone home screen.

## Commands

```
pip install -r requirements.txt
flask --app app db upgrade
flask --app app run --debug
pytest
```

## Deployment (Render)

- `render.yaml` defines one free web service.
- Build: `pip install -r requirements.txt`
- Start: `flask --app app db upgrade && gunicorn "app:create_app()"`. Whether Render's pre-deploy command works on the free tier is still unverified (render.com docs were unreachable from the build environment). If it does, move the migration there.
- `/healthz` returns 200 without touching the database.

## Documentation rules

At the end of every task, before reporting done:
1. Update this CLAUDE.md if the stack, data model, commands, env vars or rules changed.
2. Add an entry to `docs/CHANGELOG.md` with the date and what changed.
3. Record any non-obvious choice in `docs/DECISIONS.md` with the reason and the alternatives considered.
4. Keep `README.md` setup and deploy steps accurate for a beginner-to-intermediate developer.
5. Run `pytest` and report the result.

## Working style

- Flag risks and unknowns before starting a phase.
- Keep solutions simple. Don't add features that weren't asked for.
- Give complete files or clear diffs with a short explanation of each change.

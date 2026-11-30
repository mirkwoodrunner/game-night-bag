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

### Open questions

- Whether `x-moxfield-version` is required. If it is, the bookmarklet has to send a current value, and that value changes with each Moxfield release.
- Whether moxfield.com's Content Security Policy lets a bookmarklet POST to this app's domain. Not captured. Needs a browser test.
- Whether `pageSize` can be larger than 12.

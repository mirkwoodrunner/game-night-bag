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
- **`render.yaml`.** Written from memory of Render's Blueprint format, because render.com was unreachable. Confirmed working on the first Blueprint deploy on 2026-11-30.
- **One gunicorn worker.** The default. The login lockout counter is in memory, so more workers would each keep their own count.
- **pytest in `requirements.txt`.** Keeps one install command, as CLAUDE.md lists. It adds a few MB to the Render build.

## 2026-11-30 Scryfall rules, checked against real responses

Captured in `tests/fixtures/scryfall/`. These corrected the first draft of the rules in CLAUDE.md.

- **Name lookups use the front face.** `/cards/collection` returned `not_found` for `Fable of the Mirror-Breaker // Reflection of Kiki-Jiki`, `Brutal Cathar // Moonrage Brute` and `Fire // Ice`, but found all three by their first half. Lookups ignored case and accents (`lim-dul's vault` found `Lim-Dûl's Vault`).
- **Helper cards are matched by name.** The Monarch and Day // Night have `type_line` "Card", the same as `Eldritch Moon Checklist`, which Bruna's `all_parts` also lists. A rule on type would pull in checklists.
- **Experience added as a helper.** Found in the Toph deck. Toph, Earthbending Master lists an `Experience` card (type "Card", layout "normal"). It's the same kind of reminder card as The Monarch. Other counter helpers (energy, poison, rad) are not added because none were seen in real data yet.
- **Initiative and the Ring need no special case.** They arrive as `Undercity // The Initiative` (type contains "Dungeon") and `The Ring // The Ring Tempts You` (type contains "Emblem").
- **Not tokens.** Scryfall links some cards by name, for example Forest to Gilt-Leaf Alchemist and Command Tower to Tower Winder, as `combo_piece` with a creature type. Meld parts are `meld_part` and `meld_result`. None match the rules.
- **`Copy` tokens are included.** Fable lists a `Copy` token (component `token`). It's kept by the rule and can be hidden per deck.
- **`Card.lookup_key` column.** Matching pasted names to cached cards needs a case- and accent-insensitive key. Alternatives were matching in Python over all cached cards, which gets slow as the cache grows, or a database-specific case-insensitive collation, which differs between SQLite and Postgres.
- **Manual tokens come from a Scryfall exact-name search** (`!"name" include:extras`, `unique=cards`). It returns every distinct token with that name, for example 16 different Soldiers, so the user picks one. Alternative was picking only from tokens already cached, which would miss most tokens.
- **Lookups run during the request.** A 100-card deck took about 3 seconds against real Scryfall. Not worth a background job at this size.
- **If Scryfall is down,** the deck and its cards are still saved and the page says to re-lookup later.
- **Toph check.** The app found 9 tokens plus Experience for the Toph deck. Moxfield lists 19 names, but the rest are cards Moxfield shows alongside tokens (Urza's Saga, Castle Doom and similar), not tokens.

## 2026-11-30 Skip sideboard and maybeboard

Chris's choice. Only commander and main deck cards count, in pasted lists and in the Moxfield import. Risk: a list that puts the commander under a `SIDEBOARD:` header would lose it. Moxfield and the usual MTGO exports use a commander header or none, so this hasn't come up.

## 2026-11-30 Commander with no header, and single-slash names

Found when Chris pasted a real list.

- **Trailing commander.** MTGO-style exports have no headers and put the commander last, after a blank line. The parser now marks the last block as commander when the list has no section headers at all, there is an earlier block of cards, and the last block is one or two cards with quantity 1. Any header turns this off, so a list using `Commander` or `Sideboard` headers is never guessed at. Alternatives were always asking for a commander header (pasting would keep failing on common exports) or a commander field on the form (an extra step every time).
- **`A/B` names.** The list had `Bottomless Pool/Locker Room`. Scryfall's `not_found` included it, but `Bottomless Pool` resolved to `Bottomless Pool // Locker Room`. Front-face lookup now splits on one or two slashes. No real card name contains a slash outside of Un-sets.
- **Edit always re-parses.** Saving the edit form used to skip parsing when the text hadn't changed, so parser fixes never reached existing decks. Now every save re-parses. Cached cards make this quick.

## 2026-11-30 Moxfield import design

- **One deck per request.** gunicorn's sync worker kills requests after 30 seconds. A first sync of ~48 decks with an empty Scryfall cache would take minutes in one request. Per-deck requests took about 9 seconds for the Toph deck with a cold cache, 3 seconds warm. Alternatives were raising gunicorn's timeout (still one long fragile request) or a background job queue (needs a worker the free plan doesn't have).
- **The server decides what to fetch.** The bookmarklet sends the raw deck list pages to `/check` and the raw deck JSON to `/deck`. All Moxfield parsing stays in `app/importers/moxfield.py`, so a Moxfield change is fixed in Python with tests, not in bookmarklet JavaScript that Chris has to re-drag. The bookmarklet only reads `data` and `totalPages` from the list pages.
- **Unchanged decks are skipped** by comparing Moxfield's `lastUpdatedAtUtc` from the deck list with the value stored at the last sync. The deck list and the deck detail returned the same value for Toph. Side effect: a change to the import parsing doesn't reach unchanged decks until they change on Moxfield. Re-lookup tokens covers token rule changes. Alternatives were always refetching every deck (about 4 minutes per sync) or a "force" option (not needed yet).
- **Ping before syncing.** Render's free service sleeps. The bookmarklet retries a key-checked `/ping` every 5 seconds for up to 2 minutes, and stops right away on a wrong key.
- **Linking by name.** Decks pasted before syncing would otherwise be duplicated. A pasted deck (no Moxfield id) with the same name, ignoring case, is linked. Risk: two different decks with the same name. Unlikely for one person's decks, and "Keep, stop syncing" plus delete fix it.
- **Missing decks.** Flagged, never deleted. "Delete deck" refuses if the deck has logged games, so records are never lost. "Keep, stop syncing" clears the Moxfield id. `/finish` refuses an empty list so a broken deck list can't flag every deck.
- **The bookmarklet holds `IMPORT_KEY`.** Someone with it could add or overwrite synced decks but not read data or log in. Rotate by changing `IMPORT_KEY` on Render and dragging a new bookmarklet.
- **Moxfield username is a constant** (`USERNAME` in `app/importers/moxfield.py`), not an env var. One user, and it never changes.
- **Verified live on 2026-11-30.** Chris's first real sync against moxfield.com reported "53 added, 0 linked, 0 updated, 0 unchanged, 0 failed", and he confirmed all 53 decks belong. That's more than the 48 decks in his EDH folder, which he accepted.
- **Testing.** The bookmarklet was run in Chromium on a page served as `https://moxfield.com`, with Moxfield responses from saved data and the real app with real Scryfall. Chromium blocks a public site from calling `localhost`, so the test routed the app through a fake public address. That rule doesn't affect the real app on onrender.com.

## 2026-11-30 Bag page

- **One permanent bag, no game nights.** The first version had start and end game night. Chris doesn't empty the bag after a night, so the bag is one list of decks you add to and remove from. `BagSession` and `Game.session_id` were dropped, and `BagDeck` keys on `deck_id` alone. Games will record a date instead of a session.
- **No token ticking.** A tick list was built and then removed at Chris's request. The page just lists every token the decks in the bag need. `BagTokenPacked` and the tick script were dropped.
- **One migration for both.** `b4c1d2e3f405` drops `bag_session`, `bag_token_packed`, the old `bag_deck` and `game.session_id`, then creates the new `bag_deck`. It was edited in place before it was ever deployed. The dropped tables were empty in Neon. Tested on Postgres from the deployed `fece0b92edb4` state with a deck and a game present. Both survived, and the downgrade works.
- **Deck picker on its own page.** 53 decks is too long to pick from inline on a phone. A checkbox list with a filter box and a sticky Save button replaces the bag's contents in one post. Alternative was add buttons per deck on the Bag page, which means a reload for every deck.
- **Hidden tokens are left out.** A token needed by several decks shows once with every deck listed. Decks with unresolved cards get a warning, because their token list may be short.

## 2026-11-30 Games page

- **Decks in the bag are listed first** in the deck dropdown, in their own group, since those are the decks being played. Alternative was a filter box like the bag picker, but a native select is quicker one-handed and phones show it as a full-screen list.
- **Result as three big buttons** (styled radio inputs), not a dropdown. It's the one field set every game.
- **The form keeps the last logged date** so several games from one night don't each need the date changed. Pod size defaults to 4 every time. Remembering the last pod size was considered and skipped as unasked-for.
- **Edit and delete.** Chris asked for both. Edit reuses the log form (`games/_form.html`) filled in. Deleting a deck is still refused while it has games, so deleting its games first is the way to remove a deck with history.
- **History shows the latest 100.** Enough for a long time at one person's pace, and keeps the page light on a phone. No paging yet.
- **No migration.** The `Game` table already had every field.

## Token list order and images (2026-11-30)
- Sorted by `Token.name`, then `label`, so all Soldiers sit together whatever their size or color. Sorting by label (the old way) grouped by power/toughness first, which is hard to scan. Helper cards sort by their Scryfall name, so The Initiative appears under "Undercity // The Initiative".
- Images use the `small` URL already stored in `Token.image_url`, hotlinked from Scryfall's image host (not rate limited). Shown at 73x102 px, half the file's size, so it stays sharp on phone screens. No schema change or refetch needed. Considered `normal` size (bigger download for a thumbnail) and a tap-to-enlarge view (not asked for).

## Tokens made by tokens (2026-11-30)
- Scryfall's `all_parts` on a token, dungeon or helper lists both what it makes and what makes it (Treasure lists Goblin Shaman and Smaug). The direction comes from the rules text: a part counts only when the maker's text names it, with word boundaries. Checked against real responses for Undercity, Tomb of Annihilation, Treasure and The Monarch. Known weakness: a token whose text names another token without making it would be counted. Hide covers that.
- Stored per token in `Token.creates`, not per card, so it is shared by every card and deck that makes that token. Alternatives: a mixed list in `Card.related_tokens` (two shapes in one column), or clearing the whole card cache to refetch (refetches every card for one feature).
- NULL means "not checked". Tokens cached earlier are fetched once by `oracle_id` (a documented `/cards/collection` identifier, confirmed live) during re-lookup. Avoids a forced refetch of all cards.
- Depth capped at 3 to stop loops. Real chains seen are one level deep.
- A failure of this extra lookup is logged and skipped so a deck sync never fails over it. It is retried on the next re-lookup.
- Children of a token hidden on that deck are skipped, since hiding the maker means the deck doesn't make it.
- Existing decks are not re-looked-up automatically. A "re-lookup all" over ~50 decks could pass gunicorn's 30 second limit, and only a few decks use dungeons or the Initiative.

## Re-lookup all decks (2026-11-30)
- The browser loops over decks and sends one request per deck, like the Moxfield sync. One server request for all ~50 decks could pass gunicorn's 30 second timeout on the free tier, especially when many Scryfall lookups are due.
- Alternatives considered: a background job (no worker or queue on the free tier, and the single gunicorn worker would be busy), or only re-looking up decks with tokens that make tokens (needs Scryfall checks first, so not simpler).
- Covers every deck, not only synced ones. Login-protected like the rest of the app, not on the import API.
- If the session expires mid-run, the fetch is redirected to the login page. The page detects that and asks to log in again rather than counting every deck as failed.

## Bottom tab bar (2026-12-01)
- The app is used one-handed at a table, and the top of a phone screen is the hardest place to reach. A fixed bottom bar puts every page one thumb tap away.
- Sync became a tab instead of a button on Decks, so it's reachable from anywhere. Log out moved to the Sync page because it's rarely used and was easy to hit by mistake as a full tab.
- The bar uses `env(safe-area-inset-bottom)` with `viewport-fit=cover` so it clears the iPhone home indicator. Not tested on a real device yet.
- The bag picker's sticky Save bar now sits just above the tab bar instead of under it.
- Alternatives considered: keep a sticky top bar and only add an active state (smaller change, still out of thumb reach), or a hamburger menu (hides the four pages behind an extra tap).

## Games form layout (2026-12-01)
- Only deck, result and players are needed for most games, so those stay on the first screen and the rest folds under "More". The folded label shows the date so a game logged the next day isn't saved under the wrong date by accident. A date other than today shows in gold.
- Players uses buttons for 3 to 6 and an "Other" box for 2 to 10. The form posts `pod_size=other` plus `pod_size_other`, and the server reads the box only then. A plain number in `pod_size` still works. The box shows with CSS `:has()`, and browsers without `:has()` always show it.
- The default date is set by a few lines of JS from the phone's clock. Render runs on UTC, so `date.today()` on the server is tomorrow after 6 pm Central. The server value stays as the fallback without JS. After logging, the redirect still carries the date the game was logged under.
- Alternatives considered: a stepper for players (more taps for the common case), a separate quick-log page (one more page to maintain), or storing a time zone setting (more moving parts than reading the phone's date).

## Bag page layout (2026-12-01)
- At the table the token list is what matters, so the decks shrink to a row of names and the tokens follow straight after. Small thumbnails keep more tokens on screen. A tap shows the full card when the label isn't enough to find the physical token.
- The large view swaps `/small/` for `/normal/` in the stored Scryfall image URL instead of storing a second URL. Scryfall's image URLs have used this layout for years, but it isn't a documented promise. If it changes, the large view shows the small image stretched, and nothing else breaks.
- The per-deck Remove buttons were dropped, with their route, because the picker already does the same job and the buttons were easy to hit by accident with no undo.
- Alternatives considered: keep Remove behind a confirm (one more prompt for a rare action), or put tokens in a grid of images only (labels like "1/1 white Soldier" matter more than art when telling similar tokens apart).

## Deck page layout (2026-12-01)
- Tokens are what Chris checks on a deck page, so they move up and the 100-card list folds away. The fold shows a "N not found" badge so missing cards are still visible without opening it.
- Edit sits by the deck name and Re-lookup by the Tokens heading, instead of a separate button row. No overflow menu, since there are only two actions.
- Returning to the right row. Each Hide or Remove form sends `back_to`, the id of the next row (or the previous one for the last row), worked out in the template with `loop.nextitem`. The server only accepts `tokens` or `token-<id>` and falls back to `#tokens`, so the value can't redirect anywhere else. Anchoring to the hidden token itself was rejected, because it moves into the folded Hidden list and browsers differ on opening a fold for an anchor.
- Alternatives considered: hide tokens with JS and no page reload (a second code path to keep in sync with the server), or saving scroll position in the browser (breaks when the row above disappears).

## Busy buttons, shared filter and style tokens (2026-12-01)
- Busy buttons use one script in `base.html` that acts on any form with `data-busy="…"`. The button is disabled in a `setTimeout` after the submit starts, since some browsers drop a submit whose button is disabled during the event. A `pageshow` handler resets it, because Back can restore the page from the browser's cache with the button still disabled.
- The filter box is one script in `base.html` too. An input with `data-filter="<list selector>"` hides rows whose `data-search` doesn't contain the text. The Decks list only shows the box above 5 decks, where scrolling stops being quicker.
- Colors, spacing, the 44 px tap size and thumbnail size are CSS variables at the top of `style.css`. Warning and accent share a gold for now, but have separate names so they can split later.
- Alternatives considered: a CSS framework or build step (against the no-framework rule), or a spinner graphic instead of changing the button text (text says what's happening and needs no asset).

## Ink and stamp look (2026-12-01)
- Chosen by Chris from three mocked-up directions (Tabletop, Scoreboard, Ink and stamp) after the plain dark theme felt generic. The look comes from type and rules rather than color: serif display, typewriter labels, thin bone rules, square corners.
- Vermilion main color versus the "red only for errors and delete" rule. Errors, losses and Delete moved to a crimson-pink, a clearly different hue, and Delete buttons are outlined while main buttons are filled, so they differ in shape too.
- Typewriter labels are 14 px (`--label-size`), not the 12 to 13 px of the mockup, so they stay readable at a dim table.
- Instrument Serif's "1" looks like "l", which made "1/1 Soldier" read as "l/l Soldier". A font face named "Ink Digits" maps only digits and "/" to IBM Plex Mono through `unicode-range`, and comes first in the display font list.
- Fonts are self-hosted, not loaded from Google Fonts. No outside request on each page load, no privacy question, and they work offline once cached. All three are SIL Open Font License, and the license files ship next to them as the license requires. The files are Google Fonts' Latin subsets, so accented letters outside Latin-1 fall back to system fonts.
- The Moxfield bookmarklet's progress box keeps its own inline dark style. It runs on moxfield.com, not in the app, and sync is the critical feature, so it was left untouched.
- Alternatives considered: Tabletop (felt green, paper-card token rows) and Scoreboard (black and lime, condensed caps). Kept as screenshots in the session only.

## Deck page tabs, card types, no hand edits (2026-12-01)
- Edit removed. Chris syncs every deck from Moxfield, and a sync replaces the card list, so edits here were lost. Add deck by pasting stays, because it is the fallback if the Moxfield sync breaks (CLAUDE.md). A pasted deck can't be changed after saving now. Delete it and paste again, or fix it on Moxfield.
- Hide and hand-added tokens removed, with the `hidden` and `manual` columns. The migration deletes `deck_token` rows with an empty source list (hand-added tokens, and hidden ones whose card had left) and drops both columns. Downgrade brings the columns back as False but can't restore what was hidden or added. The empty-list check casts the JSON to text, tested on SQLite only.
- Sections as tabs, not folds. Tabs keep the header and record in place and need one tap to switch. The tab lives in the URL hash with `history.replaceState`, so Back leaves the deck instead of stepping through tabs, and server redirects like Re-lookup can land on a tab (`#tokens`). Without JS the tabs are plain anchors and all sections show.
- Card type comes from the cached `Card.type_line`, front face only (text before ` // `), so no new Scryfall data is needed. Lands win unless also a creature (Urza's Saga is a Land, Dryad Arbor a Creature). Otherwise the first match of Creature, Planeswalker, Battle, Instant, Sorcery, Artifact, Enchantment, so an artifact creature is a Creature. This roughly follows Moxfield's grouping.
- Scryfall links use `search?q=oracleid:<id>`, which Scryfall sends straight to the card page when there is one match. Not-found cards link to an exact-name search. No card URLs are stored.
- Alternatives considered: a dropdown to pick the section (an extra tap and a native picker), folding titles for Tokens, Cards and Sync (long pages when several are open), storing each card's Scryfall URL (a schema change for something a search link already does).


# Changelog

## 2026-12-01 (Unnumbered headings)
- Section headings no longer start with a number like "01 —". They are plain typewriter labels on the thin rule.

## 2026-12-01 (Deck page tabs and card types)
- The deck page has section tabs under the header (Tokens, Cards, Sync). One section shows at a time and the choice stays in the address (`#cards`), so Re-lookup returns to Tokens.
- The card list is grouped by type (Commander, Creature, Planeswalker, Battle, Instant, Sorcery, Artifact, Enchantment, Land, Other, Not found). Each group is folded with its card count. Every card links to Scryfall.
- The deck Edit page is gone. A synced deck's list is replaced on every sync anyway. Add deck (paste) stays. Delete deck moved to the Sync tab.
- Token hiding, hand-added tokens and the token search page are gone. A deck's tokens are exactly what its cards make. The migration deletes tokens no card makes and shows hidden ones again. The Bag now lists formerly hidden tokens too.

## 2026-12-01 (Ink and stamp look)
- New look across every page. Large serif headings and deck and token names (Instrument Serif), numbered typewriter section labels like "01 — TOKENS" on a thin rule (IBM Plex Mono), Figtree for body text, square corners, dashed list rules and outlined secondary buttons.
- Win, loss and draw show as tilted outlined stamps, on the deck page, in game history and on the picked result button.
- Vermilion is the main button color. Errors, losses and Delete use crimson, and Delete buttons are outlined so they don't look like the main button.
- Fonts are stored in the app (56 KB total, `app/static/fonts`, with OFL license files).
- The browser theme color and the app manifest colors match the new background.

## 2026-12-01 (Busy buttons and style cleanup)
- Slow buttons show they're working. Saving a deck shows "Looking up cards…", Re-lookup shows "Looking up…" and token search shows "Searching…". The button is disabled until the page changes, so it can't be tapped twice. Going Back resets it.
- The Decks list has a filter box once there are more than 5 decks. It shares its code with the bag picker's filter.
- "1 token" and "1 card" instead of "1 tokens" and "1 cards".
- The stylesheet is grouped by page, with every color, spacing step, tap size and thumbnail size defined once at the top.
- Red now means error or delete only. Warnings ("Gone from Moxfield", "not found") are gold.
- The token search page's "Back to deck" button passes the accessibility check (it was flagged as a link mixed into text).

## 2026-12-01 (Deck page)
- Compact header. Deck name with an Edit button, commander and sync status below, and the record as green, red and grey W, L and D badges ("No games logged yet" when empty).
- Tokens come straight after, with Re-lookup next to the Tokens heading. The card list is folded under "Cards (N)", which shows how many cards weren't found.
- Hiding or removing a token lands on the row that takes its place. Unhiding or adding a token lands on that token. Before, all four went to the top of the token list.
- Token thumbnails on the deck and token search pages are 48 px wide and enlarge on tap, like the Bag. The thumbnail and the large view are shared (`_thumb.html` and a dialog in `base.html`).
- The "not found on Scryfall" notice uses the gold warning style.

## 2026-12-01 (Bag page)
- Decks in the bag show as a row of tappable names, each linking to its deck page, with one Edit button for the picker. The per-deck Remove buttons and the `POST /bag/decks/<id>/remove` route are gone. Removing a deck is done in the picker.
- The token list comes right after, with smaller thumbnails (48 px wide). Tapping a thumbnail shows the token at Scryfall's `normal` size. Tap outside it to close.
- The "cards not found" notice on the bag uses a gold warning style instead of the red error style.

## 2026-12-01 (Games form)
- The log form fits on one phone screen. Deck, result and players come first. Date, turns, who won and notes sit under a "More" toggle that shows the date, highlighted when it isn't today.
- Players is a row of buttons (3, 4, 5, 6, Other), default 4. Other opens a box for 2 to 10.
- Win, loss and draw turn green, red and grey when picked.
- The Log button sticks to the bottom of the screen while the form is in view.
- Fix. A new game's date now comes from the phone, not the server. The server runs on UTC, so evening games in the US defaulted to the next day.
- Collapsible sections show an arrow.

## 2026-12-01 (Bottom nav)
- The tab bar moved from the top of the screen to a fixed bar at the bottom, in thumb reach. Tabs are Bag, Decks, Games and Sync. The current tab is highlighted.
- Log out moved from the tab bar to the bottom of the Sync page. The Sync button on the Decks page is gone, since Sync is now a tab.
- The viewport allows full-screen layout (`viewport-fit=cover`) and the bar pads for the iPhone home indicator.

## 2026-11-30 (Re-lookup all)
- Sync page has a "Re-lookup all decks" button. It looks up each deck's tokens one at a time, shows progress and lists any failures.
- New `POST /decks/<id>/relookup.json` endpoint (login required) used by the button.

## 2026-11-30 (Tokens made by tokens)
- Tokens, dungeons and helpers now bring in the tokens they make. The Initiative adds Treasure and a 4/1 Skeleton, shown as "Seasoned Dungeoneer (via The Initiative)". Hiding the maker on a deck drops what it makes.
- New migration adds `token.creates`. Existing decks pick this up on their next re-lookup or Moxfield sync of a changed deck.
- New fixture `collection_child_tokens_by_id.json` recorded from Scryfall.

## 2026-11-30 (Token list)
- Bag and deck token lists are sorted alphabetically by token name, then by label.
- Token lists on the bag, deck and token search pages show a small Scryfall image of each token.

## 2026-11-30 (Games)
- Games page. Log a game, see records per deck, and edit or delete games in the history.
- Removed the unused placeholder template.
- Recorded the first live Moxfield sync (53 decks, 0 failed) in DECISIONS.md.

## 2026-11-30 (Bag)
- Bag page. One permanent bag. Add or remove decks with a filterable list, and see every token the bag's decks need, each with the decks that need it.
- Migration `b4c1d2e3f405` removes game nights and packed-token ticks (`bag_session`, `bag_token_packed`, `game.session_id`). `bag_deck` now holds decks directly.

## 2026-11-30 (Moxfield sync)
- Moxfield sync. Sync page with a bookmarklet, import API at `/api/import/moxfield/{ping,check,deck,finish}` with key check and CORS for moxfield.com.
- Decks gone from Moxfield are flagged with Delete or Keep options. Delete is refused for decks with logged games.
- Delete deck on the edit page. Synced decks show their Moxfield link and last sync.
- Migration adds `deck.moxfield_updated_at` and `deck.moxfield_missing_at`.

## 2026-11-30 (Parser fixes)
- A commander listed last after a blank line, with no headers, is now detected.
- `A/B` names like `Bottomless Pool/Locker Room` now resolve.
- Saving the edit form always re-parses the decklist.

## 2026-11-30 (Decks)
- Decks page. Add a deck by pasting a decklist, edit it, see its cards, tokens and record.
- Scryfall lookup with caching, token extraction from `all_parts`, readable token labels.
- Hide tokens per deck, add tokens by hand from a Scryfall search, re-lookup tokens.
- New migration adds `card.lookup_key`.
- Corrected Scryfall rules in CLAUDE.md after testing real responses (front-face lookups, helper cards matched by name, Experience added).
- Favicon added.
- Sideboard cards are skipped, like maybeboard.

## 2026-11-30
- Set Render region to ohio to match Neon.
- Base app. Flask app factory, all data models, initial migration (tested on SQLite and Postgres 16), password login with lockout, `/healthz`, placeholder Bag, Decks and Games pages, web app manifest, `render.yaml`, README setup and deploy steps, 19 tests.
- Phase 0 discovery. Recorded Moxfield's deck list and deck detail endpoints in DECISIONS.md.
- Changed the sync from the private EDH folder to public Commander-format decks. Updated CLAUDE.md and DECISIONS.md.
- Browser test confirmed the version header is not required and moxfield.com allows cross-origin requests. Phase 0 feasibility proven.

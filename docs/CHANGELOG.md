# Changelog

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

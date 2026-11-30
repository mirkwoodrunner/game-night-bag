# Changelog

## 2026-11-30
- Set Render region to ohio to match Neon.
- Base app. Flask app factory, all data models, initial migration (tested on SQLite and Postgres 16), password login with lockout, `/healthz`, placeholder Bag, Decks and Games pages, web app manifest, `render.yaml`, README setup and deploy steps, 19 tests.
- Phase 0 discovery. Recorded Moxfield's deck list and deck detail endpoints in DECISIONS.md.
- Changed the sync from the private EDH folder to public Commander-format decks. Updated CLAUDE.md and DECISIONS.md.
- Browser test confirmed the version header is not required and moxfield.com allows cross-origin requests. Phase 0 feasibility proven.

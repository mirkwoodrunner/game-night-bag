"""A fake requests session that answers from saved real Scryfall responses."""
import json
from pathlib import Path

from app.names import lookup_key

FIXTURES = Path(__file__).parent / "fixtures" / "scryfall"


def load(name):
    return json.loads((FIXTURES / name).read_text())


class FakeResponse:
    def __init__(self, status_code, body):
        self.status_code = status_code
        self._body = body

    def json(self):
        return self._body


class FakeScryfall:
    def __init__(self):
        self.by_id, self.by_key, self.by_oracle = {}, {}, {}
        for f in ("collection_by_name.json", "collection_related_by_id.json", "collection_name_forms.json",
                  "collection_fable_parts_by_id.json", "collection_experience.json", "collection_room_card.json",
                  "collection_child_tokens_by_id.json"):
            for c in load(f)["data"]:
                self.by_id[c["id"]] = c
                if c.get("oracle_id"):
                    self.by_oracle.setdefault(c["oracle_id"], c)
                if c.get("layout") not in ("token", "double_faced_token", "emblem"):
                    self.by_key.setdefault(lookup_key(c["name"]), c)
        self.calls = []

    def post(self, url, json=None, **kw):
        self.calls.append(("POST", url, json))
        assert len(json["identifiers"]) <= 75
        data, not_found = [], []
        for ident in json["identifiers"]:
            if "id" in ident:
                card = self.by_id.get(ident["id"])
            elif "oracle_id" in ident:
                card = self.by_oracle.get(ident["oracle_id"])
            else:
                # Real Scryfall misses "A // B" names, so the fake does too.
                card = None if "/" in ident["name"] else self.by_key.get(lookup_key(ident["name"]))
            (data.append(card) if card else not_found.append(ident))
        return FakeResponse(200, {"object": "list", "data": data, "not_found": not_found})

    def get(self, url, params=None, **kw):
        self.calls.append(("GET", url, params))
        files = {'!"Soldier" include:extras': "search_soldier.json", '!"The Monarch" include:extras': "search_monarch.json"}
        f = files.get(params["q"])
        if not f:
            return FakeResponse(404, load("search_nothing.json"))
        return FakeResponse(200, load(f))

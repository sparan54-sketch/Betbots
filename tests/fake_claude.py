"""A stand-in for anthropic.Anthropic in tests: answers every seat's turn with schema-valid JSON, never calls Claude."""
import json
import random
from types import SimpleNamespace as NS


class FakeClaude:
    def __init__(self, seed=1, fail=(), stop=None):
        self.rng = random.Random(seed)
        self.fail = set(fail)        # seat names (as in the persona block) whose turns always error
        self.stop = stop              # force this stop_reason on every turn
        self.calls = []
        self.beta = NS(messages=NS(create=self.create))

    def create(self, **kw):
        self.calls.append(kw)
        sch = kw["output_config"]["format"]["schema"]
        seat = kw["system"][1]["text"].split("\n", 1)[0]
        if any(f in seat for f in self.fail):
            raise ConnectionError("down")
        props = sch["properties"]
        ids = props["backs"]["items"]["enum"]
        r = self.rng
        out = {"speech": f"{seat[:20]} says {ids[0]} is the play.", "backs": r.sample(ids, max(1, len(ids) // 2))}
        if "favorite" in props:
            out["favorite"] = r.choice(ids)
        if "reply_to" in props:
            out["reply_to"] = r.choice(props["reply_to"]["enum"])
            out["changed"] = [{"pick": ids[0], "now": "back", "by": r.choice(props["changed"]["items"]["properties"]["by"]["enum"]),
                               "why": "made a fair point about the price"}]
        if "cut" in props:
            out["cut"] = r.sample(ids, min(len(ids), 3))
        if "notes" in props:
            out["notes"] = [{"pick": i, "note": "solid"} for i in ids]
        text = json.dumps(out)
        return NS(stop_reason=self.stop or "end_turn", content=[NS(type="text", text=text)],
                  usage=NS(input_tokens=100, output_tokens=50, cache_read_input_tokens=0, cache_creation_input_tokens=0))

# ruff: noqa
import json
import sys

mode, out = sys.argv[1:3]
import verbatim.config as c

if mode == "nohop":
    c.HOP_SECONDS = 1e6
import verbatim.live as L

rows = []
for name in ("LiveSession", "Session", "Live"):
    if hasattr(L, name):
        S = getattr(L, name)
o = S.close_with_final


def wrap(self, it, cut, kind, mid_speech=False, before=None):
    rows.append(
        {
            "start": it.start,
            "cut": cut,
            "kind": kind,
            "total": self.total,
            "mid": mid_speech,
            "before": before,
            "keep": it.keep_from,
            "origin": self.origin,
        }
    )
    r = o(self, it, cut, kind, mid_speech, before)
    json.dump(rows, open(out, "w"))
    return r


S.close_with_final = wrap
import runpy

sys.argv = ["verbatim"]
runpy.run_module("verbatim", run_name="__main__")

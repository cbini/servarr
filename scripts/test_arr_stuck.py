#!/usr/bin/env python3
"""Self-check for arr-stuck's restore decisions, with a fake API and recycle bin: python3 scripts/test_arr_stuck.py"""
import calendar, os, tempfile, time, types

path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "arr-stuck")
A = types.ModuleType("arr_stuck")
A.__file__ = path
exec(compile(open(path).read(), path, "exec"), A.__dict__)

with tempfile.TemporaryDirectory() as tmp:
    A.ENV["DATA_PATH"] = tmp
    A.api = lambda app, method, p, body=None, **q: {"customFormatScore": -100, "series": {"id": 1}}
    folder = f"{tmp}/media/.recycle/Show (2005)/Season 01"
    os.makedirs(folder)
    when = calendar.timegm((2026, 12, 20, 10, 0, 0))
    for name, size, t in (("Ep.mkv", 5, when - 90000), ("Ep_2.mkv", 7, when), ("Ep_3.mkv", 7, when + 9000), ("Epilogue.mkv", 7, when)):
        with open(f"{folder}/{name}", "wb") as f:
            f.write(b"x" * size)
        os.utime(f"{folder}/{name}", (t, t))

    def case(score=500, size="7", n=1, protected=(), ids=(1,)):
        old = [{"sourceTitle": f"/data/media/tv/Show (2005)/Season 01/Ep{'' if i == 0 else i}.mkv", "date": "2026-12-20T10:00:00Z",
                "customFormatScore": score, "episodeId": i + 1, "data": {"size": size}} for i in range(n)]
        return A.restorable("sonarr", {"old": old, "protected": list(protected), "ids": list(ids), "file": {"relativePath": "S/new.mkv"}})

    assert case()[1] == "/data/media/.recycle/Show (2005)/Season 01/Ep_2.mkv"  # right size, closest in time
    assert case(score=-100)[0] is None                 # an equal file (the same bogus release) stays
    assert case(size="9")[0] is None                   # no copy of that size left
    assert case(protected=["keep-file"])[0] is None
    assert case(n=0)[0] is None                        # replaced nothing
    assert case(n=2, ids=(1, 2))[0] is None            # replaced two files
    assert case(ids=(1, 2))[0] is None                 # double episode over a single one
print("ok")

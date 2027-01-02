#!/usr/bin/env python3
"""Self-check for arr-stuck's restore decisions, with a fake API and recycle bin: python3 scripts/test_arr_stuck.py"""
import calendar, io, os, shutil, subprocess, sys, tempfile, time, types, urllib.error

path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "arr-stuck")


def load(name):
    m = types.ModuleType(name)
    m.__file__ = os.path.join(os.path.dirname(path), name)
    exec(compile(open(m.__file__).read(), m.__file__, "exec"), m.__dict__)
    return m


A = load("arr-stuck")

with tempfile.TemporaryDirectory() as tmp:
    os.makedirs(f"{tmp}/radarr")
    with open(f"{tmp}/radarr/config.xml", "w") as f:
        f.write("<ApiKey>k</ApiKey>")
    answers, slept = [], []

    def urlopen(req, timeout):
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return io.BytesIO(a)

    def ask(waits, *given):
        """What api() returns or raises for these answers, how many it left unused, and its waits."""
        answers[:], slept[:], B.RETRY_WAITS[:] = given, [], waits
        try:
            got = B.api("radarr", "GET", "x")
        except Exception as e:
            got = type(e)
        return got, len(answers), list(slept)

    B = load("arr-stuck")
    B.IN_CONTAINER, B.ENV = False, {"CONFIG_PATH": tmp}
    B.time = types.SimpleNamespace(sleep=slept.append)
    B.urllib = types.SimpleNamespace(parse=B.urllib.parse, error=urllib.error,
                                     request=types.SimpleNamespace(Request=B.urllib.request.Request, urlopen=urlopen))
    busy, down, gone = TimeoutError(), urllib.error.URLError("refused"), urllib.error.HTTPError("u", 404, "gone", {}, None)
    assert ask([1, 2], busy, down, b"[3]") == ([3], 0, [1, 2])
    assert ask([1], busy, busy, b"[3]") == (TimeoutError, 1, [1])        # gives up after the last wait
    assert ask([1], gone, b"[3]") == (urllib.error.HTTPError, 1, [])     # 404 means deleted: never retried
    assert ask([], busy, b"[3]") == (TimeoutError, 1, [])                # by hand: no retries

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
titles = ["Der Dieb", "Bizzaro", "Hail, Squishface", "Legend of Baggy Pants", "Pilot", "Pilot Error", "It's a Trap & More", "Ep", "The Fundraiser", "Lovely Ebony Brown", "The Web"]
for release, want in {
        "Sealab.2021.S02E04.Der.Dieb.EAC3.1080p.x265-iVy": "Der Dieb",
        "Sealab.2021.s02e04.Legend.of.Baggy.Pants.SD.DVDRip-JPS": "Legend of Baggy Pants",
        "Show.S02E06.Hail.Squishface.1080p-X": "Hail, Squishface",
        "Show.S01E01E02.Pilot.Error.1080p-X": "Pilot Error",     # longest title wins
        "Show.S01E01-E02.Its.a.Trap.and.More.1080p-X": "It's a Trap & More",
        "Show.S01E01.Pilots.1080p-X": None,                      # whole words only
        "Show.S03E06.The.Fund-Raiser.1080p-X": "The Fundraiser",
        "Show.S03E10.The.Lovely.Ebony.Brown.1080p-X": "Lovely Ebony Brown",
        "Show.S01E01.WEB.H264-X": None,                          # not the episode "The Web"
        "Show.S01E01.The.Web.1080p-X": "The Web",
        "Sealab.2021.S02E04.DVDRip.x264.AC3-TVV": None,          # number only: can't tell
        "Bizzaro.Show.S01E01.1080p-X": None}.items():            # title before the number is the show's
    assert A.named_episode(release, titles) == want, release

eps = [{"title": "Der Dieb", "seasonNumber": 2, "episodeNumber": 4, "episodeFileId": 0},
       {"title": "Bizzaro", "seasonNumber": 2, "episodeNumber": 7, "episodeFileId": 9}]
imports = [{"seriesId": 1, "sourceTitle": f"Show.S02E04.{t}.1080p-X", "data": {"fileId": f}, "downloadId": d}
           for t, f, d in (("Der.Dieb", "9", "a"), ("Der.Dieb", "8", "b"))]  # file 8 is gone
A.api = lambda app, method, p, body=None, **q: imports if p == "history/since" else eps
assert [(w[1], w[2][0]["title"]) for w in A.wrong_episodes(7)] == [("Der Dieb", "Bizzaro")]
assert A.wrong_episodes(7, "b") == []
imports[0]["sourceTitle"] = "Show.S02E04.Bizzaro.1080p-X"    # shifted number, right title
assert A.wrong_episodes(7) == []
eps[1]["title"], imports[0]["sourceTitle"] = "Der Dieb (We ****ing Mean It)", "Show.S02E07.Der.Dieb.We.Fucking.Mean.It.1080p-X"
assert A.wrong_episodes(7) == []                             # its own title starts with the other one
imports[0]["sourceTitle"] = "Show.S02E07.1080p-X"            # number only: listed for one download, not in the report
assert A.wrong_episodes(7) == [] and [w[1] for w in A.wrong_episodes(7, "a")] == [None]
last = [{"title": "The Last Last One Forever and Ever"}]
assert A.fits("The Last One", last, "Show.S06E10.The.Last.One.Forever.and.Ever.1080p-X")
assert not A.fits("The Last One", last, "Show.S06E09.The.Last.One.1080p-X")

G = load("sab-gate")
show = [{"id": 4, "title": "Der Dieb"}, {"id": 7, "title": "Bizzaro"}]
grab = lambda title, *ids: [{"seriesId": 1, "episodeId": i, "sourceTitle": title} for i in ids]
ask = lambda grabs: G.wrong_episode(lambda path, **q: show, grabs)
assert "Der Dieb" in ask(grab("Show.S02E07.Der.Dieb.1080p-X", 7))
for grabs in (grab("Show.S02E04.Der.Dieb.1080p-X", 4), grab("Show.S02E07.1080p-X", 7), grab("Show.S02.1080p-X", 4, 7),
              grab("Show.S02E06E07.Der.Dieb.1080p-X", 4, 7), grab("Show.S02E07.Der.Dieb.1080p-X", 99)):
    assert ask(grabs) is None, grabs                         # right, number only, pack, double, unknown episode
with tempfile.TemporaryDirectory() as tmp:
    root = f"{tmp}/tv"
    os.makedirs(f"{root}/job/sub")
    os.makedirs(f"{tmp}/other")
    os.symlink(f"{tmp}/other", f"{root}/link")
    for keep in (root, f"{root}/", f"{root}/job/..", f"{root}/job/sub", f"{tmp}/other", f"{root}/link", f"{root}/gone"):
        G.discard(keep, root)
    assert os.path.isdir(f"{root}/job/sub") and os.path.isdir(f"{tmp}/other") and os.path.islink(f"{root}/link")
    G.discard(f"{root}/job", root)
    assert not os.path.exists(f"{root}/job")
track = lambda kind, lang=None: {"codec_type": kind, **({"tags": {"language": lang}} if lang else {})}
fre, eng = track("audio", "fre"), track("audio", "eng")
for streams, srts, bad in (([fre], [], True), ([fre, track("subtitle", "por")], [], True), ([fre], ["/j/Subs/por.srt"], True),
                           ([fre, eng], [], False), ([fre, track("subtitle", "eng")], [], False), ([track("audio")], [], False),
                           ([fre, track("subtitle")], [], False), ([fre], ["/j/F.srt"], False), ([fre], ["/j/Subs/2_English.srt"], False),
                           ([], [], False)):
    assert G.no_english(streams, "/j/F.mkv", srts) is bad, (streams, srts)


class Radarr:
    def __init__(self, refused=0, tags=(), source="Rss", grabs=1):
        self.refused, self.tags, self.source, self.grabs, self.sent = refused, list(tags), source, grabs, []

    def __call__(self, path, method="GET", body=None, **q):
        if method != "GET":
            self.sent.append((path, body))
            return {"id": 9}
        fail = lambda message, days: {"movieId": 5, "date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - days * 86400)), "data": {"message": message}}
        return {"history": {"records": [{"movieId": 5, "sourceTitle": "F-X", "data": {"releaseSource": self.source}}] * self.grabs},
                "tag": [{"id": 1, "label": "keep-file"}], "movie/5": {"tags": self.tags},
                "history/movie": [fail("Exit(1): x", 1)] * self.refused + [fail("Exit(1): old", 9), fail("Repair failed", 1)]}[path]


if shutil.which("ffmpeg"):
    with tempfile.TemporaryDirectory() as tmp:
        clip = f"{tmp}/clip.mkv"  # its last keyframe is before the 97% point
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=d=600:s=160x120:r=2", "-g", "50", clip], check=True)
        assert G.bad_video(tmp, True) is None
        with open(clip, "r+b") as f:
            f.truncate(os.path.getsize(clip) // 2)
        assert "Broken video" in G.bad_video(tmp, True)
else:
    print("no ffmpeg: video check not tested")
G.bad_video = lambda folder, check_language: "no English" if check_language else None
judge = lambda api: G.judge(api, "x", "/j", "movie", "movie")
assert judge(Radarr()) == ("no English", False) and judge(Radarr(refused=1)) == ("no English", False)
assert judge(Radarr(tags=[1])) == judge(Radarr(source="InteractiveSearch")) == judge(Radarr(grabs=0)) == (None, False)
third = Radarr(refused=2)
assert judge(third) == ("no English", True)
assert third.sent == [("tag", {"label": "needs-review"}), ("movie/editor", {"movieIds": [5], "monitored": False, "tags": [9], "applyTags": "add"})]
env = {**os.environ, "SAB_NZO_ID": "x", "SAB_PP_STATUS": "0", "SAB_CAT": "movies", "SAB_COMPLETE_DIR": "/nowhere"}
r = subprocess.run([sys.executable, os.path.join(os.path.dirname(path), "sab-gate")], env=env, capture_output=True, text=True)
assert r.returncode == 0 and "let through" in r.stdout, r    # no Sonarr here: an error must never fail the download
print("ok")

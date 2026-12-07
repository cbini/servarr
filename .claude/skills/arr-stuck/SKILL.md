---
name: arr-stuck
description: Use when a Radarr or Sonarr download is stuck in the queue (importBlocked, importPending, "Manual Import required", "Not an upgrade", "Unable to determine if file is a sample", "Not a Custom Format upgrade"), when the user says an import is stuck, or when one release keeps being grabbed and replaced in a loop.
---

# Stuck imports in Radarr and Sonarr

`scripts/arr-stuck` runs on servarr and reads API keys from the deployed `.env` (deploy with `git pull` in `~/servarr` if it changed):

```bash
ssh servarr '~/servarr/scripts/arr-stuck'                        # list stuck items with evidence
ssh servarr '~/servarr/scripts/arr-stuck remove radarr QUEUE_ID'  # delete download + blocklist, no new search
ssh servarr '~/servarr/scripts/arr-stuck import radarr QUEUE_ID [--id MOVIE_ID] [--quality Bluray-1080p] [--group MaG] --dry-run'
```

`list` prints, per item: Radarr/Sonarr's per-file verdict (parsed quality, release group, custom-format score, rejections), the bytes actually on disk, the MKV's embedded title tag, and how often this exact release was grabbed. Read all of it before choosing a fix.

## Diagnose, then fix

| Evidence | Cause | Fix |
|---|---|---|
| `on disk` far below file size (`INCOMPLETE`), several identical-size files, "Unable to determine if file is a sample", SABnzbd says "No par2 sets" | Broken/partial Usenet post that SABnzbd still marked complete | `remove` |
| Parsed as Remux (score ≈ −1,000,000) but the release name isn't a remux; embedded title contains `REMUX` | Encode kept its source's title tag, which outranks the file name on import. Causes grab → replace → re-grab loops (grabbed N× > 1) | `import --quality Bluray-1080p` (or the real quality) |
| "matched to movie by ID. Manual Import required", target `UNMATCHED`, rejection "Unknown Movie" | Title doesn't parse (e.g. `2.1.2` for 2½) | `import` (target is taken from the grab; check it's right) |
| Group `None`, `Release Group (Missing)` in formats, "Not a Custom Format upgrade" | `…x265.group` (dot, not dash) hides the group | `import --group NAME` |
| Target is the wrong movie (e.g. `Bbs.Kids` grabbed for Kids) | Mislabelled upload matched by ID | `remove` |
| "Not an upgrade" and the parsed quality/score is right | Genuinely worse than the file you have | `remove` |

Always `--dry-run` an import first and check the target title, year and quality it prints. After a real import it prints the new file and its score: a Remux-loop fix must end with a score higher than the file it replaced, or the next upgrade search will flip it back.

## Before changing anything

- Look at the target's tags (`curl …/movie/ID | jq .tags` → `/tag`). If it has an edition tag (`directors-cut`, `extended-edition`, `theatrical-cut`, `unrated`, `imax`) or `keep-file`, the existing file was chosen deliberately: ask the user before importing over it.
- `remove` never starts a new search. Don't trigger one unasked; the Profilarr Upgrades job will retry on its own.
- Replaced files go to `/data/media/.recycle` for 7 days.
- A cause not in the table: check Radarr's/Sonarr's own source for the installed version (`/api/v3/system/status`) before guessing; Radarr's import-quality logic is in `src/NzbDrone.Core/MediaFiles/MovieImport/Aggregation/`. Add the new cause to the table.

Radarr imports with more than one video file and Sonarr files with no matched episodes are refused by `import`: do those in the app's Manual Import UI.

---
name: arr-stuck
description: Use when a Radarr or Sonarr download is stuck in the queue (importBlocked, importPending, "Manual Import required", "Not an upgrade", "Unable to determine if file is a sample", "Not a Custom Format upgrade"), when the user says an import is stuck, or when one release keeps being grabbed and replaced in a loop.
---

# Stuck imports in Radarr and Sonarr

`scripts/arr-stuck` runs on servarr and reads API keys from the deployed `.env` (deploy with `git pull` in `~/servarr` if it changed):

```bash
ssh servarr '~/servarr/scripts/arr-stuck'                        # list stuck items with evidence
ssh servarr '~/servarr/scripts/arr-stuck loops [DAYS]'           # releases imported 2+ times (loops never show in the queue)
ssh servarr '~/servarr/scripts/arr-stuck mismatched [DAYS] [--fix]'  # files scoring below their release name; --fix blocklists and restores the better old file
ssh servarr '~/servarr/scripts/arr-stuck remove radarr QUEUE_ID'  # delete download + blocklist, no new search
ssh servarr '~/servarr/scripts/arr-stuck import radarr QUEUE_ID [--id MOVIE_ID] [--quality Bluray-1080p] [--group MaG] --dry-run'
```

`list` prints, per item: Radarr/Sonarr's per-file verdict (parsed quality, release group, custom-format score, rejections), the bytes actually on disk, the MKV's embedded title tag, the video stream's encoder stamp and bitrate (the proof of encode vs remux; release names and tags can lie), and how often this exact release was grabbed. Read all of it before choosing a fix.

## Diagnose, then fix

| Evidence | Cause | Fix |
|---|---|---|
| `on disk` far below file size (`INCOMPLETE`), several identical-size files, "Unable to determine if file is a sample", SABnzbd says "No par2 sets" | Broken/partial Usenet post that SABnzbd still marked complete | `remove` |
| Parsed as Remux (score ≈ −1,000,000), embedded title contains `REMUX`, and `video stream` shows an `x264`/`x265` stamp (typically 6–15 Mbps at 1080p) | Encode kept its source's title tag, which outranks the file name on import. Causes grab → replace → re-grab loops (grabbed N× > 1) | `import --quality Bluray-1080p` (or the real quality). No stamp and 20+ Mbps means it really is a remux, whatever the name says: `remove` it instead |
| "matched to movie by ID. Manual Import required", target `UNMATCHED`, rejection "Unknown Movie" | Title doesn't parse (e.g. `2.1.2` for 2½) | `import` (target is taken from the grab; check it's right) |
| Group `None`, `Release Group (Missing)` in formats, "Not a Custom Format upgrade" | `…x265.group` (dot, not dash) hides the group | `import --group NAME` |
| Target is the wrong movie (e.g. `Bbs.Kids` grabbed for Kids) | Mislabelled upload matched by ID | `remove` |
| `loops` lists it; the grab's score is above the stored file's; the renamed file shows weaker audio/resolution than the release name (Spinal Tap `EAC3.5.1` → `[AAC 2.0]`, The Critic `720p` → `[WEBDL-480p]`) | The release name overstates the file, so the name scores as an upgrade, and once imported the file scores lower on its real media info. Profilarr's Upgrades search grabs it again | Turn off `autoRedownloadFailed` (`config/downloadclient`), `POST history/failed/{latest grab id}` to blocklist it, then turn it back on. The existing file stays |
| Sonarr season pack: one downloadId fills many queue rows (the "grabbed N×" count is then one grab per episode, not a loop), rows map to episodes off by a fixed offset, and some say "No files found are eligible" after the rest imported | Pack's files use TVDB numbering but Sonarr applied the XEM scene mapping (`sceneSeasonNumber`/`sceneEpisodeNumber`), so every file went into the wrong episode and replaced correct ones (Sealab 2021 S02 2026-12-10: off by 3) | Bulk-delete the rows with `removeFromClient=false&blocklist=true`. Move the misfiled files out, `RescanSeries`, then `ManualImport` with explicit `episodeIds`. **Keep the release name in the staging file names**: Sonarr parses quality and language from them (short names became HDTV-720p/Unknown, score ≈ −1,000,000; fixed with `PUT episodefile/bulk` + `RenameFiles`). Files for unmonitored (curated-out) episodes go to `.recycle`. Single-episode releases hit this too, and groups differ: for Sealab, TVV and iVy use TVDB numbers, JPS does not match by number, so check the title or the frames. To fetch one safely, use an override grab: `GET release?seriesId=&seasonNumber=`, then `POST release` with `guid`, `indexerId`, `shouldOverride: true`, `seriesId`, the right `episodeIds`, `quality` and `languages`. Sonarr then refuses to auto-import it into the shifted slot ("Episode 2x07 was not found in the grabbed release"), and `ManualImport` with the same `episodeIds` and the `downloadId` finishes it. `useSceneNumbering` can't be turned off: `PUT series` ignores it. **Never let such a pack finish in SABnzbd's `tv` category**: Sonarr imports it within seconds, even for unmonitored episodes and when blocklisted, and adding it with `cat=*` still landed in `tv` (2026-12-29) |
| Sonarr file "Invalid season or episode" for a special or movie (e.g. Venture Bros *Radiant Is the Blood…*) | Title has no SxxEyy | `ManualImport` via the API with `episodeIds` of the S00 episode (`import` refuses files with no matched episode) |
| `WRONG EPISODE?`, or the user says a file is the wrong episode, in a show without scene numbering | The release follows another episode order than TVDB, often off by one (Seinfeld S04 Netflix, Boondocks S03 ViETNAM, Jackass S03; 2026-12-29) | Confirm from the subtitles (`ffmpeg -ss 480 -t 60 -map 0:s:0 -f srt`; the first track may not be English), since number-only names can't be judged. Move the files out, `RescanSeries`, `ManualImport` with the right `episodeIds`, fetch what is then missing with an override grab, and add the misnumbered names to the release profile below |
| "Not an upgrade" and the parsed quality/score is right | Genuinely worse than the file you have | `remove` |

Always `--dry-run` an import first and check the target title, year and quality it prints. After a real import it prints the new file and its score: a Remux-loop fix must end with a score higher than the file it replaced, or the next upgrade search will flip it back.

`mismatched` catches the overstated-name case after the first import. Both apps also run it (report-only) on every import through Connect → Custom Script `/scripts/arr-stuck`; findings go to `${CONFIG_PATH}/<app>/arr-stuck.log`. Those checks run one at a time and retry for about 20 minutes when the app is too busy to answer; a `Traceback` in the log means one still failed, so run `mismatched` by hand. `--fix` skips items with an edition or `keep-file` tag, blocklists without a new search, and restores only when the replaced file scored higher and is still in `.recycle`. It also prints `WRONG EPISODE?` when a Sonarr release name carries another episode's title right after `SxxEyy`; that is report-only (number-only names can't be judged), so check the file before moving anything. The import log (not `mismatched` run by hand) also gets an `UNVERIFIED` line for each Sonarr import whose release name has no known episode title: not a fault, just the list to spot-check. After editing the script run `python3 scripts/test_arr_stuck.py`.

## Keeping a misnumbered release out

The blocklist stops one post, not a release name: the same release from another post or indexer still gets grabbed. For a release that is wrong wherever it comes from, add its exact name to "must not contain" in Sonarr's release profile **Misnumbered releases** (Settings → Profiles, API `releaseprofile`, no tags). Then search again and check that every post is rejected with "Contains these ignored terms". A failed download also triggers an automatic search, which can pick a misnumbered release for the empty slot, so watch the queue until the grabs finish.

## Finding files that hold the wrong episode

Names with only `SxxEyy` can't be judged, so sample the contents (2026-12-29: 53 wrong files in four shows). Read-only until the user approves fixes.

- **What to sample:** the first and last file per season and release group, plus the files around any episode streaming services have pulled, because WEB releases renumber after the gap (Always Sunny S04E03, S06E09, S08E02, S09E09, S14E03; South Park S05E03, S14E05/E06). First and last alone miss a shift in the middle of a season.
- **Dialogue:** `docker exec audiobookshelf ffmpeg -ss … -i FILE -map 0:s:0 -f srt -`. Text subtitles only; PGS fails, so try `0:s:1`. The last 60 s of anime often name the next episode.
- **Pictures** when there are no usable subtitles, or to confirm: 14–28 single frames spread over the runtime, tiled into one sheet, compared with Sonarr's overviews. Dialogue alone wrongly passed Always Sunny S14, and Boondocks S02 BLACKHAT has scrambled subtitles on correct video.
- **Load:** at most two files at a time. While SABnzbd is downloading, reads from the USB drive are about ten times slower, so wait for the queue to empty.
- **Same show under another numbering:** Beavis S04 OSiTV is the 2011 revival; Kai S02 TENEIGHTY and aAF are season 1 episodes. A whole season can be wrong. The Scrubs revival starts again at season 1, so its number-only releases land in the 2001 show (S01E08 BiOMA and S02E01 MiRA, both DSNP, 2026-12-31): prefer releases with the episode title. CtrlHD's Twilight Zone S01E34 is really S01E35, "The Mighty Casey".

## Replacing them

- **Check audio and subtitle languages on one test episode before fetching a set.** The Kai RMZ set matched the numbering but had only Portuguese and Japanese audio.
- **Look in season 0 before calling an episode "not in Sonarr".** Kai's international version (US discs, S05–S07 TABULARiA, 69 episodes) has eight story episodes that TVDB lists as S00E01–E08; `absoluteEpisodeNumber` gives the viewing order.
- **When Sonarr can't map the release numbers,** send it to SABnzbd with `mode=addurl`, `cat` = Sonarr's category and `name` = Prowlarr's `downloadUrl` with the host changed to `http://prowlarr:9696` (fetching it from a script gets a Cloudflare 403). It stops at `importBlocked`, "Invalid season or episode". Then `ManualImport` with `episodeIds` and `downloadId`; Sonarr moves the replaced file to `.recycle` itself. If the release numbers do map, it imports by itself, over the existing file.
- **Judge an import by the file size in the episode slot,** not the command status: `ManualImport` can report `failed` (NullReferenceException in its cleanup) after importing everything.
- "Permission denied" on a finished download: some posts unpack as mode 600; `chmod 644`.
- **Afterwards search again** and look for number-only releases that score above the replacement; block those names too, or the next upgrade search brings the wrong episode back.

## Refusing bad downloads before import (`sab-gate`)

SABnzbd runs `/scripts/sab-gate` on the `tv` and `movies` categories (needs its `script_dir`, `script_can_fail` and each category's script set). It refuses a download when:

- (tv) the release name carries another episode's title than the one Sonarr grabbed it for,
- the video doesn't decode at one of four points spread over its length, or
- it has neither English audio nor English subtitles, embedded or as an `.srt` (Import Extra Files is on in both apps so those come along).

It then exits 1: SABnzbd fails the job, the app blocklists it and searches again, and the existing file stays. The script deletes the refused job's folder (the apps don't). Its verdict is the "Script" line in SABnzbd's history and the failure message (`Exit(1): …`) in the app's.

**Third refusal in 7 days for the same movie or episode:** the app would search again after every failure (Sonarr even when unmonitored), so the script exits 0 instead, unmonitors the item and tags the movie or series `needs-review`. The download stays in Activity → Queue as a warning, with only `NEEDS REVIEW.txt` in its folder. To resolve: pick a release in interactive search, or monitor it again to retry; then remove the queue item and the tag.

**What passes:** names with only a number and season packs (title check only; `UNVERIFIED` after import), tracks with no language set, and any error in the check. The language check also skips releases picked in interactive search and anything tagged `keep-file`, because burned-in subtitles can't be detected.

The title check also refuses a correct release that Sonarr mapped to the wrong episode (scene numbering, e.g. Beavis "Holy Cornholio") and that you mean to import by hand. For such a grab set the job's script to None in SABnzbd's queue first, or grab it with the right episode chosen in Sonarr (override).

## Before changing anything

- Look at the target's tags (`curl …/movie/ID | jq .tags` → `/tag`). If it has an edition tag (`directors-cut`, `extended-edition`, `theatrical-cut`, `unrated`, `imax`) or `keep-file`, the existing file was chosen deliberately: ask the user before importing over it.
- `remove` never starts a new search. Don't trigger one unasked; the Profilarr Upgrades job will retry on its own.
- Replaced files go to `/data/media/.recycle` for 7 days.
- A cause not in the table: check Radarr's/Sonarr's own source for the installed version (`/api/v3/system/status`) before guessing; Radarr's import-quality logic is in `src/NzbDrone.Core/MediaFiles/MovieImport/Aggregation/`. Add the new cause to the table.

Radarr imports with more than one video file and Sonarr files with no matched episodes are refused by `import`: do those in the app's Manual Import UI.

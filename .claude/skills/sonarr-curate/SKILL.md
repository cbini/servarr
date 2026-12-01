---
name: sonarr-curate
description: Keep only the best episodes of episodic TV shows in Sonarr by IMDb episode rating (per-show top 25% or 8.0+, classic-era cutoffs), unmonitoring and deleting the rest with scripts/sonarr-curate. Use when the user wants to curate, prune, trim or rate-filter a show's episodes, adds a new episodic show, or asks which episodes to keep.
---

# Curate episodic shows by IMDb rating

`scripts/sonarr-curate` runs on servarr (it reads Sonarr's API key from the deployed `.env`). It downloads IMDb's daily datasets to `~/.cache/sonarr-curate` (about 300 MB, refreshed after a day). Deploy it first with `git pull` in `~/servarr` if it changed.

## The rule (settled with the user, 2026-11-29)

- **Keep** an episode if it's in its show's top 25% (75th percentile) **or** rated **≥ 8.0**, in any era. The floor stops consistently great shows (Seinfeld, Nathan for You) from being gutted.
- **Classic eras**: for shows in `CLASSIC` the percentile is taken over the classic seasons only, so later seasons are judged against the classic bar. Candidates are shows with a clear break (revival, creator left, format change), not gradual declines. Compare season means to find one.
- **Whole-show cutoff, not per-season.** The user accepts that high-rated seasons are really better. Hey Arnold! S1's high ratings may be the first-season vote effect, but IMDb data can't separate that from quality. Cross-check with TMDb/Trakt before switching a show to per-season cutoffs.
- **Multi-part episodes**: keep every part if any part passes. The script enforces this for titles marked "(1)", "Part 2" and so on.
- **Missing episodes**: a series with no kept episode on disk is turned off unless the user has turned it on (Broad City, Absolutely Fabulous, The Golden Girls and Trailer Park Boys were, 2026-12-01), with its kept episodes still flagged so turning it on later fetches only those. In a series that's on, every season with a kept episode is monitored, owned or not (user, 2026-12-01), so all missing keepers get downloaded; seasons without one are unmonitored.
- **Out of scope**: serial shows; reality and talk shows, which the user treats as opt-in (Cheaters, Iyanla, The Governor's Wife, Diners Drive-ins and Dives, This is Poly); and Jackass, whose ratings are bunched too tightly for a percentile to mean anything. Specials (season 0) are never touched.
- **Hand-curated by the user** (left out of `EPISODIC`): Detroiters, Mike Tyson Mysteries, Portlandia, South Side. Kept whole (2026-12-01): Father Ted, Mr. Pickles, The Critic, The Adventures of Pete & Pete, and The Boondocks S1–3 (S4 stays pruned: its 10 dropped episodes are unmonitored with no files). Single episodes the user keeps despite the rule go in `KEEP`. Never overwrite the user's own monitoring changes; ask first.

## Steps

1. **New show?** Decide whether it's episodic. Ask the user if unsure: they corrected Trailer Park Boys (episodic) and confirmed Frisky Dingo (serial). Add it to `EPISODIC`, and to `CLASSIC` if it has a clear break, then commit.
2. **Plan** (changes nothing):
   ```bash
   ssh servarr '~/servarr/scripts/sonarr-curate plan --show "Title"'   # omit --show for every EPISODIC show
   ```
   It prints a table of unmonitored episodes per season, plus files deleted per show. The per-episode CSV is at `~/.cache/sonarr-curate/plan.csv`. Show the user the table and wait for a go: this deletes files, and the recycle bin may be off.
3. **Unmatched episodes** are listed at the end and left alone: their files are kept and their monitoring follows their season. The usual causes are a retitled pilot ("The Seinfeld Chronicles" vs IMDb's "Good News, Bad News") and two-parters IMDb rates as one entry. Match them by hand against IMDb's titles, state the rating and the show's cutoff for each, and delete only what the user approves. Before deleting a file, check that no other episode shares it.
4. **Apply** after the user approves:
   ```bash
   ssh servarr '~/servarr/scripts/sonarr-curate apply ~/.cache/sonarr-curate/plan.csv'
   ```
   It first backs up the series and episodes it touches to `~/.cache/sonarr-curate/backup-*.json`. File swaps since the plan are fine (4K upgrades often import mid-run), because decisions are per episode and files are looked up live. It also removes queued downloads of dropped episodes, and stops if a planned episode has vanished.

## Things that bit before

- Sonarr splits 11-minute segment shows (Hey Arnold!, Rugrats, Rocko, Doug, Ren & Stimpy) into separate episodes, while IMDb rates "A/B" as one. The matcher splits IMDb titles on "/", so both segments get that episode's rating.
- Matching by number alone is wrong for shows whose IMDb and TVDB orders differ. The matcher requires a similar title, or an IMDb placeholder title ("Episode #1.3").
- Sonarr's bulk delete (`DELETE episodefile/bulk`) dropped its records for ~880 files but left them on disk (2026-11-29); the next disk scan re-attached them. The script now deletes one file at a time and exits if any file is still on disk.
- Monitoring a whole unowned show is still expensive, even at 1080p Efficient. Mention the disk space (`df -h /data` on servarr) whenever a plan downloads a lot.
- Turning a season on through `PUT series/{id}` monitors every episode in it (2026-11-30, The Simpsons: 211 instead of 16). Monitor the series and seasons first, then unmonitor the rest with `PUT episode/monitor`, before any search.
- `scripts/sonarr-curate --self-test` checks the matcher and the part grouping. Run it after editing either.

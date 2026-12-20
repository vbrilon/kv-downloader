# 2026-12-19: finished tracks reverted to their temp names

Routed from [`docs/known-issues.md`](../known-issues.md), entry "Finished tracks
can revert to temp names".

## Symptom

A 6-song run reported every song complete (58/58 tracks), but 5 tracks had no
final `.mp3`. Each one's audio was still in the song folder, at full size, under
its temp name:

| Song | Leftover | Path | Transfer |
|---|---|---|---|
| One Way Or Another | `…(Organ_1_Custom_Backing_Track).mp3.crdownload` | browser (after a 503) | ~4 s |
| One Way Or Another | `…(Organ_2_Custom_Backing_Track).mp3.crdownload` | browser | ~28 s |
| Rockin In The Free World | `Lead Electric Guitar.mp3.part` | direct-API | 28.3 s |
| Plush | `Drum Kit.mp3.part` | direct-API | 9.2 s |
| Plush | `Lead Electric Guitar.mp3.part` | direct-API | 37.7 s |

Every direct-API track with a transfer of 2–4 s was fine. The run log showed a
successful rename for every one of the five (`os.replace` returned, or
`📝 Cleaned filename … → 'Organ 1.mp3'`), and no retries or errors.

## What the evidence says

- `stat` on each leftover: born when the download started, last modified the
  second the log reports completion, then its rename/metadata time (`ctime`)
  changed **3–40 s later**, after the code had already given it its final name.
  Something outside the program renamed it back and the final file vanished.
- Nothing in the automation touches these files at those moments (checked
  against `logs/automation.log`). `_fetch_mp3` can't leave a `.part` behind: on
  any failure its `finally` deletes it, and a failure would have been retried
  and logged.
- `~/Dropbox` (the download root) is a Dropbox-synced folder on an external
  SSD, and both files carry `com.dropbox.*` xattrs. The suspected cause is
  Dropbox: it starts uploading the temp file while it's still being written,
  then on finishing re-applies the name it uploaded under. Slow transfers give
  it time to start that upload, which fits the pattern above.
- **Not proven.** A 20 s slow write of `X.mp3.part` plus a rename in an idle
  Dropbox folder was **not** reverted within 120 s. Renaming the five
  leftovers by hand some minutes later, with no uploads in progress, held for
  180 s. The macOS unified log had nothing from Dropbox; `sudo fs_usage -f
  filesys` during a run would name the process that does the rename.
- New on 2026-12-19: no `.part`/`.crdownload` leftovers exist from earlier runs.

## Recovery used

All five leftovers were exactly the byte count the log reported for that track
(direct-API) or matched every sibling track (browser), so they were renamed to
`<Track>.mp3` by hand. The duplicate-audio scan from
[`2026-10-13-basket-503-shifted-audio.md`](2026-10-13-basket-503-shifted-audio.md)
§ "Diagnostic recipe" found no duplicates afterwards.

**After any run, check for this:** `find ~/Dropbox/New_Song_Tracks -name
'*.part' -o -name '*.crdownload'`.

## Also seen in the same session (unrelated)

The first page load after solving a Fastly CAPTCHA failed direct-API capture
with `could not extract 'pannings' from mixer script`, and the whole song fell
back to the browser path, which then stalled. Reloading the same page later
parsed fine (the `mixer.setPannings("…")` shape hadn't changed), and a rerun
downloaded all 7 tracks via direct-API. Treat that error right after a CAPTCHA
as transient and rerun before suspecting a site change.

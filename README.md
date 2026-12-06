# Referendum tracker

Live provisional results for Slovenian referendums, from the State Electoral Commission (DVK) data at [volitve.dvk-rs.si](https://volitve.dvk-rs.si/).

Page: https://collarcore.github.io/referendum/

## How it works

- `.github/workflows/poll.yml` runs `scripts/poll.sh`. It checks DVK every 30 seconds. When DVK publishes something new, it commits `docs/data.json` and `state/` and asks GitHub Pages to rebuild.
- `docs/index.html` is the page. It reloads `data.json` every 20 seconds, so an open tab updates by itself.
- `scripts/build.py` fetches DVK's JSON and works out the forecast. It assumes each district's uncounted ballots split like the ballots counted there since DVK's previous release, and it keeps the trend history in `state/history.json`.

One run of the workflow polls for about 5 hours 40 minutes. A schedule (every 10 minutes on 6 and 7 December, UTC) queues the next run, which takes over when the current one ends. Polling stops by itself after `window.end` in `config.json` or once DVK marks the results final.

## Past elections

Past elections show as tabs on the page (`#2026-10-11`). `scripts/archive.py <id>` freezes one into `docs/arhiv/`: it fetches DVK's final data and keeps the trend recorded on the night from `archive/<id>/state/history.json`. October's trend starts at 21:10, when tracking began. DVK doesn't keep earlier releases, so the first hour of counting is missing there. Today's trend is complete, because the Action was already polling before the first results.

To archive today's referendum once DVK publishes the final result:

```sh
mkdir -p archive/2026-12-06/state
cp state/history.json archive/2026-12-06/state/
cp config.json archive/2026-12-06/config.json   # remove "window"
python3 scripts/archive.py 2026-12-06
```

## Layout check

`scripts/check_layout.py` opens every tab at 360, 390, 768, 1024 and 1280 px, in light and dark mode, with every breakdown expanded. It fails on any of these:

- sideways scrolling
- elements sticking out of their card
- clipped or wrapped numbers
- tables that need to scroll
- overlapping labels
- stat values off their baseline
- side-by-side cards whose blocks don't line up
- a missing `scrollbar-gutter: stable`

It runs on GitHub (`.github/workflows/check.yml`) whenever the page changes, and saves screenshots as a workflow artifact. To run it locally:

```sh
pip install playwright && python -m playwright install chromium
python3 scripts/check_layout.py
```

## Icon and link preview

`docs/favicon.svg` is the source for the icon. `scripts/make_images.py` renders the PNG icons and `docs/og.png`, the 1200 × 630 image used when the link is shared. The preview image is generic on purpose: Facebook, Slack and others keep it cached for a long time, so it shows no numbers that could go stale. To change the title and description in the preview, edit the `og:` and `twitter:` tags in `docs/index.html`.

## Setup (once)

1. **Settings → Pages**: Source "Deploy from a branch", branch `main`, folder `/docs`.
2. **Settings → Actions → General → Workflow permissions**: choose "Read and write permissions" if the workflow can't push.
3. To start polling by hand: **Actions → Poll DVK → Run workflow**.

## Next election

Edit `config.json`: the DVK path (`slug`, e.g. `referendum-ziurs` from `volitve.dvk-rs.si/referendum-ziurs/`), the title, the date, the polling window (Ljubljana time), and the dates in the `cron` line of the workflow. Delete `docs/data.json` and `state/` so the history starts fresh.

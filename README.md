# Referendum tracker

Live provisional results for Slovenian referendums, from the State Electoral Commission (DVK) data at [volitve.dvk-rs.si](https://volitve.dvk-rs.si/).

Page: https://collarcore.github.io/referendum/

## How it works

- `.github/workflows/poll.yml` runs `scripts/poll.sh`. It checks DVK every 30 seconds. When DVK publishes something new, it commits `docs/data.json` and `state/` and asks GitHub Pages to rebuild.
- `docs/index.html` is the page. It reloads `data.json` every 20 seconds, so an open tab updates by itself.
- `scripts/build.py` fetches DVK's JSON and works out the forecast. It assumes each district's uncounted ballots split like the ballots counted there since DVK's previous release, and it keeps the trend history in `state/history.json`.

One run of the workflow polls for about 5 hours 40 minutes. A schedule (every 10 minutes on 6 and 7 December, UTC) queues the next run, which takes over when the current one ends. Polling stops by itself after `window.end` in `config.json` or once DVK marks the results final.

## Setup (once)

1. **Settings → Pages**: Source "Deploy from a branch", branch `main`, folder `/docs`.
2. **Settings → Actions → General → Workflow permissions**: choose "Read and write permissions" if the workflow can't push.
3. To start polling by hand: **Actions → Poll DVK → Run workflow**.

## Next election

Edit `config.json`: the DVK path (`slug`, e.g. `referendum-ziurs` from `volitve.dvk-rs.si/referendum-ziurs/`), the title, the date, the polling window (Ljubljana time), and the dates in the `cron` line of the workflow. Delete `docs/data.json` and `state/` so the history starts fresh.

# aurral-qbit-cleaner

A lightweight, zero-dependency Python queue janitor for the `aurral` category in **qBittorrent**.

## Why?

When importing large playlists or libraries in [Aurral](https://github.com/lklynet/aurral) with Prowlarr + qBittorrent enabled, dead 0-seed torrents (stuck in `metaDL` or `stalledDL`) can occupy qBittorrent's active download slots and block healthy, well-seeded albums sitting in `queuedDL`.

Running `aurral_qbit_cleaner.py` on a short cron interval (e.g. every 10 minutes) keeps the queue moving:

1. **Promotes healthy queued albums:** Moves `queuedDL` torrents with active seeders (`num_complete >= 2`) or existing progress (`> 5%`) to top priority (`topPrio`) so fast downloads finish first.
2. **Prunes dead torrents:** Deletes `metaDL` / `stalledDL` torrents with `0` seeds, `< 5%` progress, and age `> 20` minutes so Aurral can fail those tracks over to secondary sources.

## Features

- **Zero external dependencies** — pure Python 3 standard library (`urllib`, `sqlite3`, `json`).
- **Category-scoped** — only touches torrents in `QBIT_CATEGORY` (`aurral` by default).
- **Flexible auth** — supports standard qBittorrent WebUI credentials (`QBIT_USERNAME`/`QBIT_PASSWORD`), read-only reuse of Aurral's stored session cookie (`AURRAL_DB`), or localhost auth bypass.
- **Safe testing** — `DRY_RUN=true` previews what would be pruned or promoted without modifying qBittorrent.

## Caveat: Fallback Audio Quality (`yt-dlp`)

Removing dead torrents causes Aurral to automatically retry those tracks using your next configured download source (typically **Soulseek -> `yt-dlp`**).

If you have **`yt-dlp`** enabled as a fallback, tracks that aren't found on Soulseek may download as lower-bitrate (~128 kbps) YouTube rips. To avoid low-quality fallbacks:

- **Disable `yt-dlp`** in Aurral (*Settings -> Download Clients -> yt-dlp*) if you only want torrent/Soulseek sources, **or**
- Keep **Soulseek** prioritized above `yt-dlp` and enable **Automatic Quality Upgrades** in Aurral's quality profile so any `yt-dlp` fallback tracks get upgraded later when higher-bitrate copies appear.

## Configuration

| Environment Variable | Default | Description |
|---|---|---|
| `QBIT_URL` | `http://127.0.0.1:8080` | qBittorrent WebUI base URL |
| `QBIT_CATEGORY` | `aurral` | Target qBittorrent category |
| `QBIT_USERNAME` | *(empty)* | qBittorrent WebUI username (uses `/api/v2/auth/login`) |
| `QBIT_PASSWORD` | *(empty)* | qBittorrent WebUI password |
| `AURRAL_DB` | *(empty)* | Optional path to `aurral.db` (read-only) to reuse Aurral's stored qBittorrent cookie instead of passing credentials |
| `STALE_MINUTES` | `20` | Minutes a 0-seed `<5%` torrent must sit before pruning |
| `MAX_DEAD_PROGRESS` | `0.05` | Progress threshold (`0.05` = 5%) below which a stalled 0-seed torrent is considered dead |
| `MIN_SEEDS_PROMOTE` | `2` | Minimum complete seeders (`num_complete`) to promote a `queuedDL` torrent to `topPrio` |
| `DRY_RUN` | `false` | Set `true` to log actions without deleting or reprioritizing |
| `HTTP_TIMEOUT` | `10` | HTTP request timeout in seconds |

## Quick Start

### 1. Dry-run test

Using qBittorrent credentials:

```bash
DRY_RUN=true QBIT_URL=http://127.0.0.1:8080 QBIT_USERNAME=admin QBIT_PASSWORD=yourpass \
  python3 aurral_qbit_cleaner.py
```

Or reusing Aurral's stored session cookie (read-only):

```bash
DRY_RUN=true QBIT_URL=http://127.0.0.1:8080 AURRAL_DB=/path/to/aurral.db \
  python3 aurral_qbit_cleaner.py
```

### 2. Schedule with cron (every 10 minutes)

```cron
*/10 * * * * QBIT_URL=http://127.0.0.1:8080 AURRAL_DB=/path/to/aurral.db /usr/bin/python3 /path/to/aurral_qbit_cleaner.py >> /var/log/aurral-qbit-cleaner.log 2>&1
```

### Recommended qBittorrent Tip

Enable **"Do not count slow torrents in these limits"** (`dont_count_slow_torrents: true`) in qBittorrent's *BitTorrent -> Torrent Queueing* settings so stalled torrents don't block active slots even between cleaner runs.

## License

MIT

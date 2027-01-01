# Telegram Collector

[![PyPI](https://img.shields.io/pypi/v/telegram-collector?color=087e8b)](https://pypi.org/project/telegram-collector/)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-356e9e)](https://www.python.org/downloads/)
[![Telethon](https://img.shields.io/badge/Telethon-1.x-22577a)](https://docs.telethon.dev/en/stable/)
[![SQLite](https://img.shields.io/badge/state-SQLite-425466)](https://sqlite.org/)

[简体中文](README.md) · **English**　|　[PyPI](https://pypi.org/project/telegram-collector/) · [Releases](https://github.com/fengleicn/telegram_collector/releases) · [Issues](https://github.com/fengleicn/telegram_collector/issues)

**Check the destination and delivery count before you send.** Use `tgc` to copy photos, videos and captions you have permission to share between Telegram chats. Backfill a collection, follow new posts, or resume a run after an interruption.

![Offline example showing two sources, one destination and 12 planned deliveries](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/preview.png)

This example runs the CLI against offline fixtures. Studio and Field have seven messages each. Two media items appear in both chats, leaving 12 deliveries to Archive. **The preview sends zero messages.**

## First run

Use Python 3.11 or later. Install the package and create a configuration file in a private directory. `init` leaves an existing `tg.ini` untouched.

```sh
python -m pip install --upgrade telegram-collector
tgc --version
tgc init
```

If `tgc` is missing from your path, use `python -m telegram_collector --help`. The same substitution works for every command.

1. Open **API development tools** at [my.telegram.org](https://my.telegram.org/). Add your own `api_id` and `api_hash` to `tg.ini`.
2. Run `tgc dialogs`. Sign in with your phone number including the country code, your login code and your two-step verification password if enabled. You can leave the chat lists empty for this step.
3. Fill in `src_dialog_ids` and `dest_dialog_ids`. Keep minus signs and separate IDs with commas. **Every source feeds every destination.** The two lists must not overlap.
4. Run `tgc check`, then `tgc preview`. Verify names, IDs and delivery counts before starting a sync. Run only one command at a time per session.

| Goal | Command | What happens |
| --- | --- | --- |
| Set up | `tgc init` | Write a local template without overwriting an existing file. |
| Validate | `tgc check` | Check settings and routes offline. Credentials and chat permissions remain unverified. |
| Find IDs | `tgc dialogs` | Sign in and list chats visible to this account. |
| Estimate deliveries | `tgc preview` | Connect to Telegram and simulate a history run with temporary progress. One message sent to two destinations counts twice. |
| Backfill | `tgc history` | Stop at the latest message observed when the scan for each source begins. |
| Follow new posts | `tgc watch` | Start at each source's current position on first use. Resume from the saved watch position on restart. |

Press **Ctrl+C** to stop. Repeat the same command to resume. Run `history` again later to pick up posts that arrived between the end of a backfill and the first start of `watch`.

## Configuration

Replace the placeholder credentials and all chat IDs. Every command accepts `--config`, for example `tgc preview --config ~/private/tg.ini`.

```ini
[default]
api_id = 123456
api_hash = YOUR_32_CHARACTER_API_HASH
session_name = tg_session

src_dialog_ids = -1001234567890, -1001234567891
dest_dialog_ids = -1009876543210
poll_interval = 5

use_proxy = false
proxy_ip = 127.0.0.1
proxy_port = 7890
```

Relative session paths resolve from the configuration directory. For SOCKS5, enable `use_proxy` and set the host and port. `poll_interval` controls the delay in seconds after each watch round.

## How recovery works

| Mechanism | Behavior and limits |
| --- | --- |
| Batching | Process up to 100 messages at a time. History prioritizes larger media within each batch. Watch follows message order, reads at most one batch per source per round and waits five seconds by default. |
| Deduplication | SQLite tracks deliveries by account, destination, media type and Telegram media ID across sources and modes. Equal file sizes do not imply duplicates. Reuploads with new IDs may be copied again. |
| Checkpoints | Each confirmed delivery is recorded immediately. The cursor advances after the whole batch. A crash between Telegram accepting a message and local confirmation or persistence can still cause a duplicate. |
| Rate limits | Flood and slow-mode waits follow Telegram's instructions. Temporary network and server errors trigger retries after 2, 4 and 8 seconds. Progress survives a final failure. |

> **Upgrading from 0.2.x**　Version 0.3.0 replaces the old flags and `TelegramCollector` class with English subcommands. Older versions kept no delivery history, so earlier copies cannot be identified automatically. Start with `watch` for future posts only, or run `preview` before a backfill.

## Data and responsible use

- Only copy material you have permission to share. The client refuses sources known to restrict forwarding. It skips protected messages, expiring media, auto-delete messages, service messages and web previews. Access to a chat does not grant redistribution rights.
- Protect `tg.ini` and `tg_session.session`. They hold application credentials and a signed-in session. Restrict file permissions and keep them out of commits, screenshots and shared folders. A preview can sign in and update the session.
- `tg_session.tgc.sqlite3` stores account, chat and media identifiers plus checkpoints. Deleting it loses delivery history. Media files are not archived locally. Clearing local progress leaves copies in destination chats.
- This independent tool has no affiliation with or endorsement from Telegram. Follow the [Telegram API terms](https://core.telegram.org/api/terms), copyright and privacy requirements. Check that every destination is authorized to receive the content.

## Development and verification

![Actual English output of tgc --help](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/commands.png)

The tests use temporary databases and offline Telegram doubles. No live account is required. On Windows PowerShell, replace the activation command with `.\.venv\Scripts\Activate.ps1`.

```sh
git clone https://github.com/fengleicn/telegram_collector.git
cd telegram_collector
python -m venv .venv
source .venv/bin/activate
python -m pip install -e . build twine ruff
python -m unittest discover -s tests -v
ruff check .
ruff format --check .
python -m build
python -m twine check --strict dist/*
```

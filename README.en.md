# Telegram Collector

[简体中文](https://github.com/fengleicn/telegram_collector/blob/master/README.md) · English · [PyPI](https://pypi.org/project/telegram-collector/) · [Releases](https://github.com/fengleicn/telegram_collector/releases) · [Report an issue](https://github.com/fengleicn/telegram_collector/issues)

`tgc` copies photos, videos and captions between chats using your Telegram account. Filter past messages by date and media type, or watch for new posts. Media stays on Telegram. A local SQLite database tracks progress and the IDs of delivered media.

![A preview scans 14 messages across two chats, skips two duplicates and estimates 12 deliveries](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/preview.png)

All screenshots use simulated data offline. Here, two source chats contain 14 messages. After deduplication, 12 would go to the archive. `Would send` is an estimate. **A preview sends nothing.**

## Install and configure

Use Python 3.11 or later. Run these commands in a private directory. `init` creates `tg.ini` and leaves any existing file untouched.

```sh
python -m pip install --upgrade telegram-collector
tgc init
```

1. Get your `api_id` and `api_hash` from **API development tools** at [my.telegram.org](https://my.telegram.org/). Enter them in `tg.ini`. Leave both chat ID fields blank for now.
2. Run `tgc dialogs` to list chat IDs. The first sign-in asks for your phone number with country code, your login code and your two-step verification password if enabled.
3. Enter the source and destination IDs in `tg.ini`. Keep any minus signs and separate multiple IDs with commas.

![tgc dialogs lists the chat IDs for Studio, Field and Archive](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/chatids.png)

This example copies media from Studio and Field to Archive. Replace the credentials and chat IDs with your own.

```ini
[default]
api_id = 123456
api_hash = YOUR_32_CHARACTER_API_HASH
session_name = tg_session
src_dialog_ids = -1001234567890, -1001234567891
dest_dialog_ids = -1009876543210
poll_interval = 5
```

**Every source feeds every destination.** A chat cannot be both a source and a destination. Make sure you can post in every destination and have permission to share the content with everyone there.

## Preview and sync

```sh
tgc check
tgc preview --media photo --since 2026-07-01 --until 2026-07-31
```

`check` validates the configuration offline. `preview` connects to Telegram and uses a temporary copy of the database, leaving your saved progress intact. Check the source and destination names, IDs and estimated count. A preview cannot verify posting permissions.

**Running `history` sends messages.** When ready, use the same filters, then check saved progress offline with `status`.

```sh
tgc history --media photo --since 2026-07-01 --until 2026-07-31
tgc status
```

![Seven photos sent for July, followed by the delivery count and last scanned message ID for each source](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/progress.png)

| Task | Command or option |
| --- | --- |
| Copy all past photos and videos | Review `tgc preview`, then run `tgc history` |
| Watch for new videos | `tgc watch --media video`. Press Ctrl+C to stop. |
| Choose media types | `--media photo`, `--media video` or the default `--media all` |
| Limit the date range | Use either or both of `--since` and `--until` with `preview` or `history`. Both dates are inclusive in UTC. |
| Use another configuration | Add `--config PATH` to any command. Relative session paths resolve from the configuration directory. |
| Use SOCKS5 | Set `use_proxy = true` in `tg.ini` and fill in `proxy_ip` and `proxy_port`. |

## Resuming and deduplication

- The first time you run `watch` with a given filter, it starts after the latest message. It checks every five seconds by default. Run the same command again to catch up after a stop. Use `history` for earlier posts.
- Each filter has its own scan position. All filters share delivery records. For each account and destination, the tool checks the media type and Telegram media ID. Uploading the same file again can give it a new ID.
- The tool records each successful delivery immediately and advances the scan position after the whole batch completes. It waits out rate limits. After an interruption, rerun the same command. A retry can send a duplicate if the process stopped after Telegram accepted a message but before the tool recorded it.

## Privacy and permissions

Protect `tg.ini` (API credentials), `tg_session.session` (login authorization) and `tg_session.tgc.sqlite3` (account, chat and media IDs and progress). Even a preview can update the login session. Keep these files and unredacted output private. Avoid sharing one session between processes. Deleting the database erases deduplication records and leaves sent messages in place.

The tool rejects sources known to restrict forwarding. It skips protected messages, expiring media, auto-deleting messages, service messages and web previews. This independent project has no affiliation with or endorsement from Telegram. Follow the [Telegram API terms](https://core.telegram.org/api/terms) and respect privacy and copyright.

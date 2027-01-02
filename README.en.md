# Telegram Collector

[简体中文](https://github.com/fengleicn/telegram_collector/blob/master/README.md) · English · [PyPI](https://pypi.org/project/telegram-collector/) · [Releases](https://github.com/fengleicn/telegram_collector/releases) · [Report an issue](https://github.com/fengleicn/telegram_collector/issues)

A group trip leaves photos in two chats. You want one archive, including captions, without sending the same photo twice. **Telegram Collector** runs under your own Telegram account. Point it at the source chats, preview the result, then choose what to copy.

![An offline preview scans 14 messages and estimates 12 deliveries](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/preview.png)

Here the two sources contain 14 messages and two duplicates. **`Would send: 12` is an estimate. The preview sends nothing.** All screenshots use offline examples.

| Goal | Command | Effect |
| --- | --- | --- |
| Check settings or read progress | `tgc check` · `tgc status` | Local only |
| Look up chat IDs | `tgc dialogs` | Connects to Telegram |
| Count deliveries | `tgc preview` | Reads history using a temporary progress database |
| Copy past media | `tgc history` | Sends matching photos, videos and captions |
| Follow new posts | `tgc watch` | Sends new matches until you press Ctrl+C |

> **Check the audience first.** Every source goes to every destination. Only copy material you have permission to share with all recipients. Keep the configuration and login session private.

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

A chat cannot be both a source and a destination. Make sure you can post in every destination.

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

### What happens if you run it again?

The July filter picked out seven photos. Run `tgc preview` without filters on the same data. Nine entries are now duplicates, leaving five deliveries. After sending those five with `tgc history`, a fresh preview reports zero.

![Unfiltered preview after the seven July photos, with five remaining deliveries](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/remaining.png)

[July filter results](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/july.png) · [Final five deliveries and an empty preview](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/done.png) · [Command reference](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/commands.png)

## Privacy and permissions

Protect `tg.ini` (API credentials), `tg_session.session` (login authorization) and `tg_session.tgc.sqlite3` (account, chat and media IDs and progress). Even a preview can update the login session. Keep these files and unredacted output private. Avoid sharing one session between processes. Deleting the database erases deduplication records and leaves sent messages in place.

The tool rejects sources known to restrict forwarding and skips protected messages, expiring media, auto-deleting messages, service messages and web previews. These checks cannot establish copyright or consent. Media stays on Telegram. SQLite holds progress and delivery IDs.

## Credits and rights

Thanks to the [Telethon](https://docs.telethon.dev/) maintainers for a Python interface that makes Telegram’s asynchronous API approachable. This is an independent project. Telegram and Telethon do not operate or endorse it. Names and trademarks belong to their respective owners. This repository does not include a separate redistribution license. Please contact me about permission before redistributing the code.

Follow the [Telegram API terms](https://core.telegram.org/api/terms) and [terms of service](https://telegram.org/tos). Access to a chat gives you no automatic right to republish its contents. The tool grants no rights in messages or media. Respect forwarding restrictions, privacy and consent.

For concerns about this repository or the examples, email [673319230@qq.com](mailto:673319230@qq.com) with the relevant link and a brief explanation. I’ll investigate and remove or correct affected material where appropriate. Never send login codes, session files or private chat exports. I cannot access or delete messages copied by other users.

# Telegram Collector

[简体中文](https://github.com/fengleicn/telegram_collector/blob/master/README.md) · English　｜　[PyPI](https://pypi.org/project/telegram-collector/) · [Releases](https://github.com/fengleicn/telegram_collector/releases) · [Report a bug](https://github.com/fengleicn/telegram_collector/issues)

A photographer posts a shot in the studio chat. Someone forwards it to the field crew. I want both chats to feed the same archive, and I only want to see that shot once.

`tgc` copies photos, videos and their captions between Telegram chats using your own account. You can catch up on older posts or leave it running for new ones. The media stays on Telegram. A local SQLite database keeps track of what went where.

![Studio and Field contain 14 messages. Two share a media ID with another post, leaving 12 deliveries.](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/preview.png)

Here's a run with two test chats, Studio and Field. Seven posts each, two items in common. That leaves **12 messages** for Archive. The words to look for are `Would send`. So far, nothing has been posted. All the screenshots below come from the same CLI run with simulated accounts, chats and deliveries.

## Pick the right chats

Use Python 3.11 or later. Run these commands in a private folder. `init` creates `tg.ini` and leaves any existing file alone.

```sh
python -m pip install --upgrade telegram-collector
tgc --version
tgc init
```

> Filters and `status` require **0.4.0** or later. If `tgc --version` reports 0.3.0, you can try the new commands with `python -m pip install --upgrade git+https://github.com/fengleicn/telegram_collector.git@master`.

Get your own `api_id` and `api_hash` from **API development tools** at [my.telegram.org](https://my.telegram.org/). Put them in `tg.ini` and leave the chat IDs blank for now. Run `tgc dialogs`. On first sign-in, enter your phone number including the country code, your login code and your two-step verification password if you use one.

![tgc dialogs lists the IDs of Studio, Field and Archive](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/chatids.png)

Put the first two IDs in `src_dialog_ids` and the last one in `dest_dialog_ids`. Keep the minus signs. Replace the sample credentials and IDs below with yours.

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

**Every source feeds every destination.** Add a second empty archive to this example and each of the 12 messages goes to both archives, for 24 deliveries. A chat can only appear on one side.

Run `tgc check` to validate the file offline. Then run `tgc preview` and double-check the chat names, IDs and expected count. Preview signs in to Telegram and works on a disposable copy of the progress database. Your saved positions stay put. You still need permission to post in each destination.

## Start with July's photos

```sh
tgc preview --media photo --since 2026-07-01 --until 2026-07-31
```

![Of ten messages in July, two are videos and one photo repeats. Seven photos would be sent.](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/july.png)

Ten messages fall in July. Two are videos and one photo appears twice. That leaves **seven photos**. Both dates are inclusive and days start at midnight **UTC**. You can leave either end open. `--media` accepts `photo`, `video` or `all`. It defaults to both types.

Happy with that list? Replace `preview` with `history`, keeping the same filters. **This next command sends messages.**

```sh
tgc history --media photo --since 2026-07-01 --until 2026-07-31
tgc status
```

![Seven saved deliveries to Archive, with separate positions for the two source chats](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/progress.png)

You can run `status` in another terminal while the sync is running. It reads local SQLite data without signing in. `Saved deliveries` counts successful deliveries for that account and destination across all filters. `Last scanned ID` marks the end of the last completed batch for a source. The 106 in the screenshot is a message ID.

## What if I want the rest later?

Run `tgc preview` again with no filters. Of the original twelve, seven are already in Archive. That leaves **five**.

![A full preview now skips nine posts and finds five left to send](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/remaining.png)

```sh
tgc history
tgc preview
```

![After sending the last five, preview shows zero pending deliveries](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/done.png)

Each set of filters keeps its own reading position. They all share the same delivery records. This lets you go back for the videos without sending July's photos again.

## Keep up with new videos

```sh
tgc watch --media video
```

The first time you watch with a particular filter, you start at the newest message in each source. Stop with **Ctrl+C**. Run the same command to pick up posts that arrived while you were away. Use `tgc watch` to follow both media types. If you switch to a new filter or start watching some time after a history run, use `history` to fill the gap. Date options apply to `preview` and `history` only.

### Things worth knowing before a long run

- **Why did the same photo show up twice?** Matching uses the media type and Telegram media ID. Uploading a file again may give it a new ID. Matching file sizes alone never cause two files to be merged.
- **Only one archive received a post.** Fix the permissions and repeat the command. The tool records each successful delivery immediately and moves the reading position after the whole batch completes. A crash between Telegram accepting a post and the local write can still cause a duplicate.
- **Is it stuck?** History processes up to 100 messages at a time, larger files first within a batch. Watch takes one batch per source in message order and waits five seconds between rounds by default. The client respects Telegram's wait times and retries temporary network and server errors after 2, 4 and 8 seconds.
- **Multiple configurations?** Every command takes `--config`, for example `tgc preview --config ~/private/tg.ini`. Relative session paths start in the configuration directory. For SOCKS5, enable `use_proxy` and set the host and port. Use one sender per session.
- **Command missing?** Try `python -m telegram_collector --help`. If you're upgrading from 0.2.x, the old flags and `TelegramCollector` class are gone. That version kept no delivery records to import. Start with `watch` if you only want new posts.

![The full English command list from tgc --help](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/commands.png)

## Keep these files private

`tg.ini` holds app credentials and `tg_session.session` authorizes your account. Even a preview may update the session. `tg_session.tgc.sqlite3` records account, chat and media identifiers along with progress. Deleting it loses the duplicate history. The adjacent `.lock` file keeps two senders from running at once. Keep these files and unredacted logs out of shared folders and repositories. Deleting local state does not retract messages already sent.

Only copy material you have permission to share with everyone in the destination chats. The tool rejects known restricted sources and skips protected posts, expiring media, auto-deleting messages, service events and web previews. Access alone does not grant redistribution rights. This is an independent project with no Telegram affiliation or endorsement. Follow the [Telegram API terms](https://core.telegram.org/api/terms) and applicable privacy and copyright rules.

## Run the tests

The suite uses temporary databases and a simulated Telegram client. No real account is needed. In Windows PowerShell, activate the environment with `.\.venv\Scripts\Activate.ps1`.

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

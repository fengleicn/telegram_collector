"""Command-line interface for tgc."""

import argparse
import asyncio
import os
import sqlite3
import sys
from datetime import date
from getpass import getpass
from pathlib import Path

from telethon import TelegramClient, errors

from . import __version__
from .collector import ALL_MEDIA, Collector, Filters
from .config import ConfigError, Settings, create_config, load_config
from .state import open_progress, status_lines

COMMANDS = {
    "init": "Create a new configuration file.",
    "check": "Check your local settings without connecting to Telegram.",
    "status": "Show saved progress without connecting to Telegram.",
    "dialogs": "List available chats and their IDs.",
    "preview": "Preview a history sync without sending messages.",
    "history": "Copy past photos and videos, resuming where you left off.",
    "watch": "Copy new photos and videos as they arrive.",
}


def day(value):
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() == value:
            return parsed
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("Use a calendar date in YYYY-MM-DD format.")


def parse_args(argv):
    config = argparse.ArgumentParser(add_help=False)
    config.add_argument(
        "--config",
        metavar="PATH",
        type=Path,
        default=argparse.SUPPRESS,
        help="Use PATH for the configuration file (default: tg.ini).",
    )
    parser = argparse.ArgumentParser(
        prog="tgc",
        parents=[config],
        description="Copy photos and videos between Telegram chats.",
        epilog="Get started with 'tgc init', then run 'tgc dialogs' to find chat IDs.",
        allow_abbrev=False,
    )
    parser.add_argument("--version", action="version", version=f"tgc {__version__}")
    commands = parser.add_subparsers(title="commands", dest="command", metavar="COMMAND")
    for name, help_text in COMMANDS.items():
        command = commands.add_parser(
            name, parents=[config], help=help_text, description=help_text, allow_abbrev=False
        )
        command.set_defaults(media="all", since=None, until=None)
        if name in {"preview", "history", "watch"}:
            command.add_argument(
                "--media",
                choices=("all", "photo", "video"),
                default="all",
                help="Select photos, videos, or both (default: all).",
            )
        if name in {"preview", "history"}:
            for flag, bound in (("--since", "First"), ("--until", "Last")):
                command.add_argument(
                    flag,
                    type=day,
                    metavar="YYYY-MM-DD",
                    help=f"{bound} day to include (UTC).",
                )
    args = parser.parse_args(argv)
    if args.command and args.since and args.until and args.since > args.until:
        parser.error("--since cannot be later than --until.")
    if not args.command:
        parser.print_help()
    return args


def chat_name(chat) -> str:
    # Chat names are remote input. Keep terminal controls out of the route summary.
    return "".join(c for c in (chat.name or "") if c.isprintable()) or "(unnamed)"


def show_routes(settings: Settings, dialogs: dict) -> None:
    for chat_id in settings.sources + settings.destinations:
        if chat_id not in dialogs:
            raise ConfigError(f"Chat {chat_id} was not found. Check the ID with 'tgc dialogs'.")
    for source in settings.sources:
        if getattr(dialogs[source].entity, "noforwards", False):
            raise ConfigError(f"Chat {source} restricts forwarding. Remove it from src_dialog_ids.")

    for label, ids in (("Sources", settings.sources), ("Destinations", settings.destinations)):
        print(label + ": " + ", ".join(f"{chat_name(dialogs[i])} ({i})" for i in ids))


async def sync(settings: Settings, command: str, filters: Filters):
    client = TelegramClient(
        str(settings.session),
        settings.api_id,
        settings.api_hash,
        proxy=settings.proxy,
        flood_sleep_threshold=0,
        receive_updates=False,
    )
    try:
        await client.start(
            phone=lambda: input("Phone number (including country code): "),
            code_callback=lambda: getpass("Telegram login code: "),
            password=lambda: getpass("Two-step verification password: "),
        )
        dialogs = await client.get_dialogs()
        if command == "dialogs":
            print("Chat ID             Name")
            for chat in dialogs:
                print(f"{chat.id:<19} {chat_name(chat)}")
            return

        show_routes(settings, {d.id: d for d in dialogs})
        if filters != ALL_MEDIA:
            mode = "watch" if command == "watch" else "history"
            print(
                "Selection: "
                + filters.scope(mode)
                + (" (UTC)" if filters.since or filters.until else "")
            )
        preview = command == "preview"
        if preview:
            print("Preview only. No messages will be sent.")
        if command == "watch":
            print("Watching for new media. Press Ctrl+C to stop.", flush=True)
        account = (await client.get_me()).id
        with open_progress(settings.database, account, preview=preview) as progress:
            collector = Collector(client, settings, progress, filters)
            stats = await collector.run(watch=command == "watch")
        if preview:
            print(f"Preview complete. Messages to send: {stats.delivered}.")
        else:
            print(f"History sync complete. Messages sent: {stats.delivered}.")
    finally:
        await client.disconnect()


def main(argv=None):
    args = parse_args(argv)
    if not args.command:
        return 0
    path = getattr(args, "config", Path("tg.ini")).expanduser()
    try:
        if args.command == "init":
            create_config(path)
            print(f"Created {path}. Add your API credentials, then run 'tgc dialogs'.")
            return 0
        settings = load_config(path, dialogs_only=args.command == "dialogs")
        if args.command == "status":
            for line in status_lines(settings):
                print(line)
            return 0
        if args.command == "check":
            print(
                f"Configuration is valid. Sources: {len(settings.sources)}. "
                f"Destinations: {len(settings.destinations)}."
            )
            return 0
        # Telethon creates a session file containing the account's authorization key.
        previous_mask = os.umask(0o077)
        try:
            filters = Filters(args.media, args.since, args.until)
            asyncio.run(sync(settings, args.command, filters))
        finally:
            os.umask(previous_mask)
        return 0
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nStopped. Run the same command to resume.", file=sys.stderr)
        return 130
    except (errors.FloodWaitError, errors.SlowModeWaitError) as exc:
        print(f"Telegram rate limit reached. Try again in {exc.seconds} seconds.", file=sys.stderr)
    except errors.ApiIdInvalidError:
        print("Telegram rejected your API credentials. Check api_id and api_hash.", file=sys.stderr)
    except errors.ChatWriteForbiddenError:
        print("You need permission to post in each destination chat.", file=sys.stderr)
    except PermissionError:
        print("Access denied. Check the permissions on your local files.", file=sys.stderr)
    except sqlite3.Error:
        print(
            "Cannot access the local database. Check permissions and close other tgc runs.",
            file=sys.stderr,
        )
    except (errors.RPCError, OSError, ValueError, RuntimeError, EOFError) as exc:
        # Raw Telegram errors can contain message text, login details or proxy addresses.
        print(
            f"Command failed ({type(exc).__name__}). Check your connection and chat permissions.",
            file=sys.stderr,
        )
    return 1


if __name__ == "__main__":
    sys.exit(main())

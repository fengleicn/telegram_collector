"""Read and validate local settings before opening a Telegram session."""

import os
import re
from configparser import ConfigParser
from configparser import Error as IniError
from dataclasses import dataclass, field
from pathlib import Path


class ConfigError(ValueError):
    pass


EXAMPLE = """[default]
; Create your own application at https://my.telegram.org.
api_id =
api_hash =
session_name = tg_session

; Run "tgc dialogs" first. Separate signed chat IDs with commas.
src_dialog_ids =
dest_dialog_ids =

; Seconds between checks in watch mode.
poll_interval = 5

; Optional SOCKS5 proxy
use_proxy = false
proxy_ip = 127.0.0.1
proxy_port = 7890
"""


def create_config(path: Path) -> None:
    # Exclusive creation also protects against two simultaneous init commands.
    try:
        with open(
            path, "x", encoding="utf-8", opener=lambda name, flags: os.open(name, flags, 0o600)
        ) as out:
            out.write(EXAMPLE)
    except FileExistsError:
        raise ConfigError(
            f"{path} already exists. Choose a different path with --config."
        ) from None


@dataclass(frozen=True)
class Settings:
    api_id: int
    api_hash: str = field(repr=False)
    session: Path
    sources: tuple[int, ...]
    destinations: tuple[int, ...]
    poll_interval: int
    proxy: tuple[str, str, int] | None

    @property
    def database(self) -> Path:
        return Path(f"{self.session}.tgc.sqlite3")


def _ids(raw: str, key: str) -> tuple[int, ...]:
    try:
        ids = tuple(dict.fromkeys(int(item.strip()) for item in raw.split(",")))
        if all(0 < abs(chat_id) < 2**63 for chat_id in ids):
            return ids
    except ValueError:
        pass
    raise ConfigError(
        f"Set {key} to comma-separated, nonzero chat IDs. Run 'tgc dialogs' to list them."
    )


def load_config(path: Path, *, dialogs_only: bool = False) -> Settings:
    parser = ConfigParser(interpolation=None)
    try:
        with path.open(encoding="utf-8-sig") as stream:
            parser.read_file(stream)
    except FileNotFoundError:
        raise ConfigError(
            f"Could not find {path}. Run 'tgc init' to create a configuration file."
        ) from None
    except (IniError, UnicodeError):
        raise ConfigError(
            f"Invalid configuration in {path}. Check the INI syntax and UTF-8 encoding."
        ) from None
    if not parser.has_section("default"):
        raise ConfigError(f"Add a [default] section to {path}.")
    section = parser["default"]

    def number(key, default, upper):
        try:
            value = int(section.get(key, default))
            if 1 <= value <= upper:
                return value
        except ValueError:
            pass
        raise ConfigError(f"Set {key} to an integer between 1 and {upper}.")

    api_id = number("api_id", 0, 2**31 - 1)
    api_hash = section.get("api_hash", "")
    if not re.fullmatch(r"[0-9a-fA-F]{32}", api_hash):
        raise ConfigError("Set api_hash to the 32-character hash from my.telegram.org.")
    session = section.get("session_name", "tg_session")
    if not session or session.endswith(("/", "\\")):
        raise ConfigError("Set session_name to a file name.")
    proxy = None
    try:
        use_proxy = section.getboolean("use_proxy", False)
    except ValueError:
        raise ConfigError("Set use_proxy to true or false.") from None
    if use_proxy:
        host = section.get("proxy_ip", "127.0.0.1")
        if not host:
            raise ConfigError("Set proxy_ip to the host name or IP address of your SOCKS5 proxy.")
        proxy = ("socks5", host, number("proxy_port", 7890, 65535))

    sources = destinations = ()
    if not dialogs_only:
        sources = _ids(section.get("src_dialog_ids", ""), "src_dialog_ids")
        destinations = _ids(section.get("dest_dialog_ids", ""), "dest_dialog_ids")
        if set(sources) & set(destinations):
            raise ConfigError("A chat cannot be both a source and a destination.")
    return Settings(
        api_id,
        api_hash,
        path.parent / session,
        sources,
        destinations,
        number("poll_interval", 5, 86400),
        proxy,
    )

"""Stream Telegram media in bounded batches and resume at committed checkpoints."""

import asyncio
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from telethon import errors

from .config import Settings
from .state import Progress

BATCH_SIZE = 100


def media_info(message, source):
    """Return a stable media key and an approximate size for ordering only."""
    attachment = getattr(message, "media", None)
    if (
        getattr(message, "noforwards", False)
        or getattr(message, "ttl_period", None)
        or getattr(attachment, "ttl_seconds", None)
        or getattr(attachment, "webpage", None)
        or getattr(message, "action", None)
    ):
        return None
    if message.video:
        kind, media = "video", message.video
        size = getattr(media, "size", 0)
    elif message.photo:
        kind, media = "photo", message.photo
        size = max(
            (
                getattr(s, "size", None) or max(getattr(s, "sizes", ()), default=0)
                for s in getattr(media, "sizes", ())
            ),
            default=0,
        )
    else:
        return None
    media_id = getattr(media, "id", None)
    key = f"{kind}:{media_id}" if media_id else f"message:{source}:{message.id}"
    return key, size


@dataclass(frozen=True)
class Filters:
    media: str = "all"
    since: date | None = None
    until: date | None = None

    def scope(self, mode: str) -> str:
        # Never let a narrow run advance a broader run. Keep 0.3 cursors intact.
        if self.since or self.until:
            return f"{mode} {self.media} {self.since or '*'}..{self.until or '*'}"
        return mode if self.media == "all" else f"{mode} {self.media}"

    def matches(self, message) -> bool:
        if self.media != "all" and not getattr(message, self.media):
            return False
        if not (self.since or self.until):
            return True
        stamp = getattr(message, "date", None)
        if not stamp:
            return False
        day = stamp.astimezone(UTC).date()
        return (self.since or date.min) <= day <= (self.until or date.max)


ALL_MEDIA = Filters()


@dataclass
class Stats:
    scanned: int = 0
    delivered: int = 0
    duplicates: int = 0
    filtered: int = 0


class Collector:
    def __init__(
        self, client, settings: Settings, progress: Progress, filters: Filters = ALL_MEDIA
    ):
        self.filters = filters
        self.client = client
        self.settings = settings
        self.progress = progress
        self.stats = Stats()

    async def _deliver(self, source, mode, messages, positions):
        media = []
        for message in messages:
            info = media_info(message, source)
            if not info:
                continue
            if not self.filters.matches(message):
                self.stats.filtered += 1
                continue
            key, size = info
            media.append((message, key, size))
        if mode == "history":
            media.sort(key=lambda item: item[2], reverse=True)

        for message, key, _ in media:
            for dest in self.settings.destinations:
                if message.id <= positions.get(dest, 0):
                    continue
                if self.progress.delivered(dest, key):
                    self.stats.duplicates += 1
                    continue
                if not self.progress.preview:
                    await self.client.send_message(entity=dest, message=message)
                # A later destination may fail. Save each confirmed delivery
                # immediately, but only move the cursor after the whole batch.
                self.progress.record(dest, key)
                self.stats.delivered += 1
                if not self.progress.preview:
                    await asyncio.sleep(1)

        self.progress.advance(
            self.filters.scope(mode), source, self.settings.destinations, messages[-1].id
        )
        self.stats.scanned += len(messages)
        label = "Would send" if self.progress.preview else "Sent"
        filtered = f" | Filtered out: {self.stats.filtered}" if self.filters != ALL_MEDIA else ""
        print(
            f"Scanned: {self.stats.scanned} | {label}: {self.stats.delivered} | "
            f"Duplicates skipped: {self.stats.duplicates}{filtered}",
            flush=True,
        )

    async def _latest(self, source, before=None):
        # Telegram's offset_date is exclusive. Resolve day boundaries to message
        # IDs once, so a short date range need not page through years of history.
        options = {"offset_date": datetime.combine(before, time.min, UTC)} if before else {}
        messages = await self.client.get_messages(source, limit=1, **options)
        return messages[0].id if messages else 0

    async def _scan(self, source, mode, positions):
        lower = min(positions.get(d, 0) for d in self.settings.destinations)
        if mode == "history":
            # A fixed upper bound lets history finish even in a busy chat.
            # Do not pass dates outside Telegram’s lifetime to its timestamp API.
            today = datetime.now(UTC).date()
            since, until = self.filters.since, self.filters.until
            if (since and since > today) or (until and until.year < 2013):
                return
            end = until + timedelta(days=1) if until and until < today else None
            latest = await self._latest(source, before=end)
            if latest > lower and since and since.year >= 2013:
                lower = max(lower, await self._latest(source, before=since))
            if latest <= lower:
                return
            options = {"max_id": latest + 1, "limit": None}
        else:
            # One page per chat per round keeps a busy source from starving others.
            options = {"limit": BATCH_SIZE}

        batch = []
        async for message in self.client.iter_messages(
            source, min_id=lower, reverse=True, **options
        ):
            batch.append(message)
            if len(batch) == BATCH_SIZE:
                await self._deliver(source, mode, batch, positions)
                batch = []
        if batch:
            await self._deliver(source, mode, batch, positions)

    async def _round(self, mode):
        scope = self.filters.scope(mode)
        if mode == "history":
            for source in self.settings.sources:
                await self._scan(source, mode, self.progress.positions(scope, source))
            return

        # Establish all new watch routes before spending time on the first backlog.
        routes = {}
        for source in self.settings.sources:
            positions = self.progress.positions(scope, source)
            missing = [d for d in self.settings.destinations if d not in positions]
            if missing:
                latest = await self._latest(source)
                self.progress.advance(scope, source, missing, latest)
                positions.update(dict.fromkeys(missing, latest))
            routes[source] = positions
        for source, positions in routes.items():
            await self._scan(source, mode, positions)

    async def run(self, *, watch=False):
        failures = 0
        while True:
            try:
                await self._round("watch" if watch else "history")
            except (errors.FloodWaitError, errors.SlowModeWaitError) as exc:
                wait = max(1, exc.seconds)
                print(f"Telegram requested a pause. Retrying in {wait} seconds.", flush=True)
                await asyncio.sleep(wait)
                continue
            except (OSError, errors.ServerError):
                if failures >= 3:
                    raise
                wait = 2 ** (failures + 1)
                failures += 1
                print(f"Connection interrupted. Retrying in {wait} seconds.", flush=True)
                await asyncio.sleep(wait)
                continue
            if not watch:
                return self.stats
            failures = 0
            await asyncio.sleep(self.settings.poll_interval)

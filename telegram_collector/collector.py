"""Stream Telegram media in bounded batches and resume at committed checkpoints."""

import asyncio
from dataclasses import dataclass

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


@dataclass
class Stats:
    scanned: int = 0
    delivered: int = 0
    duplicates: int = 0


class Collector:
    def __init__(self, client, settings: Settings, progress: Progress):
        self.client = client
        self.settings = settings
        self.progress = progress
        self.preview = progress.preview
        self.stats = Stats()

    async def _deliver(self, source, mode, messages, positions):
        media = []
        for message in messages:
            info = media_info(message, source)
            if info:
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
                if not self.preview:
                    await self.client.send_message(entity=dest, message=message)
                # A later destination may fail. Save each confirmed delivery
                # immediately, but only move the cursor after the whole batch.
                self.progress.record(dest, key)
                self.stats.delivered += 1
                if not self.preview:
                    await asyncio.sleep(1)

        self.progress.advance(mode, source, self.settings.destinations, messages[-1].id)
        self.stats.scanned += len(messages)
        label = "Would send" if self.preview else "Sent"
        print(
            f"Scanned: {self.stats.scanned} | {label}: {self.stats.delivered} | "
            f"Duplicates skipped: {self.stats.duplicates}",
            flush=True,
        )

    async def _latest(self, source):
        messages = await self.client.get_messages(source, limit=1)
        return messages[0].id if messages else 0

    async def _scan(self, source, mode):
        positions = self.progress.positions(mode, source)
        lower = min(positions.get(d, 0) for d in self.settings.destinations)
        if mode == "history":
            # A fixed upper bound lets history finish even in a busy chat.
            latest = await self._latest(source)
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
        if mode == "watch":
            # Establish all new routes before spending time on the first backlog.
            for source in self.settings.sources:
                positions = self.progress.positions(mode, source)
                missing = [d for d in self.settings.destinations if d not in positions]
                if missing:
                    self.progress.advance(mode, source, missing, await self._latest(source))
        for source in self.settings.sources:
            await self._scan(source, mode)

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

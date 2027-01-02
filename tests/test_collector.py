import asyncio
import io
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, patch

from telethon import errors

from telegram_collector.collector import ALL_MEDIA, Collector, Filters, media_info
from telegram_collector.config import Settings
from telegram_collector.state import open_progress, status_lines


def message(index, *, video=None, photo=None, size=1, **kwargs):
    return Obj(
        id=index,
        text="private caption",
        photo=Obj(id=photo, sizes=[]) if photo else None,
        video=Obj(id=video, size=size) if video else None,
        **kwargs,
    )


class FakeClient:
    def __init__(self):
        self.chats = {-10: []}
        self.calls = []
        self.send_message = AsyncMock()

    async def get_messages(self, source, limit, offset_date=None):
        items = self.chats[source]
        if offset_date:
            items = [m for m in items if getattr(m, "date", None) and m.date < offset_date]
        return items[-limit:][::-1]

    async def iter_messages(self, source, *, min_id, reverse, limit, max_id=None):
        self.calls.append((source, min_id, max_id, limit, reverse))
        items = (
            m for m in self.chats[source] if m.id > min_id and (max_id is None or m.id < max_id)
        )
        for i, item in enumerate(items):
            if limit is not None and i == limit:
                break
            yield item

    @property
    def transfers(self):
        return [
            (c.kwargs["entity"], c.kwargs["message"].id) for c in self.send_message.await_args_list
        ]


class SyncTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.cfg = Settings(123, "a" * 32, Path(tmp) / "test", (-10,), (-20,), 5, None)
        self.client = FakeClient()
        self.sleep = self.enterContext(
            patch("telegram_collector.collector.asyncio.sleep", new_callable=AsyncMock)
        )
        self.stdout = self.enterContext(redirect_stdout(io.StringIO()))

    async def run_history(self, *, account=1, preview=False, filters=ALL_MEDIA):
        with open_progress(self.cfg.database, account, preview=preview) as store:
            return await Collector(self.client, self.cfg, store, filters).run()

    async def test_history_streams_once_and_resumes_instead_of_reloading(self):
        self.client.chats[-10] = [message(i) for i in range(1, 2501)]
        self.client.chats[-10].append(message(2501, photo=27))
        stats = await self.run_history()
        self.assertEqual(stats.scanned, 2501)
        self.assertEqual(self.client.calls, [(-10, 0, 2502, None, True)])
        self.assertEqual((await self.run_history()).scanned, 0)
        self.client.chats[-10].append(message(2600, video=35))
        await self.run_history()
        self.assertEqual(self.client.calls[-1][1], 2501)
        self.assertEqual(self.client.transfers, [(-20, 2501), (-20, 2600)])
        self.assertNotIn("private caption", self.stdout.getvalue())

    async def test_first_batch_is_sent_before_reading_the_next_one(self):
        async def stream(*args, **kwargs):
            for i in range(1, 101):
                yield message(i, video=i if i == 100 else None)
            self.assertEqual(self.client.send_message.await_count, 1)
            yield message(101, video=101)

        self.client.chats[-10] = [message(101)]
        self.client.iter_messages = stream
        self.assertEqual((await self.run_history()).delivered, 2)

    async def test_same_size_distinct_media_and_cross_source_duplicates(self):
        self.cfg = replace(self.cfg, sources=(-10, -11))
        self.client.chats[-10] = [message(1, video=7), message(2, video=8), message(3, photo=7)]
        self.client.chats[-11] = [message(8, video=7)]
        stats = await self.run_history()
        self.assertEqual((stats.delivered, stats.duplicates), (3, 1))
        self.assertEqual(self.client.transfers, [(-20, 1), (-20, 2), (-20, 3)])

    async def test_protected_temporary_and_non_media_messages_are_skipped(self):
        self.client.chats[-10] = [
            message(1),
            message(2, video=2, noforwards=True),
            message(3, photo=2, media=Obj(ttl_seconds=10)),
            message(4, photo=3, media=Obj(webpage=True)),
            message(5, photo=3, action=True),
            message(6, video=6, ttl_period=60),
        ]
        self.assertEqual((await self.run_history()).delivered, 0)
        self.assertEqual((await self.run_history()).scanned, 0)
        self.client.send_message.assert_not_awaited()

    async def test_photo_sizes_and_history_order(self):
        photo = message(2, photo=3)
        photo.photo.sizes = [Obj(sizes=[32, 512]), Obj(size=12)]
        self.assertEqual(media_info(photo, -10), ("photo:3", 512))
        self.client.chats[-10] = [message(1, video=1, size=12), photo, message(3, photo=4)]
        await self.run_history()
        self.assertEqual(self.client.transfers, [(-20, 2), (-20, 1), (-20, 3)])

    async def test_preview_has_no_side_effects_and_accounts_for_saved_progress(self):
        self.client.chats[-10] = [message(1, video=1), message(2, video=1)]
        first = await self.run_history(preview=True)
        self.assertEqual((first.delivered, first.duplicates), (1, 1))
        self.assertFalse(self.cfg.database.exists())
        self.client.send_message.assert_not_awaited()
        await self.run_history()
        before = self.cfg.database.read_bytes()
        self.client.chats[-10] += [message(3, video=1), message(4, video=2)]
        second = await self.run_history(preview=True)
        self.assertEqual((second.delivered, second.duplicates), (1, 1))
        self.assertEqual(self.cfg.database.read_bytes(), before)
        self.assertEqual(self.client.transfers, [(-20, 1)])
        self.assertEqual((await self.run_history()).delivered, 1)

    async def test_failed_destination_does_not_lose_media_or_repeat_successes(self):
        self.cfg = replace(self.cfg, destinations=(-20, -21))
        self.client.chats[-10] = [message(1, video=42)]
        self.client.send_message.side_effect = [None, RuntimeError("interrupted")]
        with self.assertRaises(RuntimeError):
            await self.run_history()
        with open_progress(self.cfg.database, 1) as store:
            self.assertEqual(store.positions("history", -10), {})
        self.client.send_message.side_effect = None
        await self.run_history()
        self.assertEqual(self.client.transfers, [(-20, 1), (-21, 1), (-21, 1)])

    async def test_new_destination_and_different_account_have_independent_progress(self):
        self.client.chats[-10] = [message(1, photo=22)]
        await self.run_history()
        self.cfg = replace(self.cfg, destinations=(-20, -21))
        await self.run_history()
        await self.run_history(account=2)
        self.assertEqual(self.client.transfers, [(-20, 1), (-21, 1), (-20, 1), (-21, 1)])

    async def test_idle_watch_waits_even_for_an_empty_chat(self):
        self.sleep.side_effect = asyncio.CancelledError
        with open_progress(self.cfg.database, 1) as store:
            with self.assertRaises(asyncio.CancelledError):
                await Collector(self.client, self.cfg, store).run(watch=True)
            self.assertEqual(store.positions("watch", -10), {-20: 0})
            self.assertIn("Saved deliveries: 0", "\n".join(status_lines(self.cfg)))
        self.sleep.assert_awaited_once_with(5)

    async def test_watch_resumes_in_order_and_shares_receipts_with_history(self):
        self.client.chats[-10] = [message(1, video=1)]
        with open_progress(self.cfg.database, 1) as store:
            await Collector(self.client, self.cfg, store)._round("watch")
        self.client.send_message.assert_not_awaited()
        self.client.chats[-10] += [message(3, video=3), message(5, video=4, size=20)]
        with open_progress(self.cfg.database, 1) as store:
            await Collector(self.client, self.cfg, store)._round("watch")
        await self.run_history()
        self.assertEqual(self.client.transfers, [(-20, 3), (-20, 5), (-20, 1)])

    async def test_server_wait_is_honored_and_transient_failures_back_off(self):
        self.client.chats[-10] = [message(1, video=1)]
        self.client.send_message.side_effect = [
            errors.FloodWaitError(None, capture=17),
            TimeoutError(),
            None,
        ]
        await self.run_history()
        self.assertEqual([a.args[0] for a in self.sleep.await_args_list], [17, 2, 1])

    async def test_persistent_network_error_stops_after_three_retries(self):
        self.client.chats[-10] = [message(1, photo=1)]
        self.client.send_message.side_effect = ConnectionError()
        with self.assertRaises(ConnectionError):
            await self.run_history()
        self.assertEqual([a.args[0] for a in self.sleep.await_args_list], [2, 4, 8])

    async def test_active_session_prevents_another_sender_from_racing(self):
        with open_progress(self.cfg.database, 1) as store:
            store.record(-20, "photo:5")
            self.assertIn("Saved deliveries: 1", "\n".join(status_lines(self.cfg)))
            with (
                self.assertRaisesRegex(sqlite3.OperationalError, "locked"),
                open_progress(self.cfg.database, 2),
            ):
                self.fail("a second sender acquired the writer lock")
        with open_progress(self.cfg.database, 1) as store:
            self.assertTrue(store.delivered(-20, "photo:5"))

    async def test_adding_a_watch_destination_preserves_the_existing_backlog(self):
        self.cfg = replace(self.cfg, destinations=(-20, -21))
        self.client.chats[-10] = [message(1, photo=101), message(2, photo=102)]
        with open_progress(self.cfg.database, 1) as store:
            store.advance("watch", -10, [-20], 1)
            collector = Collector(self.client, self.cfg, store)
            with patch.object(store, "positions", wraps=store.positions) as read:
                await collector._round("watch")
                read.assert_called_once_with("watch", -10)
            self.assertEqual(self.client.transfers, [(-20, 2)])
            self.assertEqual(store.positions("watch", -10), {-20: 2, -21: 2})
            self.client.chats[-10].append(message(3, photo=103))
            await collector._round("watch")
            self.assertEqual(self.client.transfers, [(-20, 2), (-20, 3), (-21, 3)])

    async def test_busy_watch_leaves_time_for_other_chats_and_resumes(self):
        self.cfg = replace(self.cfg, sources=(-10, -11))
        self.client.chats[-11] = []
        with open_progress(self.cfg.database, 1) as store:
            collector = Collector(self.client, self.cfg, store)
            await collector._round("watch")
            self.client.chats[-10] = [message(i) for i in range(1, 101)] + [message(101, video=7)]
            self.client.chats[-11] = [message(2, photo=4)]
            await collector._round("watch")
            self.assertEqual(self.client.transfers, [(-20, 2)])
            self.assertEqual(store.positions("watch", -10), {-20: 100})
            await collector._round("watch")
            self.assertEqual(self.client.transfers, [(-20, 2), (-20, 101)])

    async def test_filtered_history_and_preview_share_receipts_but_not_positions(self):
        self.client.chats[-10] = [message(1, video=1), message(2, photo=2), message(3, photo=2)]
        photos = Filters(media="photo")
        stats = await self.run_history(filters=photos, preview=True)
        self.assertEqual((stats.delivered, stats.duplicates, stats.filtered), (1, 1, 1))
        self.assertFalse(self.cfg.database.exists())
        self.assertEqual((await self.run_history(filters=photos)).delivered, 1)
        self.assertEqual((await self.run_history(filters=photos)).scanned, 0)
        self.assertEqual((await self.run_history()).delivered, 1)
        self.assertEqual((await self.run_history(filters=Filters(media="video"))).duplicates, 1)
        self.assertEqual(self.client.transfers, [(-20, 2), (-20, 1)])

    async def test_inclusive_utc_range_then_wider_history(self):
        start = datetime(2024, 7, 1, tzinfo=UTC)
        finish = datetime(2024, 8, 1, tzinfo=UTC)
        local = timezone(timedelta(hours=8))
        times = [start - timedelta(seconds=1), start, finish - timedelta(seconds=1), finish]
        self.client.chats[-10] = [
            message(i, photo=i, date=t.astimezone(local)) for i, t in enumerate(times, 1)
        ] + [message(5, photo=5)]
        july = Filters("photo", start.date(), date(2024, 7, 31))
        await self.run_history(filters=july)
        self.assertEqual(self.client.calls, [(-10, 1, 4, None, True)])
        self.assertEqual(self.client.transfers, [(-20, 2), (-20, 3)])
        self.assertEqual((await self.run_history(filters=july)).scanned, 0)
        await self.run_history(filters=Filters(since=start.date()))
        await self.run_history(filters=Filters(until=start.date()))
        self.assertEqual(self.client.transfers[-2:], [(-20, 4), (-20, 1)])
        self.assertEqual((await self.run_history()).delivered, 1)

    async def test_watch_filters_do_not_skip_each_others_backlogs(self):
        with open_progress(self.cfg.database, 1) as store:
            photos = Collector(self.client, self.cfg, store, Filters(media="photo"))
            videos = Collector(self.client, self.cfg, store, Filters(media="video"))
            await photos._round("watch")
            await videos._round("watch")
            self.client.chats[-10] = [message(1, video=1), message(2, photo=2)]
            await photos._round("watch")
            self.assertEqual(store.positions("watch video", -10), {-20: 0})
            await videos._round("watch")
        self.assertEqual(self.client.transfers, [(-20, 2), (-20, 1)])
        self.assertEqual((await self.run_history()).delivered, 0)

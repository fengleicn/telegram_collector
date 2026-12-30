"""Exercise Telethon's real pagination and media handling with an offline transport."""

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import AsyncMock, patch

from telethon import TelegramClient, functions, types
from telethon.sessions import MemorySession

from telegram_collector.collector import Collector
from telegram_collector.config import Settings
from telegram_collector.state import open_progress


class OfflineClient(TelegramClient):
    def __init__(self, messages):
        super().__init__(MemorySession(), 123, "a" * 32)
        self.messages = messages
        self.send_file = AsyncMock()

    async def get_input_entity(self, peer):
        return types.InputPeerChat(-peer)

    async def __call__(self, request):
        if not isinstance(request, functions.messages.GetHistoryRequest):
            raise TypeError(type(request).__name__)
        if request.offset_id:
            page = [m for m in self.messages if m.id >= request.offset_id][: request.limit]
        else:
            page = self.messages[-request.limit :]
        return types.messages.MessagesSlice(
            count=len(self.messages), messages=page[::-1], topics=[], chats=[], users=[]
        )


class TelethonTests(unittest.IsolatedAsyncioTestCase):
    async def test_photos_and_videos_across_page_boundaries(self):
        messages = [
            types.Message(i, types.PeerChat(10), message=f"Caption {i}") for i in range(1, 102)
        ]
        messages[99].media = types.MessageMediaPhoto(
            photo=types.Photo(
                28, 1, b"", None, [types.PhotoSizeProgressive("x", 50, 50, [40, 90])], 1
            )
        )
        messages[100].media = types.MessageMediaDocument(
            document=types.Document(
                29, 1, b"", None, "video/mp4", 100, 1, [types.DocumentAttributeVideo(1, 50, 50)]
            )
        )
        client = OfflineClient(messages)
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        cfg = Settings(123, "a" * 32, root / "test", (-10,), (-20,), 5, None)
        with (
            redirect_stdout(io.StringIO()),
            patch("asyncio.sleep", new_callable=AsyncMock),
            open_progress(cfg.database, 1) as store,
        ):
            stats = await Collector(client, cfg, store).run()
            self.assertEqual(store.positions("history", -10), {-20: 101})
        self.assertEqual((stats.scanned, stats.delivered), (101, 2))
        calls = client.send_file.await_args_list
        self.assertEqual([c.kwargs["caption"] for c in calls], ["Caption 100", "Caption 101"])
        self.assertEqual([c.args[0].chat_id for c in calls], [20, 20])
        self.assertFalse(client.is_connected())

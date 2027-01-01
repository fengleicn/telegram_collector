import asyncio
import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, patch

from python_socks.async_.asyncio import Proxy
from telethon.network.connection.connection import Connection

from telegram_collector.__main__ import main
from telegram_collector.config import ConfigError, load_config
from telegram_collector.state import open_progress


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.root / "config.ini"
        self.create_client = self.enterContext(patch("telegram_collector.__main__.TelegramClient"))
        self.client = self.create_client.return_value
        self.client.start = AsyncMock()
        self.client.disconnect = AsyncMock()
        self.client.get_me = AsyncMock(return_value=Obj(id=88))
        self.client.get_dialogs = AsyncMock(
            return_value=[
                Obj(id=-1, name="Source", entity=Obj()),
                Obj(id=-2, name="Target", entity=Obj()),
            ]
        )
        self.client.get_messages = AsyncMock(return_value=[])
        self.client.send_message = AsyncMock()

    def config(self, extra="", *, route=True):
        self.path.write_text(
            "[default]\napi_id=501\napi_hash="
            + "b" * 32
            + "\n"
            + ("src_dialog_ids=-1, -1\ndest_dialog_ids=-2\n" if route else "")
            + extra,
            encoding="utf-8-sig",
        )

    def cli(self, *args):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            try:
                code = main(list(args))
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue()

    def test_help_is_english_and_does_not_start_a_client(self):
        for args in [(), ("--help",), ("watch", "--help"), ("--version",)]:
            code, text = self.cli(*args)
            self.assertEqual(code, 0)
            self.assertTrue(text.isascii())
        for name in ["init", "check", "dialogs", "history", "preview", "watch"]:
            self.assertIn(name, self.cli()[1])
        for flag in ("-a", "-b", "-p", "-t", "unknown"):
            self.assertEqual(self.cli(flag)[0], 2)
        self.create_client.assert_not_called()

    def test_init_both_config_positions_and_overwrite_protection(self):
        self.assertEqual(self.cli("--config", self.path.as_posix(), "init")[0], 0)
        self.assertIn("api_id =", self.path.read_text())
        if os.name == "posix":
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.config()
        saved = self.path.read_bytes()
        code, text = self.cli("init", "--config", str(self.path))
        self.assertEqual(code, 2)
        self.assertIn("already exists", text)
        self.assertEqual(saved, self.path.read_bytes())
        code, text = self.cli("check", "--config", str(self.path))
        self.assertEqual(code, 0)
        self.assertIn("Sources: 1", text)
        self.create_client.assert_not_called()

    def test_invalid_settings_are_actionable_and_do_not_echo_secrets(self):
        for part, hint in [
            ("poll_interval=0", "poll_interval"),
            ("use_proxy=maybe", "use_proxy"),
            ("use_proxy=true\nproxy_port=65536", "proxy_port"),
            ("session_name=", "session_name"),
        ]:
            self.config(part)
            code, text = self.cli("history", "--config", str(self.path))
            self.assertEqual(code, 2)
            self.assertIn(hint, text)
            self.assertNotIn("b" * 32, text)
        self.path.write_text("api_hash=private-value")
        code, text = self.cli("check", "--config", str(self.path))
        self.assertEqual(code, 2)
        self.assertNotIn("private-value", text)
        self.create_client.assert_not_called()

    def test_invalid_or_overlapping_routes(self):
        for ids in ["0", "", "not-a-number", "-1, ", "-2", "9999999999999999999999"]:
            self.config(f"src_dialog_ids={ids}\ndest_dialog_ids=-2", route=False)
            with self.assertRaises(ConfigError):
                load_config(self.path)

    def test_proxy_can_be_constructed_by_telethon_without_connecting(self):
        self.config("use_proxy=true\nproxy_port=1080")
        settings = load_config(self.path)
        self.assertEqual(settings.session, self.root / "tg_session")
        self.assertEqual(settings.proxy, ("socks5", "127.0.0.1", 1080))

        async def create_proxy():
            return Proxy.create(*Connection._parse_proxy(*settings.proxy))

        self.assertIsInstance(asyncio.run(create_proxy()), Proxy)
        self.assertNotIn("b" * 32, repr(settings))

    def test_dialogs_does_not_require_route_ids(self):
        self.config(route=False)
        code, text = self.cli("dialogs", "--config", str(self.path))
        self.assertEqual(code, 0)
        self.assertIn("Source", text)
        self.client.disconnect.assert_awaited_once()
        self.client.send_message.assert_not_awaited()

    def test_chat_names_cannot_inject_terminal_controls(self):
        self.config()
        self.client.get_dialogs.return_value[0].name = "Source\n\x1b[2J"
        for command in ("dialogs", "preview"):
            code, text = self.cli(command, "--config", str(self.path))
            self.assertEqual(code, 0)
            self.assertIn("Source[2J", text)
            self.assertNotIn("\x1b", text)

    def test_protected_or_missing_chats_fail_before_any_transfers(self):
        self.config()
        self.client.get_dialogs.return_value[0].entity.noforwards = True
        code, text = self.cli("history", "--config", str(self.path))
        self.assertEqual(code, 2)
        self.assertIn("restricts forwarding", text)
        self.client.get_dialogs.return_value.pop()
        code, text = self.cli("watch", "--config", str(self.path))
        self.assertEqual(code, 2)
        self.assertIn("not found", text)
        self.assertEqual(self.client.disconnect.await_count, 2)
        self.client.send_message.assert_not_awaited()

    def test_session_is_closed_on_login_failure(self):
        self.config()
        self.client.start.side_effect = RuntimeError("secret text")
        code, text = self.cli("history", "--config", str(self.path))
        self.assertEqual(code, 1)
        self.assertNotIn("secret text", text)
        self.client.disconnect.assert_awaited_once()

    def test_preview_then_history(self):
        self.config()
        db = load_config(self.path).database
        code, text = self.cli("preview", "--config", str(self.path))
        self.assertEqual(code, 0)
        self.assertIn("Target (-2)", text)
        self.assertIn("Messages to send: 0", text)
        self.assertFalse(db.exists())
        code, text = self.cli("history", "--config", str(self.path))
        self.assertEqual(code, 0)
        self.assertIn("Messages sent: 0", text)
        self.assertTrue(db.exists())
        self.client.send_message.assert_not_awaited()

    def test_invalid_filters_fail_before_login(self):
        self.config()
        for command in (
            "preview --media document",
            "history --since 2026-02-29",
            "preview --until 20260701",
            "watch --since 2026-01-01",
            "history --since 2026-07-31 --until 2026-07-01",
        ):
            with self.subTest(command=command):
                code, text = self.cli(*command.split(), "--config", str(self.path))
                self.assertEqual(code, 2)
                self.assertTrue(text.isascii())
        self.create_client.assert_not_called()

    def test_filter_summary_and_read_only_status(self):
        self.config()
        settings = load_config(self.path)
        switches = ("--config", str(self.path))
        code, text = self.cli(*switches, "status")
        self.assertEqual(code, 0)
        self.assertIn("No saved progress", text)
        self.assertEqual(list(self.root.iterdir()), [self.path])

        for account in (88, 89):
            with open_progress(settings.database, account) as progress:
                progress.record(-2, "video:91")
                progress.advance("history photo", -1, [-2], 42)
                progress.advance("watch", -4, [-3], 999)
        before = settings.database.read_bytes()
        code, text = self.cli("status", *switches)
        self.assertEqual(code, 0)
        for item in ("Account 88", "Account 89", "history photo", "Last scanned ID: 42"):
            self.assertIn(item, text)
        for private in ("b" * 32, "video:91", "999"):
            self.assertNotIn(private, text)
        self.assertEqual(settings.database.read_bytes(), before)
        self.create_client.assert_not_called()
        code, text = self.cli("preview", "--media", "video", "--since", "2026-07-01", *switches)
        self.assertEqual(code, 0)
        self.assertIn("video 2026-07-01..* (UTC)", text)
        self.client.send_message.assert_not_awaited()

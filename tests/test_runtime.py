from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import bot
from ops import runtime


class StatusTests(unittest.TestCase):
    def test_poller(self):
        with TemporaryDirectory() as d, patch.object(runtime, "DIRECTORY", Path(d)):
            self.assertEqual(runtime.status()[1], 1)
            with runtime.lock() as held:
                self.assertTrue(held)
                runtime.record("Подключение")
                self.assertEqual(runtime.status()[1], 2)
                runtime.record("ok")
                self.assertEqual(runtime.status()[1], 0)
                with patch("ops.runtime.time.time", return_value=0):
                    runtime.record("ok")
                self.assertEqual(runtime.status()[1], 2)
            self.assertEqual(runtime.status()[1], 1)

    @patch("bot.telegram")
    def test_private_status(self, api):
        kb = bot.KnowledgeBase(bot.ROOT / "data" / "kb_data.zip")
        config = {"CHAT_ID": "42"}
        msg = {"from": {"id": 41}, "text": "/status", "chat": {"type": "private", "id": 41}}
        bot.handle(msg, config, kb)
        api.assert_not_called()
        msg["chat"]["id"] = msg["from"]["id"] = 42
        bot.handle(msg, config, kb)
        self.assertIn("Бот работает", api.call_args.kwargs["text"])

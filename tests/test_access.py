from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import bot
from ops import access, menu


class AccessTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.cfg = dict(CHAT_ID="42", ALLOWED_EMAILS="owner@example.com", USE_GMAIL_API="1",
                        SMTP_FROM="owner@example.com")
        self.kb = bot.KnowledgeBase(bot.ROOT / "data" / "kb_data.zip")
        self.api = self.mock("bot.telegram")
        self.send = self.mock("bot.send_digest")
        self.mock("ops.access.FILE", Path(directory.name) / "guests.json")
        self.mock("bot.panel", access.Panel())
        self.mock("bot.settings", bot.recipient.Settings())

    def mock(self, name, *args):
        p = patch(name, *args)
        self.addCleanup(p.stop)
        return p.start()

    def message(self, uid, text, sender=None, kind="private"):
        bot.handle({"chat": {"type": kind, "id": uid}, "from": {"id": sender or uid},
                    "text": text}, self.cfg, self.kb)

    def click(self, uid, key, sender=None):
        bot.callback({"id": "test", "from": {"id": sender or uid}, "data": key,
                      "message": {"chat": {"type": "private", "id": uid}, "message_id": 12}},
                     self.cfg, self.kb)

    def key(self, index=0):
        return self.api.call_args.kwargs["reply_markup"]["inline_keyboard"][index][0]["callback_data"]

    def test_owner_flow(self):
        self.message(70, "/start")
        self.assertIn("70", self.api.call_args.kwargs["text"])
        self.message(42, "🔐 Управление доступом")
        self.click(42, self.key())
        self.message(42, "70")
        confirm = self.key()
        self.click(70, confirm)
        self.click(42, confirm, sender=70)
        self.assertEqual(access.load("42"), set())
        self.click(42, confirm)
        self.assertEqual(access.load("42"), {"70"})
        self.assertEqual(access.role({"type": "private", "id": 70}, {"id": 70}, "42"), "guest")
        self.message(70, "/start")
        self.assertEqual(self.api.call_args.kwargs["reply_markup"], menu.GUEST_KEYBOARD)
        self.message(70, "/bench")
        self.assertIn("USD", self.api.call_args.kwargs["text"])
        self.click(70, "q:0")
        self.assertIn("1/7", self.api.call_args.kwargs["text"])
        self.message(42, "/access")
        self.click(42, self.key(1))
        self.click(42, self.key())
        self.click(42, confirm)
        self.assertEqual(access.load("42"), set())
        self.api.reset_mock()
        self.message(70, "/bench")
        self.click(70, "q:0")
        self.api.assert_not_called()

    def test_owner_only(self):
        access.save("42", {"70"})
        self.message(42, "/email")
        change = bot.settings.change
        for cmd in ("/access", "/access@bot", "/email", "🔐 Управление доступом"):
            self.message(70, cmd)
            self.assertIn("владельцу", self.api.call_args.kwargs["text"])
            self.assertNotIn("owner@example.com", str(self.api.call_args.kwargs))
        self.assertIs(bot.settings.change, change)
        self.api.reset_mock()
        for data in ("acl:add", "acl:remove:70", "acl:page:0", "save:test", "email", "mail:token"):
            self.click(70, data)
        self.message(42, "/access", sender=70)
        self.message(42, "/access", kind="group")
        self.message(70, "/bench", kind="group")
        self.api.assert_not_called()
        self.send.assert_not_called()
        self.assertEqual(access.load("42"), {"70"})

    def test_guest_send(self):
        access.save("42", {"70"})
        self.message(70, "/digest other@example.com")
        self.send.assert_not_called()
        self.message(70, "/DIGEST@bot owner@example.com")
        self.send.assert_called_once()
        self.send.reset_mock()
        self.message(42, "/digest")
        owner_key = self.key()
        self.message(70, "✉️ Дайджест")
        guest_key = self.key()
        self.assertNotIn("owner@example.com", str(self.api.call_args.kwargs))
        self.assertNotIn("Изменить почту", str(self.api.call_args.kwargs))
        self.click(70, owner_key)
        self.send.assert_not_called()
        self.click(70, guest_key)
        self.click(70, guest_key)
        self.send.assert_called_once()
        self.click(42, owner_key)
        self.assertEqual(self.send.call_count, 2)

    def test_guest_revoke(self):
        access.save("42", {"70"})
        self.message(70, "/digest")
        key = self.key()
        self.cfg["ALLOWED_EMAILS"] = "new@example.com"
        self.click(70, key)
        self.send.assert_not_called()
        self.message(70, "/digest")
        key = self.key()
        access.save("42", set())
        self.click(70, key)
        self.message(70, "/digest new@example.com")
        self.send.assert_not_called()

    def test_invalid_and_cancel(self):
        self.click(42, "acl:add")
        for value in ("0", "42abc", "@name", "-23", "1.5"):
            self.message(42, value)
            self.assertIn("числовой", self.api.call_args.kwargs["text"])
        self.message(42, "42")
        self.assertIn("владельца", self.api.call_args.kwargs["text"])
        self.click(42, "acl:add")
        self.message(42, "75")
        confirm = self.key()
        self.click(42, self.key(1))
        self.click(42, confirm)
        self.assertEqual(access.load("42"), set())

    def test_fail_closed(self):
        access.save("43", {"70"})
        self.message(70, "/bench")
        access.FILE.write_text("{", encoding="utf-8")
        self.message(70, "/bench")
        self.api.assert_not_called()
        self.message(42, "/bench")
        self.assertIn("USD", self.api.call_args.kwargs["text"])

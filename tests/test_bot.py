import unittest
from unittest.mock import patch
import requests

import bot
from bot import ROOT, date, KnowledgeBase


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kb = KnowledgeBase(ROOT / "data" / "kb_data.zip")
        cls.questions = (ROOT / "data" / "questions.txt").read_text(encoding="utf-8").splitlines()

    def test_questions(self):
        expected = [("8 чел.", "34,896.00", "D018"), ("D005", "D012", "D018"),
                    ("63.19%", "64.03%"), ("23.93%", "37,720.00", "24,316.00", "4,376.88"),
                    ("5 чел.", "D011", "D015", "D018", "D027", "D030"),
                    ("В базе нет данных.",), ("Письмо не отправлено",)]
        self.assertEqual(len(self.questions), 7)
        for q, fragments in zip(self.questions, expected):
            with self.subTest(question=q):
                answer = self.kb.answer(q, {}, date(2026, 12, 28))
                for part in fragments:
                    self.assertIn(part, answer)

    def test_source_priority(self):
        answer = self.kb.answer("Сколько на бенче Backend?", {})
        self.assertIn("1 чел.", answer)
        self.assertIn("D027", answer)
        self.assertIn("6 чел.", self.kb.answer("Сколько человек работает на P03?", {}))

    def test_archive(self):
        self.assertEqual(self.kb.duplicates, {"D037": "D009"})
        self.assertEqual(len(self.kb.staff), 36)
        self.assertEqual(len(self.kb.bench), 8)
        self.assertEqual(bot.reply("/bench", self.kb, {}), self.kb.bench_report())
        self.assertNotIn("D011", self.kb.duration(90, date(2026, 12, 3)))
        self.assertNotIn("audit@", str(self.kb.facts))

    @patch("bot.send_digest")
    def test_digest(self, send):
        self.assertIn("не настроена", bot.reply("/digest me@example.org", self.kb, {}))
        send.assert_not_called()
        cfg = dict.fromkeys(bot.REQUIRED, "test")
        cfg["ALLOWED_EMAILS"] = "me@example.org"
        for q in ("/digest", "/digest me@example.org.evil", "/digest me@example.org\nBcc: other",
                  self.questions[-1], "/digest audit@example.org"):
            bot.reply(q, self.kb, cfg)
        send.assert_not_called()
        bot.reply("/digest ME@example.org", self.kb, cfg)
        send.assert_called_once()
        self.assertIn("34,896", send.call_args.args[2])
        self.assertNotIn("rate_usd_h", send.call_args.args[2])

    @patch("bot.smtplib.SMTP")
    @patch("bot.requests.post")
    def test_brevo_api(self, post, smtp):
        cfg = dict(SMTP_FROM="from@example.org", BREVO_API_KEY="test", ALLOWED_EMAILS="me@example.org")
        bot.reply("/digest other@example.org", self.kb, cfg)
        post.assert_not_called()
        post.return_value.status_code = 201
        post.return_value.json.return_value = {"messageId": "id"}
        self.assertIn("принял", bot.reply("/digest me@example.org", self.kb, cfg))
        self.assertEqual(post.call_args.kwargs["json"]["to"], [{"email": "me@example.org"}])
        self.assertIn("34,896", post.call_args.kwargs["json"]["textContent"])
        self.assertIn("<tbody>", post.call_args.kwargs["json"]["htmlContent"])
        post.side_effect = requests.Timeout
        self.assertIn("нет подтверждения", bot.reply("/digest me@example.org", self.kb, cfg))
        smtp.assert_not_called()
        response = requests.Response()
        response.status_code = 403
        response._content = b'{"message":"Your SMTP account is not yet activated."}'
        post.side_effect = requests.HTTPError(response=response)
        self.assertIn("активировать", bot.reply("/digest me@example.org", self.kb, cfg))
        smtp.assert_not_called()

    @patch("bot.smtplib.SMTP")
    def test_smtp(self, smtp):
        cfg = dict(SMTP_FROM="from@example.org", SMTP_PORT="587", SMTP_HOST="example.org",
                   SMTP_LOGIN="test", SMTP_KEY="test", ALLOWED_EMAILS="me@example.org")
        bot.reply("/digest me@example.org", self.kb, cfg)
        server = smtp.return_value.__enter__.return_value
        server.starttls.assert_called_once()
        self.assertEqual(server.send_message.call_args.args[0]["To"], "me@example.org")

    @patch("bot.requests.post")
    @patch("bot.gmail_connection")
    def test_gmail(self, connect, post):
        cfg = dict(SMTP_FROM="me@gmail.com", ALLOWED_EMAILS="me@gmail.com",
                   GMAIL_APP_PASSWORD="test", BREVO_API_KEY="test")
        self.assertIn("setup_gmail", bot.reply("/digest me@gmail.com", self.kb,
                                              dict(cfg, SMTP_FROM="me@inbox.ru")))
        bot.reply("/digest other@example.org", self.kb, cfg)
        connect.assert_not_called()
        self.assertIn("Gmail принял", bot.reply("/digest me@gmail.com", self.kb, cfg))
        server = connect.return_value.__enter__.return_value
        server.login.assert_called_once_with("me@gmail.com", "test")
        server.send_message.assert_called_once()
        post.assert_not_called()

    @patch("bot.gmail_connection")
    @patch("ops.gmail_api.Credentials.from_authorized_user_file")
    @patch("ops.gmail_api.requests.post")
    def test_https(self, post, creds, smtp):
        import base64
        from email import message_from_bytes
        config = dict(SMTP_FROM="me@gmail.com", ALLOWED_EMAILS="me@gmail.com",
                      USE_GMAIL_API="1", GMAIL_APP_PASSWORD="test", BREVO_API_KEY="test")
        bot.reply("/digest outside@example.org", self.kb, config)
        creds.assert_not_called()
        creds.return_value.valid = True
        creds.return_value.token = "test"
        post.return_value.status_code = 200
        post.return_value.json.return_value = {"id": "test"}
        self.assertIn("Gmail API принял", bot.reply("/digest me@gmail.com", self.kb, config))
        self.assertEqual(post.call_args.args[0], bot.gmail_api.URL)
        msg = message_from_bytes(base64.urlsafe_b64decode(post.call_args.kwargs["json"]["raw"]))
        self.assertEqual(msg["To"], "me@gmail.com")
        self.assertEqual(msg.get_content_type(), "multipart/alternative")
        plain, html = msg.get_payload()
        self.assertIn(b"34,896", plain.get_payload(decode=True))
        self.assertEqual(html.get_content_type(), "text/html")
        self.assertIn(b"<tbody>", html.get_payload(decode=True))
        post.side_effect = requests.Timeout
        self.assertIn("Нет подтверждения", bot.reply("/digest me@gmail.com", self.kb, config))
        self.assertEqual(post.call_count, 2)
        smtp.assert_not_called()

    @patch("bot.telegram")
    @patch("bot.send_digest")
    def test_private(self, send, api):
        cfg = dict(CHAT_ID="42", ALLOWED_EMAILS="me@example.org")
        for kind, cid in (("private", 23), ("group", 42)):
            bot.handle({"from": {"id": cid}, "chat": {"type": kind, "id": cid}, "text": "/digest me@example.org"}, cfg, self.kb)
        api.assert_not_called()
        send.assert_not_called()
        bot.handle({"from": {"id": 42}, "chat": {"type": "private", "id": 42}, "text": "/bench"}, cfg, self.kb)
        api.assert_called_once()

    def test_digest_table(self):
        html = bot.digest.render(self.kb, date(2026, 12, 28))
        self.assertIn("34 896", html)
        self.assertIn("D018", html)
        self.assertLess(html.index("D030"), html.index("D011"))
        self.assertNotIn("D003", html)
        self.assertIn("Нет сотрудников", bot.digest.render(self.kb, date(2026, 6, 3)))

    @patch("bot.telegram")
    @patch("bot.send_digest")
    def test_buttons(self, send, api):
        cfg = dict(CHAT_ID="42", SMTP_FROM="me@gmail.com", ALLOWED_EMAILS="me@gmail.com",
                   USE_GMAIL_API="1")
        msg = {"from": {"id": 42}, "chat": {"type": "private", "id": 42}, "message_id": 13}
        def tap(key, owner=42):
            bot.callback({"id": "test", "from": {"id": owner}, "message": msg, "data": key}, cfg, self.kb)
        def ask():
            bot.handle(dict(msg, text="✉️ Дайджест"), cfg, self.kb)
            buttons = api.call_args.kwargs["reply_markup"]["inline_keyboard"]
            return [r[0]["callback_data"] for r in buttons]
        bot.handle(dict(msg, text="/start"), cfg, self.kb)
        self.assertEqual(len(api.call_args.kwargs["reply_markup"]["keyboard"]), 4)
        for label in bot.menu.SHORTCUTS:
            bot.handle(dict(msg, text=label), cfg, self.kb)
        for i in range(7):
            tap(f"q:{i}")
            self.assertIn(f"{i+1}/7", api.call_args.kwargs["text"])
        first, _, cancel = ask()
        tap(cancel)
        tap(first)
        first, _, cancel = ask()
        tap(first, 77)
        send.assert_not_called()
        tap(first)
        tap(first)
        send.assert_called_once()
        key, _, _ = ask()
        cfg["ALLOWED_EMAILS"] = "other@example.org"
        tap(key)
        self.assertIn("вне белого списка", api.call_args.kwargs["text"])
        send.assert_called_once()

    @patch("bot.send_digest")
    @patch("bot.telegram")
    def test_change_recipient(self, api, send):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        cfg = dict(CHAT_ID="42", SMTP_FROM="owner@gmail.com", ALLOWED_EMAILS="old@example.org",
                   USE_GMAIL_API="1")
        msg = {"from": {"id": 42}, "chat": {"type": "private", "id": 42}, "message_id": 13}
        def enter(text):
            bot.handle(dict(msg, text=text), cfg, self.kb)
        def tap(key, uid=42):
            bot.callback({"id": "test", "from": {"id": uid}, "message": msg, "data": key}, cfg, self.kb)
        def key(index=0):
            return api.call_args.kwargs["reply_markup"]["inline_keyboard"][index][0]["callback_data"]
        with TemporaryDirectory() as d, patch.object(bot.recipient, "ENV", Path(d)/".env") as env:
            env.write_text("SMTP_FROM=owner@gmail.com\nALLOWED_EMAILS=old@example.org\n")
            enter("✉️ Дайджест")
            tap(key(1))
            enter("bad@example.org\nBcc: other@example.org")
            self.assertIn("один адрес", api.call_args.kwargs["text"])
            tap(key())
            self.assertIn("отменено", api.call_args.kwargs["text"])
            enter("/email")
            enter("new+ops@example.org")
            save = key()
            tap(save, 99)
            self.assertNotIn("new+ops", env.read_text())
            tap(save)
            self.assertEqual(bot.dotenv_values(env)["ALLOWED_EMAILS"], "new+ops@example.org,old@example.org")
            self.assertEqual(bot.dotenv_values(env)["SMTP_FROM"], "owner@gmail.com")
            tap(save)
            enter("/email")
            tap(key())
            tap(key())
            self.assertEqual(cfg["ALLOWED_EMAILS"], "old@example.org,new+ops@example.org")
            send.assert_not_called()
            enter("/digest")
            tap(key())
            send.assert_called_once()
            self.assertEqual(send.call_args.args[1], "old@example.org")

    @patch("ops.kb.requests.post")
    def test_ai(self, post):
        def answer():
            return self.kb.answer("Сколько составляют накладные на лицензии?", {"OPENROUTER_API_KEY": "test"})
        for raw, expected in (("[1]", "18%"), ("[]", "В базе нет данных"),
                              ("[0]", "OpenRouter"), ("/digest me@example.org", "OpenRouter")):
            post.return_value.json.return_value = {"choices": [{"message": {"content": raw}}]}
            self.assertIn(expected, answer())
        post.side_effect = requests.Timeout
        self.assertIn("OpenRouter", answer())


if __name__ == "__main__":
    unittest.main()

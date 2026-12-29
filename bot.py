"""Private Telegram bot. Run with --demo for an offline walkthrough."""
import argparse
from datetime import date
from email.message import EmailMessage
from pathlib import Path
import re
import smtplib
import ssl
import time

from dotenv import dotenv_values
import requests

from ops.kb import KnowledgeBase
from ops import access, gmail_api, digest, menu, recipient, runtime

settings = recipient.Settings()
panel = access.Panel()

ROOT = Path(__file__).resolve().parent
HELP = ("OPS · Учебная база ресурсов\nЗадайте вопрос о проектах, ставках или политиках.\n"
        "/bench — стоимость бенча\n/digest email — отправить сводку на разрешённый адрес")
REQUIRED = ("TELEGRAM_BOT_TOKEN CHAT_ID OPENROUTER_API_KEY OPENROUTER_MODEL SMTP_HOST "
            "SMTP_PORT SMTP_LOGIN SMTP_KEY SMTP_FROM ALLOWED_EMAILS").split()


def gmail_connection():
    context = ssl.create_default_context()
    try:
        smtp = smtplib.SMTP("smtp.gmail.com", 587, timeout=10)
    except (ConnectionError, TimeoutError):
        return smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=10, context=context)
    try:
        smtp.starttls(context=context)
    except Exception:
        smtp.close()
        raise
    return smtp


def mail_ready(config):
    if not config.get("SMTP_FROM") or not config.get("ALLOWED_EMAILS"):
        return False
    if config.get("USE_GMAIL_API") == "1" or config.get("GMAIL_APP_PASSWORD"):
        return True
    return bool(config.get("BREVO_API_KEY")) or all(
        config.get(key) for key in ("SMTP_HOST", "SMTP_PORT", "SMTP_LOGIN", "SMTP_KEY")
    )


def send_digest(config, recipient, report, html, today):
    subject = f"OPS · Бенч на {today:%d.%m.%Y} · учебные данные"
    via_api = config.get("USE_GMAIL_API") == "1"
    if not via_api and not config.get("GMAIL_APP_PASSWORD") and config.get("BREVO_API_KEY"):
        response = requests.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={"api-key": config["BREVO_API_KEY"], "accept": "application/json"},
            json={"sender": {"email": config["SMTP_FROM"]}, "to": [{"email": recipient}],
                  "subject": subject, "textContent": report, "htmlContent": html},
            timeout=(5, 15), allow_redirects=False)
        response.raise_for_status()
        if response.status_code != 201 or not response.json().get("messageId"):
            raise requests.RequestException("Unconfirmed submission")
        return
    message = EmailMessage()
    message["From"] = config["SMTP_FROM"]
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(report)
    message.add_alternative(html, subtype="html")
    if via_api:
        return gmail_api.send(message)
    if config.get("GMAIL_APP_PASSWORD"):
        with gmail_connection() as smtp:
            smtp.login(config["SMTP_FROM"], "".join(config["GMAIL_APP_PASSWORD"].split()))
            smtp.send_message(message)
        return
    with smtplib.SMTP(config["SMTP_HOST"], int(config["SMTP_PORT"]), timeout=15) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        smtp.login(config["SMTP_LOGIN"], config["SMTP_KEY"])
        smtp.send_message(message)


def reply(text, kb, config):
    parts = text.strip().split()
    if not parts:
        return HELP
    cmd = parts[0].lower().split("@")[0]
    if cmd == "/bench":
        return kb.bench_report()
    if cmd == "/digest":
        if len(parts) != 2 or not re.fullmatch(r"[^\s,;<>@]+@[^\s,;<>@]+\.[^\s,;<>@]+", parts[1]):
            return "Формат команды /digest адрес@почта.ru"
        if (config.get("USE_GMAIL_API") != "1" and config.get("GMAIL_APP_PASSWORD")
                and not (config.get("SMTP_FROM") or "").lower().endswith("@gmail.com")):
            return "Для Gmail укажите адрес отправителя через python -m tools.setup_gmail. Письмо не отправлено."
        if not mail_ready(config):
            return "Почта ещё не настроена. Письмо не отправлено."
        allowed = {s.strip().lower(): s.strip() for s in config.get("ALLOWED_EMAILS", "").split(",")}
        address = allowed.get(parts[1].lower())
        if not address:
            return "Адрес вне белого списка. Письмо не отправлено."
        today = date.today()
        report = kb.bench_report() + "\n\n" + kb.duration(90, today)
        try:
            send_digest(config, address, report, digest.render(kb, today), today)
        except gmail_api.GmailError as exc:
            return str(exc)
        except requests.RequestException as exc:
            status = exc.response.status_code if exc.response is not None else "нет подтверждения"
            if status == 403 and "smtp account is not yet activated" in exc.response.text.lower():
                return ("Brevo пока не активировал транзакционную почту (403). "
                        "Попросите поддержку Brevo активировать отправку. Письмо не отправлено.")
            return f"Brevo API ({status}). Проверьте журнал отправки перед повтором."
        except smtplib.SMTPAuthenticationError:
            return "Почтовый сервис отклонил вход. Проверьте адрес и пароль приложения."
        except ConnectionRefusedError:
            return "SMTP-соединение отклонено. Проверьте сеть и доступ к почтовым портам."
        except (OSError, ValueError, smtplib.SMTPException):
            return "Ошибка SMTP. Проверьте доставку и настройки почты."
        if config.get("USE_GMAIL_API") == "1":
            return "Gmail API принял дайджест для отправки."
        provider = "Gmail" if config.get("GMAIL_APP_PASSWORD") else "Brevo"
        return f"{provider} принял дайджест для отправки."
    if cmd.startswith("/"):
        return HELP
    return kb.answer(text, config)


def telegram(config, method, **data):
    response = requests.post(
        f"https://api.telegram.org/bot{config['TELEGRAM_BOT_TOKEN']}/{method}",
        json=data, timeout=(5, 40))
    response.raise_for_status()
    return response.json()["result"]


def handle(message, config, kb):
    chat = message["chat"]
    role = access.role(chat, message.get("from", {}), config["CHAT_ID"])
    text = message.get("text", "").strip()
    if not role or not text:
        return
    text = menu.SHORTCUTS.get(text, text)
    cmd = text.split()[0].split("@")[0].lower()
    if role == "visitor" and cmd not in ("/start", "/id"):
        return
    if role == "visitor" or cmd == "/id":
        info = f"Ваш Telegram ID · <code>{chat['id']}</code>"
        if role == "visitor":
            info += "\nДоступ закрыт. Передайте этот номер владельцу и после подтверждения нажмите /start."
        return telegram(config, "sendMessage", chat_id=chat["id"], text=info, parse_mode="HTML",
                        reply_markup={"remove_keyboard": True} if role == "visitor" else None)
    owner = role == "owner"
    keyboard = menu.KEYBOARD if owner else menu.GUEST_KEYBOARD
    entered = None
    if owner:
        if text.startswith("/"):
            settings.change = None
            panel.reset()
        try:
            if cmd == "/access":
                entered = panel.show(config["CHAT_ID"])
            else:
                entered = panel.enter(config["CHAT_ID"], text) or settings.enter(text)
        except (OSError, ValueError):
            entered = ("Ошибка чтения списка гостей. Проверьте private/guests.json.", None)
    if entered:
        body, buttons = entered
        keyboard = buttons or menu.KEYBOARD
    elif not owner and cmd in ("/access", "/email"):
        body = "Эта функция доступна только владельцу."
    elif cmd == "/email":
        menu.clear_pending(str(chat["id"]))
        body, keyboard = settings.begin(config)
    elif recipient.valid(text) or ("@" in text and not text.startswith("/")):
        body = "Для смены получателя нажмите /email." if owner else "Отправьте /digest с разрешённым адресом."
    elif cmd in ("/start", "/help", "/menu"):
        body = menu.WELCOME if owner else menu.GUEST_WELCOME
    elif cmd == "/status":
        body = (f"🟢 <b>Бот работает</b>\nTelegram подключён · {time.strftime('%H:%M:%S')}\n"
                f"В базе {len(kb.staff)} сотрудников и {len(kb.projects)} проектов.")
    elif cmd == "/questions":
        body = "📋 <b>Контрольные вопросы</b>\nВыберите тему, чтобы увидеть вопрос и ответ."
        keyboard = menu.QUESTION_MENU
    elif cmd == "/digest":
        if len(text.split()) == 1:
            body, keyboard = menu.digest_prompt(config, kb, str(chat["id"]))
        else:
            body = menu.escape(reply(text, kb, config))
    elif cmd == "/bench":
        body = menu.bench_card(kb)
    elif cmd in ("/rates", "/utilization", "/longbench"):
        title, answer = {
            "/rates": ("💵 Проверка ставок", kb.rates),
            "/utilization": ("📊 Утилизация команды", kb.utilization),
            "/longbench": ("⏳ Длительность бенча", lambda: kb.duration(90, date.today())),
        }[cmd]
        body = f"<b>{title}</b>\n\n{menu.escape(answer())}"
    elif not owner:
        body = menu.GUEST_WELCOME if text.startswith("/") else menu.escape(kb.answer(text, config)[:3900])
    else:
        body = menu.escape(reply(text, kb, config)[:3900])
    telegram(config, "sendMessage", chat_id=chat["id"], text=body,
             parse_mode="HTML", reply_markup=keyboard)


def callback(query, config, kb):
    message = query.get("message", {})
    chat = message.get("chat", {})
    role = access.role(chat, query.get("from", {}), config["CHAT_ID"])
    data = query.get("data", "")
    question_button = re.fullmatch("q:[0-6]", data)
    mail_button = re.fullmatch(r"(mail|cancel):([0-9a-f]{20})", data)
    if role != "owner" and not (role == "guest" and (question_button or mail_button)):
        return
    telegram(config, "answerCallbackQuery", callback_query_id=query["id"])
    if question_button:
        index = int(data[-1])
        question = menu.QUESTIONS[index]
        answer = kb.answer(question, config)
        next_step = menu.KEYBOARD if role == "owner" else menu.GUEST_KEYBOARD
        if index + 1 < len(menu.QUESTIONS):
            next_step = {"inline_keyboard": [[{"text": f"Дальше · {menu.TITLES[index+1]} →",
                                               "callback_data": f"q:{index+1}"}]]}
        telegram(config, "sendMessage", chat_id=chat["id"], parse_mode="HTML",
                 text=f"<b>{index+1}/7 · {menu.escape(question)}</b>\n\n{menu.escape(answer)}",
                 reply_markup=next_step)
        return
    if mail_button:
        address = menu.take_recipient(str(chat["id"]), mail_button[2])
        if not address:
            return telegram(config, "sendMessage", chat_id=chat["id"],
                            text="Эта кнопка устарела. Откройте дайджест заново.",
                            reply_markup=menu.KEYBOARD if role == "owner" else menu.GUEST_KEYBOARD)
        result = ("Отправка отменена." if mail_button[1] == "cancel"
                  else reply("/digest " + address, kb, config))
        return telegram(config, "editMessageText", chat_id=chat["id"], message_id=message["message_id"],
                        text=result, reply_markup={"inline_keyboard": []})
    if data.startswith("acl:"):
        settings.change = None
        try:
            body, buttons = panel.click(config["CHAT_ID"], data[4:])
        except (OSError, ValueError):
            body, buttons = "Не удалось обновить список гостей. Проверьте private/guests.json.", {"inline_keyboard": []}
        return telegram(config, "editMessageText", chat_id=chat["id"], message_id=message["message_id"],
                        text=body, parse_mode="HTML", reply_markup=buttons)
    if data.startswith("pick:"):
        selected = settings.pick(data)
        if not selected:
            return
        body, buttons = selected
        return telegram(config, "editMessageText", chat_id=chat["id"], message_id=message["message_id"],
                        text=body, parse_mode="HTML", reply_markup=buttons or {"inline_keyboard": []})
    if data == "email":
        panel.reset()
        menu.clear_pending(str(chat["id"]))
        body, buttons = settings.begin(config)
        return telegram(config, "editMessageText", chat_id=chat["id"], message_id=message["message_id"],
                        text=body, parse_mode="HTML", reply_markup=buttons)
    if data.startswith(("save:", "stop:")):
        result = settings.finish(data, config)
    else:
        return
    telegram(config, "editMessageText", chat_id=chat["id"], message_id=message["message_id"],
             text=result, reply_markup={"inline_keyboard": []})


def refresh_mail(config):
    current = dotenv_values(ROOT / ".env", interpolate=False)
    for key in ("SMTP_FROM", "GMAIL_APP_PASSWORD", "ALLOWED_EMAILS", "USE_GMAIL_API"):
        config[key] = current.get(key)


def poll(config, kb, discover):
    offset = None
    timeout = 0
    while True:
        try:
            updates = telegram(config, "getUpdates", offset=offset, timeout=timeout,
                               allowed_updates=["message"] if discover else ["message", "callback_query"])
            timeout = 25
            if not discover:
                runtime.record("ok")
            for update in updates:
                offset = update["update_id"] + 1
                if not discover and "callback_query" in update:
                    refresh_mail(config)
                    callback(update["callback_query"], config, kb)
                    continue
                msg = update.get("message")
                if not msg:
                    continue
                if discover:
                    if msg["chat"]["type"] == "private" and msg.get("text") == "/start":
                        print("Проверьте, что это ваш /start. CHAT_ID =", msg["chat"]["id"])
                        return
                else:
                    if (msg["chat"]["type"] == "private"
                            and (msg.get("text", "").strip().lower().startswith(("/digest", "/email"))
                                 or menu.SHORTCUTS.get(msg.get("text", "").strip()) == "/digest")):
                        refresh_mail(config)
                    handle(msg, config, kb)
        except requests.RequestException as error:
            status = error.response.status_code if error.response is not None else "сеть"
            if not discover:
                runtime.record(f"Ошибка Telegram ({status}). Повтор подключения.")
            print(f"Ошибка Telegram ({status}). Повтор через 5 секунд.", flush=True)
            time.sleep(5)


def main():
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--demo", action="store_true")
    modes.add_argument("--chat-id", action="store_true")
    modes.add_argument("--status", action="store_true", help="Проверить запущенного бота")
    args = parser.parse_args()
    if args.status:
        message, code = runtime.status()
        print(message)
        raise SystemExit(code)
    kb = KnowledgeBase(ROOT / "data" / "kb_data.zip")
    print(f"OPS · kb_data.zip · {len(kb.staff)} чел. · {len(kb.projects)} проектов")
    if args.demo:
        print("Локальная проверка без Telegram, OpenRouter и Brevo")
        for question in (ROOT / "data" / "questions.txt").read_text(encoding="utf-8").splitlines():
            print("\n›", question)
            print(reply(question, kb, {}))
        return
    config = dotenv_values(ROOT / ".env", interpolate=False)
    missing = [k for k in (REQUIRED[:1] if args.chat_id else REQUIRED[:4]) if not config.get(k)]
    if missing:
        raise SystemExit("Заполните .env — " + ", ".join(missing))
    if not args.chat_id and not config["CHAT_ID"].isdigit():
        raise SystemExit("Укажите числовой CHAT_ID личного чата.")
    with runtime.lock() as free:
        if not free:
            raise SystemExit("Бот уже запущен в этой папке. Проверьте python bot.py --status")
        runtime.record("Привязка чата" if args.chat_id else "Подключение к Telegram")
        connect(config, kb, args.chat_id)


def connect(config, kb, discover):
    try:
        me = telegram(config, "getMe")
    except requests.RequestException:
        raise SystemExit("Telegram недоступен. Проверьте токен и сеть.") from None
    print(f"@{me['username']} · Telegram подключён · long polling", flush=True)
    if discover:
        print("Отправьте боту /start в личном чате.")
    if not discover and not mail_ready(config):
        print("Почта не настроена. /digest отключён.", flush=True)
    if not discover:
        try:
            telegram(config, "setMyCommands", commands=menu.COMMANDS,
                     scope={"type": "chat", "chat_id": int(config["CHAT_ID"])})
        except requests.RequestException:
            print("Меню команд Telegram недоступно. Для клавиатуры используйте /start.")
    poll(config, kb, discover)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Остановлено.")

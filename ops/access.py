"""Access to private chats. The owner is configured only in .env."""
import json
import os
from pathlib import Path
import re
import secrets
from tempfile import NamedTemporaryFile
import time

FILE = Path(__file__).resolve().parents[1] / "private" / "guests.json"
PAGE = 8


def valid(uid):
    return bool(re.fullmatch(r"[1-9][0-9]{0,15}", uid)) and int(uid) < 2**52


def load(owner):
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return set()
    if not isinstance(data, dict) or data.get("owner") != owner:
        raise ValueError("Wrong owner")
    guests = data.get("guests")
    if not isinstance(guests, list) or not all(isinstance(uid, str) and valid(uid) for uid in guests):
        raise ValueError("Invalid user ID")
    return set(guests) - {owner}


def save(owner, guests):
    FILE.parent.mkdir(mode=0o700, exist_ok=True)
    with NamedTemporaryFile(dir=FILE.parent, mode="w", delete=False) as out:
        json.dump({"owner": owner, "guests": sorted(guests)}, out)
    os.replace(out.name, FILE)


def role(chat, sender, owner):
    uid = str(sender.get("id", ""))
    if (chat.get("type") != "private" or sender.get("is_bot") or not valid(uid)
            or uid != str(chat.get("id"))):
        return None
    if uid == owner:
        return "owner"
    try:
        return "guest" if uid in load(owner) else "visitor"
    except (OSError, ValueError):
        return "visitor"


def button(text, action):
    return {"text": text, "callback_data": "acl:" + action}


class Panel:
    """One active five-minute change, accessible only in the owner's chat."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.until = 0
        self.pending = None

    def show(self, owner, page=0, notice=""):
        self.reset()
        ids = sorted(load(owner), key=int)
        page = min(page, max(0, (len(ids)-1)//PAGE))
        rows = [[button("＋ Добавить гостя", "add")]]
        for uid in ids[page*PAGE:(page+1)*PAGE]:
            rows.append([button(f"Убрать · {uid}", f"remove:{uid}")])
        nav = []
        if page:
            nav.append(button("← Назад", f"page:{page-1}"))
        if (page+1)*PAGE < len(ids):
            nav.append(button("Далее →", f"page:{page+1}"))
        if nav:
            rows.append(nav)
        return (notice + f"<b>🔐 Управление доступом</b>\n\nГостей в списке · {len(ids)}\n"
                "Гости могут задавать вопросы и отправлять отчёты на разрешённые адреса. Только вы меняете настройки.\n\n"
                "Чтобы узнать свой ID, гость может отправить боту /start.",
                {"inline_keyboard": rows})

    def enter(self, owner, text):
        if not self.until or self.pending:
            return None
        if time.monotonic() >= self.until:
            return self.show(owner, notice="Время ввода истекло.\n\n")
        if not valid(text):
            return self.prompt("Нужен числовой Telegram ID из сообщения бота.\n")
        return self.confirm(owner, "add", text)

    def prompt(self, notice=""):
        self.reset()
        self.until = time.monotonic() + 300
        return (notice + "Введите Telegram ID гостя одним сообщением.\nПроверьте ID у самого гостя.",
                {"inline_keyboard": [[button("Отмена", "page:0")]]})

    def confirm(self, owner, action, uid):
        if uid == owner:
            return self.show(owner, notice="У владельца всегда есть доступ.\n\n")
        if (uid in load(owner)) == (action == "add"):
            return self.show(owner, notice="Список уже актуален.\n\n")
        token = secrets.token_hex(12)
        self.pending = (owner, action, uid, token)
        self.until = time.monotonic() + 300
        verb = "Предоставить доступ" if action == "add" else "Отозвать доступ"
        return (f"{verb} для ID <code>{uid}</code>?",
                {"inline_keyboard": [[button(verb, "yes:" + token)], [button("Отмена", "page:0")]]})

    def click(self, owner, action):
        if action == "add":
            return self.prompt()
        if re.fullmatch(r"page:[0-9]{1,8}", action):
            return self.show(owner, int(action.split(":")[1]))
        if action.startswith("remove:") and valid(action[7:]):
            return self.confirm(owner, "remove", action[7:])
        if (not self.pending or self.pending[0] != owner or action != "yes:" + self.pending[3]
                or time.monotonic() >= self.until):
            return "Подтверждение устарело. Откройте /access заново.", {"inline_keyboard": []}
        _, operation, uid, _ = self.pending
        self.reset()
        guests = load(owner)
        if operation == "add":
            guests.add(uid)
            notice = f"✅ Доступ открыт для {uid}. Попросите гостя нажать /start."
        else:
            guests.discard(uid)
            notice = f"Доступ для {uid} отозван."
        save(owner, guests)
        return self.show(owner, notice=notice + "\n\n")

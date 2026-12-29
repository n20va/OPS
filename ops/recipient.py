"""Owner-only recipient settings for the single private chat."""
from dataclasses import dataclass
from html import escape
from pathlib import Path
import re
import secrets
import time

from dotenv import dotenv_values, set_key

ENV = Path(__file__).resolve().parents[1] / ".env"
TTL = 300


def addresses(config):
    return [s.strip() for s in (config.get("ALLOWED_EMAILS") or "").split(",") if s.strip()]


def valid(address):
    if len(address) > 254 or address.count("@") != 1:
        return False
    local, domain = address.split("@")
    return (len(local) <= 64 and not local.startswith(".") and not local.endswith(".")
            and ".." not in local and bool(re.fullmatch(r"[a-zA-Z0-9._%+'-]+", local))
            and bool(re.fullmatch(r"(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,63}", domain)))


@dataclass
class Change:
    token: str
    until: float
    previous: list[str]
    address: str = ""


class Settings:
    def __init__(self):
        self.change = None

    def begin(self, config):
        self.change = Change(secrets.token_hex(10), time.monotonic() + TTL, addresses(config))
        current = self.change.previous[0] if self.change.previous else "не выбран"
        return (f"📬 <b>Получатель дайджеста</b>\n\nСейчас  <code>{escape(current)}</code>\n\n"
                "Введите адрес одним сообщением или выберите сохранённый из списка, если он доступен. Изменение нужно будет подтвердить.",
                self.buttons())

    def buttons(self):
        token = self.change.token
        rows = []
        if self.change.address:
            rows.append([{"text": "✓ Сохранить получателя", "callback_data": "save:" + token}])
        else:
            for index, address in enumerate(self.change.previous[1:11], start=1):
                rows.append([{"text": address, "callback_data": f"pick:{token}:{index}"}])
        rows.append([{"text": "Отмена", "callback_data": "stop:" + token}])
        return {"inline_keyboard": rows}

    def pick(self, data):
        match = re.fullmatch(r"pick:([0-9a-f]{20}):([1-9]|10)", data)
        if not match or not self.change or self.change.token != match[1]:
            return None
        index = int(match[2])
        if index >= len(self.change.previous):
            return None
        return self.enter(self.change.previous[index])

    def enter(self, text):
        if not self.change or self.change.address:
            return None
        if self.change.until <= time.monotonic():
            self.change = None
            return "Время истекло. Откройте /email ещё раз.", None
        if not valid(text):
            return "Введите один адрес в формате name@example.com или нажмите «Отмена».", self.buttons()
        self.change.address = text
        adding = text.lower() not in {a.lower() for a in self.change.previous}
        action = "Добавить в белый список и сделать основным получателем" if adding else "Сделать основным получателем"
        return (f"📬 <b>{action}?</b>\n\n<code>{escape(text)}</code>\n\n"
                "Прежние адреса останутся разрешёнными. Письмо сейчас не отправится.", self.buttons())

    def finish(self, data, config):
        action, _, token = data.partition(":")
        change = self.change
        if not change or token != change.token or change.until <= time.monotonic():
            return "Кнопка устарела. Откройте /email заново."
        if action == "stop":
            self.change = None
            return "Изменение отменено."
        if action != "save" or not change.address:
            return "Сначала укажите адрес через /email."
        self.change = None
        try:
            if addresses(dotenv_values(ENV, interpolate=False)) != change.previous:
                return "Список адресов изменился. Откройте /email ещё раз."
            others = [a for a in change.previous if a.lower() != change.address.lower()]
            value = ",".join([change.address, *others])
            set_key(ENV, "ALLOWED_EMAILS", value, quote_mode="always")
            config["ALLOWED_EMAILS"] = value
        except OSError:
            return "Не удалось сохранить адрес. Проверьте доступ к .env."
        return "Получатель сохранён. Откройте ✉️ Дайджест, чтобы отправить сводку."

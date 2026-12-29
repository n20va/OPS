"""Pair the OPS bot with a private chat without printing credentials."""
from getpass import getpass
import os
from pathlib import Path
import re
import secrets
import time

import requests
from bot import ROOT, telegram

USERNAME = "Varvara_OPS_Assistant_bot"


def save(path: Path, token: str, chat_id: int):
    values = {"TELEGRAM_BOT_TOKEN": token, "CHAT_ID": str(chat_id)}
    lines = path.read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        key = line.partition("=")[0].strip()
        if key in values:
            lines[i] = f"{key}={values.pop(key)}"
    lines.extend(f"{k}={v}" for k, v in values.items())
    os.chmod(path, 0o600)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    token = getpass("Вставь новый токен из BotFather и нажми Enter (ввод скрыт) > ").strip()
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
        print("Проверь формат токена.")
        return
    config = {"TELEGRAM_BOT_TOKEN": token}
    me = telegram(config, "getMe")
    if me["username"].lower() != USERNAME.lower():
        print("Это токен другого бота. Настройки не изменены.")
        return
    code = "/start " + secrets.token_hex(6)
    print(f"Отправь в личный чат https://t.me/{USERNAME} в течение 5 минут команду\n{code}")
    deadline = time.monotonic() + 300
    offset = None
    while time.monotonic() < deadline:
        for update in telegram(config, "getUpdates", offset=offset, timeout=15, allowed_updates=["message"]):
            offset = update["update_id"] + 1
            msg = update.get("message", {})
            chat = msg.get("chat", {})
            if chat.get("type") == "private" and msg.get("text", "").strip() == code:
                save(ROOT / ".env", token, chat["id"])
                print("Готово. Токен и CHAT_ID сохранены в .env.")
                return
    print("Время истекло. Запусти настройку заново.")


if __name__ == "__main__":
    try:
        main()
    except (requests.RequestException, ValueError, KeyError):
        print("Ошибка Telegram. Проверь токен, подключение и останови другие копии бота.")
    except (KeyboardInterrupt, EOFError):
        print("Настройка отменена.")

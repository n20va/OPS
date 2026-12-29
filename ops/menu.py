"""Private Telegram controls. Only local knowledge-base actions in shortcuts."""
from datetime import date
from html import escape
from pathlib import Path
import secrets
import time

from .recipient import addresses as recipients

QUESTIONS = (Path(__file__).resolve().parents[1] / "data" / "questions.txt").read_text(encoding="utf-8").splitlines()
TITLES = ["Бенч", "Ставки", "Утилизация", "Проект P03", "Более 90 дней", "Проект P09", "Заметки встречи"]
SHORTCUTS = {
    "👥 Бенч": "/bench", "✉️ Дайджест": "/digest",
    "⏳ Более 90 дней": "/longbench", "📊 Утилизация": "/utilization",
    "💵 Ставки": "/rates", "📋 7 вопросов": "/questions",
}
GUEST_LABELS = list(SHORTCUTS)
SHORTCUTS["🔐 Управление доступом"] = "/access"
LAYOUT = list(SHORTCUTS)
KEYBOARD = {
    "keyboard": [LAYOUT[i:i+2] for i in range(0, len(LAYOUT), 2)],
    "resize_keyboard": True, "is_persistent": True,
    "input_field_placeholder": "Выберите отчёт или задайте вопрос",
}
GUEST_KEYBOARD = dict(KEYBOARD, keyboard=[GUEST_LABELS[i:i+2] for i in range(0, len(GUEST_LABELS), 2)])
GUEST_WELCOME = ("<b>OPS Assistant · Гостевой доступ</b>\n\nВыберите отчёт или задайте вопрос "
                 "по учебной базе. Дайджест можно отправить только на разрешённый адрес.")
COMMANDS = [
    {"command": cmd, "description": desc} for cmd, desc in (
        ("start", "Открыть меню"), ("status", "Проверить работу бота"), ("bench", "Численность и стоимость бенча"),
        ("digest", "Отправить сводку на почту"), ("longbench", "Более 90 дней на бенче"),
        ("utilization", "Средняя утилизация"), ("rates", "Ставки вне диапазона"),
        ("access", "Управление доступом"), ("questions", "7 контрольных вопросов"), ("email", "Изменить получателя дайджеста"),
    )
]
WELCOME = ("<b>OPS Assistant</b>  ·  Учебная база\n\n"
           "Выберите отчёт внизу или задайте вопрос о команде, проектах и ставках.\n\n"
           "✉️ <b>Дайджест</b> — сводка на почту с таблицей.\n"
           "📋 <b>7 вопросов</b> — проверка ответов по базе.")
QUESTION_MENU = {"inline_keyboard": [
    [{"text": f"{i+1}. {TITLES[i]}", "callback_data": f"q:{i}"}
     for i in range(start, min(start+2, len(TITLES)))]
    for start in range(0, len(TITLES), 2)
]}
# One active confirmation per private chat.
_pending = {}


def clear_pending(uid):
    _pending.pop(uid, None)


def digest_prompt(config, kb, uid):
    addresses = recipients(config)
    owner = uid == config["CHAT_ID"]
    clear_pending(uid)
    rows = []
    token = secrets.token_hex(10)
    recipient = "не выбран"
    if addresses:
        address = addresses[0]
        recipient = escape(address) if owner else "адрес, выбранный владельцем"
        _pending[uid] = (time.monotonic() + 300, address, token)
        rows.append([{"text": "✉️ Отправить", "callback_data": "mail:" + token}])
    elif not owner:
        return "Попросите владельца добавить адрес для отправки.", GUEST_KEYBOARD
    if owner:
        rows.append([{"text": "📬 Изменить почту", "callback_data": "email"}])
    rows.append([{"text": "Отмена", "callback_data": "cancel:" + token}])
    return (f"✉️ <b>Дайджест на {date.today():%d.%m.%Y}</b>\n\n{escape(kb.bench_report())}\n\n"
            "В письме также будет таблица сотрудников на бенче дольше 90 дней.\n"
            f"\nПолучатель   <code>{recipient}</code>\n"
            "Подтверждение действует 5 минут.", {"inline_keyboard": rows})


def take_recipient(uid, token):
    item = _pending.get(uid)
    if not item or item[2] != token:
        return None
    clear_pending(uid)
    return item[1] if time.monotonic() < item[0] else None


def bench_card(kb):
    count, cost, missing = kb.bench_totals()
    amount = f"{cost:,.2f}".replace(",", " ").replace(".", ",").removesuffix(",00")
    body = (f"👥 <b>Бенч на {date.today():%d.%m.%Y}</b>\n\n"
            f"Сотрудников   <b>{count}</b>\nЗатраты в месяц   <b>{amount} USD</b>\n"
            f"Дольше 90 дней   <b>{len(kb.long_bench(90, date.today()))}</b>\n\n"
            "<i>160 часов в месяц без накладных расходов.</i>")
    if missing:
        body += (f"\n\n⚠️ Учтены {count-len(missing)} из {count}. "
                 f"Нет себестоимости для {escape(', '.join(missing))}. Полная сумма неизвестна.")
    return body

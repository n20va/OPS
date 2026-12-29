"""One local poller per workspace, with a record of the last Telegram response."""
from contextlib import contextmanager
from datetime import datetime
import json
import os
from pathlib import Path
import time

DIRECTORY = Path(__file__).resolve().parents[1] / ".runtime"


@contextmanager
def lock():
    DIRECTORY.mkdir(mode=0o700, exist_ok=True)
    with (DIRECTORY / "poll.lock").open("a+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (BlockingIOError, PermissionError):
            yield False
        else:
            yield True


def record(state):
    tmp = DIRECTORY / "status.tmp"
    tmp.write_text(json.dumps({"pid": os.getpid(), "time": time.time(), "state": state}))
    tmp.replace(DIRECTORY / "status.json")


def status():
    with lock() as free:
        if free:
            return "Бот остановлен. Для запуска выполните python bot.py", 1
        try:
            info = json.loads((DIRECTORY / "status.json").read_text())
            stamp = datetime.fromtimestamp(info["time"]).strftime("%d.%m %H:%M:%S")
            label = f"Процесс {info['pid']} · {stamp}"
            if time.time() - info["time"] > 90:
                return f"{label} · более 90 секунд без ответа Telegram. Проверьте Terminal.", 2
            if info["state"] == "ok":
                return f"Бот запущен · последний успешный опрос Telegram {stamp} · PID {info['pid']}", 0
            return f"{label} · {info['state']}", 2
        except (OSError, ValueError, KeyError):
            return "Процесс запущен. Ожидаю первый ответ Telegram.", 2

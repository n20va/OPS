"""Verify Gmail SMTP locally and save an app password only after successful login."""
from getpass import getpass
import os
import re
import smtplib
import sys
import warnings

from dotenv import dotenv_values, set_key
from bot import ROOT, gmail_connection


def main():
    path = ROOT / ".env"
    config = dotenv_values(path, interpolate=False)
    if not sys.stdin.isatty():
        raise SystemExit("Запусти команду во вкладке Terminal в PyCharm.")
    address = input("Адрес Gmail, для которого создан пароль приложения > ").strip().lower()
    if not re.fullmatch(r"[a-z0-9.]+@gmail[.]com", address):
        raise SystemExit("Нужен адрес вида имя@gmail.com.")
    password = config.get("GMAIL_APP_PASSWORD") or ""
    print("Проверяю подключение к Gmail…")
    try:
        with gmail_connection() as smtp:
            if not password:
                with warnings.catch_warnings():
                    warnings.simplefilter("error", UserWarning)
                    password = getpass("Пароль приложения Google (ввод скрыт) > ")
            password = "".join(password.split())
            if len(password) != 16 or not password.isascii() or not password.isalnum():
                raise SystemExit("Нужен 16-значный пароль приложения Google.")
            smtp.login(address, password)
    except smtplib.SMTPAuthenticationError:
        raise SystemExit("Gmail отклонил вход. Проверь аккаунт и пароль приложения.")
    except (OSError, smtplib.SMTPException):
        raise SystemExit("Не удалось подключиться к Gmail. Проверь сеть, VPN и доступ к SMTP 587 или 465. Настройки не изменены.")
    except (KeyboardInterrupt, EOFError, UserWarning):
        raise SystemExit("Ввод отменён.")
    os.chmod(path, 0o600)
    set_key(path, "SMTP_FROM", address)
    set_key(path, "GMAIL_APP_PASSWORD", password)
    os.chmod(path, 0o600)
    print("Вход в Gmail подтверждён. /digest теперь использует Gmail. Письмо не отправлялось.")


if __name__ == "__main__":
    main()

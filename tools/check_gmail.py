"""Check Gmail login without submitting a message or displaying credentials."""
from bot import ROOT, gmail_connection
from dotenv import dotenv_values
from smtplib import SMTPAuthenticationError, SMTPException


def check():
    config = dotenv_values(ROOT / ".env", interpolate=False)
    if not config.get("GMAIL_APP_PASSWORD") or not config.get("SMTP_FROM"):
        raise SystemExit("Не заполнены настройки Gmail.")
    try:
        with gmail_connection() as server:
            server.login(config["SMTP_FROM"], "".join(config["GMAIL_APP_PASSWORD"].split()))
    except SMTPAuthenticationError:
        raise SystemExit("Gmail отклонил вход. Проверьте адрес и пароль приложения.")
    except ConnectionRefusedError:
        raise SystemExit("Нет соединения с smtp.gmail.com на портах 587 и 465. Вход не выполнялся.")
    except (OSError, SMTPException) as exc:
        raise SystemExit("Ошибка Gmail: " + type(exc).__name__)
    print("Gmail SMTP · вход подтверждён. Письмо не отправлялось.")


if __name__ == "__main__":
    check()

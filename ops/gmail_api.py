"""One-time Google OAuth consent and send-only Gmail HTTPS client."""
import base64
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from dotenv import dotenv_values, set_key
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
import requests

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "private"
TOKEN = PRIVATE / "gmail_token.json"
SCOPES = ["https://www.googleapis.com/auth/gmail.send"]
URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"


class GmailError(Exception):
    pass


def save_token(credentials):
    with NamedTemporaryFile(mode="w", dir=PRIVATE, delete=False) as out:
        out.write(credentials.to_json())
    os.replace(out.name, TOKEN)


def authorize():
    PRIVATE.mkdir(mode=0o700, exist_ok=True)
    client = PRIVATE / "credentials.json"
    if not client.exists():
        raise SystemExit("Поместите JSON клиента Google Desktop app в OPS/private под именем credentials.json.")
    os.chmod(client, 0o600)
    env = ROOT / ".env"
    address = dotenv_values(env, interpolate=False).get("SMTP_FROM")
    if not address:
        raise SystemExit("Заполните SMTP_FROM в .env.")
    cfg = json.loads(client.read_text(encoding="utf-8"))
    installed = cfg.get("installed", {})
    if (installed.get("auth_uri") != "https://accounts.google.com/o/oauth2/auth"
            or installed.get("token_uri") != "https://oauth2.googleapis.com/token"):
        raise SystemExit("Требуется исходный JSON клиента Desktop app из Google Cloud.")
    flow = InstalledAppFlow.from_client_config(cfg, SCOPES, autogenerate_code_verifier=True)
    creds = flow.run_local_server(
        host="127.0.0.1", port=0, timeout_seconds=300, login_hint=address,
        prompt="consent", access_type="offline",
        authorization_prompt_message="Подтвердите доступ к отправке в браузере.",
        success_message="Return to Terminal to check the result.")
    if not creds.refresh_token or set(creds.granted_scopes or creds.scopes or []) != set(SCOPES):
        raise SystemExit("Не удалось получить отдельное разрешение gmail.send.")
    save_token(creds)
    set_key(env, "USE_GMAIL_API", "1")
    print("Gmail API подключён. Команда /digest использует HTTPS. Письмо не отправлялось.")


def send(message):
    try:
        creds = Credentials.from_authorized_user_file(str(TOKEN), SCOPES)
        if not creds.valid:
            creds.refresh(Request())
            save_token(creds)
    except (OSError, ValueError, GoogleAuthError) as exc:
        raise GmailError("Проверьте доступ Google через python -m ops.gmail_api. Письмо не отправлено.") from exc
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
    try:
        response = requests.post(URL, headers={"Authorization": f"Bearer {creds.token}"},
                                 json={"raw": raw}, timeout=(5, 20), allow_redirects=False)
        if response.status_code != 200:
            raise GmailError(f"Gmail API ({response.status_code}). Проверьте доступ и папку «Отправленные».")
        if not response.json().get("id"):
            raise ValueError
    except (requests.RequestException, ValueError, AttributeError) as exc:
        raise GmailError("Нет подтверждения Gmail. Перед повтором проверьте «Отправленные».") from exc


if __name__ == "__main__":
    try:
        authorize()
    except Exception as exc:
        raise SystemExit(f"Авторизация Google не завершена ({type(exc).__name__}). Проверьте настройки OAuth.") from None

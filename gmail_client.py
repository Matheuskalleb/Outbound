"""Gmail API por usuário: OAuth web, envio e leitura de threads."""
import base64
import json
import os
from email.message import EmailMessage
from email.utils import formataddr

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build

from . import store

SCOPES = [
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.readonly",
]


def _flow() -> Flow:
    return Flow.from_client_secrets_file(
        os.getenv("GOOGLE_CLIENT_SECRETS", "credentials.json"),
        scopes=SCOPES,
        redirect_uri=os.getenv("OAUTH_REDIRECT_URI"),
        autogenerate_code_verifier=False,
    )


def auth_url(user_id: int) -> str:
    url, _ = _flow().authorization_url(
        access_type="offline", prompt="consent", state=store.new_state(user_id)
    )
    return url


def finish_auth(state: str, code: str) -> int:
    user_id = store.pop_state(state)
    if not user_id:
        raise ValueError("state inválido ou expirado")
    flow = _flow()
    flow.fetch_token(code=code)
    store.set_gmail_token(user_id, flow.credentials.to_json())
    return user_id


def _creds(user_id: int) -> Credentials:
    raw = store.get_gmail_token(user_id)
    if not raw:
        raise RuntimeError("Gmail não conectado: use GET /gmail/connect")
    creds = Credentials.from_authorized_user_info(json.loads(raw), SCOPES)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        store.set_gmail_token(user_id, creds.to_json())
    if not creds.valid:
        raise RuntimeError("Token do Gmail expirou: reconecte em /gmail/connect")
    return creds


def _service(user_id: int):
    return build("gmail", "v1", credentials=_creds(user_id), cache_discovery=False)


def my_address(user_id: int) -> str:
    return _service(user_id).users().getProfile(userId="me").execute()["emailAddress"]


def send(user_id: int, to: str, subject: str, body: str, from_name: str | None = None) -> tuple[str, str]:
    """Retorna (message_id, thread_id)."""
    svc = _service(user_id)
    me = svc.users().getProfile(userId="me").execute()["emailAddress"]
    msg = EmailMessage()
    msg["To"] = to
    msg["From"] = formataddr((from_name, me)) if from_name else me
    msg["Subject"] = subject
    msg["List-Unsubscribe"] = f"<mailto:{me}?subject=remover>"
    msg.set_content(body)
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    r = svc.users().messages().send(userId="me", body={"raw": raw}).execute()
    return r["id"], r["threadId"]


def thread_messages(user_id: int, thread_id: str) -> list[dict]:
    t = (
        _service(user_id).users().threads()
        .get(userId="me", id=thread_id, format="metadata", metadataHeaders=["From"])
        .execute()
    )
    return t.get("messages", [])

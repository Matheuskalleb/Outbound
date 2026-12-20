"""Persistência em SQLite, multiusuário: tudo é escopado por user_id."""
import hashlib
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from cryptography.fernet import Fernet

from .schemas import EmailDraft, Lead


def _db_path() -> str:
    return os.getenv("DB_PATH", "drafts.db")


@contextmanager
def _conn():
    c = sqlite3.connect(_db_path())
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def _fernet() -> Fernet:
    key = os.getenv("TOKEN_ENC_KEY")
    if not key:
        raise RuntimeError("TOKEN_ENC_KEY ausente (veja .env.example)")
    return Fernet(key.encode())


def init_db() -> None:
    with _conn() as c:
        cols = {r["name"] for r in c.execute("PRAGMA table_info(drafts)")}
        if cols and "user_id" not in cols:
            raise RuntimeError(
                "Banco da fase 3/4 (sem user_id). Apague drafts.db ou use outro DB_PATH."
            )
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                api_key_hash TEXT NOT NULL UNIQUE,
                gmail_token_enc TEXT,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS drafts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                lead_json TEXT NOT NULL,
                subject TEXT NOT NULL,
                body TEXT NOT NULL,
                hook TEXT,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL,
                sent_at TEXT,
                error TEXT,
                gmail_thread_id TEXT,
                gmail_message_id TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_drafts_user ON drafts(user_id, status);
            CREATE TABLE IF NOT EXISTS suppressions (
                user_id INTEGER NOT NULL,
                email TEXT NOT NULL,
                reason TEXT,
                created_at TEXT NOT NULL,
                PRIMARY KEY (user_id, email)
            );
            CREATE TABLE IF NOT EXISTS credit_ledger (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                delta INTEGER NOT NULL,
                reason TEXT,
                ref TEXT UNIQUE,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS contacts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                vertical TEXT NOT NULL,
                name TEXT NOT NULL,
                phone TEXT, email TEXT, source TEXT, notes TEXT, city TEXT,
                src_created TEXT, src_last_contact TEXT,
                interactions INTEGER NOT NULL DEFAULT 0,
                extra_json TEXT,
                status TEXT NOT NULL DEFAULT 'novo',
                temperature TEXT, score INTEGER, reason_json TEXT, next_step TEXT,
                call_script TEXT, gatekeeper_line TEXT, whatsapp_text TEXT,
                email_subject TEXT, email_body TEXT, objections_json TEXT, flags_json TEXT,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_contacts_user ON contacts(user_id, status, temperature);
            CREATE TABLE IF NOT EXISTS oauth_states (
                state TEXT PRIMARY KEY, user_id INTEGER NOT NULL, created_at TEXT NOT NULL
            );
            """
        )


# ---------- usuários ----------
def create_user(email: str) -> tuple[int, str]:
    api_key = "oib_" + secrets.token_urlsafe(32)
    free = int(os.getenv("FREE_CREDITS", "25"))
    with _conn() as c:
        try:
            cur = c.execute(
                "INSERT INTO users (email, api_key_hash, created_at) VALUES (?,?,?)",
                (email.lower().strip(), _hash(api_key), _now()),
            )
        except sqlite3.IntegrityError:
            raise ValueError("E-mail já cadastrado")
        uid = cur.lastrowid
        c.execute(
            "INSERT INTO credit_ledger (user_id, delta, reason, created_at) VALUES (?,?,?,?)",
            (uid, free, "créditos grátis", _now()),
        )
    return uid, api_key


def user_by_api_key(key: str) -> dict | None:
    with _conn() as c:
        r = c.execute(
            "SELECT id, email, gmail_token_enc IS NOT NULL AS gmail_connected "
            "FROM users WHERE api_key_hash=?",
            (_hash(key),),
        ).fetchone()
        return dict(r) if r else None


def set_gmail_token(user_id: int, token_json: str) -> None:
    enc = _fernet().encrypt(token_json.encode()).decode()
    with _conn() as c:
        c.execute("UPDATE users SET gmail_token_enc=? WHERE id=?", (enc, user_id))


def get_gmail_token(user_id: int) -> str | None:
    with _conn() as c:
        r = c.execute("SELECT gmail_token_enc FROM users WHERE id=?", (user_id,)).fetchone()
    if not r or not r["gmail_token_enc"]:
        return None
    return _fernet().decrypt(r["gmail_token_enc"].encode()).decode()


def new_state(user_id: int) -> str:
    state = secrets.token_urlsafe(24)
    with _conn() as c:
        c.execute("INSERT INTO oauth_states VALUES (?,?,?)", (state, user_id, _now()))
    return state


def pop_state(state: str) -> int | None:
    with _conn() as c:
        r = c.execute("SELECT * FROM oauth_states WHERE state=?", (state,)).fetchone()
        if not r:
            return None
        c.execute("DELETE FROM oauth_states WHERE state=?", (state,))
    age = datetime.now(timezone.utc) - datetime.fromisoformat(r["created_at"])
    return r["user_id"] if age < timedelta(minutes=10) else None


# ---------- rascunhos ----------
def _row(r: sqlite3.Row) -> EmailDraft:
    return EmailDraft(
        id=r["id"], lead=Lead.model_validate_json(r["lead_json"]), subject=r["subject"],
        body=r["body"], hook=r["hook"], status=r["status"], created_at=r["created_at"],
        sent_at=r["sent_at"], error=r["error"], gmail_thread_id=r["gmail_thread_id"],
    )


def create(user_id: int, lead: Lead, subject: str, body: str, hook: str | None) -> EmailDraft:
    with _conn() as c:
        cur = c.execute(
            "INSERT INTO drafts (user_id, lead_json, subject, body, hook, created_at) VALUES (?,?,?,?,?,?)",
            (user_id, lead.model_dump_json(), subject, body, hook, _now()),
        )
        return _row(c.execute("SELECT * FROM drafts WHERE id=?", (cur.lastrowid,)).fetchone())


def get(user_id: int, draft_id: int) -> EmailDraft | None:
    with _conn() as c:
        r = c.execute("SELECT * FROM drafts WHERE id=? AND user_id=?", (draft_id, user_id)).fetchone()
        return _row(r) if r else None


def list_drafts(user_id: int, status: str | None = None) -> list[EmailDraft]:
    with _conn() as c:
        if status:
            rows = c.execute(
                "SELECT * FROM drafts WHERE user_id=? AND status=? ORDER BY id", (user_id, status)
            ).fetchall()
        else:
            rows = c.execute("SELECT * FROM drafts WHERE user_id=? ORDER BY id", (user_id,)).fetchall()
        return [_row(r) for r in rows]


def edit(user_id: int, draft_id: int, subject: str | None, body: str | None) -> EmailDraft | None:
    """Editar volta para 'pending'. Rascunho já enviado não pode ser editado."""
    d = get(user_id, draft_id)
    if not d:
        return None
    if d.status in {"sent", "replied", "bounced"}:
        raise ValueError("Rascunho já enviado não pode ser editado")
    with _conn() as c:
        c.execute(
            "UPDATE drafts SET subject=?, body=?, status='pending' WHERE id=? AND user_id=?",
            (subject or d.subject, body or d.body, draft_id, user_id),
        )
    return get(user_id, draft_id)


def set_status(user_id: int, draft_id: int, status: str, error: str | None = None) -> EmailDraft | None:
    with _conn() as c:
        c.execute(
            "UPDATE drafts SET status=?, error=? WHERE id=? AND user_id=?",
            (status, error, draft_id, user_id),
        )
    return get(user_id, draft_id)


def mark_sent(user_id: int, draft_id: int, thread_id: str, message_id: str) -> None:
    with _conn() as c:
        c.execute(
            "UPDATE drafts SET status='sent', sent_at=?, gmail_thread_id=?, gmail_message_id=?, error=NULL "
            "WHERE id=? AND user_id=?",
            (_now(), thread_id, message_id, draft_id, user_id),
        )


# ---------- limites ----------
def sent_today(user_id: int) -> int:
    today = datetime.now(timezone.utc).date().isoformat()
    with _conn() as c:
        return c.execute(
            "SELECT COUNT(*) FROM drafts WHERE user_id=? AND sent_at LIKE ?", (user_id, today + "%")
        ).fetchone()[0]


def first_sent_at(user_id: int) -> str | None:
    with _conn() as c:
        return c.execute(
            "SELECT MIN(sent_at) FROM drafts WHERE user_id=? AND sent_at IS NOT NULL", (user_id,)
        ).fetchone()[0]


def already_sent_to(user_id: int, email: str) -> bool:
    with _conn() as c:
        return c.execute(
            "SELECT 1 FROM drafts WHERE user_id=? AND sent_at IS NOT NULL "
            "AND LOWER(json_extract(lead_json,'$.email'))=? LIMIT 1",
            (user_id, email.lower()),
        ).fetchone() is not None


# ---------- supressão ----------
def suppress(user_id: int, email: str, reason: str) -> None:
    with _conn() as c:
        c.execute(
            "INSERT OR IGNORE INTO suppressions VALUES (?,?,?,?)",
            (user_id, email.lower().strip(), reason, _now()),
        )


def is_suppressed(user_id: int, email: str) -> bool:
    with _conn() as c:
        return c.execute(
            "SELECT 1 FROM suppressions WHERE user_id=? AND email=?", (user_id, email.lower().strip())
        ).fetchone() is not None


def list_suppressions(user_id: int) -> list[dict]:
    with _conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT email, reason, created_at FROM suppressions WHERE user_id=? ORDER BY created_at",
            (user_id,),
        )]


# ---------- créditos ----------
def credit_balance(user_id: int) -> int:
    with _conn() as c:
        return c.execute(
            "SELECT COALESCE(SUM(delta),0) FROM credit_ledger WHERE user_id=?", (user_id,)
        ).fetchone()[0]


def add_credits(user_id: int, delta: int, reason: str, ref: str | None = None) -> int | None:
    """`ref` único garante idempotência (ex.: id da sessão Stripe). Retorna None se já processado."""
    with _conn() as c:
        try:
            c.execute(
                "INSERT INTO credit_ledger (user_id, delta, reason, ref, created_at) VALUES (?,?,?,?,?)",
                (user_id, delta, reason, ref, _now()),
            )
        except sqlite3.IntegrityError:
            return None
    return credit_balance(user_id)

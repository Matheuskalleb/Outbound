"""Envio controlado (por usuário) dos rascunhos aprovados + leitura de respostas/bounces."""
import os
import random
import re
import threading
import time
from datetime import datetime, timezone

from . import gmail_client, store

_guard = threading.Lock()
_locks: dict[int, threading.Lock] = {}
_last: dict[int, dict] = {}

OPT_OUT_RE = re.compile(
    r"\b(remover|remova|remove|unsubscribe|stop|descadastrar|n[ãa]o quero)\b", re.IGNORECASE
)


def _lock(uid: int) -> threading.Lock:
    with _guard:
        return _locks.setdefault(uid, threading.Lock())


def _int(name: str, default: int) -> int:
    return int(os.getenv(name, str(default)))


def dry_run() -> bool:
    return os.getenv("DRY_RUN", "true").lower() != "false"


def is_running(uid: int) -> bool:
    return _lock(uid).locked()


def daily_limit(uid: int) -> int:
    """Aquecimento por caixa de e-mail: WARMUP_START no 1º dia, +WARMUP_STEP/dia, até DAILY_CAP."""
    first = store.first_sent_at(uid)
    days = 0
    if first:
        days = (datetime.now(timezone.utc).date() - datetime.fromisoformat(first).date()).days
    return min(_int("DAILY_CAP", 40), _int("WARMUP_START", 10) + _int("WARMUP_STEP", 5) * days)


def status(uid: int) -> dict:
    limit, sent = daily_limit(uid), store.sent_today(uid)
    return {
        "dry_run": dry_run(),
        "running": is_running(uid),
        "daily_limit": limit,
        "sent_today": sent,
        "remaining_today": max(0, limit - sent),
        "credits": store.credit_balance(uid),
        "approved_queue": len(store.list_drafts(uid, "approved")),
        "last_result": _last.get(uid),
    }


def run_batch(uid: int, max_n: int | None = None, sleep=time.sleep, send_fn=None) -> dict:
    lock = _lock(uid)
    if not lock.acquire(blocking=False):
        raise RuntimeError("Já existe um envio em andamento")
    try:
        send_fn = send_fn or (lambda to, s, b: gmail_client.send(uid, to, s, b))
        remaining = max(0, daily_limit(uid) - store.sent_today(uid))
        n = remaining if max_n is None else min(max_n, remaining)
        res = {"sent": 0, "would_send": [], "skipped": [], "failed": [], "stopped": None}
        if n == 0:
            res["stopped"] = "cota diária esgotada"
        taken = 0
        for d in store.list_drafts(uid, "approved"):
            if taken >= n:
                break
            email = (d.lead.email or "").lower()
            if not email:
                store.set_status(uid, d.id, "skipped", "lead sem e-mail")
                res["skipped"].append({"id": d.id, "why": "sem e-mail"})
                continue
            if store.is_suppressed(uid, email):
                store.set_status(uid, d.id, "skipped", "e-mail na lista de supressão")
                res["skipped"].append({"id": d.id, "why": "suprimido"})
                continue
            if store.already_sent_to(uid, email):
                store.set_status(uid, d.id, "skipped", "já enviado a este e-mail")
                res["skipped"].append({"id": d.id, "why": "duplicado"})
                continue
            if store.credit_balance(uid) < 1:
                res["stopped"] = "sem créditos"
                break
            if dry_run():
                res["would_send"].append({"id": d.id, "to": email, "subject": d.subject})
                taken += 1
                continue
            try:
                msg_id, thread_id = send_fn(email, d.subject, d.body)
                store.mark_sent(uid, d.id, thread_id, msg_id)
                store.add_credits(uid, -1, f"envio do rascunho {d.id}")
                res["sent"] += 1
            except Exception as e:
                store.set_status(uid, d.id, "failed", str(e)[:300])
                res["failed"].append({"id": d.id, "error": str(e)[:300]})
            taken += 1
            if taken < n:
                sleep(random.uniform(_int("SEND_MIN_DELAY", 45), _int("SEND_MAX_DELAY", 150)))
        _last[uid] = res
        return res
    finally:
        lock.release()


def check_inbox(uid: int, thread_fn=None, me: str | None = None) -> dict:
    thread_fn = thread_fn or (lambda tid: gmail_client.thread_messages(uid, tid))
    me = (me or gmail_client.my_address(uid)).lower()
    out = {"replied": 0, "bounced": 0, "opt_outs": 0}
    for d in store.list_drafts(uid, "sent"):
        if not d.gmail_thread_id:
            continue
        others = []
        for m in thread_fn(d.gmail_thread_id):
            h = {x["name"].lower(): x["value"].lower() for x in m.get("payload", {}).get("headers", [])}
            if me not in h.get("from", ""):
                others.append((h.get("from", ""), m.get("snippet", "")))
        if not others:
            continue
        email = (d.lead.email or "").lower()
        if any("mailer-daemon" in f or "postmaster" in f for f, _ in others):
            store.set_status(uid, d.id, "bounced")
            if email:
                store.suppress(uid, email, "bounce")
            out["bounced"] += 1
            continue
        store.set_status(uid, d.id, "replied")
        out["replied"] += 1
        # só o começo do snippet: o final costuma citar o seu próprio opt-out
        if email and any(OPT_OUT_RE.search(s[:80]) for _, s in others):
            store.suppress(uid, email, "opt-out por resposta")
            out["opt_outs"] += 1
    return out

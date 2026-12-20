"""Persistência do Modo B (contatos importados)."""
import json
from urllib.parse import quote

from .store import _conn, _now


def _row(r) -> dict:
    d = dict(r)
    for k in ("extra_json", "reason_json", "objections_json", "flags_json"):
        d[k[:-5]] = json.loads(d.pop(k)) if d.get(k) else None
    d["whatsapp_url"] = (
        f"https://wa.me/{d['phone']}?text={quote(d['whatsapp_text'])}"
        if d.get("phone") and d.get("whatsapp_text") else None
    )
    return d


def exists(c, user_id: int, phone: str | None, email: str | None) -> bool:
    if phone and c.execute("SELECT 1 FROM contacts WHERE user_id=? AND phone=?", (user_id, phone)).fetchone():
        return True
    if email and c.execute(
        "SELECT 1 FROM contacts WHERE user_id=? AND LOWER(email)=?", (user_id, email.lower())
    ).fetchone():
        return True
    return False


def insert_many(user_id: int, vertical: str, rows: list[dict], is_suppressed) -> dict:
    ins = dup = sup = 0
    with _conn() as c:
        for r in rows:
            if exists(c, user_id, r.get("phone"), r.get("email")):
                dup += 1
                continue
            status = "novo"
            if r.get("email") and is_suppressed(user_id, r["email"]):
                status = "suprimido"; sup += 1
            c.execute(
                """INSERT INTO contacts (user_id, vertical, name, phone, email, source, notes, city,
                   src_created, src_last_contact, interactions, extra_json, status, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (user_id, vertical, r["name"], r.get("phone"), r.get("email"), r.get("source"),
                 r.get("notes"), r.get("city"), r.get("src_created"), r.get("src_last_contact"),
                 r.get("interactions") or 0, json.dumps(r.get("extra") or {}, ensure_ascii=False),
                 status, _now()),
            )
            ins += 1
    return {"imported": ins, "duplicates": dup, "suppressed": sup}


def get(user_id: int, cid: int) -> dict | None:
    with _conn() as c:
        r = c.execute("SELECT * FROM contacts WHERE id=? AND user_id=?", (cid, user_id)).fetchone()
        return _row(r) if r else None


def list_contacts(user_id: int, temperature=None, status=None, limit: int = 100, ids=None) -> list[dict]:
    q, args = "SELECT * FROM contacts WHERE user_id=?", [user_id]
    if temperature:
        q += " AND temperature=?"; args.append(temperature)
    if status:
        q += " AND status=?"; args.append(status)
    if ids:
        q += f" AND id IN ({','.join('?' * len(ids))})"; args += list(ids)
    q += " ORDER BY COALESCE(score,0) DESC, id LIMIT ?"; args.append(limit)
    with _conn() as c:
        return [_row(r) for r in c.execute(q, args)]


def save_triage(user_id: int, cid: int, t: dict) -> None:
    with _conn() as c:
        c.execute(
            "UPDATE contacts SET temperature=?, score=?, reason_json=?, next_step=?, status=? "
            "WHERE id=? AND user_id=?",
            (t["temperature"], t["score"], json.dumps(t["reasons"], ensure_ascii=False), t["next_step"],
             "descartado" if t["next_step"] == "descartar" else "triado", cid, user_id),
        )


def save_prepared(user_id: int, cid: int, m: dict, flags: list[str]) -> None:
    with _conn() as c:
        c.execute(
            "UPDATE contacts SET call_script=?, gatekeeper_line=?, whatsapp_text=?, email_subject=?, "
            "email_body=?, objections_json=?, flags_json=?, status='preparado' WHERE id=? AND user_id=?",
            (m["call_script"], m["gatekeeper_line"], m["whatsapp_text"], m["email_subject"], m["email_body"],
             json.dumps(m["objections"], ensure_ascii=False), json.dumps(flags, ensure_ascii=False),
             cid, user_id),
        )


def edit_texts(user_id: int, cid: int, fields: dict) -> None:
    allowed = {"call_script", "whatsapp_text", "email_subject", "email_body"}
    sets = {k: v for k, v in fields.items() if k in allowed and v is not None}
    if not sets:
        return
    with _conn() as c:
        c.execute(
            f"UPDATE contacts SET {', '.join(k + '=?' for k in sets)} WHERE id=? AND user_id=?",
            (*sets.values(), cid, user_id),
        )


def set_status(user_id: int, cid: int, status: str) -> None:
    with _conn() as c:
        c.execute("UPDATE contacts SET status=? WHERE id=? AND user_id=?", (status, cid, user_id))

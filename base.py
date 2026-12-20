"""Modo B — Ativar sua base: importar leads, classificar temperatura, preparar abordagem."""
import csv
import io
import re
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from . import base_store, playbooks, prepare, store, triage
from .auth import current_user
from .ratelimit import limit_user
from .schemas import ContactEdit, ContactStatusIn, PrepareIn

router = APIRouter(prefix="/base", tags=["Modo B — ativar sua base"])

MAX_ROWS = 2000
ALIASES = {
    "name": ["nome", "name", "cliente", "lead", "nome_completo"],
    "phone": ["telefone", "celular", "whatsapp", "fone", "phone", "tel"],
    "email": ["email", "e_mail", "e-mail"],
    "source": ["origem", "fonte", "source", "canal"],
    "notes": ["observacoes", "observacao", "obs", "interesse", "mensagem", "notes", "detalhes"],
    "src_created": ["data", "data_cadastro", "cadastro", "criado_em", "created_at", "data_do_lead"],
    "src_last_contact": ["ultimo_contato", "ultima_interacao", "last_contact"],
    "interactions": ["interacoes", "respostas", "interactions"],
    "city": ["cidade", "city"],
}


def _key(h: str) -> str:
    h = unicodedata.normalize("NFKD", h or "").encode("ascii", "ignore").decode().lower().strip()
    return re.sub(r"[^a-z0-9]+", "_", h).strip("_")


def normalize_phone(raw: str | None) -> str | None:
    d = re.sub(r"\D", "", raw or "")
    if len(d) in (10, 11):
        d = "55" + d
    return d if len(d) in (12, 13) else None


def parse_date(raw: str | None) -> str | None:
    raw = (raw or "").strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d/%m/%y"):
        try:
            return datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def parse_csv(content: bytes) -> list[dict]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("latin-1")
    first = text.splitlines()[0] if text.strip() else ""
    delim = max([";", ",", "\t"], key=first.count)
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    lookup = {a: field for field, names in ALIASES.items() for a in names}
    rows = []
    for raw in reader:
        rec, extra = {}, {}
        for h, v in raw.items():
            field = lookup.get(_key(h))
            if field:
                rec[field] = (v or "").strip()
            elif h:
                extra[h] = (v or "").strip()
        rec["extra"] = extra
        rows.append(rec)
    return rows


def clean_row(r: dict) -> dict | None:
    phone = normalize_phone(r.get("phone"))
    email = (r.get("email") or "").strip().lower() or None
    if email and "@" not in email:
        email = None
    name = (r.get("name") or "").strip()
    if not name or not (phone or email):
        return None
    try:
        inter = int(re.sub(r"\D", "", r.get("interactions") or "") or 0)
    except ValueError:
        inter = 0
    return {
        "name": name, "phone": phone, "email": email, "source": r.get("source"),
        "notes": r.get("notes"), "city": r.get("city"),
        "src_created": parse_date(r.get("src_created")), "src_last_contact": parse_date(r.get("src_last_contact")),
        "interactions": inter, "extra": r.get("extra"),
    }


@router.post("/import")
async def import_base(file: UploadFile = File(...), vertical: str = Form(...), user: dict = Depends(current_user)):
    """CSV com cabeçalho. Colunas reconhecidas: nome, telefone, email, origem, observacoes,
    data_cadastro, ultimo_contato, interacoes, cidade (outras colunas ficam guardadas)."""
    try:
        playbooks.get(vertical)
    except ValueError as e:
        raise HTTPException(422, str(e))
    rows = parse_csv(await file.read())
    if len(rows) > MAX_ROWS:
        raise HTTPException(422, f"Máximo de {MAX_ROWS} linhas por arquivo")
    cleaned = [c for c in (clean_row(r) for r in rows) if c]
    res = base_store.insert_many(user["id"], vertical, cleaned, store.is_suppressed)
    res["ignored_invalid"] = len(rows) - len(cleaned)
    return res


@router.post("/triage")
def run_triage(force: bool = False, user: dict = Depends(current_user)):
    """Classifica contatos novos (ou todos, com force=true) em quente/morno/frio/curioso. Sem custo de IA."""
    items = base_store.list_contacts(user["id"], status=None if force else "novo", limit=MAX_ROWS)
    allowed = ("novo", "triado") if force else ("novo",)
    items = [c for c in items if c["status"] in allowed]
    for c in items:
        t = triage.triage(c, date.today())
        base_store.save_triage(user["id"], c["id"], t)
        if t["next_step"] == "descartar" and c.get("email"):
            # pediu para não ser contatado: entra na lista de supressão por e-mail
            store.suppress(user["id"], c["email"], "pediu para não ser contatado (detectado na triagem)")
    counts = Counter(base_store.get(user["id"], c["id"])["temperature"] for c in items)
    return {"classified": len(items), "by_temperature": dict(counts)}


@router.get("/contacts")
def contacts(temperature: str | None = None, status: str | None = None, limit: int = 100,
             user: dict = Depends(current_user)):
    return base_store.list_contacts(user["id"], temperature, status, min(limit, 500))


@router.post("/prepare")
def prepare_batch(body: PrepareIn, user: dict = Depends(limit_user("prepare", "RATE_COSTLY_PER_MIN", 30, 60))):
    """Gera roteiro de ligação, WhatsApp e e-mail. Custa 1 crédito por contato preparado."""
    uid = user["id"]
    if body.ids:
        items = base_store.list_contacts(uid, ids=body.ids, limit=body.limit)
    else:
        items = base_store.list_contacts(uid, temperature=body.temperature, status="triado", limit=body.limit)
    items = [c for c in items if c["status"] not in ("descartado", "suprimido")]
    if not items:
        raise HTTPException(404, "Nenhum contato elegível (importe e rode /base/triage primeiro)")
    if store.credit_balance(uid) < len(items):
        raise HTTPException(402, f"Créditos insuficientes: precisa de {len(items)}")

    def work(c):
        return c, prepare.prepare_contact(c, c["vertical"], body.empresa, body.vendedor, body.oferta)

    done, errors = [], []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = [(c, pool.submit(work, c)) for c in items]
        for c, f in futs:
            try:
                _, (m, flags) = f.result()
                base_store.save_prepared(uid, c["id"], m, flags)
                store.add_credits(uid, -1, f"preparo do contato {c['id']}")
                done.append({"id": c["id"], "name": c["name"], "flags": flags})
            except Exception as e:
                errors.append(f"{c['name']}: {e}")
    return {"prepared": done, "errors": errors, "credits": store.credit_balance(uid)}


@router.get("/{contact_id}")
def get_contact(contact_id: int, user: dict = Depends(current_user)):
    c = base_store.get(user["id"], contact_id)
    if not c:
        raise HTTPException(404, "Contato não encontrado")
    return c


@router.patch("/{contact_id}")
def edit_contact(contact_id: int, body: ContactEdit, user: dict = Depends(current_user)):
    if not base_store.get(user["id"], contact_id):
        raise HTTPException(404, "Contato não encontrado")
    base_store.edit_texts(user["id"], contact_id, body.model_dump())
    return base_store.get(user["id"], contact_id)


@router.post("/{contact_id}/status")
def set_contact_status(contact_id: int, body: ContactStatusIn, user: dict = Depends(current_user)):
    c = base_store.get(user["id"], contact_id)
    if not c:
        raise HTTPException(404, "Contato não encontrado")
    if body.status not in {"contatado", "descartado"}:
        raise HTTPException(422, "status deve ser 'contatado' ou 'descartado'")
    base_store.set_status(user["id"], contact_id, body.status)
    if body.suprimir and c.get("email"):
        store.suppress(user["id"], c["email"], "opt-out registrado no Modo B")
    return base_store.get(user["id"], contact_id)

import os
from concurrent.futures import ThreadPoolExecutor

from dotenv import load_dotenv

load_dotenv()

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Request  # noqa: E402

import logging  # noqa: E402

from . import base, billing, emailgen, gmail_client, ratelimit, sender, store  # noqa: E402
from .analyzer import analyze_site  # noqa: E402
from .auth import current_user  # noqa: E402
from .leads import find_leads  # noqa: E402
from .schemas import (  # noqa: E402
    ICP, AnalyzeIn, CheckoutIn, EditDraftIn, EmailDraft, GenerateEmailsIn,
    GenerateEmailsOut, Lead, LeadsIn, PipelineIn, SignupIn,
)

app = FastAPI(title="Outbound IA", version="0.5.0")
store.init_db()
app.include_router(base.router)

User = Depends(current_user)
Costly = Depends(ratelimit.limit_user("costly", "RATE_COSTLY_PER_MIN", 30, 60))  # rotas que gastam IA/dados

if not os.getenv("INVITE_CODE"):
    logging.getLogger("uvicorn.error").warning(
        "INVITE_CODE não definido: /signup está aberto a qualquer pessoa e concede créditos grátis."
    )


@app.get("/health")
def health():
    return {"ok": True}


# ---------- Conta ----------
@app.post("/signup")
def signup(body: SignupIn, _rl: None = Depends(ratelimit.limit_ip("signup", "RATE_SIGNUP_PER_HOUR", 5, 3600))):
    """Devolve a API key UMA vez. Guarde-a: só o hash fica no banco."""
    invite = os.getenv("INVITE_CODE")
    if invite and body.invite_code != invite:
        raise HTTPException(403, "Código de convite inválido")
    if "@" not in body.email:
        raise HTTPException(422, "e-mail inválido")
    try:
        uid, key = store.create_user(body.email)
    except ValueError as e:
        raise HTTPException(409, str(e))
    return {"user_id": uid, "api_key": key, "credits": store.credit_balance(uid)}


@app.get("/me")
def me(user: dict = User):
    return {**user, "credits": store.credit_balance(user["id"])}


# ---------- Gmail ----------
@app.get("/gmail/connect")
def gmail_connect(user: dict = User):
    return {"url": gmail_client.auth_url(user["id"])}


@app.get("/gmail/callback")
def gmail_callback(state: str, code: str):
    try:
        gmail_client.finish_auth(state, code)
    except Exception as e:
        raise HTTPException(400, f"Falha ao conectar o Gmail: {e}")
    return {"connected": True}


# ---------- Fases 1 e 2 ----------
@app.post("/analyze", response_model=ICP)
def analyze(body: AnalyzeIn, user: dict = Costly):
    try:
        return analyze_site(str(body.url))
    except Exception as e:
        raise HTTPException(502, f"Falha ao analisar o site: {e}")


@app.post("/leads", response_model=list[Lead])
def leads(body: LeadsIn, user: dict = Costly):
    try:
        return find_leads(body.icp, body.limit)
    except Exception as e:
        raise HTTPException(502, f"Falha ao buscar leads: {e}")


@app.post("/pipeline")
def pipeline(body: PipelineIn, user: dict = Costly):
    icp = analyze(AnalyzeIn(url=body.url), user)
    return {"icp": icp, "leads": leads(LeadsIn(icp=icp, limit=body.limit), user)}


# ---------- Fase 3: e-mails com revisão manual ----------
@app.post("/emails/generate", response_model=GenerateEmailsOut)
def generate_emails(body: GenerateEmailsIn, user: dict = Costly):
    if len(body.leads) > 100:
        raise HTTPException(422, "Máximo de 100 leads por chamada")

    def work(lead: Lead):
        return emailgen.generate_email(
            body.icp, lead, body.sender_name, body.sender_company, body.language, body.opt_out_text
        )

    drafts: list[EmailDraft] = []
    errors: list[str] = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [(l, pool.submit(work, l)) for l in body.leads]
        for lead, fut in futures:
            try:
                out = fut.result()
                drafts.append(store.create(user["id"], lead, out["subject"], out["body"], out["hook"]))
            except Exception as e:
                errors.append(f"{lead.name} ({lead.company}): {e}")
    return GenerateEmailsOut(drafts=drafts, errors=errors)


@app.get("/emails", response_model=list[EmailDraft])
def list_emails(status: str | None = None, user: dict = User):
    valid = {"pending", "approved", "rejected", "sent", "failed", "replied", "bounced", "skipped"}
    if status and status not in valid:
        raise HTTPException(422, "status inválido")
    return store.list_drafts(user["id"], status)


@app.patch("/emails/{draft_id}", response_model=EmailDraft)
def edit_email(draft_id: int, body: EditDraftIn, user: dict = User):
    try:
        d = store.edit(user["id"], draft_id, body.subject, body.body)
    except ValueError as e:
        raise HTTPException(409, str(e))
    if not d:
        raise HTTPException(404, "Rascunho não encontrado")
    return d


@app.post("/emails/{draft_id}/approve", response_model=EmailDraft)
def approve_email(draft_id: int, user: dict = User):
    d = store.get(user["id"], draft_id)
    if not d:
        raise HTTPException(404, "Rascunho não encontrado")
    if not d.lead.email:
        raise HTTPException(422, "Lead sem e-mail: não dá para aprovar para envio")
    if store.is_suppressed(user["id"], d.lead.email):
        raise HTTPException(422, "E-mail na lista de supressão")
    if d.status in {"sent", "replied", "bounced"}:
        raise HTTPException(409, "Rascunho já enviado")
    return store.set_status(user["id"], draft_id, "approved")


@app.post("/emails/{draft_id}/reject", response_model=EmailDraft)
def reject_email(draft_id: int, user: dict = User):
    if not store.get(user["id"], draft_id):
        raise HTTPException(404, "Rascunho não encontrado")
    return store.set_status(user["id"], draft_id, "rejected")


# ---------- Fase 4: envio ----------
@app.get("/send/status")
def send_status(user: dict = User):
    return sender.status(user["id"])


@app.post("/send/run")
def send_run(background: BackgroundTasks, max_n: int | None = None, user: dict = User):
    uid = user["id"]
    if sender.is_running(uid):
        raise HTTPException(409, "Já existe um envio em andamento")
    if sender.dry_run():
        return sender.run_batch(uid, max_n)
    if not user["gmail_connected"]:
        raise HTTPException(422, "Conecte o Gmail primeiro: GET /gmail/connect")
    background.add_task(sender.run_batch, uid, max_n)
    return {"started": True, "status": sender.status(uid)}


@app.post("/inbox/check")
def inbox_check(user: dict = User):
    try:
        return sender.check_inbox(user["id"])
    except Exception as e:
        raise HTTPException(502, f"Falha ao ler o Gmail: {e}")


@app.get("/suppressions")
def suppressions(user: dict = User):
    return store.list_suppressions(user["id"])


@app.post("/suppressions")
def add_suppression(body: dict, user: dict = User):
    email = (body.get("email") or "").strip()
    if "@" not in email:
        raise HTTPException(422, "e-mail inválido")
    store.suppress(user["id"], email, body.get("reason") or "manual")
    return {"ok": True}


# ---------- Fase 5: créditos e Stripe ----------
@app.get("/credits")
def credits(user: dict = User):
    return {"balance": store.credit_balance(user["id"])}


@app.get("/billing/packs")
def packs():
    return billing.PACKS


@app.post("/billing/checkout")
def checkout(body: CheckoutIn, user: dict = User):
    try:
        return {"url": billing.create_checkout(user["id"], body.pack, body.success_url, body.cancel_url)}
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.post("/stripe/webhook")
async def stripe_webhook(request: Request, stripe_signature: str | None = Header(default=None)):
    payload = await request.body()
    try:
        event = billing.verify_event(payload, stripe_signature)
    except Exception:
        raise HTTPException(400, "assinatura inválida")
    return {"result": billing.handle_event(event)}


@app.post("/admin/credits/grant")
def grant_credits(body: dict, x_admin_token: str | None = Header(default=None)):
    token = os.getenv("ADMIN_TOKEN")
    if not token or x_admin_token != token:
        raise HTTPException(403, "ADMIN_TOKEN ausente ou incorreto")
    amount = int(body.get("amount", 0))
    if amount <= 0:
        raise HTTPException(422, "amount deve ser > 0")
    bal = store.add_credits(int(body["user_id"]), amount, body.get("reason") or "concessão manual")
    return {"balance": bal}

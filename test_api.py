import os
from datetime import date
from pathlib import Path

import pytest

from app import base, billing, emailgen, playbooks, prepare, ratelimit, sender, store, triage
from app.netguard import UnsafeURL, assert_public_url

EXEMPLO = Path(__file__).parent.parent / "exemplos" / "leads_consorcio.csv"
ICP = {"product_summary": "x", "value_proposition": "y"}


def _leads(*emails):
    return [{"name": f"L{i}", "title": "CEO", "company": "C", "email": e} for i, e in enumerate(emails)]


@pytest.fixture
def fake_email(monkeypatch):
    monkeypatch.setattr(emailgen, "generate_email", lambda *a, **k: {"subject": "Oi", "body": "corpo", "hook": None})


# ---------- autenticação e isolamento ----------
def test_auth_required(client):
    assert client.get("/emails").status_code == 401
    assert client.get("/emails", headers={"X-API-Key": "falsa"}).status_code == 401


def test_signup_duplicate(client):
    body = {"email": "dup@t.test"}
    assert client.post("/signup", json=body).status_code == 200
    assert client.post("/signup", json=body).status_code == 409


def test_isolation_between_users(client, make_user, fake_email):
    _, ha = make_user(); _, hb = make_user()
    d = client.post("/emails/generate", headers=ha, json={"icp": ICP, "leads": _leads("a@x.com"),
                    "sender_name": "M", "sender_company": "Z"}).json()["drafts"][0]
    assert client.get("/emails", headers=hb).json() == []
    assert client.post(f"/emails/{d['id']}/approve", headers=hb).status_code == 404


# ---------- envio, créditos, supressão ----------
def test_send_credits_dedup_suppression(client, make_user, fake_email, monkeypatch):
    uid, h = make_user()
    ds = client.post("/emails/generate", headers=h, json={"icp": ICP,
        "leads": _leads("a@x.com", "b@x.com", "a@x.com", "c@x.com"), "sender_name": "M", "sender_company": "Z"}).json()["drafts"]
    store.suppress(uid, "c@x.com", "teste")
    for d in ds:
        client.post(f"/emails/{d['id']}/approve", headers=h)
    monkeypatch.setenv("DRY_RUN", "false")
    sent = []
    r = sender.run_batch(uid, sleep=lambda s: None, send_fn=lambda to, s, b: (sent.append(to), (f"m{to}", f"t{to}"))[1])
    assert sorted(sent) == ["a@x.com", "b@x.com"]          # duplicado e suprimido não saem
    assert r["sent"] == 2 and store.credit_balance(uid) == 3  # 5 grátis - 2


def test_dry_run_does_not_spend(client, make_user, fake_email):
    uid, h = make_user()
    d = client.post("/emails/generate", headers=h, json={"icp": ICP, "leads": _leads("z@x.com"),
        "sender_name": "M", "sender_company": "Z"}).json()["drafts"][0]
    client.post(f"/emails/{d['id']}/approve", headers=h)
    r = client.post("/send/run", headers=h).json()
    assert len(r["would_send"]) == 1 and store.credit_balance(uid) == 5


def test_inbox_bounce_and_optout(client, make_user, fake_email, monkeypatch):
    uid, h = make_user()
    ds = client.post("/emails/generate", headers=h, json={"icp": ICP, "leads": _leads("a@x.com", "b@x.com"),
        "sender_name": "M", "sender_company": "Z"}).json()["drafts"]
    for d in ds:
        client.post(f"/emails/{d['id']}/approve", headers=h)
    monkeypatch.setenv("DRY_RUN", "false")
    sender.run_batch(uid, sleep=lambda s: None, send_fn=lambda to, s, b: (f"m{to}", f"t{to}"))
    me = {"payload": {"headers": [{"name": "From", "value": "me@meu.com"}]}, "snippet": "oi"}
    def thread(tid):
        if tid == "ta@x.com":
            return [me, {"payload": {"headers": [{"name": "From", "value": "MAILER-DAEMON@g.com"}]}, "snippet": "x"}]
        return [me, {"payload": {"headers": [{"name": "From", "value": "b@x.com"}]}, "snippet": "Pode remover"}]
    out = sender.check_inbox(uid, thread_fn=thread, me="me@meu.com")
    assert out == {"replied": 1, "bounced": 1, "opt_outs": 1}
    assert store.is_suppressed(uid, "a@x.com") and store.is_suppressed(uid, "b@x.com")


# ---------- Stripe ----------
def test_webhook_idempotent_and_pix_async(client, make_user):
    uid, _ = make_user()
    ev = lambda t, ps: {"type": t, "data": {"object": {"id": "cs_t1", "payment_status": ps,
        "metadata": {"user_id": str(uid), "credits": "100"}}}}
    assert billing.handle_event(ev("checkout.session.completed", "unpaid")) == "not_paid"
    assert billing.handle_event(ev("checkout.session.async_payment_succeeded", "paid")) == "credited"
    assert billing.handle_event(ev("checkout.session.async_payment_succeeded", "paid")) == "duplicate"
    assert store.credit_balance(uid) == 105


def test_webhook_rejects_bad_signature(client):
    assert client.post("/stripe/webhook", content=b"{}", headers={"stripe-signature": "x"}).status_code == 400


# ---------- Modo B ----------
def test_modo_b_flow(client, make_user, monkeypatch):
    uid, h = make_user()
    files = {"file": ("l.csv", EXEMPLO.read_bytes())}
    r = client.post("/base/import", headers=h, files=files, data={"vertical": "consorcio"}).json()
    assert r["imported"] == 6 and r["duplicates"] == 1 and r["ignored_invalid"] == 1
    assert client.post("/base/import", headers=h, files={"file": ("l.csv", EXEMPLO.read_bytes())},
                       data={"vertical": "xyz"}).status_code == 422
    t = client.post("/base/triage", headers=h).json()
    assert t["classified"] == 6
    assert any(s["email"] == "elisa@exemplo.test" for s in client.get("/suppressions", headers=h).json())
    elisa = [c for c in client.get("/base/contacts", headers=h).json() if c["name"].startswith("Elisa")][0]
    assert client.post("/base/prepare", headers=h, json={"empresa": "Z", "vendedor": "M", "oferta": "x",
                       "ids": [elisa["id"]]}).status_code == 404  # descartado não é preparado

    monkeypatch.setattr(prepare, "generate_materials", lambda *a, **k: {
        "call_script": "Temos contemplação garantida", "gatekeeper_line": "g", "whatsapp_text": "ok",
        "email_subject": "s", "email_body": "e", "objections": []})
    alvo = [c for c in client.get("/base/contacts", headers=h).json() if c["status"] == "triado"][0]
    p = client.post("/base/prepare", headers=h, json={"empresa": "Z", "vendedor": "M", "oferta": "x", "ids": [alvo["id"]]}).json()
    assert p["prepared"][0]["flags"], "guardrail deveria sinalizar 'garantida'"
    assert store.credit_balance(uid) == 4


def test_triage_rules():
    hoje = date(2026, 12, 18)
    quente = triage.triage({"notes": "Quero uma simulação", "source": "Indicação", "src_created": "2026-12-17",
                            "phone": "5511900000001", "email": "a@a.com", "interactions": 1}, hoje)
    assert quente["temperature"] == "quente" and quente["reasons"]
    assert triage.triage({"notes": "só estou olhando", "src_created": "2026-12-15", "phone": "5511900000001"}, hoje)["temperature"] == "curioso"
    assert triage.triage({"notes": "não tenho interesse", "phone": "5511900000001"}, hoje)["next_step"] == "descartar"
    assert triage.triage({"source": "Lista fria", "src_created": "2026-01-01", "email": "a@a.com"}, hoje)["temperature"] == "frio"


def test_csv_parsing_and_phone():
    assert base.normalize_phone("(11) 90000-0001") == "5511900000001"
    assert base.normalize_phone("123") is None
    rows = base.parse_csv("Nome;Telefone;Observações\nAna;11900000001;quero\n".encode("utf-8"))
    assert rows[0]["name"] == "Ana" and rows[0]["notes"] == "quero"


def test_guardrails():
    assert playbooks.check_guardrails("investimentos", {"email": "Rentabilidade garantida de 12% ao mês"})
    assert not playbooks.check_guardrails("consorcio", {"email": "Posso apresentar algumas opções de carta?"})


# ---------- segurança ----------
@pytest.mark.parametrize("url", ["http://127.0.0.1/", "http://10.0.0.5/x", "http://169.254.169.254/latest/meta-data",
                                 "http://[::1]/", "file:///etc/passwd", "ftp://example.com", "http://0.0.0.0/"])
def test_netguard_blocks_internal(url):
    with pytest.raises(UnsafeURL):
        assert_public_url(url)


def test_netguard_allows_public_ip():
    assert_public_url("https://93.184.216.34/")


def test_ratelimit_window():
    key = ("t", "ip")
    assert all(ratelimit._allow(key, 3, 60) for _ in range(3))
    assert ratelimit._allow(key, 3, 60) is False


def test_signup_rate_limited(client, monkeypatch):
    monkeypatch.setenv("RATE_SIGNUP_PER_HOUR", "2")
    ratelimit._hits.clear()
    codes = [client.post("/signup", json={"email": f"rl{i}{os.urandom(3).hex()}@t.test"}).status_code for i in range(3)]
    assert codes == [200, 200, 429]
    ratelimit._hits.clear()

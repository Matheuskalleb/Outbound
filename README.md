# Outbound IA — MVP fases 1 a 5 (base)

URL do site -> ICP (Claude) -> leads (Apollo/mock) -> e-mails personalizados com revisão
manual -> envio pelo Gmail -> respostas/bounces -> créditos pagos via Stripe. Multiusuário.

Veja `VALIDATION.md` para o roteiro de validação com envios reais.

## Rodar
    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    cp .env.example .env     # preencha ANTHROPIC_API_KEY e TOKEN_ENC_KEY (comando no arquivo)
    uvicorn app.main:app --reload       # docs: http://localhost:8000/docs

Atenção: o schema do banco mudou na fase 5. Se você tem um `drafts.db` das fases 3/4, apague-o.

## Fluxo (todas as rotas, exceto as marcadas, exigem header X-API-Key)
1. `POST /signup {email, invite_code}` (sem key) -> devolve sua API key UMA vez
2. `GET /gmail/connect` -> abra a URL, autorize; o Google volta em `/gmail/callback`
3. `POST /pipeline {url, limit}` -> ICP + leads
4. `POST /emails/generate` -> rascunhos (nada é enviado)
5. `GET /emails?status=pending`, `PATCH /emails/{id}`, `POST /emails/{id}/approve|reject`
6. `POST /send/run` -> com DRY_RUN=true só simula; false envia de verdade (background)
7. `POST /inbox/check` -> detecta respostas/bounces; opt-outs entram na supressão
8. `GET /billing/packs`, `POST /billing/checkout` -> Stripe; webhook em `POST /stripe/webhook`

## Setup do Gmail (OAuth "Web application")
Google Cloud: ative a Gmail API, crie credenciais OAuth do tipo Web, adicione
`OAUTH_REDIRECT_URI` como URI autorizada e salve o JSON como `credentials.json`.
Em dev local (http) use `OAUTHLIB_INSECURE_TRANSPORT=1`. Em modo "Testing" o token expira em 7 dias.

## Stripe
Preços em `app/billing.py` são PLACEHOLDERS. Aponte o webhook para `/stripe/webhook`
(evento `checkout.session.completed`) e coloque o segredo em `STRIPE_WEBHOOK_SECRET`.
O crédito é idempotente pelo id da sessão.

## Ainda NÃO existe
Painel web, follow-ups automáticos, verificação de e-mail no signup, rate limit por usuário,
cobrança dos custos de Claude/Apollo (só o envio consome créditos), reembolsos, logs/monitoramento.

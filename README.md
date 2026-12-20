# Outbound IA — MVP fases 1 a 5 (base) + Modo B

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
Pix (provisório): ativo por padrão em `STRIPE_PAYMENT_METHODS=card,pix`. Habilite também os eventos
`checkout.session.async_payment_succeeded` e `async_payment_failed` no webhook.
Planilha de custos: `custo-por-email.xlsx` (premissas em amarelo precisam de confirmação).

## Modo B — ativar sua base (consórcio, imobiliária, autos, investimentos etc.)
    POST /base/import   (arquivo CSV + vertical)   # veja exemplos/leads_consorcio.csv
    POST /base/triage                              # quente/morno/frio/curioso, com a explicação da nota
    POST /base/prepare  {empresa, vendedor, oferta, temperature|ids, limit}
    GET  /base/contacts?temperature=quente         # roteiro 30 s, fala de secretária, WhatsApp, e-mail
    GET  /base/{id}                                # inclui whatsapp_url (WhatsApp assistido: você envia)
    PATCH /base/{id}  |  POST /base/{id}/status {status: contatado|descartado, suprimir}
- A triagem usa regras transparentes (sem IA). Os pesos são um ponto de partida: calibre com resultados reais.
- Preparar um contato custa 1 crédito. Os avisos de guardrail ("contemplação garantida", "rentabilidade
  garantida" etc.) aparecem em `flags`: revise antes de usar. As listas em `app/playbooks.py` precisam de
  validação jurídica.
- Quem pede para não ser contatado vai para a lista de supressão por e-mail. Contatos só com telefone
  são marcados como descartados, mas a supressão por telefone ainda NÃO existe.
- Nada é enviado automaticamente: ligação e WhatsApp são feitos por você.

## Testes
    pip install -r requirements-dev.txt
    pytest -q          # 22 testes; não usam rede nem chaves reais

## Antes de publicar no GitHub
1. `git status`: confirme que `.env`, `credentials.json`, `token*.json` e `*.db` NÃO aparecem (o `.gitignore` já cobre).
2. Se alguma chave já foi commitada, apagar o arquivo não basta: o histórico guarda. Gere uma chave nova.
3. Mantenha o repositório privado e ative o "secret scanning" nas configurações do GitHub.
4. Antes de expor a API na internet: HTTPS, `INVITE_CODE` e `ADMIN_TOKEN` fortes, `TRUST_PROXY=true`
   só atrás de um proxy seu. O limite de requisições é em memória (1 processo); com mais processos, use Redis.

## Ainda NÃO existe
Painel web, follow-ups automáticos, verificação de e-mail no signup, rate limit por usuário,
cobrança dos custos de Claude/Apollo (só o envio consome créditos), reembolsos, logs/monitoramento.

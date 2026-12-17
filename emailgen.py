"""Fase 3: gera 1 e-mail personalizado por lead (Claude)."""
import os

from anthropic import Anthropic

from .analyzer import MODEL, _parse_json, fetch_site_text
from .schemas import ICP, Lead

SYSTEM = """Você escreve e-mails de cold outreach B2B curtos e honestos.
Regras:
- Máximo 110 palavras. Um único CTA, de baixo atrito (pergunta simples).
- Use SOMENTE fatos presentes no contexto fornecido. Nunca invente clientes,
  métricas, notícias ou elogios que não estejam no contexto.
- "hook" = o fato específico do site da empresa do lead que você usou.
  Se o contexto não tiver nada útil, use hook=null e escreva um e-mail
  simples e direto, sem fingir que pesquisou a empresa.
- Tom humano, sem jargão de marketing, sem emojis, sem exclamações.
- Não inclua assinatura nem texto de opt-out (o sistema adiciona).
- Escreva no idioma pedido.
Responda APENAS com JSON: {"hook": str|null, "subject": str, "body": str}"""

DEFAULT_OPT_OUT = {
    "en": "If this isn't relevant, just reply \"remove\" and I won't write again.",
    "pt-BR": "Se não fizer sentido, é só responder \"remover\" e não escrevo mais.",
}


def _company_context(lead: Lead) -> str:
    if not lead.company_domain:
        return ""
    try:
        return fetch_site_text(f"https://{lead.company_domain}")[:3000]
    except Exception:
        return ""


def generate_email(
    icp: ICP,
    lead: Lead,
    sender_name: str,
    sender_company: str,
    language: str = "en",
    opt_out_text: str | None = None,
) -> dict:
    context = _company_context(lead)
    user = (
        f"Idioma: {language}\n"
        f"Remetente: {sender_name} ({sender_company})\n"
        f"O que o remetente vende: {icp.product_summary}\n"
        f"Proposta de valor: {icp.value_proposition}\n"
        f"Dores do ICP: {'; '.join(icp.pains)}\n\n"
        f"Lead: {lead.name}, {lead.title} na {lead.company}\n"
        f"Site da empresa do lead (pode estar vazio):\n{context or '(indisponível)'}"
    )
    client = Anthropic()
    msg = client.messages.create(
        model=MODEL,
        max_tokens=700,
        system=SYSTEM,
        messages=[{"role": "user", "content": user}],
    )
    raw = "".join(b.text for b in msg.content if b.type == "text")
    data = _parse_json(raw)

    opt_out = opt_out_text or DEFAULT_OPT_OUT.get(language, DEFAULT_OPT_OUT["en"])
    body = f"{data['body'].strip()}\n\n{sender_name}\n{sender_company}\n\n{opt_out}"
    return {"subject": data["subject"].strip(), "body": body, "hook": data.get("hook")}

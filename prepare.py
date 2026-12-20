"""Gera roteiro de ligação (30 s), WhatsApp e e-mail para um contato, com guardrails da vertical."""
from anthropic import Anthropic

from . import playbooks
from .analyzer import MODEL, _parse_json

SYSTEM = """Você ajuda vendedores brasileiros a abordar leads que JÁ estão na base deles.
Escreva em português do Brasil, tom humano, sem emojis nem exclamações em excesso.
Regras:
- Use SOMENTE fatos presentes nos dados do lead. Não invente interesse, valores, prazos ou taxas.
- Siga o tom e a regra extra da vertical. Nunca use promessas de resultado ou de aprovação.
- call_script: abertura para os primeiros 30 segundos da ligação (até 90 palavras), terminando com
  um convite para uma conversa curta.
- gatekeeper_line: uma frase curta para quando atender uma secretária/outra pessoa (sem revelar detalhes
  comerciais, sem mentir sobre quem você é).
- whatsapp: até 60 palavras, uma pergunta simples no final.
- email_subject e email_body: até 110 palavras, um único pedido.
- objections: até 3 respostas curtas para as objeções informadas.
- Não inclua assinatura nem texto de descadastro (o sistema adiciona).
Responda APENAS com JSON:
{"call_script": str, "gatekeeper_line": str, "whatsapp": str, "email_subject": str,
 "email_body": str, "objections": [{"objection": str, "reply": str}]}"""

OPT_OUT = "Se preferir não receber mais contato, é só me avisar e eu paro por aqui."


def generate_materials(contact: dict, vertical: str, empresa: str, vendedor: str, oferta: str) -> dict:
    pb = playbooks.get(vertical)
    user = (
        f"Vertical: {pb['nome']} | Tom: {pb['tom']}\nObjetivo: {pb['objetivo']}\n"
        f"Regra extra: {pb['regra_extra']}\nObjeções comuns: {'; '.join(pb['objecoes'])}\n\n"
        f"Quem fala: {vendedor} da {empresa}\nO que é oferecido: {oferta}\n\n"
        f"Lead: {contact['name']} | cidade: {contact.get('city') or 'n/d'} | origem: {contact.get('source') or 'n/d'}\n"
        f"Observações do lead: {contact.get('notes') or 'n/d'}\n"
        f"Temperatura: {contact.get('temperature')} (nota {contact.get('score')})"
    )
    msg = Anthropic().messages.create(
        model=MODEL, max_tokens=1000, system=SYSTEM, messages=[{"role": "user", "content": user}]
    )
    data = _parse_json("".join(b.text for b in msg.content if b.type == "text"))
    return {
        "call_script": data["call_script"].strip(),
        "gatekeeper_line": data["gatekeeper_line"].strip(),
        "whatsapp_text": f"{data['whatsapp'].strip()}\n\n{OPT_OUT}",
        "email_subject": data["email_subject"].strip(),
        "email_body": f"{data['email_body'].strip()}\n\n{vendedor}\n{empresa}\n\n{OPT_OUT}",
        "objections": data.get("objections", [])[:3],
    }


def prepare_contact(contact: dict, vertical: str, empresa: str, vendedor: str, oferta: str) -> tuple[dict, list[str]]:
    m = generate_materials(contact, vertical, empresa, vendedor, oferta)
    flags = playbooks.check_guardrails(vertical, {
        "roteiro": m["call_script"], "whatsapp": m["whatsapp_text"], "email": m["email_body"],
        "objecoes": " ".join(o.get("reply", "") for o in m["objections"]),
    })
    return m, flags

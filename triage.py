"""Triagem de temperatura por regras transparentes (sem custo de IA).
Os pesos são um ponto de partida: calibre com os seus resultados reais."""
import re
import unicodedata
from datetime import date

INTENT = re.compile(
    r"\b(quero|gostaria|simul\w*|proposta|valor|parcela\w*|credito|carta|comprar|contratar|urgente|"
    r"orcamento|preco|reuniao|agendar|ligar|retorn\w*)\b")
CURIOUS = re.compile(
    r"(so (estou )?(olhando|conhecendo|vendo)|apenas (olhando|pesquisando|conhecendo)|pesquisando|"
    r"sem pressa|curiosidade|talvez (no futuro|mais pra frente|ano que vem))")
NOT_INTERESTED = re.compile(
    r"(nao tenho interesse|nao quero|sem interesse|remover|pare de|descadastr\w*|nao me ligue|nao entre em contato)")


def _norm(text: str | None) -> str:
    t = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return t


def _days_since(iso: str | None, today: date) -> int | None:
    if not iso:
        return None
    try:
        return (today - date.fromisoformat(iso[:10])).days
    except ValueError:
        return None


def triage(c: dict, today: date | None = None) -> dict:
    today = today or date.today()
    text = _norm(c.get("notes"))
    src = _norm(c.get("source"))
    score, why = 20, ["base 20"]

    if NOT_INTERESTED.search(text):
        return {"temperature": "frio", "score": 0, "next_step": "descartar",
                "reasons": ["pediu para não ser contatado / sem interesse"]}

    age = _days_since(c.get("src_created"), today)
    if age is not None:
        for limit, pts in ((2, 25), (7, 20), (30, 10), (90, 0)):
            if age <= limit:
                score += pts; why.append(f"cadastro há {age} dia(s): {pts:+d}"); break
        else:
            score -= 10; why.append(f"cadastro há {age} dias: -10")

    intent = bool(INTENT.search(text))
    curious = bool(CURIOUS.search(text))
    if intent:
        score += 25; why.append("demonstrou intenção de compra nas observações: +25")
    if curious:
        score -= 10 if intent else 20
        why.append("disse que está só olhando/pesquisando: " + ("-10" if intent else "-20"))

    if (c.get("interactions") or 0) > 0:
        score += 15; why.append("já interagiu/respondeu: +15")
    if c.get("phone"):
        score += 10; why.append("tem telefone: +10")
    if c.get("email"):
        score += 5; why.append("tem e-mail: +5")
    if re.search(r"indic|parceir", src):
        score += 15; why.append("veio por indicação/parceiro: +15")
    elif re.search(r"anunc|meta|google|ads|formul|portal|site", src):
        score += 5; why.append("veio de anúncio/portal/formulário: +5")
    elif re.search(r"lista fria|base comprada", src):
        score -= 10; why.append("lista fria: -10")

    score = max(0, min(100, score))
    if curious and not intent:
        temp = "curioso"
    elif score >= 65:
        temp = "quente"
    elif score >= 40:
        temp = "morno"
    else:
        temp = "frio"

    has_phone = bool(c.get("phone"))
    nxt = {
        "quente": "ligar agora (roteiro de 30 s)" if has_phone else "enviar e-mail hoje",
        "morno": "WhatsApp assistido hoje" if has_phone else "enviar e-mail",
        "curioso": "enviar material leve, sem pressão",
        "frio": "nutrir por e-mail e reavaliar em 30 dias",
    }[temp]
    return {"temperature": temp, "score": score, "next_step": nxt, "reasons": why}

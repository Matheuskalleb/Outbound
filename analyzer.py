"""Fase 1: URL do site -> perfil do negócio + ICP (via Claude)."""
import json
import os
import re

import httpx
from anthropic import Anthropic
from bs4 import BeautifulSoup

from .schemas import ICP

MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
MAX_CHARS = 12_000

SYSTEM = """Você é um analista de vendas B2B. Dado o texto de um site de SaaS,
extraia o perfil do negócio e defina o ICP (cliente ideal) para outbound.
Responda APENAS com JSON válido, sem texto extra, neste formato:
{
  "product_summary": str,
  "value_proposition": str,
  "pains": [str],
  "target_titles": [str],          // cargos decisores, em inglês
  "target_industries": [str],
  "company_size_ranges": [str],    // formato "min,max", ex: "11,50"
  "keywords": [str]
}
Baseie-se só no texto fornecido. Não invente clientes ou métricas."""


def fetch_site_text(url: str) -> str:
    headers = {"User-Agent": "Mozilla/5.0 (compatible; OutboundIA/0.1)"}
    r = httpx.get(url, headers=headers, timeout=15, follow_redirects=True)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    title = soup.title.string.strip() if soup.title and soup.title.string else ""
    text = " ".join(soup.get_text(" ").split())
    return f"TITLE: {title}\n\n{text}"[:MAX_CHARS]


def _parse_json(raw: str) -> dict:
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        if not m:
            raise ValueError("Resposta da IA sem JSON válido")
        return json.loads(m.group(0))


def analyze_site(url: str) -> ICP:
    text = fetch_site_text(url)
    client = Anthropic()  # lê ANTHROPIC_API_KEY
    msg = client.messages.create(
        model=MODEL,
        max_tokens=1200,
        system=SYSTEM,
        messages=[{"role": "user", "content": f"URL: {url}\n\n{text}"}],
    )
    raw = "".join(b.text for b in msg.content if b.type == "text")
    return ICP(**_parse_json(raw))

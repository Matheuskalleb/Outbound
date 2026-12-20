"""Conversão USD -> BRL. Referência padrão: R$ 5,77 (fechamento de 16/12/2026).
Atualize FX_USD_BRL no .env, ou use live=True para consultar a cotação (AwesomeAPI)."""
import os

import httpx

DEFAULT_RATE = 5.77


def rate(live: bool = False) -> float:
    if live:
        try:
            r = httpx.get("https://economia.awesomeapi.com.br/json/last/USD-BRL", timeout=5)
            return float(r.json()["USDBRL"]["bid"])
        except Exception:
            pass  # cai para a taxa configurada
    return float(os.getenv("FX_USD_BRL", DEFAULT_RATE))


def usd_to_brl(usd: float, live: bool = False) -> float:
    return round(usd * rate(live), 2)

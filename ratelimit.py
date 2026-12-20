"""Limite de requisições em memória (processo único). Em produção com vários processos, use Redis."""
import os
import threading
import time
from collections import defaultdict, deque

from fastapi import Depends, HTTPException, Request

from .auth import current_user

_hits: dict = defaultdict(deque)
_lock = threading.Lock()


def _allow(key, limit: int, window: float) -> bool:
    now = time.monotonic()
    with _lock:
        q = _hits[key]
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True


def _client_ip(request: Request) -> str:
    # só confie em X-Forwarded-For se estiver atrás de um proxy seu (TRUST_PROXY=true)
    if os.getenv("TRUST_PROXY", "false").lower() == "true":
        xff = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        if xff:
            return xff
    return request.client.host if request.client else "?"


def limit_ip(name: str, env: str, default: int, window: float):
    def dep(request: Request):
        if not _allow((name, _client_ip(request)), int(os.getenv(env, default)), window):
            raise HTTPException(429, "Muitas requisições. Tente novamente mais tarde.")
    return dep


def limit_user(name: str, env: str, default: int, window: float):
    def dep(user: dict = Depends(current_user)):
        if not _allow((name, user["id"]), int(os.getenv(env, default)), window):
            raise HTTPException(429, "Limite de uso atingido. Aguarde um minuto.")
        return user
    return dep

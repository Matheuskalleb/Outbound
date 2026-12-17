from fastapi import Header, HTTPException

from . import store


def current_user(x_api_key: str | None = Header(default=None)) -> dict:
    if not x_api_key:
        raise HTTPException(401, "Header X-API-Key ausente")
    user = store.user_by_api_key(x_api_key)
    if not user:
        raise HTTPException(401, "API key inválida")
    return user

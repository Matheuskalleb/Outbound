"""Compra de créditos via Stripe Checkout. Os preços abaixo são PLACEHOLDERS."""
import os

import stripe

from . import store

# amount em centavos da moeda (STRIPE_CURRENCY). Defina com base no seu custo real por e-mail.
PACKS = {
    "starter": {"credits": 100, "amount": 2900},
    "growth": {"credits": 500, "amount": 11900},
    "scale": {"credits": 2000, "amount": 39900},
}


def create_checkout(user_id: int, pack: str, success_url: str, cancel_url: str) -> str:
    if pack not in PACKS:
        raise ValueError("pacote inválido")
    stripe.api_key = os.getenv("STRIPE_SECRET_KEY")
    p = PACKS[pack]
    session = stripe.checkout.Session.create(
        mode="payment",
        line_items=[{
            "quantity": 1,
            "price_data": {
                "currency": os.getenv("STRIPE_CURRENCY", "usd"),
                "unit_amount": p["amount"],
                "product_data": {"name": f"{p['credits']} créditos de e-mail"},
            },
        }],
        client_reference_id=str(user_id),
        metadata={"user_id": str(user_id), "credits": str(p["credits"])},
        success_url=success_url,
        cancel_url=cancel_url,
    )
    return session.url


def verify_event(payload: bytes, signature: str | None):
    return stripe.Webhook.construct_event(payload, signature, os.getenv("STRIPE_WEBHOOK_SECRET"))


def handle_event(event) -> str:
    """Credita após pagamento confirmado. Idempotente pelo id da sessão."""
    if event["type"] != "checkout.session.completed":
        return "ignored"
    s = event["data"]["object"]
    if s.get("payment_status") != "paid":
        return "not_paid"
    balance = store.add_credits(
        int(s["metadata"]["user_id"]), int(s["metadata"]["credits"]), "compra Stripe", ref=s["id"]
    )
    return "duplicate" if balance is None else "credited"

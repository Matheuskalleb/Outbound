"""Compra de créditos via Stripe Checkout. Preços em BRL, PLACEHOLDERS a calibrar com o custo real.
Referência: Explee cobra ~US$0,04/e-mail (~R$0,23), com busca de leads incluída. Veja BENCHMARKS.md."""
import os

import stripe

from . import store

# amount em centavos de real (STRIPE_CURRENCY=brl). Preço por e-mail: R$0,29 / R$0,26 / R$0,22.
PACKS = {
    "starter": {"credits": 100, "amount": 2900},
    "growth": {"credits": 500, "amount": 12900},
    "scale": {"credits": 2000, "amount": 44900},
}


def create_checkout(user_id: int, pack: str, success_url: str, cancel_url: str) -> str:
    if pack not in PACKS:
        raise ValueError("pacote inválido")
    stripe.api_key = os.getenv("STRIPE_SECRET_KEY")
    p = PACKS[pack]
    methods = [m.strip() for m in os.getenv("STRIPE_PAYMENT_METHODS", "card,pix").split(",") if m.strip()]
    session = stripe.checkout.Session.create(
        mode="payment",
        payment_method_types=methods,  # Pix: disponibilidade informada pelo dono da conta (provisório)
        line_items=[{
            "quantity": 1,
            "price_data": {
                "currency": os.getenv("STRIPE_CURRENCY", "brl"),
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
    etype = event["type"]
    if etype == "checkout.session.async_payment_failed":
        return "failed"
    # Pix e outros métodos assíncronos confirmam depois: o crédito sai quando payment_status == "paid"
    if etype not in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
        return "ignored"
    s = event["data"]["object"]
    if s.get("payment_status") != "paid":
        return "not_paid"
    balance = store.add_credits(
        int(s["metadata"]["user_id"]), int(s["metadata"]["credits"]), "compra Stripe", ref=s["id"]
    )
    return "duplicate" if balance is None else "credited"

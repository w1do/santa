import json
from dataclasses import dataclass
from typing import Protocol
from uuid import uuid4


@dataclass(frozen=True)
class PaymentIntent:
    payment_id: str
    status: str


class PaymentProvider(Protocol):
    async def create_payment(self, amount_minor: int) -> PaymentIntent: ...


class MockPaymentProvider:
    async def create_payment(self, amount_minor: int) -> PaymentIntent:
        return PaymentIntent(payment_id=str(uuid4()), status="pending")

    def build_event(self, payment_id: str, status: str) -> bytes:
        return json.dumps({"payment_id": payment_id, "status": status}, separators=(",", ":")).encode("utf-8")

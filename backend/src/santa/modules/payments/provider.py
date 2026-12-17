from dataclasses import dataclass
from typing import Protocol
from uuid import uuid4


@dataclass(frozen=True)
class PaymentIntent:
    payment_id: str
    status: str


@dataclass(frozen=True)
class PaymentDecision:
    status: str


class PaymentProvider(Protocol):
    async def create_payment(self, amount_minor: int, outcome: str) -> PaymentIntent: ...

    async def confirm_payment(self, payment_id: str, outcome: str) -> PaymentDecision: ...


class MockPaymentProvider:
    async def create_payment(self, amount_minor: int, outcome: str) -> PaymentIntent:
        return PaymentIntent(payment_id=str(uuid4()), status="pending")

    async def confirm_payment(self, payment_id: str, outcome: str) -> PaymentDecision:
        if outcome == "fail":
            return PaymentDecision(status="failed")
        return PaymentDecision(status="succeeded")

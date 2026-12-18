import html
from dataclasses import dataclass

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse

from santa.modules.cms.client import (
    CmsAuthResult,
    CmsNotFoundError,
    CmsPayment,
    CmsPlan,
    CmsSubscribeResult,
    CmsSubscription,
    CmsUnauthorizedError,
    CmsUser,
    CmsValidationError,
)

FAKE_PLAN_PRICES_MINOR = (10_000, 50_000, 100_000)


@dataclass
class _FakeUser:
    id: str
    email: str
    password: str
    name: str
    blocked: bool = False

    def view(self) -> CmsUser:
        return CmsUser(id=self.id, name=self.name, email=self.email, blocked=self.blocked)


@dataclass
class _FakeSubscription:
    id: str
    user_id: str
    status: str
    grants_access: bool
    plan: CmsPlan
    payment: CmsPayment

    def view(self) -> CmsSubscription:
        return CmsSubscription(
            id=self.id,
            status=self.status,
            grants_access=self.grants_access,
            plan=self.plan,
            payment=self.payment,
            current_period_ends_at="2027-01-01T00:00:00+00:00",
        )


@dataclass
class _FakePayment:
    payment_id: str
    subscription_id: str
    return_url: str | None


class FakeCmsClient:
    def __init__(self) -> None:
        self._users_by_email: dict[str, _FakeUser] = {}
        self._users_by_id: dict[str, _FakeUser] = {}
        self._tokens: dict[str, str] = {}
        self._plans = [
            CmsPlan(
                code=f"plan-{price}",
                name=f"Донат {price // 100} ₽",
                price_minor=price,
                currency="RUB",
                interval="month",
            )
            for price in FAKE_PLAN_PRICES_MINOR
        ]
        self._subscriptions: dict[str, _FakeSubscription] = {}
        self._payments: dict[str, _FakePayment] = {}
        self._idempotency: dict[str, CmsSubscribeResult] = {}
        self._next_user = 1
        self._next_subscription = 1
        self._next_token = 1

    def _issue_token(self, user: _FakeUser) -> str:
        token = f"fake-cms-token-{self._next_token}"
        self._next_token += 1
        self._tokens[token] = user.email
        return token

    def _user_of_token(self, token: str) -> _FakeUser:
        email = self._tokens.get(token)
        if email is None:
            raise CmsUnauthorizedError("Токен недействителен")
        user = self._users_by_email.get(email)
        if user is None:
            raise CmsUnauthorizedError("Токен недействителен")
        return user

    def has_payment(self, payment_id: str) -> bool:
        return payment_id in self._payments

    def confirm_payment(self, payment_id: str) -> str | None:
        record = self._payments.get(payment_id)
        if record is None:
            return None
        subscription = self._subscriptions.get(record.subscription_id)
        if subscription is None:
            return record.return_url
        subscription.status = "active"
        subscription.grants_access = True
        subscription.payment = CmsPayment(
            id=subscription.payment.id,
            amount_minor=subscription.payment.amount_minor,
            status="succeeded",
            redirect_url=subscription.payment.redirect_url,
            currency=subscription.payment.currency,
        )
        return record.return_url

    async def register(self, email: str, password: str, name: str | None = None) -> CmsAuthResult:
        normalized = email.strip().lower()
        if normalized in self._users_by_email:
            raise CmsValidationError("The given data was invalid.", {"email": ["The email has already been taken."]})
        user = _FakeUser(
            id=str(self._next_user),
            email=normalized,
            password=password,
            name=name or normalized.split("@", 1)[0],
        )
        self._next_user += 1
        self._users_by_email[normalized] = user
        self._users_by_id[user.id] = user
        return CmsAuthResult(token=self._issue_token(user), user=user.view())

    async def login(self, email: str, password: str) -> CmsAuthResult:
        user = self._users_by_email.get(email.strip().lower())
        if user is None or user.password != password:
            raise CmsValidationError("The given data was invalid.", {"password": ["Wrong password."]})
        return CmsAuthResult(token=self._issue_token(user), user=user.view())

    async def me(self, token: str) -> CmsUser:
        return self._user_of_token(token).view()

    async def logout(self, token: str) -> None:
        if token not in self._tokens:
            raise CmsUnauthorizedError("Токен недействителен")
        self._tokens.pop(token)

    async def list_plans(self) -> list[CmsPlan]:
        return list(self._plans)

    async def list_subscriptions(self, token: str) -> list[CmsSubscription]:
        user = self._user_of_token(token)
        return [item.view() for item in self._subscriptions.values() if item.user_id == user.id]

    async def create_subscription(
        self,
        token: str,
        plan_code: str,
        return_url: str | None,
        idempotency_key: str,
    ) -> CmsSubscribeResult:
        user = self._user_of_token(token)
        cached = self._idempotency.get(idempotency_key)
        if cached is not None:
            return cached
        plan = next((item for item in self._plans if item.code == plan_code), None)
        if plan is None:
            raise CmsValidationError("Неизвестный план", {"plan_code": ["Unknown plan."]})
        number = self._next_subscription
        self._next_subscription += 1
        payment_id = f"fake-pay-{number}"
        payment = CmsPayment(
            id=payment_id,
            amount_minor=plan.price_minor,
            status="pending",
            redirect_url=f"/api/v1/cms/fake/pay/{payment_id}",
            currency=plan.currency,
        )
        subscription = _FakeSubscription(
            id=f"fake-sub-{number}",
            user_id=user.id,
            status="pending",
            grants_access=False,
            plan=plan,
            payment=payment,
        )
        self._subscriptions[subscription.id] = subscription
        self._payments[payment_id] = _FakePayment(
            payment_id=payment_id,
            subscription_id=subscription.id,
            return_url=return_url,
        )
        result = CmsSubscribeResult(subscription=subscription.view(), payment=payment)
        self._idempotency[idempotency_key] = result
        return result

    async def cancel_subscription(self, token: str, subscription_id: str, idempotency_key: str) -> CmsSubscription:
        user = self._user_of_token(token)
        subscription = self._subscriptions.get(subscription_id)
        if subscription is None or subscription.user_id != user.id:
            raise CmsNotFoundError()
        subscription.status = "canceled"
        subscription.grants_access = False
        return subscription.view()


def build_fake_pay_router(fake: FakeCmsClient) -> APIRouter:
    router = APIRouter(tags=["cms-fake"])

    @router.get("/cms/fake/pay/{payment_id}", response_class=HTMLResponse)
    async def fake_pay_page(payment_id: str) -> HTMLResponse:
        if not fake.has_payment(payment_id):
            raise HTTPException(status_code=404, detail="Платёж не найден")
        escaped = html.escape(payment_id, quote=True)
        return HTMLResponse(
            '<!doctype html><html lang="ru"><head><meta charset="utf-8"><title>Оплата</title></head>'
            "<body><h1>Оплата</h1>"
            f'<p><a href="/api/v1/cms/fake/pay/{escaped}/confirm">Оплатить</a></p></body></html>'
        )

    @router.get("/cms/fake/pay/{payment_id}/confirm", response_class=HTMLResponse)
    async def fake_pay_confirm(payment_id: str) -> HTMLResponse:
        return_url = fake.confirm_payment(payment_id)
        if return_url is None:
            raise HTTPException(status_code=404, detail="Платёж не найден")
        escaped = html.escape(return_url, quote=True)
        return HTMLResponse(
            '<!doctype html><html lang="ru"><head><meta charset="utf-8">'
            f'<meta http-equiv="refresh" content="0;url={escaped}"><title>Оплачено</title></head>'
            f'<body><p>Оплачено. <a href="{escaped}">Вернуться</a></p></body></html>'
        )

    return router

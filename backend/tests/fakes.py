from dataclasses import dataclass
from typing import Any

from santa.modules.cms.client import (
    CmsAuthResult,
    CmsNotFoundError,
    CmsPayment,
    CmsPlan,
    CmsRateLimitedError,
    CmsSubscribeResult,
    CmsSubscription,
    CmsUnauthorizedError,
    CmsUnavailableError,
    CmsUser,
    CmsValidationError,
)

DEFAULT_PLAN_PRICES = sorted(
    {
        *range(100, 10_001, 100),
        50_000,
        100_000,
        150_000,
        200_000,
        1_000_000,
        5_000_000_000_000_000_000,
    }
)


@dataclass
class FakeCmsUser:
    id: str
    email: str
    password: str
    name: str
    blocked: bool = False

    def view(self) -> CmsUser:
        return CmsUser(id=self.id, name=self.name, email=self.email, blocked=self.blocked)


@dataclass
class FakeCmsSubscription:
    id: str
    user_id: str
    status: str
    grants_access: bool
    plan: CmsPlan
    payment: CmsPayment | None
    current_period_ends_at: str | None

    def view(self, *, with_payment: bool = True) -> CmsSubscription:
        return CmsSubscription(
            id=self.id,
            status=self.status,
            grants_access=self.grants_access,
            plan=self.plan,
            payment=self.payment if with_payment else None,
            current_period_ends_at=self.current_period_ends_at,
        )


class FakeCmsClient:
    def __init__(self) -> None:
        self.users_by_email: dict[str, FakeCmsUser] = {}
        self.users_by_id: dict[str, FakeCmsUser] = {}
        self.tokens: dict[str, str] = {}
        self.plans: list[CmsPlan] = [
            CmsPlan(
                code=f"plan-{price}",
                name=f"План {price}",
                price_minor=price,
                currency="RUB",
                interval="month",
            )
            for price in DEFAULT_PLAN_PRICES
        ]
        self.subscriptions: dict[str, FakeCmsSubscription] = {}
        self.idempotency: dict[str, CmsSubscribeResult] = {}
        self.auto_succeed = True
        self.fail_register_times = 0
        self.fail_login_times = 0
        self.fail_create_times = 0
        self.fail_cancel_attempts = 0
        self.cancel_calls: list[tuple[str, str]] = []
        self.logout_calls: list[str] = []
        self.me_calls = 0
        self.create_calls = 0
        self.return_urls: list[str | None] = []
        self._next_user = 1
        self._next_subscription = 1
        self._next_token = 1

    def ensure_plan(self, amount_minor: int, *, interval: str | None = "month", archived: bool = False) -> CmsPlan:
        for plan in self.plans:
            if plan.price_minor == amount_minor and plan.archived == archived:
                return plan
        plan = CmsPlan(
            code=f"plan-{amount_minor}",
            name=f"План {amount_minor}",
            price_minor=amount_minor,
            currency="RUB",
            interval=interval,
            archived=archived,
        )
        self.plans.append(plan)
        return plan

    def set_interval(self, interval: str | None) -> None:
        self.plans = [
            CmsPlan(
                code=plan.code,
                name=plan.name,
                price_minor=plan.price_minor,
                currency=plan.currency,
                interval=interval,
                archived=plan.archived,
            )
            for plan in self.plans
        ]

    def _issue_token(self, user: FakeCmsUser) -> str:
        token = f"cms-token-{user.email}-{self._next_token}"
        self._next_token += 1
        self.tokens[token] = user.email
        return token

    def user_of_token(self, token: str) -> FakeCmsUser:
        email = self.tokens.get(token)
        if email is None:
            raise CmsUnauthorizedError("Токен недействителен")
        user = self.users_by_email.get(email)
        if user is None:
            raise CmsUnauthorizedError("Токен недействителен")
        return user

    async def register(self, email: str, password: str, name: str | None = None) -> CmsAuthResult:
        if self.fail_register_times > 0:
            self.fail_register_times -= 1
            raise CmsRateLimitedError()
        normalized = email.strip().lower()
        if normalized in self.users_by_email:
            raise CmsValidationError("The given data was invalid.", {"email": ["The email has already been taken."]})
        user = FakeCmsUser(
            id=str(self._next_user),
            email=normalized,
            password=password,
            name=name or normalized.split("@", 1)[0],
        )
        self._next_user += 1
        self.users_by_email[normalized] = user
        self.users_by_id[user.id] = user
        return CmsAuthResult(token=self._issue_token(user), user=user.view())

    async def login(self, email: str, password: str) -> CmsAuthResult:
        if self.fail_login_times > 0:
            self.fail_login_times -= 1
            raise CmsRateLimitedError()
        normalized = email.strip().lower()
        user = self.users_by_email.get(normalized)
        if user is None or user.password != password:
            raise CmsValidationError("The given data was invalid.", {"password": ["Wrong password."]})
        return CmsAuthResult(token=self._issue_token(user), user=user.view())

    async def me(self, token: str) -> CmsUser:
        self.me_calls += 1
        return self.user_of_token(token).view()

    async def logout(self, token: str) -> None:
        if token not in self.tokens:
            raise CmsUnauthorizedError("Токен недействителен")
        self.tokens.pop(token)
        self.logout_calls.append(token)

    async def list_plans(self) -> list[CmsPlan]:
        return list(self.plans)

    async def list_subscriptions(self, token: str) -> list[CmsSubscription]:
        user = self.user_of_token(token)
        return [sub.view() for sub in self.subscriptions.values() if sub.user_id == user.id]

    async def create_subscription(
        self,
        token: str,
        plan_code: str,
        return_url: str | None,
        idempotency_key: str,
    ) -> CmsSubscribeResult:
        if self.fail_create_times > 0:
            self.fail_create_times -= 1
            raise CmsUnavailableError()
        self.create_calls += 1
        self.return_urls.append(return_url)
        user = self.user_of_token(token)
        cached = self.idempotency.get(idempotency_key)
        if cached is not None:
            return cached
        plan = next((item for item in self.plans if item.code == plan_code and not item.archived), None)
        if plan is None:
            raise CmsValidationError("The given data was invalid.", {"plan_code": ["Unknown or archived plan."]})
        number = self._next_subscription
        self._next_subscription += 1
        payment_status = "succeeded" if self.auto_succeed else "pending"
        subscription_status = "active" if self.auto_succeed else "pending"
        payment = CmsPayment(
            id=f"cms-pay-{number}",
            amount_minor=plan.price_minor,
            status=payment_status,
            redirect_url=f"https://pay.cms.example/{number}",
            currency=plan.currency,
        )
        sub = FakeCmsSubscription(
            id=f"cms-sub-{number}",
            user_id=user.id,
            status=subscription_status,
            grants_access=self.auto_succeed,
            plan=plan,
            payment=payment,
            current_period_ends_at="2027-01-01T00:00:00+00:00",
        )
        self.subscriptions[sub.id] = sub
        result = CmsSubscribeResult(subscription=sub.view(), payment=payment)
        self.idempotency[idempotency_key] = result
        return result

    async def cancel_subscription(self, token: str, subscription_id: str, idempotency_key: str) -> CmsSubscription:
        user = self.user_of_token(token)
        self.cancel_calls.append((subscription_id, idempotency_key))
        if self.fail_cancel_attempts > 0:
            self.fail_cancel_attempts -= 1
            raise CmsUnavailableError()
        sub = self.subscriptions.get(subscription_id)
        if sub is None or sub.user_id != user.id:
            raise CmsNotFoundError()
        sub.status = "canceled"
        return sub.view(with_payment=False)

    def complete_last(self, status: str = "succeeded", *, email: str | None = None) -> None:
        candidates = list(self.subscriptions.values())
        if email is not None:
            user = self.users_by_email[email.strip().lower()]
            candidates = [sub for sub in candidates if sub.user_id == user.id]
        if not candidates:
            raise AssertionError("Нет подписок CMS")
        sub = candidates[-1]
        if sub.payment is None:
            raise AssertionError("У подписки нет платежа")
        if status == "succeeded":
            sub.payment = CmsPayment(
                id=sub.payment.id,
                amount_minor=sub.payment.amount_minor,
                status="succeeded",
                redirect_url=sub.payment.redirect_url,
                currency=sub.payment.currency,
            )
            sub.status = "active"
            sub.grants_access = True
        else:
            sub.payment = CmsPayment(
                id=sub.payment.id,
                amount_minor=sub.payment.amount_minor,
                status=status,
                redirect_url=sub.payment.redirect_url,
                currency=sub.payment.currency,
            )
            sub.status = "canceled"
            sub.grants_access = False

    def set_amount(self, amount_minor: int, *, email: str | None = None) -> None:
        candidates = list(self.subscriptions.values())
        if email is not None:
            user = self.users_by_email[email.strip().lower()]
            candidates = [sub for sub in candidates if sub.user_id == user.id]
        sub = candidates[-1]
        assert sub.payment is not None
        sub.payment = CmsPayment(
            id=sub.payment.id,
            amount_minor=amount_minor,
            status=sub.payment.status,
            redirect_url=sub.payment.redirect_url,
            currency=sub.payment.currency,
        )

    def block(self, email: str, blocked: bool = True) -> None:
        self.users_by_email[email.strip().lower()].blocked = blocked

    def expire_tokens(self, email: str | None = None) -> None:
        if email is None:
            self.tokens.clear()
            return
        normalized = email.strip().lower()
        for token, token_email in list(self.tokens.items()):
            if token_email == normalized:
                del self.tokens[token]

    def last_subscription(self, email: str | None = None) -> FakeCmsSubscription:
        candidates = list(self.subscriptions.values())
        if email is not None:
            user = self.users_by_email[email.strip().lower()]
            candidates = [sub for sub in candidates if sub.user_id == user.id]
        return candidates[-1]

    def subscription_count(self) -> int:
        return len(self.subscriptions)

    def as_any(self) -> Any:
        return self

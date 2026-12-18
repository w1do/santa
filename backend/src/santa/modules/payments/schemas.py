from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from santa.core.schemas import AtmosphereConfirmView, DonationItem, GiftConfirmView


class PaymentWebhookRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    payment_id: str = Field(max_length=64, description="ID платежа")
    status: Literal["succeeded", "failed"] = Field(description="Исход платежа у провайдера")
    event_id: str | None = Field(default=None, max_length=128, description="ID события провайдера для идемпотентности")


class PaymentWebhookResponse(BaseModel):
    payment_id: str = Field(description="ID платежа")
    status: str = Field(description="Статус платежа: paid или failed")
    donation: DonationItem | None = Field(default=None, description="Донат по успешному платежу")
    gift: GiftConfirmView | None = Field(default=None, description="Подарок по успешному платежу")
    atmosphere: AtmosphereConfirmView | None = Field(default=None, description="Изменение атмосферы")

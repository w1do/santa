from pydantic import BaseModel, ConfigDict, Field

MAX_MESSAGE_LENGTH = 500
MAX_AMOUNT_MINOR = 9_000_000_000_000_000_000


class DonationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount_minor: int = Field(gt=0, le=MAX_AMOUNT_MINOR, description="Сумма доната в копейках, целое число")
    message: str = Field(default="", max_length=MAX_MESSAGE_LENGTH, description="Сообщение дарителю, до 500 символов")
    return_url: str | None = Field(
        default=None,
        max_length=2048,
        description="Адрес возврата после оплаты; не передан — из настроек SANTA_PAYMENT_RETURN_URL",
    )

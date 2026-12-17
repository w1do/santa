from datetime import datetime

from pydantic import BaseModel, Field

from santa.core.schemas import PayoutItem


class AdminUserView(BaseModel):
    id: int = Field(description="ID пользователя")
    public_id: str = Field(description="Публичный ID вида Santa #482")
    nickname: str = Field(description="Ник участника")
    email: str | None = Field(description="Email")
    phone: str | None = Field(description="Телефон")
    avatar_seed: str = Field(description="Сид аватара")
    is_admin: bool = Field(description="Роль администратора")
    is_blocked: bool = Field(description="Пользователь заблокирован")
    block_reason: str | None = Field(description="Причина блокировки")
    personal_points: float = Field(description="Очки атмосферы пользователя")
    personal_level: int = Field(description="Личный уровень")
    created_at: datetime = Field(description="Время регистрации")


class AdminUserPage(BaseModel):
    items: list[AdminUserView] = Field(description="Пользователи")
    next_cursor: str | None = Field(description="Курсор следующей страницы")


class BlockRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=255, description="Причина блокировки")


class AdminUserRef(BaseModel):
    id: int = Field(description="ID пользователя")
    nickname: str = Field(description="Ник участника")
    public_id: str = Field(description="Публичный ID участника")


class AdminGiftRef(BaseModel):
    id: int = Field(description="ID подарка")
    status: str = Field(description="Статус подарка")
    recipient_public_id: str | None = Field(description="Публичный ID получателя")


class AdminDonationItem(BaseModel):
    id: int = Field(description="ID доната")
    user: AdminUserRef = Field(description="Даритель")
    amount_minor: int = Field(description="Сумма в копейках")
    message: str = Field(description="Сообщение дарителя")
    points: float = Field(description="Очки атмосферы за донат")
    created_at: datetime = Field(description="Время доната")
    gift: AdminGiftRef | None = Field(description="Подарок доната")


class AdminDonationPage(BaseModel):
    items: list[AdminDonationItem] = Field(description="Донаты")
    next_cursor: str | None = Field(description="Курсор следующей страницы")


class AdminConfigView(BaseModel):
    donations_start: datetime = Field(description="Старт приёма донатов")
    deadline: datetime = Field(description="Дедлайн приёма донатов")
    reveal_at: datetime = Field(description="Раскрытие имён дарителей")
    draw_at: datetime = Field(description="Розыгрыш призов")
    prize_fund_share: float = Field(description="Доля призового фонда от пула")
    goal_minor: int = Field(description="Цель сбора в копейках")
    min_donation_minor: int = Field(description="Минимальный донат в копейках")
    updated_at: datetime = Field(description="Время последнего изменения")


class AdminConfigUpdateRequest(BaseModel):
    donations_start: datetime = Field(description="Старт приёма донатов")
    deadline: datetime = Field(description="Дедлайн приёма донатов")
    reveal_at: datetime = Field(description="Раскрытие имён дарителей")
    draw_at: datetime = Field(description="Розыгрыш призов")
    prize_fund_share: float = Field(ge=0, le=1, description="Доля призового фонда от пула, 0..1")
    goal_minor: int = Field(gt=0, description="Цель сбора в копейках")
    min_donation_minor: int = Field(gt=0, description="Минимальный донат в копейках")


class FreezeResponse(BaseModel):
    frozen_at: datetime = Field(description="Время фиксации результатов")


class DrawResponse(BaseModel):
    draw_id: int = Field(description="ID розыгрыша")
    created_at: datetime = Field(description="Время розыгрыша")
    payouts: list[PayoutItem] = Field(description="Моковые выплаты победителям")

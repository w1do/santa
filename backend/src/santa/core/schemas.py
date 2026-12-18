from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Phase = Literal["before_start", "active", "frozen", "drawn"]
Board = Literal["amount", "count", "santa_index"]


class UserMini(BaseModel):
    nickname: str = Field(description="Ник участника")
    public_id: str = Field(description="Публичный ID вида Santa #482")


class UserBrief(BaseModel):
    nickname: str = Field(description="Ник участника")
    public_id: str = Field(description="Публичный ID вида Santa #482")
    avatar_seed: str = Field(description="Сид аватара")
    level: int = Field(description="Личный уровень участника")
    badge: str = Field(description="Название бейджа личного уровня")


class LevelView(BaseModel):
    number: int = Field(description="Номер личного уровня")
    name: str = Field(description="Название личного уровня")
    badge: str = Field(description="Бейдж личного уровня")
    personal_mult: float = Field(description="Личный множитель тикетов и шанса")


class TotalsView(BaseModel):
    donated_minor: int = Field(description="Всего подарено в копейках")
    gifts_sent: int = Field(description="Отправлено подарков")
    gifts_received: int = Field(description="Получено подарков")


class MeView(BaseModel):
    id: int = Field(description="Внутренний ID пользователя")
    public_id: str = Field(description="Публичный ID вида Santa #482")
    nickname: str = Field(description="Ник участника")
    avatar_seed: str = Field(description="Сид аватара")
    is_admin: bool = Field(description="Роль администратора")
    is_blocked: bool = Field(description="Пользователь заблокирован")
    level: LevelView = Field(description="Личный уровень")
    points: float = Field(description="Очки атмосферы пользователя")
    next_level_points: float | None = Field(description="Порог следующего личного уровня")
    tickets: float = Field(description="Тикеты за донаты с учётом бонусов")
    chance: float = Field(description="Шанс получить подарок, не больше 1")
    totals: TotalsView = Field(description="Итоги пользователя")


class GiftRef(BaseModel):
    id: int = Field(description="ID подарка")
    status: str = Field(description="Статус подарка: assigned или unassigned")


class DonationItem(BaseModel):
    id: int = Field(description="ID доната")
    amount_minor: int = Field(description="Сумма в копейках")
    message: str = Field(description="Сообщение дарителя")
    points: float = Field(description="Очки атмосферы за донат")
    created_at: datetime = Field(description="Время доната")
    gift: GiftRef | None = Field(description="Подарок, созданный донатом")


class DonationPage(BaseModel):
    items: list[DonationItem] = Field(description="Донаты пользователя")
    next_cursor: str | None = Field(description="Курсор следующей страницы")


class ReceivedGiftItem(BaseModel):
    id: int = Field(description="ID подарка")
    amount_minor: int = Field(description="Сумма в копейках")
    message: str = Field(description="Сообщение дарителя")
    created_at: datetime = Field(description="Время подарка")
    donor: UserMini | None = Field(description="Даритель; скрыт до раскрытия имён")


class ReceivedPage(BaseModel):
    items: list[ReceivedGiftItem] = Field(description="Полученные подарки")
    next_cursor: str | None = Field(description="Курсор следующей страницы")


class GiftDetail(BaseModel):
    id: int = Field(description="ID подарка")
    amount_minor: int = Field(description="Сумма в копейках")
    message: str = Field(description="Сообщение дарителя")
    status: str = Field(description="Статус подарка")
    created_at: datetime = Field(description="Время подарка")
    donor: UserBrief | None = Field(description="Даритель; скрыт от получателя до раскрытия")
    recipient: UserBrief | None = Field(description="Получатель; скрыт от дарителя до раскрытия")
    revealed: bool = Field(description="Имена раскрыты")


class AtmosphereStats(BaseModel):
    points: float = Field(description="Суммарные очки атмосферы")
    level: int = Field(description="Текущий глобальный уровень")
    level_name: str = Field(description="Название глобального уровня")
    global_bonus: float = Field(description="Бонус глобального уровня к тикетам и шансу")
    current_threshold: float = Field(description="Порог текущего уровня")
    next_threshold: float | None = Field(description="Порог следующего уровня")
    progress: float = Field(description="Доля пути до следующего уровня от 0 до 1")


class DatesView(BaseModel):
    donations_start: datetime = Field(description="Старт приёма донатов")
    deadline: datetime = Field(description="Дедлайн приёма донатов")
    reveal_at: datetime = Field(description="Раскрытие имён дарителей")
    draw_at: datetime = Field(description="Розыгрыш призов")


class StatsView(BaseModel):
    collected_minor: int = Field(description="Собрано донатами в копейках")
    goal_minor: int = Field(description="Цель сбора в копейках")
    min_donation_minor: int = Field(description="Минимальный донат в копейках")
    donors_count: int = Field(description="Число донатеров")
    gifts_count: int = Field(description="Число подарков")
    online: int = Field(description="Онлайн-подключения по WebSocket")
    atmosphere: AtmosphereStats = Field(description="Состояние атмосферы")
    phase: Phase = Field(description="Фаза проекта")
    dates: DatesView = Field(description="Ключевые даты")
    server_time: datetime = Field(description="Время сервера в UTC")


class FeedRecipient(BaseModel):
    nickname: str = Field(description="Ник получателя")
    public_id: str = Field(description="Публичный ID получателя")
    avatar_seed: str = Field(description="Сид аватара получателя")


class FeedItem(BaseModel):
    id: int = Field(description="ID подарка")
    donor: UserBrief = Field(description="Даритель")
    recipient: FeedRecipient | None = Field(description="Получатель; скрыт до раскрытия имён")
    amount_minor: int = Field(description="Сумма в копейках")
    message: str = Field(description="Сообщение дарителя")
    created_at: datetime = Field(description="Время подарка")


class FeedPage(BaseModel):
    items: list[FeedItem] = Field(description="Подарки ленты")
    next_cursor: str | None = Field(description="Курсор следующей страницы")


class LeaderboardUser(BaseModel):
    nickname: str = Field(description="Ник участника")
    public_id: str = Field(description="Публичный ID вида Santa #482")
    avatar_seed: str = Field(description="Сид аватара")
    badge: str = Field(description="Бейдж личного уровня")
    level: int = Field(description="Личный уровень")


class LeaderboardItem(BaseModel):
    rank: int = Field(description="Место в топе")
    user: LeaderboardUser = Field(description="Участник")
    total_minor: int = Field(description="Сумма донатов в копейках")
    gifts_count: int = Field(description="Число подарков")
    unique_recipients: int = Field(description="Число уникальных получателей")
    santa_index: float = Field(description="Индекс Санты: сумма в рублях × уникальные получатели")


class LeaderboardView(BaseModel):
    board: Board = Field(description="Борд: amount, count или santa_index")
    frozen: bool = Field(description="Результаты зафиксированы")
    frozen_at: datetime | None = Field(description="Время фиксации результатов")
    items: list[LeaderboardItem] = Field(description="Топ участников")


class PayoutUser(BaseModel):
    nickname: str = Field(description="Ник победителя")
    public_id: str = Field(description="Публичный ID победителя")


class PayoutItem(BaseModel):
    id: int = Field(description="ID выплаты")
    draw_id: int = Field(description="ID розыгрыша")
    rank: int = Field(description="Место в призовом топе")
    user: PayoutUser = Field(description="Победитель")
    share: float = Field(description="Доля призового фонда")
    amount_minor: int = Field(description="Сумма выплаты в копейках")
    status: str = Field(description="Статус выплаты")
    created_at: datetime = Field(description="Время создания выплаты")


class DrawInfo(BaseModel):
    id: int = Field(description="ID розыгрыша")
    total_pool_minor: int = Field(description="Суммарный пул донатов в копейках")
    fund_minor: int = Field(description="Призовой фонд в копейках")
    created_at: datetime = Field(description="Время розыгрыша")


class PayoutPage(BaseModel):
    items: list[PayoutItem] = Field(description="Выплаты")
    draw: DrawInfo | None = Field(description="Розыгрыш, к которому относятся выплаты")


class AuditItem(BaseModel):
    id: int = Field(description="ID записи аудита")
    actor_type: str = Field(description="Кто выполнил действие: user, admin, mcp или system")
    actor_id: int | None = Field(description="ID пользователя-исполнителя")
    action: str = Field(description="Код действия")
    entity_type: str | None = Field(description="Тип объекта действия")
    entity_id: str | None = Field(description="ID объекта действия")
    payload: dict[str, object] = Field(description="Параметры действия")
    created_at: datetime = Field(description="Время действия")


class AuditPage(BaseModel):
    items: list[AuditItem] = Field(description="Записи аудита, новые первыми")
    next_cursor: str | None = Field(description="Курсор следующей страницы")


class DonationCreatedView(BaseModel):
    payment_id: str = Field(description="ID платежа для подтверждения")
    status: str = Field(description="Статус платежа")
    amount_minor: int = Field(description="Сумма в копейках")
    redirect_url: str | None = Field(description="Адрес страницы оплаты CMS")


class GiftConfirmView(BaseModel):
    id: int = Field(description="ID подарка")
    status: str = Field(description="Статус подарка: assigned или unassigned")
    amount_minor: int = Field(description="Сумма в копейках")
    message: str = Field(description="Сообщение дарителя")
    created_at: datetime = Field(description="Время подарка")


class AtmosphereConfirmView(BaseModel):
    points_added: float = Field(description="Начисленные очки атмосферы")
    level: int = Field(description="Глобальный уровень после доната")
    level_up: bool = Field(description="Уровень атмосферы повысился")


class DonationConfirmView(BaseModel):
    donation: DonationItem = Field(description="Донат")
    gift: GiftConfirmView = Field(description="Подарок")
    atmosphere: AtmosphereConfirmView = Field(description="Изменение атмосферы")


class PaymentStatusView(BaseModel):
    payment_id: str = Field(description="ID платежа")
    status: str = Field(description="Статус платежа: pending, paid, failed или expired")
    amount_minor: int = Field(description="Сумма в копейках")
    redirect_url: str | None = Field(description="Адрес страницы оплаты CMS")
    confirmed_at: datetime | None = Field(description="Время подтверждения платежа")
    donation: DonationItem | None = Field(description="Донат по успешному платежу")
    gift: GiftConfirmView | None = Field(description="Подарок по успешному платежу")
    atmosphere: AtmosphereConfirmView | None = Field(description="Изменение атмосферы по успешному платежу")

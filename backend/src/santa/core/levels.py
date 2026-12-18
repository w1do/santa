import math
from dataclasses import dataclass

from santa.core.contracts import UserAtmosphereProfile
from santa.models import User

GLOBAL_LEVELS: tuple[tuple[int, float, str, float], ...] = (
    (1, 0.0, "Снежинка", 0.0),
    (2, 100.0, "Хлопушка", 0.05),
    (3, 500.0, "Гирлянда", 0.10),
    (4, 2_000.0, "Ёлка", 0.15),
    (5, 10_000.0, "Фейерверк", 0.25),
    (6, 50_000.0, "Полярное сияние", 0.40),
    (7, 200_000.0, "Новый год мечты", 0.60),
    (8, 1_000_000.0, "Легенда", 1.00),
)

PERSONAL_LEVELS: tuple[tuple[int, float, str, float], ...] = (
    (1, 0.0, "Новичок", 1.00),
    (2, 10.0, "Снежинка", 1.05),
    (3, 50.0, "Даритель", 1.10),
    (4, 200.0, "Ёлочка", 1.15),
    (5, 1_000.0, "Тайный Санта", 1.20),
    (6, 5_000.0, "Звезда", 1.35),
    (7, 20_000.0, "Легенда", 1.50),
)

MIN_GIFTS_FOR_LEADERBOARD = 3
PRIZE_SHARES: dict[int, float] = {1: 0.40, 2: 0.20, 3: 0.10} | {rank: 0.30 / 7 for rank in range(4, 11)}


@dataclass(frozen=True)
class GlobalLevel:
    number: int
    threshold: float
    name: str
    bonus: float


@dataclass(frozen=True)
class PersonalLevel:
    number: int
    threshold: float
    name: str
    mult: float


def atmosphere_points(amount_minor: int) -> float:
    amount_rub = amount_minor / 100
    if amount_rub <= 1:
        return 0.0
    return 1.0 + math.log2(amount_rub)


def global_level_for(points: float) -> GlobalLevel:
    level = GLOBAL_LEVELS[0]
    for candidate in GLOBAL_LEVELS:
        if points >= candidate[1]:
            level = candidate
    return GlobalLevel(number=level[0], threshold=level[1], name=level[2], bonus=level[3])


def global_level_by_number(number: int) -> GlobalLevel:
    for candidate in GLOBAL_LEVELS:
        if candidate[0] == number:
            return GlobalLevel(number=candidate[0], threshold=candidate[1], name=candidate[2], bonus=candidate[3])
    first = GLOBAL_LEVELS[0]
    return GlobalLevel(number=first[0], threshold=first[1], name=first[2], bonus=first[3])


def next_global_level(level: int) -> GlobalLevel | None:
    for candidate in GLOBAL_LEVELS:
        if candidate[0] == level + 1:
            return GlobalLevel(number=candidate[0], threshold=candidate[1], name=candidate[2], bonus=candidate[3])
    return None


def personal_level_for(points: float) -> PersonalLevel:
    level = PERSONAL_LEVELS[0]
    for candidate in PERSONAL_LEVELS:
        if points >= candidate[1]:
            level = candidate
    return PersonalLevel(number=level[0], threshold=level[1], name=level[2], mult=level[3])


def personal_level_by_number(number: int) -> PersonalLevel:
    for candidate in PERSONAL_LEVELS:
        if candidate[0] == number:
            return PersonalLevel(number=candidate[0], threshold=candidate[1], name=candidate[2], mult=candidate[3])
    first = PERSONAL_LEVELS[0]
    return PersonalLevel(number=first[0], threshold=first[1], name=first[2], mult=first[3])


def next_personal_level(level: int) -> PersonalLevel | None:
    for candidate in PERSONAL_LEVELS:
        if candidate[0] == level + 1:
            return PersonalLevel(number=candidate[0], threshold=candidate[1], name=candidate[2], mult=candidate[3])
    return None


def neutral_profile(user: User, active_count: int) -> UserAtmosphereProfile:
    level = personal_level_by_number(user.personal_level)
    next_level = next_personal_level(user.personal_level)
    base_chance = 1.0 / active_count if active_count else 0.0
    return UserAtmosphereProfile(
        points=user.personal_points,
        level=level.number,
        level_name=level.name,
        badge=level.name,
        personal_mult=level.mult,
        next_level_points=next_level.threshold if next_level is not None else None,
        tickets=user.personal_points * level.mult,
        chance=min(1.0, base_chance * level.mult),
    )

from __future__ import annotations

from datetime import date, timedelta


def easter_date(year: int) -> date:
    """Domingo de Pascua (algoritmo gregoriano anónimo)."""
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    ell = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * ell) // 451
    month = (h + ell - 7 * m + 114) // 31
    day = ((h + ell - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def ecuador_holidays(year: int) -> set[date]:
    easter = easter_date(year)
    movable = {
        easter - timedelta(days=48),  # Lunes de carnaval
        easter - timedelta(days=47),  # Martes de carnaval
        easter - timedelta(days=2),  # Viernes Santo
    }
    fixed = {
        date(year, 1, 1),
        date(year, 5, 1),
        date(year, 5, 24),
        date(year, 8, 10),
        date(year, 10, 9),
        date(year, 11, 2),
        date(year, 11, 3),
        date(year, 12, 25),
    }
    return fixed | movable


def parse_extra_holidays(raw: str | None, default_year: int) -> set[date]:
    if not raw:
        return set()
    found: set[date] = set()
    for chunk in raw.replace(";", ",").split(","):
        text = chunk.strip()
        if not text:
            continue
        parts = text.replace(".", "-").replace("/", "-").split("-")
        if len(parts) == 3:
            if len(parts[0]) == 4:
                year, month, day = (int(parts[0]), int(parts[1]), int(parts[2]))
            else:
                day, month, year = (int(parts[0]), int(parts[1]), int(parts[2]))
                if year < 100:
                    year += 2000
            found.add(date(year, month, day))
        elif len(parts) == 2:
            found.add(date(default_year, int(parts[1]), int(parts[0])) if int(parts[0]) > 12 else date(default_year, int(parts[0]), int(parts[1])))
    return found


def is_weekend(day: date) -> bool:
    return day.weekday() >= 5


def is_rest_day(day: date, holidays: set[date]) -> bool:
    return is_weekend(day) or day in holidays

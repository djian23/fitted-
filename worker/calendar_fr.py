"""Calendrier d'envoi : jours ouvrés, heures de bureau à l'heure de Paris et jours fériés français.

Aucune dépendance : le décalage horaire de Paris suit la règle européenne (heure d'été du dernier dimanche
de mars, 1 h UTC, au dernier dimanche d'octobre, 1 h UTC). Pâques est calculé par l'algorithme grégorien
anonyme (Meeus/Jones/Butcher) ; le lundi de Pâques, l'Ascension et le lundi de Pentecôte en découlent.
"""
from datetime import date, datetime, time, timedelta, timezone

OPEN_HOUR, CLOSE_HOUR = 9, 18            # créneaux d'envoi : 9 h 00 à 17 h 59, heure de Paris


def easter(year: int) -> date:
    """Dimanche de Pâques (calendrier grégorien)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = (h + l - 7 * m + 114) % 31 + 1
    return date(year, month, day)


def holidays(year: int) -> dict[date, str]:
    """Les 11 jours fériés légaux en métropole (Code du travail, art. L3133-1)."""
    p = easter(year)
    return {
        date(year, 1, 1): "Jour de l'an",
        p + timedelta(days=1): "Lundi de Pâques",
        date(year, 5, 1): "Fête du Travail",
        date(year, 5, 8): "Victoire 1945",
        p + timedelta(days=39): "Ascension",
        p + timedelta(days=50): "Lundi de Pentecôte",
        date(year, 7, 14): "Fête nationale",
        date(year, 8, 15): "Assomption",
        date(year, 11, 1): "Toussaint",
        date(year, 11, 11): "Armistice 1918",
        date(year, 12, 25): "Noël",
    }


def holiday_name(d: date) -> str | None:
    return holidays(d.year).get(d)


def is_business_day(d: date) -> bool:
    return d.weekday() < 5 and d not in holidays(d.year)


def next_business_day(d: date, include_today: bool = True) -> date:
    d = d if include_today else d + timedelta(days=1)
    while not is_business_day(d):
        d += timedelta(days=1)
    return d


# ── Heure de Paris ────────────────────────────────────────────────────────────

def _last_sunday(year: int, month: int) -> date:
    d = date(year, month, 31)
    return d - timedelta(days=(d.weekday() + 1) % 7)


def paris_offset(utc: datetime) -> timedelta:
    """+1 h en hiver, +2 h en été (changement à 1 h UTC, comme dans toute l'Union européenne)."""
    utc = utc.astimezone(timezone.utc)
    start = datetime.combine(_last_sunday(utc.year, 3), time(1), tzinfo=timezone.utc)
    end = datetime.combine(_last_sunday(utc.year, 10), time(1), tzinfo=timezone.utc)
    return timedelta(hours=2 if start <= utc < end else 1)


def to_paris(dt: datetime) -> datetime:
    """Heure locale de Paris (datetime sans fuseau)."""
    dt = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return (dt.astimezone(timezone.utc) + paris_offset(dt)).replace(tzinfo=None)


def from_paris(local: datetime) -> datetime:
    """Heure de Paris (sans fuseau) → datetime UTC."""
    naive = local.replace(tzinfo=timezone.utc)
    winter = naive - timedelta(hours=1)
    return winter if paris_offset(winter) == timedelta(hours=1) else naive - timedelta(hours=2)


def paris_today(now: datetime | None = None) -> date:
    return to_paris(now or datetime.now(timezone.utc)).date()


def at_paris(d: date, hour: int = OPEN_HOUR, minute: int = 0) -> datetime:
    """Ce jour-là à hour:minute, heure de Paris, en UTC."""
    return from_paris(datetime.combine(d, time(hour, minute)))


# ── Créneaux d'envoi ──────────────────────────────────────────────────────────

def is_office_time(dt: datetime | None = None) -> bool:
    """Jour ouvré (ni week-end ni jour férié) et heures de bureau, à l'heure de Paris."""
    local = to_paris(dt or datetime.now(timezone.utc))
    return is_business_day(local.date()) and OPEN_HOUR <= local.hour < CLOSE_HOUR


def next_office_slot(dt: datetime) -> datetime:
    """dt s'il tombe dans les heures de bureau, sinon le prochain jour ouvré à 9 h (heure de Paris), en UTC."""
    dt = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    local = to_paris(dt)
    if is_business_day(local.date()) and OPEN_HOUR <= local.hour < CLOSE_HOUR:
        return dt
    day = local.date()
    if not (is_business_day(day) and local.hour < OPEN_HOUR):
        day = next_business_day(day, include_today=False)
    return at_paris(day)


def business_hours_between(start: datetime, end: datetime) -> float:
    """Heures de bureau (jours ouvrés, 9 h - 18 h à Paris) écoulées entre deux instants."""
    if end <= start:
        return 0.0
    a, b = to_paris(start), to_paris(end)
    total, day = 0.0, a.date()
    while day <= b.date():
        if is_business_day(day):
            lo = max(a, datetime.combine(day, time(OPEN_HOUR)))
            hi = min(b, datetime.combine(day, time(CLOSE_HOUR)))
            if hi > lo:
                total += (hi - lo).total_seconds() / 3600
        day += timedelta(days=1)
    return total

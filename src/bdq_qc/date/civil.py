"""A calendar day in the proleptic Gregorian calendar, with astronomical years.

``datetime.date`` cannot hold years before 1 or after 9999, and ISO 8601 (as
``java.time.LocalDate``) allows both, so the interval code uses this type. Year
0 is 1 BCE, year -1 is 2 BCE. Years are limited to +/-999,999,999, as in Java.
"""

from dataclasses import dataclass

MAX_YEAR = 999_999_999
_DAYS = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)


def is_leap_year(year: int) -> bool:
    """Divisible by 4 and not by 100, or divisible by 400."""
    return year % 400 == 0 or (year % 4 == 0 and year % 100 != 0)


def days_in_year(year: int) -> int:
    return 366 if is_leap_year(year) else 365


def days_in_month(year: int, month: int) -> int:
    if not 1 <= month <= 12:
        raise ValueError(f"Month {month} is not in 1 to 12")
    return 29 if month == 2 and is_leap_year(year) else _DAYS[month - 1]


@dataclass(frozen=True, order=True)
class CivilDate:
    """A valid day; construction raises ``ValueError`` for an invalid one."""

    year: int
    month: int
    day: int

    def __post_init__(self) -> None:
        if not -MAX_YEAR <= self.year <= MAX_YEAR:
            raise ValueError(f"Year {self.year} is out of range")
        if not 1 <= self.day <= days_in_month(self.year, self.month):
            raise ValueError(f"Invalid date: {self.year}-{self.month}-{self.day}")

    @classmethod
    def from_year_day(cls, year: int, day_of_year: int) -> "CivilDate":
        """The day with the given 1-based ordinal in ``year``."""
        if not 1 <= day_of_year <= days_in_year(year):
            raise ValueError(f"Day {day_of_year} is not in 1 to {days_in_year(year)} for {year}")
        month = 1
        while day_of_year > days_in_month(year, month):
            day_of_year -= days_in_month(year, month)
            month += 1
        return cls(year, month, day_of_year)

    @property
    def day_of_year(self) -> int:
        return sum(days_in_month(self.year, m) for m in range(1, self.month)) + self.day

    def last_of_month(self) -> "CivilDate":
        return CivilDate(self.year, self.month, days_in_month(self.year, self.month))

    def last_of_year(self) -> "CivilDate":
        return CivilDate(self.year, 12, 31)

    def to_ordinal(self) -> int:
        """Days since 1970-01-01 (negative before it)."""
        year = self.year - (self.month <= 2)
        era = year // 400
        year_of_era = year - era * 400
        shifted_month = self.month + (-3 if self.month > 2 else 9)
        day_of_year = (153 * shifted_month + 2) // 5 + self.day - 1
        day_of_era = year_of_era * 365 + year_of_era // 4 - year_of_era // 100 + day_of_year
        return era * 146097 + day_of_era - 719468

    def iso(self) -> str:
        """``yyyy-MM-dd``; years outside 0000 to 9999 carry a sign."""
        if 0 <= self.year <= 9999:
            year = f"{self.year:04d}"
        else:
            year = f"{'-' if self.year < 0 else '+'}{abs(self.year):04d}"
        return f"{year}-{self.month:02d}-{self.day:02d}"

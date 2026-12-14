import calendar
from datetime import date

from .models import EffectRecord, Project, Status


def quarter_of(d: date) -> tuple[int, int]:
    return d.year, (d.month - 1) // 3 + 1


def previous_quarter(d: date) -> tuple[int, int]:
    year, q = quarter_of(d)
    return (year - 1, 4) if q == 1 else (year, q - 1)


def quarter_end(year: int, quarter: int) -> date:
    month = quarter * 3
    return date(year, month, calendar.monthrange(year, month)[1])


def missing_effect_projects(today: date):
    year, q = previous_quarter(today)
    done = EffectRecord.objects.filter(year=year, quarter=q).values("project_id")
    return (Project.objects.filter(status=Status.OPERATING, is_deleted=False,
                                   completed_date__isnull=False,
                                   completed_date__lte=quarter_end(year, q))
            .exclude(pk__in=done))

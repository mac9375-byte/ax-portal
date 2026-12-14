from datetime import date

from django.db.models import Q

from .models import Project, Status


def _int(value):
    try:
        v = int(value)
    except (TypeError, ValueError):
        return None
    return v if 0 < v <= 2**63 - 1 else None


def _date(value):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def filter_projects(params):
    """GET 유사 매핑으로 삭제되지 않은 과제를 거른다. 잘못된 값은 무시한다."""
    qs = Project.active.select_related("division", "proposer", "tech_type")
    if (v := _int(params.get("division"))) is not None:
        qs = qs.filter(division_id=v)
    if params.get("status") in Status.values:
        qs = qs.filter(status=params["status"])
    if (v := _int(params.get("tech_type"))) is not None:
        qs = qs.filter(tech_type_id=v)
    if d := _date(params.get("from")):
        qs = qs.filter(created_at__date__gte=d)
    if d := _date(params.get("to")):
        qs = qs.filter(created_at__date__lte=d)
    if q := (params.get("q") or "").replace("\x00", "").strip():
        qs = qs.filter(Q(title__icontains=q) | Q(as_is__icontains=q) | Q(to_be__icontains=q))
    return qs

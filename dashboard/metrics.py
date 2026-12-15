from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from statistics import median

from django.db.models import Sum
from django.db.models.functions import Coalesce

from accounts.models import Division
from projects.models import EffectRecord, Project, Status
from projects.quarters import quarter_of

METRICS = ("total", "conversion", "participation")


@dataclass
class DivisionMetrics:
    division: Division
    total: int
    by_status: dict
    conversion: float | None
    saved_hours: Decimal
    saved_cost: int
    participation: float | None


def _period_projects(start, end):
    qs = Project.active.all()
    if start:
        qs = qs.filter(created_at__date__gte=start)
    if end:
        qs = qs.filter(created_at__date__lte=end)  # end 포함
    return qs


def division_metrics(start: date | None = None, end: date | None = None,
                     include_closed: bool = True, include_rejected: bool = True) -> list[DivisionMetrics]:
    # include_closed/include_rejected는 total/by_status 표시에만 적용한다.
    # conversion(운영+종료 분자)과 participation은 종료 과제를 빼면 의미가 깨지므로 기간 내 전체 상태로 계산한다.
    counts = defaultdict(lambda: defaultdict(int))
    proposers = defaultdict(set)
    for div_id, status, proposer_id in _period_projects(start, end).values_list(
            "division_id", "status", "proposer_id"):
        counts[div_id][status] += 1
        proposers[div_id].add(proposer_id)

    # 효과는 기간과 무관한 누적 합계
    effects = {r["project__division_id"]: r for r in
               EffectRecord.objects.filter(project__is_deleted=False)
               .values("project__division_id")
               .annotate(h=Coalesce(Sum("saved_hours"), Decimal(0)), c=Coalesce(Sum("saved_cost"), 0))}

    rows = []
    for div in Division.objects.filter(is_active=True).order_by("sort_order", "name"):
        c = counts.get(div.pk, {})
        all_total = sum(c.values())
        denom = all_total - c.get(Status.REJECTED, 0)
        conversion = (c.get(Status.OPERATING, 0) + c.get(Status.CLOSED, 0)) / denom if denom else None
        # ponytail: 인원(headcount)은 관리자가 수기로 관리해 실제보다 적을 수 있어 100%로 상한을 둔다.
        #           소속 이력을 저장하게 되면 기간 내 실제 인원으로 바꾼다.
        participation = min(len(proposers.get(div.pk, ())) / div.headcount, 1.0) if div.headcount else None
        shown = {s: n for s, n in c.items() if (include_closed or s != Status.CLOSED)
                 and (include_rejected or s != Status.REJECTED)}
        eff = effects.get(div.pk)
        rows.append(DivisionMetrics(
            division=div, total=sum(shown.values()), by_status=shown, conversion=conversion,
            saved_hours=eff["h"] if eff else Decimal(0), saved_cost=eff["c"] if eff else 0,
            participation=participation,
        ))
    return rows


def flag_divisions(rows, threshold: float) -> dict[int, set[str]]:
    threshold = float(threshold)
    flags: dict[int, set[str]] = {}
    for metric in METRICS:
        values = [getattr(r, metric) for r in rows if getattr(r, metric) is not None]
        if not values:
            continue
        limit = median(values) * threshold
        for r in rows:
            v = getattr(r, metric)
            if v is not None and v < limit:
                flags.setdefault(r.division.id, set()).add(metric)
    return flags


def quarterly_trend(start: date | None = None, end: date | None = None,
                    include_closed: bool = True, include_rejected: bool = True):
    """분기별 제안 건수. 반환: (라벨 리스트, [{label: 분야명, data: [...]}])."""
    from django.utils import timezone
    counts = defaultdict(lambda: defaultdict(int))
    quarters = set()
    qs = _period_projects(start, end)
    if not include_closed:
        qs = qs.exclude(status=Status.CLOSED)
    if not include_rejected:
        qs = qs.exclude(status=Status.REJECTED)
    for div_id, created in qs.values_list("division_id", "created_at"):
        q = quarter_of(timezone.localtime(created).date())
        quarters.add(q)
        counts[div_id][q] += 1
    ordered = sorted(quarters)
    labels = [f"{y}년 {q}분기" for y, q in ordered]
    datasets = [{"label": d.name, "data": [counts[d.pk].get(q, 0) for q in ordered]}
                for d in Division.objects.filter(is_active=True).order_by("sort_order", "name")]
    return labels, datasets

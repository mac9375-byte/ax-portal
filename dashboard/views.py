from datetime import date

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.utils import timezone

from accounts.roles import is_portal_admin
from projects.models import Project, Status
from projects.quarters import missing_effect_projects, previous_quarter

from .metrics import division_metrics, flag_divisions, quarterly_trend
from .models import DashboardSetting


def _admin_only(request):
    if not is_portal_admin(request.user):
        raise PermissionDenied


def _parse_date(value):
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


@login_required
def index(request):
    _admin_only(request)
    start = _parse_date(request.GET.get("from"))
    end = _parse_date(request.GET.get("to"))
    include_closed = (request.GET.getlist("include_closed") or ["1"])[-1] != "0"
    include_rejected = (request.GET.getlist("include_rejected") or ["1"])[-1] != "0"
    rows = division_metrics(start, end, include_closed, include_rejected)
    threshold = DashboardSetting.get().threshold
    flags = flag_divisions(rows, threshold)
    statuses = [s for s in Status if (include_closed or s != Status.CLOSED)
                and (include_rejected or s != Status.REJECTED)]
    max_count = max((n for r in rows for n in r.by_status.values()), default=0)
    matrix = [{
        "row": r,
        "flags": flags.get(r.division.id, set()),
        "cells": [{"count": r.by_status.get(s.value, 0),
                   "alpha": round(0.6 * r.by_status.get(s.value, 0) / max_count, 2) if max_count else 0}
                  for s in statuses],
    } for r in rows]
    labels, datasets = quarterly_trend(start, end, include_closed, include_rejected)
    kpi = {
        "total": sum(r.total for r in rows),
        "operating": sum(r.by_status.get(Status.OPERATING, 0) for r in rows),
        "saved_cost": sum(r.saved_cost for r in rows),
        "pending": Project.active.filter(status__in=[Status.PROPOSED, Status.REVIEW]).count(),
    }
    return render(request, "dashboard/index.html", {
        "rows": rows, "matrix": matrix, "statuses": statuses, "threshold": threshold,
        "start": start, "end": end, "include_closed": include_closed,
        "include_rejected": include_rejected,
        "trend": {"labels": labels, "datasets": datasets}, "kpi": kpi,
    })


@login_required
def approvals(request):
    _admin_only(request)
    projects = (Project.active.filter(status__in=[Status.PROPOSED, Status.REVIEW])
                .select_related("division", "proposer").order_by("created_at"))
    return render(request, "dashboard/approval_queue.html", {"projects": projects})


@login_required
def missing_effects(request):
    _admin_only(request)
    today = timezone.localdate()
    year, q = previous_quarter(today)
    projects = (missing_effect_projects(today).select_related("division", "proposer")
                .prefetch_related("assignees"))
    return render(request, "dashboard/missing_effects.html", {
        "projects": projects, "quarter_label": f"{year}년 {q}분기",
    })

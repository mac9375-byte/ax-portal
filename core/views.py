import logging

from django.contrib.auth.decorators import login_required
from django.db import connection
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from projects.models import Project, Status

logger = logging.getLogger(__name__)

@login_required
def home(request):
    user = request.user
    mine = (Project.active.filter(Q(proposer=user) | Q(assignees=user)).distinct()
            .order_by("-updated_at"))
    my_groups = []
    for status in Status:
        items = [p for p in mine if p.status == status]
        if items:
            my_groups.append((status, items))
    division = user.division
    division_counts = []
    if division:
        counts = dict(Project.active.filter(division=division).values_list("status")
                      .annotate(n=Count("pk")))
        division_counts = [(s, counts.get(s.value, 0)) for s in Status]
    return render(request, "home.html", {
        "my_groups": my_groups, "division": division, "division_counts": division_counts,
    })


@require_GET
def healthz(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        logger.exception("healthz: DB check failed")
        return HttpResponse("db error", status=503, content_type="text/plain")
    return HttpResponse("ok", content_type="text/plain")

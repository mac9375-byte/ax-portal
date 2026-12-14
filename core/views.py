from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import render

from projects.models import Project, Status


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

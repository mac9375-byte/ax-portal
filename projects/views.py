from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.models import Division
from accounts.roles import is_portal_admin
from audit.models import Action
from audit.services import record

from .filters import filter_projects
from .forms import ProjectEditForm, ProjectProposeForm
from .models import Project, Status, TechType
from .permissions import can_edit, can_transition, can_view
from .services import TransitionError, allowed_targets, transition


def _get_viewable(request, pk):
    project = get_object_or_404(Project.objects, pk=pk)
    if not can_view(request.user, project):
        raise Http404
    return project


def _json_value(value):
    if hasattr(value, "pk"):
        return value.pk
    if hasattr(value, "all"):
        return sorted(o.pk for o in value.all())
    if value is None or isinstance(value, (bool, int)):
        return value
    return str(value)


@login_required
def project_list(request):
    qs = filter_projects(request.GET)
    page_obj = Paginator(qs, 20).get_page(request.GET.get("page"))
    query = request.GET.copy()
    query.pop("page", None)
    return render(request, "projects/list.html", {
        "page_obj": page_obj,
        "querystring": query.urlencode(),
        "divisions": Division.objects.all(),
        "tech_types": TechType.objects.all(),
        "statuses": Status.choices,
        "params": request.GET,
    })


@login_required
def project_create(request):
    if request.method == "POST":
        form = ProjectProposeForm(request.POST)
        if form.is_valid():
            project = form.save(commit=False)
            project.proposer = request.user
            project.save()
            record(request.user, Action.CREATE, project, after={"title": project.title}, request=request)
            messages.success(request, "과제를 제안했습니다.")
            return redirect("projects:detail", pk=project.pk)
    else:
        form = ProjectProposeForm(initial={"division": request.user.division_id})
    return render(request, "projects/form.html", {"form": form, "title": "신규 과제 제안"})


@login_required
def project_detail(request, pk):
    project = _get_viewable(request, pk)
    buttons = [(s, Status(s).label) for s in sorted(allowed_targets(project))
               if can_transition(request.user, project, s)]
    return render(request, "projects/detail.html", {
        "project": project,
        "history": project.history.select_related("actor"),
        "assignees": project.assignees.all(),
        "buttons": buttons,
        "can_edit": can_edit(request.user, project),
    })


@login_required
def project_edit(request, pk):
    project = _get_viewable(request, pk)
    if not can_edit(request.user, project):
        raise PermissionDenied
    if request.method == "POST":
        old = Project.objects.get(pk=project.pk)  # is_valid()가 instance를 바꾸므로 변경 전 사본을 쓴다
        form = ProjectEditForm(request.POST, instance=project)
        if form.is_valid():
            before = {f: _json_value(getattr(old, f)) for f in form.changed_data}
            project = form.save()
            after = {f: _json_value(getattr(project, f)) for f in form.changed_data}
            if form.changed_data:
                record(request.user, Action.UPDATE, project, before=before, after=after, request=request)
            messages.success(request, "수정했습니다.")
            return redirect("projects:detail", pk=project.pk)
    else:
        form = ProjectEditForm(instance=project)
    return render(request, "projects/form.html", {"form": form, "title": "과제 수정", "project": project})


@login_required
@require_POST
def project_transition(request, pk):
    project = _get_viewable(request, pk)
    try:
        transition(project, request.POST.get("to_status", ""), request.user, request.POST.get("reason", ""))
        messages.success(request, "상태를 변경했습니다.")
    except TransitionError as e:
        messages.error(request, str(e))
    return redirect("projects:detail", pk=pk)


@login_required
@require_POST
def project_delete(request, pk):
    if not is_portal_admin(request.user):
        raise PermissionDenied
    project = get_object_or_404(Project.objects, pk=pk)
    project.is_deleted = True
    project.save(update_fields=["is_deleted", "updated_at"])
    record(request.user, Action.DELETE, project, before={"is_deleted": False},
           after={"is_deleted": True}, request=request)
    messages.success(request, "과제를 삭제했습니다.")
    return redirect("projects:list")

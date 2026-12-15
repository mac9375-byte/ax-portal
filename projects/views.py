from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import FileResponse, Http404, HttpResponse
from django.utils import timezone
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.models import Division
from accounts.roles import is_portal_admin
from audit.models import Action
from audit.services import record

from .filters import filter_projects
from .export import build_workbook
from .forms import EffectForm, ProjectEditForm, ProjectProposeForm
from .models import Attachment, Comment, EffectRecord, Project, Status, TechType
from .permissions import can_edit, can_transition, can_view
from .quarters import previous_quarter
from .services import TransitionError, allowed_targets, transition
from .uploads import clean_name, safe_stored_name, validate_upload


REASON_MAX = 1000
COMMENT_MAX = 5000
EFFECT_STATUSES = (Status.OPERATING, Status.CLOSED)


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


EXPORT_FILTER_KEYS = ("q", "division", "status", "tech_type", "from", "to")


@login_required
def project_export(request):
    qs = filter_projects(request.GET)
    count = qs.count()
    filters = {k: v for k in EXPORT_FILTER_KEYS if (v := request.GET.get(k, "").replace("\x00", ""))}
    record(request.user, Action.EXPORT, after={"filters": filters, "count": count}, request=request)
    resp = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="ax_projects_{timezone.localdate():%Y%m%d}.xlsx"'
    build_workbook(qs).save(resp)
    return resp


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
        "comments": project.comments.select_related("author"),
        "attachments": project.attachments.select_related("uploaded_by"),
        "effects": project.effects.order_by("-year", "-quarter"),
        "effect_open": project.status in EFFECT_STATUSES,
        "effect_defaults": dict(zip(("year", "quarter"), previous_quarter(timezone.localdate()))),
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
    reason = request.POST.get("reason", "").replace("\x00", "")
    if len(reason) > REASON_MAX:
        messages.error(request, f"사유는 {REASON_MAX}자 이하로 입력하세요.")
        return redirect("projects:detail", pk=pk)
    try:
        transition(project, request.POST.get("to_status", ""), request.user, reason)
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
    if project.is_deleted:
        messages.info(request, "이미 삭제된 과제입니다.")
        return redirect("projects:list")
    project.is_deleted = True
    project.save(update_fields=["is_deleted", "updated_at"])
    record(request.user, Action.DELETE, project, before={"is_deleted": False},
           after={"is_deleted": True}, request=request)
    messages.success(request, "과제를 삭제했습니다.")
    return redirect("projects:list")


@login_required
@require_POST
def comment_add(request, pk):
    project = _get_viewable(request, pk)
    body = request.POST.get("body", "").replace("\x00", "").strip()
    if len(body) > COMMENT_MAX:
        messages.error(request, f"메모는 {COMMENT_MAX}자 이하로 입력하세요.")
    elif body:
        with transaction.atomic():
            c = Comment.objects.create(project=project, author=request.user, body=body)
            record(request.user, Action.CREATE, c, after={"project": project.pk, "length": len(body)},
                   request=request)
    else:
        messages.error(request, "메모 내용을 입력하세요.")
    return redirect("projects:detail", pk=pk)


@login_required
@require_POST
def attachment_upload(request, pk):
    project = _get_viewable(request, pk)
    if not can_edit(request.user, project):
        raise PermissionDenied
    f = request.FILES.get("file")
    if f is None:
        messages.error(request, "파일을 선택하세요.")
        return redirect("projects:detail", pk=pk)
    try:
        validate_upload(f)
    except ValidationError as e:
        messages.error(request, " ".join(e.messages))
        return redirect("projects:detail", pk=pk)
    original = clean_name(f.name)[:255]
    f.name = safe_stored_name(f.name)
    att = Attachment(project=project, file=f, original_name=original, size=f.size, uploaded_by=request.user)
    try:
        with transaction.atomic():  # 첨부 행과 감사 기록은 함께 저장되거나 함께 취소된다
            att.save()
            record(request.user, Action.CREATE, att,
                   after={"project": project.pk, "name": original, "size": att.size}, request=request)
    except Exception:
        if att.file.name:
            att.file.storage.delete(att.file.name)  # DB가 취소되면 저장된 파일도 지운다
        raise
    messages.success(request, "파일을 첨부했습니다.")
    return redirect("projects:detail", pk=pk)


@login_required
def attachment_download(request, pk):
    att = get_object_or_404(Attachment.objects.select_related("project"), pk=pk)
    if not can_view(request.user, att.project):
        raise Http404
    try:
        fh = att.file.open("rb")
    except FileNotFoundError:
        raise Http404
    return FileResponse(fh, as_attachment=True, filename=att.original_name)


def _effect_values(e):
    return {"saved_hours": str(e.saved_hours), "saved_cost": e.saved_cost, "memo": e.memo}


@login_required
@require_POST
def effect_save(request, pk):
    project = _get_viewable(request, pk)
    if not can_edit(request.user, project) or project.status not in EFFECT_STATUSES:
        raise PermissionDenied
    form = EffectForm(request.POST)
    if not form.is_valid():
        errors = " ".join(e for errs in form.errors.values() for e in errs)
        messages.error(request, f"실적 입력값이 올바르지 않습니다. {errors}")
        return redirect("projects:detail", pk=pk)
    d = form.cleaned_data
    old = EffectRecord.objects.filter(project=project, year=d["year"], quarter=d["quarter"]).first()
    effect, _ = EffectRecord.objects.update_or_create(
        project=project, year=d["year"], quarter=d["quarter"],
        defaults={"saved_hours": d["saved_hours"], "saved_cost": d["saved_cost"],
                  "memo": d["memo"], "entered_by": request.user})
    record(request.user, Action.EFFECT_SAVE, effect,
           before=_effect_values(old) if old else None,
           after={"year": d["year"], "quarter": d["quarter"], **_effect_values(effect)}, request=request)
    messages.success(request, "효과 실적을 저장했습니다.")
    return redirect("projects:detail", pk=pk)

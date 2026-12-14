from django.db import transaction
from django.utils import timezone

from audit.models import Action
from audit.services import record

from .models import Project, Status, StatusHistory
from .notifications import notify_status_change
from .permissions import can_transition


class TransitionError(Exception):
    pass


ALLOWED = {
    Status.PROPOSED: {Status.REVIEW},
    Status.REVIEW: {Status.APPROVED, Status.REJECTED, Status.ON_HOLD},
    Status.APPROVED: {Status.DEVELOPING, Status.ON_HOLD},
    Status.DEVELOPING: {Status.OPERATING, Status.ON_HOLD},
    Status.OPERATING: {Status.CLOSED},
    Status.REJECTED: {Status.PROPOSED},
}
REASON_REQUIRED = {Status.REJECTED, Status.ON_HOLD, Status.CLOSED}


def _resume_target(project):
    last = (StatusHistory.objects.filter(project=project, to_status=Status.ON_HOLD)
            .order_by("-created_at", "-pk").first())
    return last.from_status if last else None


def _targets(project, status):
    if status == Status.ON_HOLD:
        target = _resume_target(project)
        return {target} if target else set()
    return set(ALLOWED.get(status, set()))


def allowed_targets(project) -> set:
    return _targets(project, project.status)


def transition(project, to_status, actor, reason="") -> StatusHistory:
    reason = (reason or "").strip()
    with transaction.atomic():
        # 전달받은 객체가 아닌 DB 최신 상태로 판정한다(동시·오래된 객체 방어).
        locked = Project.objects.select_for_update().get(pk=project.pk)
        current = locked.status
        if to_status not in _targets(locked, current):
            raise TransitionError(f"허용되지 않은 상태 전이입니다: {current} → {to_status}")
        if not can_transition(actor, locked, to_status):
            raise TransitionError("상태를 변경할 권한이 없습니다.")
        if to_status in REASON_REQUIRED and not reason:
            raise TransitionError("사유를 입력해야 합니다.")
        locked.status = to_status
        fields = ["status", "updated_at"]
        if to_status == Status.OPERATING and locked.completed_date is None:
            locked.completed_date = timezone.localdate()
            fields.append("completed_date")
        locked.save(update_fields=fields)
        history = StatusHistory.objects.create(
            project=locked, from_status=current, to_status=to_status, actor=actor, reason=reason,
        )
        record(actor, Action.STATUS_CHANGE, target=locked,
               before={"status": current}, after={"status": to_status})
        transaction.on_commit(lambda: notify_status_change(history))
    project.status = locked.status
    project.completed_date = locked.completed_date
    return history

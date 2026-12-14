from accounts.roles import is_portal_admin

from .models import Status


def _active(user) -> bool:
    return bool(user and user.is_authenticated and user.is_active)


def _is_owner(user, project) -> bool:
    return (project.proposer_id == user.pk
            or project.assignees.filter(pk=user.pk).exists())


def can_view(user, project) -> bool:
    if not _active(user):
        return False
    return not project.is_deleted or is_portal_admin(user)


def can_edit(user, project) -> bool:
    if not _active(user):
        return False
    if is_portal_admin(user):
        return True
    return project.status != Status.CLOSED and _is_owner(user, project)


def can_transition(user, project, to_status) -> bool:
    # 허용 전이표 검증은 services.transition 몫. 여기서는 "누가"만 판정한다.
    if project.is_deleted or not _active(user):
        return False
    if is_portal_admin(user):
        return True
    pair = (project.status, to_status)
    if pair in {(Status.APPROVED, Status.DEVELOPING), (Status.DEVELOPING, Status.OPERATING)}:
        return project.assignees.filter(pk=user.pk).exists()
    if pair == (Status.REJECTED, Status.PROPOSED):
        return project.proposer_id == user.pk
    return False

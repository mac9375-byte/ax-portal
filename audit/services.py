from .models import Action, AuditLog


def record(actor, action: Action, target=None, before=None, after=None, request=None) -> AuditLog:
    target_type = target_id = ""
    if target is not None:
        target_type = f"{target._meta.app_label}.{target._meta.model_name}"
        target_id = str(target.pk)
    ip = request.META.get("REMOTE_ADDR") if request is not None else None
    if actor is not None and not getattr(actor, "is_authenticated", False):
        actor = None
    return AuditLog.objects.create(
        actor=actor, action=action, target_type=target_type, target_id=target_id,
        before=before, after=after, ip=ip,
    )

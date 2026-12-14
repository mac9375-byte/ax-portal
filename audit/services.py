import ipaddress

from django.conf import settings

from .models import Action, AuditLog


def client_ip(request):
    remote = request.META.get("REMOTE_ADDR")
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if remote in settings.TRUSTED_PROXIES and xff:
        hop = xff.split(",")[-1].strip()
        try:
            return str(ipaddress.ip_address(hop))
        except ValueError:
            pass
    return remote


def record(actor, action: Action, target=None, before=None, after=None, request=None) -> AuditLog:
    target_type = target_id = ""
    if target is not None:
        target_type = f"{target._meta.app_label}.{target._meta.model_name}"
        target_id = str(target.pk)
    ip = client_ip(request) if request is not None else None
    if actor is not None and not getattr(actor, "is_authenticated", False):
        actor = None
    return AuditLog.objects.create(
        actor=actor, action=action, target_type=target_type, target_id=target_id,
        before=before, after=after, ip=ip,
    )

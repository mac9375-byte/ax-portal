from datetime import date, datetime, time, timezone
from decimal import Decimal

from audit.models import Action
from audit.services import record

ROLE_FIELDS = {"is_active", "is_staff", "is_superuser", "division"}
M2M_FIELDS = ("groups", "user_permissions", "permissions")
SECRET_FIELDS = {"password"}


def _plain(value):
    if isinstance(value, datetime) and value.tzinfo is not None:
        value = value.astimezone(timezone.utc)
    if isinstance(value, (Decimal, date, datetime, time)):
        return str(value)
    return value


def _snapshot(obj, names):
    fields = {f.name: f for f in obj._meta.concrete_fields}
    return {n: _plain(fields[n].value_from_object(obj)) for n in names if n in fields and n not in SECRET_FIELDS}


def _m2m_state(obj, name):
    manager = getattr(obj, name)
    if name == "groups":
        return sorted(manager.values_list("name", flat=True))
    return sorted(manager.values_list("codename", flat=True))


class AuditedAdminMixin:
    """관리 화면 변경을 audit.record()로 남긴다. 삭제는 막는다(is_active로 비활성화)."""

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        before = None
        if change:
            names = list(form.changed_data)
            old = type(obj).objects.filter(pk=obj.pk).first()
            before = _snapshot(old, names) if old else {}
        else:
            names = list(form.fields)
        super().save_model(request, obj, form, change)
        after = _snapshot(obj, names)
        if change:
            before = {k: v for k, v in before.items() if k in after}
            if before == after:
                return
            after = {k: v for k, v in after.items() if before.get(k) != v}
            before = {k: before[k] for k in after}
        if not after:
            return
        is_role = obj._meta.model_name == "group" or (
            obj._meta.model_name == "user" and bool(ROLE_FIELDS & set(after)))
        record(request.user, Action.ROLE_CHANGE if is_role else Action.MASTER_CHANGE,
               target=obj, before=before, after=after, request=request)

    def save_related(self, request, form, formsets, change):
        obj = form.instance
        names = [n for n in M2M_FIELDS if n in form.fields and hasattr(obj, n)]
        before = {n: _m2m_state(obj, n) for n in names} if obj.pk else {}
        super().save_related(request, form, formsets, change)
        after = {n: _m2m_state(obj, n) for n in names}
        diff = [n for n in names if before.get(n, []) != after[n]]
        if diff:
            record(request.user, Action.ROLE_CHANGE, target=obj,
                   before={n: before.get(n, []) for n in diff}, after={n: after[n] for n in diff},
                   request=request)

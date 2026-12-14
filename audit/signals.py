from django.contrib.auth.models import Group
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver

from accounts.roles import USER_GROUP

from .models import Action
from .services import record


@receiver(user_logged_in)
def on_login(sender, request, user, **kwargs):
    record(user, Action.LOGIN, target=user, request=request)


@receiver(user_login_failed)
def on_login_failed(sender, credentials, request=None, **kwargs):
    # 비밀번호 등 나머지 credentials는 기록하지 않는다.
    record(None, Action.LOGIN_FAILED, after={"username": str(credentials.get("username", ""))[:150]}, request=request)


@receiver(user_logged_out)
def on_logout(sender, request, user, **kwargs):
    if user is not None:
        record(user, Action.LOGOUT, target=user, request=request)


def add_new_ldap_user_to_user_group(sender, user=None, **kwargs):
    group, _ = Group.objects.get_or_create(name=USER_GROUP)
    if user.pk is None:
        user.save()
    user.groups.add(group)


# django-auth-ldap는 AD 서버에서만 설치되므로 import 가능할 때만 연결한다.
try:
    from django_auth_ldap.backend import populate_user
except ImportError:  # pragma: no cover
    pass
else:
    populate_user.connect(add_new_ldap_user_to_user_group)

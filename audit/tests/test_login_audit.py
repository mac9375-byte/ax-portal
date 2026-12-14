from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from accounts.roles import ADMIN_GROUP, USER_GROUP
from audit.models import Action, AuditLog
from audit.signals import add_new_ldap_user_to_user_group


class LoginAuditTests(TestCase):
    def setUp(self):
        self.u = get_user_model().objects.create_user(username="u", password="pw", employee_no="E1")

    def test_login_success_audited(self):
        self.client.post(reverse("login"), {"username": "u", "password": "pw"})
        self.assertTrue(AuditLog.objects.filter(action=Action.LOGIN, actor=self.u).exists())

    def test_login_failure_audited_without_password(self):
        self.client.post(reverse("login"), {"username": "u", "password": "bad"})
        log = AuditLog.objects.get(action=Action.LOGIN_FAILED)
        self.assertEqual(log.after, {"username": "u"})  # 비밀번호는 기록하지 않음

    def test_logout_audited(self):
        self.client.login(username="u", password="pw")
        self.client.post(reverse("logout"))
        self.assertTrue(AuditLog.objects.filter(action=Action.LOGOUT, actor=self.u).exists())

    def test_inactive_user_cannot_login(self):
        self.u.is_active = False
        self.u.save()
        self.assertFalse(self.client.login(username="u", password="pw"))

    def test_home_requires_login(self):
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_home_renders_when_logged_in(self):
        self.client.login(username="u", password="pw")
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_admin_menu_only_for_admin(self):
        self.client.login(username="u", password="pw")
        self.assertNotContains(self.client.get("/"), "/dashboard/")
        self.u.groups.add(Group.objects.get_or_create(name=ADMIN_GROUP)[0])
        self.assertContains(self.client.get("/"), "/dashboard/")

    def test_new_ldap_user_added_to_user_group(self):
        add_new_ldap_user_to_user_group(sender=None, user=self.u)
        self.assertTrue(self.u.groups.filter(name=USER_GROUP).exists())


class LongUsernameTests(TestCase):
    def test_failed_login_username_truncated(self):
        self.client.post(reverse("login"), {"username": "a" * 500, "password": "bad"})
        self.assertEqual(len(AuditLog.objects.get(action=Action.LOGIN_FAILED).after["username"]), 150)

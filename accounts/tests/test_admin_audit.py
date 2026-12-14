from django.apps import apps
from django.contrib import admin
from django.contrib.auth.models import Group
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Division, User
from audit.models import Action, AuditLog
from dashboard.models import DashboardSetting
from projects.models import TechType


class AdminAuditTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.root = User.objects.create_superuser("root", password="pw-test-1234")
        cls.div = Division.objects.create(name="생산", headcount=10)
        cls.group, _ = Group.objects.get_or_create(name="관리자")
        cls.target = User.objects.create_user("kim", password="pw-test-1234", division=cls.div)
        cls.target.date_joined = cls.target.date_joined.replace(microsecond=0)
        cls.target.save()

    def setUp(self):
        self.client.force_login(self.root)

    def user_post(self, **over):
        t = self.target
        t.refresh_from_db()
        joined = timezone.localtime(t.date_joined)
        data = {
            "username": t.username, "first_name": "", "last_name": "", "email": "",
            "is_active": "on" if t.is_active else "",
            "date_joined_0": joined.strftime("%Y-%m-%d"), "date_joined_1": joined.strftime("%H:%M:%S"),
            "employee_no": t.employee_no or "", "division": t.division_id or "",
        }
        data.update(over)
        return {k: v for k, v in data.items() if v != ""}

    def post_user(self, **over):
        url = reverse("admin:accounts_user_change", args=[self.target.pk])
        resp = self.client.post(url, self.user_post(**over))
        self.assertEqual(resp.status_code, 302, getattr(resp, "context", None) and resp.context["adminform"].form.errors)

    def test_group_change_logged_as_role_change(self):
        self.post_user(groups=[self.group.pk])
        log = AuditLog.objects.get(action=Action.ROLE_CHANGE, target_id=str(self.target.pk))
        self.assertEqual(log.before["groups"], [])
        self.assertEqual(log.after["groups"], ["관리자"])
        self.assertEqual(log.actor, self.root)
        self.assertIsNotNone(log.ip)

    def test_deactivate_user_logged(self):
        self.post_user(is_active="")
        log = AuditLog.objects.get(action=Action.ROLE_CHANGE, target_id=str(self.target.pk))
        self.assertEqual(log.before["is_active"], True)
        self.assertEqual(log.after["is_active"], False)
        self.assertNotIn("password", log.before)

    def test_unchanged_save_not_logged(self):
        self.post_user()
        self.assertFalse(AuditLog.objects.filter(target_id=str(self.target.pk)).exists())

    def test_division_headcount_change_logged(self):
        url = reverse("admin:accounts_division_change", args=[self.div.pk])
        resp = self.client.post(url, {"name": "생산", "sort_order": 0, "headcount": 25, "is_active": "on"})
        self.assertEqual(resp.status_code, 302)
        log = AuditLog.objects.get(action=Action.MASTER_CHANGE, target_type="accounts.division")
        self.assertEqual(log.before, {"headcount": 10})
        self.assertEqual(log.after, {"headcount": 25})

    def test_techtype_create_logged(self):
        resp = self.client.post(reverse("admin:projects_techtype_add"), {"name": "RPA", "sort_order": 1, "is_active": "on"})
        self.assertEqual(resp.status_code, 302)
        log = AuditLog.objects.get(action=Action.MASTER_CHANGE, target_type="projects.techtype")
        self.assertIsNone(log.before)
        self.assertEqual(log.after["name"], "RPA")

    def test_dashboard_threshold_logged_once(self):
        s = DashboardSetting.objects.first() or DashboardSetting.objects.create()
        url = reverse("admin:dashboard_dashboardsetting_change", args=[s.pk])
        resp = self.client.post(url, {"threshold": "0.40"})
        self.assertEqual(resp.status_code, 302)
        logs = AuditLog.objects.filter(action=Action.MASTER_CHANGE, target_type="dashboard.dashboardsetting")
        self.assertEqual(logs.count(), 1)
        self.assertEqual(logs[0].after, {"threshold": "0.40"})

    def test_project_not_in_admin(self):
        self.assertFalse(admin.site.is_registered(apps.get_model("projects", "Project")))

    def test_delete_disabled(self):
        request = RequestFactory().get("/")
        request.user = self.root
        for model in (User, Division, TechType):
            self.assertFalse(admin.site._registry[model].has_delete_permission(request), model)


class GroupAdminAuditTests(TestCase):
    def setUp(self):
        self.root = User.objects.create_superuser("root2", password="pw-test-1234")
        self.client.force_login(self.root)

    def test_group_rename_logged_and_delete_disabled(self):
        g = Group.objects.create(name="옛이름")
        resp = self.client.post(reverse("admin:auth_group_change", args=[g.pk]), {"name": "새이름"})
        self.assertEqual(resp.status_code, 302)
        log = AuditLog.objects.get(action=Action.ROLE_CHANGE, target_type="auth.group")
        self.assertEqual((log.before, log.after), ({"name": "옛이름"}, {"name": "새이름"}))
        req = RequestFactory().get("/")
        req.user = self.root
        self.assertFalse(admin.site._registry[Group].has_delete_permission(req))

    def test_group_permission_change_logged(self):
        from django.contrib.auth.models import Permission
        g = Group.objects.create(name="g")
        perm = Permission.objects.get(codename="view_auditlog")
        resp = self.client.post(reverse("admin:auth_group_change", args=[g.pk]),
                                {"name": "g", "permissions": [perm.pk]})
        self.assertEqual(resp.status_code, 302)
        log = AuditLog.objects.get(action=Action.ROLE_CHANGE, target_type="auth.group")
        self.assertEqual(log.after["permissions"], ["view_auditlog"])


class PasswordChangeAuditTests(TestCase):
    def test_admin_password_change_logged_without_value(self):
        root = User.objects.create_superuser("root3", password="pw-test-1234")
        target = User.objects.create_user("lee", password="old-pw-1234")
        self.client.force_login(root)
        resp = self.client.post(reverse("admin:auth_user_password_change", args=[target.pk]),
                                {"password1": "Brand-new-pw-98", "password2": "Brand-new-pw-98"})
        self.assertEqual(resp.status_code, 302)
        log = AuditLog.objects.get(action=Action.ROLE_CHANGE, target_id=str(target.pk))
        self.assertEqual(log.after, {"password_changed": True})
        self.assertNotIn("Brand-new", str(log.before) + str(log.after))

    def test_failed_password_change_not_logged(self):
        root = User.objects.create_superuser("root4", password="pw-test-1234")
        target = User.objects.create_user("park", password="old-pw-1234")
        self.client.force_login(root)
        self.client.post(reverse("admin:auth_user_password_change", args=[target.pk]),
                         {"password1": "a", "password2": "b"})
        self.assertFalse(AuditLog.objects.filter(target_id=str(target.pk)).exists())

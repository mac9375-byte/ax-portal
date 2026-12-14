from django.contrib.admin.sites import site
from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase, override_settings

from audit.admin import AuditLogAdmin
from audit.models import Action, AuditLog
from audit.services import record

User = get_user_model()


class AuditLogTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("alice", password="x")

    def test_record_stores_target_and_diff(self):
        log = record(self.user, Action.UPDATE, target=self.user, before={"a": 1}, after={"a": 2})
        self.assertEqual((log.target_type, log.target_id), ("accounts.user", str(self.user.pk)))
        self.assertEqual(log.after, {"a": 2})

    def test_record_stores_ip_from_request(self):
        req = RequestFactory().get("/", REMOTE_ADDR="10.1.2.3")
        self.assertEqual(record(self.user, Action.LOGIN, request=req).ip, "10.1.2.3")

    def test_log_cannot_be_updated(self):
        log = record(self.user, Action.LOGIN)
        log.action = Action.LOGOUT
        with self.assertRaises(PermissionError):
            log.save()

    def test_log_cannot_be_deleted(self):
        with self.assertRaises(PermissionError):
            record(self.user, Action.LOGIN).delete()

    def test_admin_has_no_add_change_or_delete(self):
        admin_user = User.objects.create_superuser("root", password="x")
        req = RequestFactory().get("/")
        req.user = admin_user
        ma = AuditLogAdmin(AuditLog, site)
        self.assertFalse(ma.has_add_permission(req))
        self.assertFalse(ma.has_change_permission(req))
        self.assertFalse(ma.has_delete_permission(req))


class ClientIpTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("bob", password="x")

    def ip(self, **meta):
        return record(self.user, Action.LOGIN, request=RequestFactory().get("/", **meta)).ip

    def test_untrusted_remote_ignores_xff(self):
        self.assertEqual(self.ip(REMOTE_ADDR="10.1.2.3", HTTP_X_FORWARDED_FOR="9.9.9.9"), "10.1.2.3")

    @override_settings(TRUSTED_PROXIES=["10.0.0.1"])
    def test_trusted_proxy_uses_last_xff_hop(self):
        self.assertEqual(
            self.ip(REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR="6.6.6.6, 192.168.1.5 "), "192.168.1.5")

    @override_settings(TRUSTED_PROXIES=["10.0.0.1"])
    def test_trusted_proxy_invalid_xff_falls_back(self):
        self.assertEqual(self.ip(REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR="not-an-ip"), "10.0.0.1")

    @override_settings(TRUSTED_PROXIES=["10.0.0.1"])
    def test_trusted_proxy_without_xff(self):
        self.assertEqual(self.ip(REMOTE_ADDR="10.0.0.1"), "10.0.0.1")


class AuditAdminConfigTests(TestCase):
    def test_date_hierarchy(self):
        self.assertEqual(AuditLogAdmin.date_hierarchy, "created_at")

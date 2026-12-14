from unittest import mock

from django.core.management import call_command
from django.db import OperationalError
from django.test import TestCase, override_settings


class HealthzTests(TestCase):
    def test_healthz_ok_without_login(self):
        resp = self.client.get("/healthz")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.content.decode(), "ok")

    def test_healthz_503_when_db_down(self):
        with mock.patch("django.db.connection.cursor", side_effect=OperationalError("secret detail")):
            resp = self.client.get("/healthz")
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.content.decode(), "db error")

    def test_healthz_get_only(self):
        self.assertEqual(self.client.post("/healthz").status_code, 405)


@override_settings(
    DEBUG=False,
    SECRET_KEY="x7Qp-" * 12 + "Zk9!vB2#nL5@wR8$",
    ALLOWED_HOSTS=["portal.example.com"],
    SESSION_COOKIE_SECURE=True,
    CSRF_COOKIE_SECURE=True,
    SECURE_CONTENT_TYPE_NOSNIFF=True,
    X_FRAME_OPTIONS="DENY",
    SECURE_SSL_REDIRECT=True,
    SECURE_HSTS_SECONDS=31536000,
)
class DeployCheckTests(TestCase):
    def test_check_deploy_passes_with_production_settings(self):
        call_command("check", "--deploy", "--fail-level", "ERROR")


class SecuritySettingsTests(TestCase):
    def test_session_age_and_frame_options(self):
        from django.conf import settings
        self.assertEqual(settings.SESSION_COOKIE_AGE, 8 * 3600)
        self.assertEqual(settings.X_FRAME_OPTIONS, "DENY")


class HealthzProbeTests(TestCase):
    @override_settings(SECURE_SSL_REDIRECT=True, SECURE_REDIRECT_EXEMPT=[r"^healthz$"])
    def test_healthz_not_redirected_to_https(self):
        self.assertEqual(self.client.get("/healthz").status_code, 200)

    def test_healthz_logs_db_failure(self):
        with mock.patch("django.db.connection.cursor", side_effect=OperationalError("x")):
            with self.assertLogs("core.views", level="ERROR"):
                self.client.get("/healthz")


class AuthUrlTests(TestCase):
    def test_only_login_logout_exposed(self):
        self.assertEqual(self.client.get("/accounts/login/").status_code, 200)
        for path in ("password_reset/", "password_change/", "reset/done/"):
            self.assertEqual(self.client.get("/accounts/" + path).status_code, 404, path)

from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from accounts.roles import ADMIN_GROUP
from audit.models import Action, AuditLog
from dashboard.admin import DashboardSettingAdmin
from dashboard.models import DashboardSetting
from projects.models import Status
from projects.tests.factories import make_division, make_project, make_user

URLS = ("dashboard:index", "dashboard:approvals", "dashboard:missing_effects")


def admin_user():
    a = make_user()
    a.groups.add(Group.objects.get_or_create(name=ADMIN_GROUP)[0])
    return a


class AccessTests(TestCase):
    def test_non_admin_403(self):
        self.client.force_login(make_user())
        for n in URLS:
            self.assertEqual(self.client.get(reverse(n)).status_code, 403, n)

    def test_anonymous_redirects_to_login(self):
        for n in URLS:
            r = self.client.get(reverse(n))
            self.assertEqual(r.status_code, 302, n)
            self.assertIn("/accounts/login/", r["Location"])

    def test_admin_200(self):
        self.client.force_login(admin_user())
        for n in URLS:
            self.assertEqual(self.client.get(reverse(n)).status_code, 200, n)


class DashboardTests(TestCase):
    def setUp(self):
        self.client.force_login(admin_user())

    def _setup_divisions(self):
        for total in (10, 8, 5):
            d = make_division(headcount=0)
            for _ in range(total):
                make_project(division=d)
        return d  # the one with 5

    def test_threshold_change_changes_flags(self):
        self._setup_divisions()
        self.assertNotContains(self.client.get(reverse("dashboard:index")), "<span class=\"badge\">개선 필요</span>")
        DashboardSetting.objects.update_or_create(pk=1, defaults={"threshold": Decimal("0.90")})
        self.assertContains(self.client.get(reverse("dashboard:index")), "<span class=\"badge\">개선 필요</span>")

    def test_bad_params_ignored(self):
        r = self.client.get(reverse("dashboard:index"), {"from": "zzz", "to": "2026-99-99", "include_closed": "x"})
        self.assertEqual(r.status_code, 200)

    def test_period_and_include_closed_params(self):
        d = make_division()
        make_project(division=d, status=Status.CLOSED)
        r = self.client.get(reverse("dashboard:index"), {"include_closed": "0"})
        row = next(x for x in r.context["rows"] if x.division.pk == d.pk)
        self.assertEqual(row.total, 0)
        r = self.client.get(reverse("dashboard:index"), {"from": "2999-01-01"})
        self.assertEqual(r.context["rows"][0].total, 0)

    def test_include_closed_like_browser_submit(self):
        d = make_division()
        make_project(division=d, status=Status.CLOSED)

        def total(qs):
            r = self.client.get(reverse("dashboard:index") + qs)
            return next(x for x in r.context["rows"] if x.division.pk == d.pk).total
        self.assertEqual(total("?include_closed=0"), 0)
        self.assertEqual(total("?include_closed=0&include_closed=1"), 1)
        self.assertEqual(total(""), 1)

    def test_chart_data_json_script(self):
        make_project()
        self.assertContains(self.client.get(reverse("dashboard:index")), 'id="trend-data"')


class QueueTests(TestCase):
    def setUp(self):
        self.client.force_login(admin_user())

    def test_approval_queue_proposed_and_review_oldest_first(self):
        a = make_project(title="먼저", status=Status.REVIEW)
        b = make_project(title="나중", status=Status.REVIEW)
        c = make_project(title="제안상태", status=Status.PROPOSED)
        make_project(title="운영중", status=Status.OPERATING)
        make_project(title="삭제됨", status=Status.REVIEW, is_deleted=True)
        r = self.client.get(reverse("dashboard:approvals"))
        self.assertEqual([p.pk for p in r.context["projects"]], [a.pk, b.pk, c.pk])
        self.assertContains(r, reverse("projects:detail", args=[a.pk]))
        self.assertNotContains(r, "운영중")
        self.assertNotContains(r, "삭제됨")

    def test_missing_effects_lists_projects(self):
        from unittest import mock
        p = make_project(title="미입력과제", status=Status.OPERATING, completed_date=date(2026, 1, 5))
        with mock.patch("dashboard.views.timezone") as d:
            d.localdate.return_value = date(2026, 4, 10)
            r = self.client.get(reverse("dashboard:missing_effects"))
        self.assertContains(r, "미입력과제")
        self.assertContains(r, "2026년 1분기")


class SettingAuditTests(TestCase):
    def test_save_model_records_master_change(self):
        from django.contrib.admin.sites import site
        from django.test import RequestFactory
        s = DashboardSetting.get()
        req = RequestFactory().post("/")
        req.user = admin_user()
        s.threshold = Decimal("0.70")
        DashboardSettingAdmin(DashboardSetting, site).save_model(req, s, SimpleNamespace(changed_data=["threshold"], fields={}), True)
        log = AuditLog.objects.get(action=Action.MASTER_CHANGE)
        self.assertEqual(log.before, {"threshold": "0.50"})
        self.assertEqual(log.after, {"threshold": "0.70"})


class ApprovalStatusTests(TestCase):
    def test_proposed_listed_with_review(self):
        self.client.force_login(admin_user())
        p = make_project(title="제안상태과제", status=Status.PROPOSED)
        r = self.client.get(reverse("dashboard:approvals"))
        self.assertIn(p.pk, [x.pk for x in r.context["projects"]])
        self.assertContains(r, "상태")


class IncludeRejectedViewTests(TestCase):
    def test_include_rejected_like_browser_submit(self):
        self.client.force_login(admin_user())
        d = make_division()
        make_project(division=d, status=Status.REJECTED)

        def total(qs):
            r = self.client.get(reverse("dashboard:index") + qs)
            return next(x for x in r.context["rows"] if x.division.pk == d.pk).total
        self.assertEqual(total("?include_rejected=0"), 0)
        self.assertEqual(total("?include_rejected=0&include_rejected=1"), 1)
        self.assertEqual(total(""), 1)


class NumberFormatTests(TestCase):
    def test_saved_cost_shown_with_thousand_separator(self):
        from projects.models import EffectRecord
        p = make_project(division=make_division("포맷"), status=Status.OPERATING)
        EffectRecord.objects.create(project=p, year=2026, quarter=1, saved_hours=Decimal("1234.5"),
                                    saved_cost=41500000, entered_by=p.proposer)
        self.client.force_login(admin_user())
        r = self.client.get(reverse("dashboard:index"))
        self.assertContains(r, "41,500,000")
        self.assertContains(r, "1,234.5")


class KpiTests(TestCase):
    def test_dashboard_kpi_values(self):
        from projects.models import EffectRecord
        d = make_division("KPI")
        op = make_project(division=d, status=Status.OPERATING)
        EffectRecord.objects.create(project=op, year=2026, quarter=1, saved_hours=Decimal("10"),
                                    saved_cost=1200000, entered_by=op.proposer)
        make_project(division=d, status=Status.PROPOSED)
        make_project(division=d, status=Status.REVIEW)
        make_project(division=d, status=Status.OPERATING, is_deleted=True)
        self.client.force_login(admin_user())
        r = self.client.get(reverse("dashboard:index"))
        self.assertEqual(r.context["kpi"], {"total": 3, "operating": 1, "saved_cost": 1200000, "pending": 2})
        self.assertContains(r, "1,200,000")

from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace

from django.test import TestCase
from django.utils import timezone

from dashboard.metrics import DivisionMetrics, division_metrics, flag_divisions
from dashboard.models import DashboardSetting
from projects.models import EffectRecord, Status
from projects.tests.factories import make_division, make_project, make_user


def row(rows, division):
    return next(r for r in rows if r.division.pk == division.pk)


def m(div_id, total=None, conversion=None, participation=None):
    return DivisionMetrics(SimpleNamespace(id=div_id), total, {}, conversion, Decimal(0), 0, participation)


class MetricsTests(TestCase):
    def test_conversion_excludes_rejected(self):
        prod = make_division("생산", headcount=10)
        for s in (Status.PROPOSED, Status.REJECTED, Status.OPERATING, Status.CLOSED):
            make_project(division=prod, status=s)
        self.assertAlmostEqual(row(division_metrics(), prod).conversion, 2 / 3)

    def test_conversion_none_when_denominator_zero(self):
        d = make_division(headcount=5)
        make_project(division=d, status=Status.REJECTED)
        self.assertIsNone(row(division_metrics(), d).conversion)

    def test_participation_none_when_headcount_zero(self):
        d = make_division(headcount=0)
        make_project(division=d)
        self.assertIsNone(row(division_metrics(), d).participation)

    def test_participation_distinct_proposers(self):
        d = make_division(headcount=4)
        u = make_user(division=d)
        make_project(division=d, proposer=u)
        make_project(division=d, proposer=u)
        make_project(division=d)
        self.assertAlmostEqual(row(division_metrics(), d).participation, 2 / 4)

    def test_division_without_projects_included_as_zero(self):
        d = make_division(headcount=3)
        r = row(division_metrics(), d)
        self.assertEqual((r.total, r.saved_cost, r.saved_hours, r.participation), (0, 0, Decimal(0), 0.0))
        self.assertIsNone(r.conversion)

    def test_inactive_division_excluded_and_deleted_project_ignored(self):
        off = make_division(is_active=False)
        d = make_division()
        make_project(division=d, is_deleted=True)
        rows = division_metrics()
        self.assertFalse(any(r.division.pk == off.pk for r in rows))
        self.assertEqual(row(rows, d).total, 0)

    def test_period_filter_by_created_at(self):
        d = make_division()
        old = make_project(division=d)
        new = make_project(division=d)
        tz = timezone.get_current_timezone()
        type(old).objects.filter(pk=old.pk).update(created_at=datetime(2026, 1, 10, 12, tzinfo=tz))
        type(new).objects.filter(pk=new.pk).update(created_at=datetime(2026, 3, 31, 23, 30, tzinfo=tz))
        r = row(division_metrics(date(2026, 3, 1), date(2026, 3, 31)), d)
        self.assertEqual(r.total, 1)
        self.assertEqual(row(division_metrics(end=date(2026, 3, 31)), d).total, 2)

    def test_include_closed_toggle_affects_total_not_conversion(self):
        d = make_division()
        make_project(division=d, status=Status.OPERATING)
        make_project(division=d, status=Status.CLOSED)
        both = row(division_metrics(), d)
        no_closed = row(division_metrics(include_closed=False), d)
        self.assertEqual((both.total, no_closed.total), (2, 1))
        self.assertNotIn("closed", no_closed.by_status)
        self.assertEqual(both.conversion, no_closed.conversion)

    def test_include_rejected_toggle_affects_total_not_conversion(self):
        d = make_division()
        make_project(division=d, status=Status.OPERATING)
        make_project(division=d, status=Status.REJECTED)
        both = row(division_metrics(), d)
        no_rej = row(division_metrics(include_rejected=False), d)
        self.assertEqual((both.total, no_rej.total), (2, 1))
        self.assertNotIn("rejected", no_rej.by_status)
        self.assertEqual(both.conversion, no_rej.conversion)

    def test_effects_cumulative_regardless_of_period(self):
        d = make_division()
        p = make_project(division=d, status=Status.OPERATING)
        EffectRecord.objects.create(project=p, year=2025, quarter=1, saved_hours=Decimal("10.5"),
                                    saved_cost=1000, entered_by=p.proposer)
        EffectRecord.objects.create(project=p, year=2025, quarter=2, saved_hours=Decimal("2"),
                                    saved_cost=500, entered_by=p.proposer)
        r = row(division_metrics(date(2030, 1, 1), date(2030, 12, 31)), d)
        self.assertEqual((r.saved_hours, r.saved_cost, r.total), (Decimal("12.5"), 1500, 0))


class FlagTests(TestCase):
    def test_flag_below_half_median(self):
        rows = [m(1, total=10), m(2, total=8), m(3, total=2)]
        self.assertEqual(flag_divisions(rows, 0.5), {3: {"total"}})

    def test_flag_ignores_none(self):
        rows = [m(1, participation=None), m(2, participation=0.8), m(3, participation=0.1),
                m(4, participation=0.9)]
        self.assertEqual(flag_divisions(rows, 0.5), {3: {"participation"}})

    def test_all_none_no_flags(self):
        self.assertEqual(flag_divisions([m(1), m(2)], 0.5), {})

    def test_single_division_never_flagged(self):
        self.assertEqual(flag_divisions([m(1, total=0)], 0.5), {})

    def test_threshold_changes_result(self):
        rows = [m(1, total=10), m(2, total=8), m(3, total=5)]
        self.assertEqual(flag_divisions(rows, 0.5), {})
        self.assertEqual(flag_divisions(rows, 0.9), {3: {"total"}})


class SettingTests(TestCase):
    def test_get_creates_default(self):
        self.assertEqual(DashboardSetting.get().threshold, Decimal("0.50"))
        self.assertEqual(DashboardSetting.objects.count(), 1)

    def test_threshold_validated(self):
        from django.core.exceptions import ValidationError
        for bad in ("0", "1.01", "-0.1"):
            with self.assertRaises(ValidationError):
                DashboardSetting(threshold=Decimal(bad)).full_clean()
        DashboardSetting(threshold=Decimal("1.00")).full_clean()


class FollowupMetricTests(TestCase):
    def test_participation_capped_at_100_percent(self):
        d = make_division(headcount=1)
        make_project(division=d)
        make_project(division=d)  # 서로 다른 제안자 2명, 인원 1명
        self.assertEqual(row(division_metrics(), d).participation, 1.0)

    def test_trend_respects_closed_and_rejected_toggles(self):
        from dashboard.metrics import quarterly_trend
        d = make_division("추이")
        make_project(division=d, status=Status.PROPOSED)
        make_project(division=d, status=Status.CLOSED)
        make_project(division=d, status=Status.REJECTED)
        _, datasets = quarterly_trend(include_closed=False, include_rejected=False)
        self.assertEqual(sum(next(x for x in datasets if x["label"] == "추이")["data"]), 1)

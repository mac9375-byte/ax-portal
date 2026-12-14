from datetime import date

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from audit.models import Action, AuditLog
from projects.models import EffectRecord, Status
from projects.quarters import missing_effect_projects, previous_quarter, quarter_of

from .factories import make_project, make_user


class QuarterTests(TestCase):
    def test_quarter_of_boundaries(self):
        self.assertEqual(quarter_of(date(2026, 3, 31)), (2026, 1))
        self.assertEqual(quarter_of(date(2026, 4, 1)), (2026, 2))

    def test_previous_quarter_wraps_year(self):
        self.assertEqual(previous_quarter(date(2027, 1, 15)), (2026, 4))
        self.assertEqual(previous_quarter(date(2026, 5, 1)), (2026, 1))


class EffectSaveTests(TestCase):
    def setUp(self):
        self.project = make_project(status=Status.OPERATING, completed_date=date(2026, 1, 5))
        self.owner = self.project.proposer
        self.client.force_login(self.owner)
        self.url = reverse("projects:effect_save", args=[self.project.pk])
        self.data = {"year": 2026, "quarter": 1, "saved_hours": "12.5", "saved_cost": "100000", "memo": "m"}

    def test_effect_upsert_audited(self):
        self.client.post(self.url, self.data)
        e = EffectRecord.objects.get()
        self.assertEqual(e.entered_by, self.owner)
        log = AuditLog.objects.get(action=Action.EFFECT_SAVE)
        self.assertIsNone(log.before)
        self.assertEqual(log.after["saved_hours"], "12.5")
        self.client.post(self.url, {**self.data, "saved_hours": "20.0"})
        self.assertEqual(EffectRecord.objects.count(), 1)
        self.assertEqual(EffectRecord.objects.get().saved_hours, 20)
        log2 = AuditLog.objects.filter(action=Action.EFFECT_SAVE).latest("pk")
        self.assertEqual(log2.before["saved_hours"], "12.5")
        self.assertEqual(log2.after["saved_hours"], "20.0")

    def test_other_user_cannot_save_effect(self):
        self.client.force_login(make_user())
        self.assertEqual(self.client.post(self.url, self.data).status_code, 403)
        self.assertEqual(EffectRecord.objects.count(), 0)

    def test_invalid_input_no_500_no_save(self):
        for bad in ({"quarter": 5}, {"quarter": 0}, {"year": 1999}, {"saved_hours": "-1"},
                    {"saved_cost": "-5"}, {"saved_hours": "abc"}, {"saved_cost": ""}):
            r = self.client.post(self.url, {**self.data, **bad})
            self.assertRedirects(r, reverse("projects:detail", args=[self.project.pk]))
        self.assertEqual(EffectRecord.objects.count(), 0)
        self.assertEqual(AuditLog.objects.filter(action=Action.EFFECT_SAVE).count(), 0)

    def test_rejected_when_not_operating_or_closed(self):
        p = make_project(status=Status.DEVELOPING)
        self.client.force_login(p.proposer)
        r = self.client.post(reverse("projects:effect_save", args=[p.pk]), self.data)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(EffectRecord.objects.count(), 0)

    def test_detail_shows_effect_table_when_operating(self):
        self.client.post(self.url, self.data)
        r = self.client.get(reverse("projects:detail", args=[self.project.pk]))
        self.assertContains(r, "2026년 1분기")
        self.assertContains(r, self.url)


class MissingEffectTests(TestCase):
    def test_missing_effect_projects(self):
        today = date(2026, 5, 10)  # 직전 분기 = 2026 Q1
        missing = make_project(status=Status.OPERATING, completed_date=date(2026, 2, 1))
        done = make_project(status=Status.OPERATING, completed_date=date(2026, 2, 1))
        EffectRecord.objects.create(project=done, year=2026, quarter=1, saved_hours=1,
                                    saved_cost=1, entered_by=done.proposer)
        make_project(status=Status.OPERATING, completed_date=date(2026, 4, 2))   # 이번 분기 시작
        make_project(status=Status.OPERATING, completed_date=date(2026, 2, 1), is_deleted=True)
        make_project(status=Status.DEVELOPING, completed_date=date(2026, 2, 1))
        make_project(status=Status.OPERATING, completed_date=None)
        edge = make_project(status=Status.OPERATING, completed_date=date(2026, 3, 31))
        self.assertEqual(set(missing_effect_projects(today)), {missing, edge})


class EffectDefaultsTests(TestCase):
    def test_default_is_previous_quarter(self):
        project = make_project(status=Status.OPERATING, completed_date=date(2026, 1, 5))
        self.client.force_login(project.proposer)
        r = self.client.get(reverse("projects:detail", args=[project.pk]))
        year, q = previous_quarter(timezone.localdate())
        self.assertEqual(r.context["effect_defaults"], {"year": year, "quarter": q})

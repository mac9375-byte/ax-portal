from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import TestCase

from projects.models import EffectRecord, Project, Status
from projects.tests.factories import make_division, make_project, make_user


class ProjectModelTests(TestCase):
    def setUp(self):
        self.prod = make_division("생산")
        self.qual = make_division("품질")

    def test_default_status_is_proposed(self):
        self.assertEqual(make_project().status, Status.PROPOSED)

    def test_status_labels(self):
        self.assertEqual(Status.REVIEW.label, "검토중")
        self.assertEqual(Status.ON_HOLD.value, "on_hold")
        self.assertEqual(len(Status.values), 8)

    def test_active_manager_excludes_deleted(self):
        p = make_project()
        p.is_deleted = True
        p.save()
        self.assertNotIn(p, Project.active.all())
        self.assertIn(p, Project.objects.all())

    def test_default_manager_is_objects(self):
        self.assertIn(make_project(is_deleted=True), Project._default_manager.all())

    def test_project_division_unchanged_when_proposer_moves(self):
        p = make_project(division=self.prod)
        p.proposer.division = self.qual
        p.proposer.save()
        p.refresh_from_db()
        self.assertEqual(p.division, self.prod)

    def test_effect_record_unique_per_quarter(self):
        p, u = make_project(), make_user()
        EffectRecord.objects.create(project=p, year=2026, quarter=4, saved_hours=1, saved_cost=0, entered_by=u)
        with self.assertRaises(IntegrityError):
            EffectRecord.objects.create(project=p, year=2026, quarter=4, saved_hours=2, saved_cost=0, entered_by=u)

    def test_quarter_range_validated(self):
        p, u = make_project(), make_user()
        with self.assertRaises(ValidationError):
            EffectRecord(project=p, year=2026, quarter=5, saved_hours=0, saved_cost=0, entered_by=u).full_clean()

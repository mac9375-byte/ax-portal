import os
from io import StringIO
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import TestCase

from accounts.models import Division, User
from accounts.roles import is_portal_admin
from projects.models import EffectRecord, Project, Status, StatusHistory
from projects.quarters import missing_effect_projects
from django.utils import timezone


class SeedDemoTests(TestCase):
    def run_seed(self):
        call_command("seed_demo", stdout=StringIO())

    def test_creates_demo_dataset(self):
        self.run_seed()
        self.assertEqual(Division.objects.count(), 5)
        self.assertTrue(is_portal_admin(User.objects.get(username="it_admin")))
        self.assertFalse(is_portal_admin(User.objects.get(username="prod1")))
        self.assertGreaterEqual(Project.objects.count(), 15)
        # 모든 상태가 한 건 이상 있다
        self.assertEqual(set(Project.objects.values_list("status", flat=True)), set(Status.values))
        self.assertTrue(EffectRecord.objects.exists())
        self.assertTrue(missing_effect_projects(timezone.localdate()).exists())

    def test_status_reached_through_history(self):
        self.run_seed()
        for p in Project.objects.exclude(status=Status.PROPOSED):
            last = StatusHistory.objects.filter(project=p).order_by("-pk").first()
            self.assertEqual(last.to_status, p.status, p.title)

    def test_second_run_is_refused(self):
        self.run_seed()
        with self.assertRaises(CommandError):
            self.run_seed()
        self.assertEqual(Division.objects.count(), 5)

    def test_refused_in_production(self):
        with mock.patch.dict(os.environ, {"DJANGO_ENV": "production"}):
            with self.assertRaises(CommandError):
                self.run_seed()
        self.assertFalse(Division.objects.exists())

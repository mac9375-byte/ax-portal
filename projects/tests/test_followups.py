"""PLAN.md 후속 1순위 항목 재현 테스트 (2026-12-15)."""
from datetime import date
from io import StringIO
from unittest import mock

from django.contrib.auth.models import Group
from django.core import mail
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from accounts.roles import ADMIN_GROUP
from audit.models import Action, AuditLog
from projects.models import Attachment, Comment, Status
from projects.services import transition

from .factories import make_project, make_user
from .test_comments_attachments import MediaTestCase


class MailFollowupTests(TestCase):
    def run_reminders(self):
        call_command("send_effect_reminders", "--date", "2026-04-10", stdout=StringIO())

    def test_reminder_not_resent_for_same_quarter(self):
        p = make_project(status=Status.OPERATING, completed_date=date(2026, 2, 1))
        p.assignees.add(make_user(email="a@example.com"))
        self.run_reminders()
        self.run_reminders()
        self.assertEqual(len(mail.outbox), 1)

    def test_reminder_retried_when_send_failed(self):
        p = make_project(status=Status.OPERATING, completed_date=date(2026, 2, 1))
        p.assignees.add(make_user(email="a@example.com"))
        with mock.patch("projects.notifications.send_mail", side_effect=OSError):
            with self.assertLogs("projects.notifications", level="ERROR"):
                self.run_reminders()
        self.run_reminders()
        self.assertEqual(len(mail.outbox), 1)

    def test_status_mail_sent_when_title_has_newline(self):
        admin = make_user()
        admin.groups.add(Group.objects.get_or_create(name=ADMIN_GROUP)[0])
        p = make_project(title="첫줄\r\n둘째줄", proposer=make_user(email="p@example.com"))
        with self.captureOnCommitCallbacks(execute=True):
            transition(p, Status.REVIEW, admin)
        self.assertEqual(len(mail.outbox), 1)
        self.assertNotIn("\n", mail.outbox[0].subject)
        self.assertIn("첫줄 둘째줄", mail.outbox[0].subject)


class AuditFollowupTests(MediaTestCase):
    def test_comment_is_audited(self):
        self.client.post(reverse("projects:comment_add", args=[self.project.pk]), {"body": "진행 중"})
        c = Comment.objects.get()
        self.assertTrue(AuditLog.objects.filter(
            action=Action.CREATE, target_type="projects.comment", target_id=str(c.pk)).exists())

    def test_upload_rolled_back_when_audit_fails(self):
        with mock.patch("projects.views.record", side_effect=RuntimeError("audit down")):
            with self.assertRaises(RuntimeError):
                self.upload("a.pdf")
        self.assertFalse(Attachment.objects.exists())
        import os
        stored = [f for _, _, fs in os.walk(self.media) for f in fs]
        self.assertEqual(stored, [])

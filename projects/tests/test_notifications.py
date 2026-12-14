from datetime import date
from io import StringIO
from unittest import mock

from django.contrib.auth.models import Group
from django.core import mail
from django.core.management import CommandError, call_command
from django.test import TestCase

from accounts.roles import ADMIN_GROUP
from projects.models import Status, StatusHistory
from projects.notifications import notify_status_change
from projects.services import transition
from projects.tests.factories import make_project, make_user


class StatusMailTests(TestCase):
    def setUp(self):
        self.admin = make_user()
        self.admin.groups.add(Group.objects.get_or_create(name=ADMIN_GROUP)[0])
        self.proposer = make_user(email="p@example.com")
        self.assignee = make_user(email="a@example.com")
        self.p = make_project(title="챗봇", proposer=self.proposer)
        self.p.assignees.add(self.assignee)

    def test_status_change_sends_mail(self):
        with self.captureOnCommitCallbacks(execute=True):
            transition(self.p, Status.REVIEW, self.admin)
        self.assertEqual(len(mail.outbox), 1)
        m = mail.outbox[0]
        self.assertEqual(m.subject, "[AX Portal] '챗봇' 상태가 검토중(으)로 변경되었습니다")
        self.assertCountEqual(m.to, ["p@example.com", "a@example.com"])
        self.assertIn(f"/projects/{self.p.pk}/", m.body)

    def test_no_mail_when_no_email(self):
        p = make_project(proposer=make_user(email=""))
        with self.captureOnCommitCallbacks(execute=True):
            transition(p, Status.REVIEW, self.admin)
        self.assertEqual(len(mail.outbox), 0)

    def test_inactive_user_excluded_and_deduplicated(self):
        self.assignee.is_active = False
        self.assignee.save()
        self.p.assignees.add(self.proposer)
        with self.captureOnCommitCallbacks(execute=True):
            transition(self.p, Status.REVIEW, self.admin)
        self.assertEqual(mail.outbox[0].to, ["p@example.com"])

    def test_mail_failure_does_not_break_transition(self):
        with mock.patch("projects.notifications.send_mail", side_effect=OSError("smtp down")):
            with self.assertLogs("projects.notifications", level="ERROR"):
                with self.captureOnCommitCallbacks(execute=True):
                    transition(self.p, Status.REVIEW, self.admin)
        self.p.refresh_from_db()
        self.assertEqual(self.p.status, Status.REVIEW)
        self.assertEqual(StatusHistory.objects.filter(project=self.p).count(), 1)

    def test_notify_returns_zero_on_failure(self):
        h = StatusHistory.objects.create(project=self.p, from_status=Status.PROPOSED,
                                         to_status=Status.REVIEW, actor=self.admin)
        with mock.patch("projects.notifications.send_mail", side_effect=OSError):
            with self.assertLogs("projects.notifications", level="ERROR"):
                self.assertEqual(notify_status_change(h), 0)


class ReminderCommandTests(TestCase):
    def run_cmd(self, *args):
        out = StringIO()
        call_command("send_effect_reminders", *args, stdout=out)
        return out.getvalue()

    def test_reminder_command_targets_missing_only(self):
        assignee = make_user(email="a@example.com")
        missing = make_project(title="누락", status=Status.OPERATING, completed_date=date(2026, 2, 1))
        missing.assignees.add(assignee)
        fallback = make_project(title="담당자없음", status=Status.OPERATING,
                                completed_date=date(2026, 2, 1),
                                proposer=make_user(email="prop@example.com"))
        make_project(status=Status.DEVELOPING, completed_date=date(2026, 2, 1))
        out = self.run_cmd("--date", "2026-04-10")
        self.assertEqual(len(mail.outbox), 2)
        by_to = {tuple(m.to): m for m in mail.outbox}
        m = by_to[("a@example.com",)]
        self.assertEqual(m.subject, "[AX Portal] 2026년 1분기 효과 실적을 입력해 주세요")
        self.assertIn("누락", m.body)
        self.assertIn(f"/projects/{missing.pk}/", m.body)
        self.assertIn(("prop@example.com",), by_to)
        self.assertIn("발송 2건", out)
        self.assertNotEqual(fallback.pk, missing.pk)

    def test_bad_date_raises(self):
        with self.assertRaises(CommandError):
            self.run_cmd("--date", "2026/04/10")

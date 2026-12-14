from django.contrib.auth.models import Group
from django.test import TestCase

from accounts.roles import ADMIN_GROUP
from audit.models import Action, AuditLog
from projects.models import Project, Status, StatusHistory
from projects.services import ALLOWED, TransitionError, allowed_targets, transition
from projects.tests.factories import make_project, make_user


class TransitionTests(TestCase):
    def setUp(self):
        self.admin = make_user()
        self.admin.groups.add(Group.objects.get_or_create(name=ADMIN_GROUP)[0])
        self.proposer = make_user()
        self.p = make_project(proposer=self.proposer)

    def _to_review(self):
        transition(self.p, Status.REVIEW, self.admin)

    def test_admin_full_path(self):
        for s in (Status.REVIEW, Status.APPROVED, Status.DEVELOPING, Status.OPERATING):
            transition(self.p, s, self.admin)
        transition(self.p, Status.CLOSED, self.admin, "종료 사유")
        self.assertEqual(StatusHistory.objects.filter(project=self.p).count(), 5)
        self.assertEqual(self.p.status, Status.CLOSED)

    def test_illegal_transition_rejected(self):
        with self.assertRaises(TransitionError):
            transition(self.p, Status.OPERATING, self.admin)
        self.assertEqual(StatusHistory.objects.count(), 0)

    def test_reason_required_for_reject(self):
        self._to_review()
        with self.assertRaises(TransitionError):
            transition(self.p, Status.REJECTED, self.admin, reason="  ")

    def test_on_hold_resumes_to_previous(self):
        self._to_review()
        transition(self.p, Status.APPROVED, self.admin)
        transition(self.p, Status.ON_HOLD, self.admin, "예산")
        self.assertEqual(allowed_targets(self.p), {Status.APPROVED})
        transition(self.p, Status.APPROVED, self.admin)
        self.assertEqual(self.p.status, Status.APPROVED)

    def test_on_hold_cannot_resume_elsewhere(self):
        self._to_review()
        transition(self.p, Status.ON_HOLD, self.admin, "예산")
        with self.assertRaises(TransitionError):
            transition(self.p, Status.APPROVED, self.admin)

    def test_second_transition_from_stale_state_fails(self):
        self._to_review()
        stale = Project.objects.get(pk=self.p.pk)
        transition(self.p, Status.APPROVED, self.admin)
        with self.assertRaises(TransitionError):
            transition(stale, Status.REJECTED, self.admin, "x")
        self.assertEqual(StatusHistory.objects.filter(to_status=Status.REJECTED).count(), 0)

    def test_transition_writes_audit(self):
        transition(self.p, Status.REVIEW, self.admin)
        log = AuditLog.objects.get(action=Action.STATUS_CHANGE)
        self.assertEqual((log.before, log.after), ({"status": "proposed"}, {"status": "review"}))

    def test_regular_user_cannot_approve(self):
        self._to_review()
        with self.assertRaises(TransitionError):
            transition(self.p, Status.APPROVED, self.proposer)
        self.p.refresh_from_db()
        self.assertEqual(self.p.status, Status.REVIEW)

    def test_completed_date_set_once_on_operating(self):
        for s in (Status.REVIEW, Status.APPROVED, Status.DEVELOPING, Status.OPERATING):
            transition(self.p, s, self.admin)
        self.p.refresh_from_db()
        self.assertIsNotNone(self.p.completed_date)

    def test_rejected_can_be_reproposed(self):
        self._to_review()
        transition(self.p, Status.REJECTED, self.admin, "부족")
        transition(self.p, Status.PROPOSED, self.admin)
        self.assertEqual(self.p.status, Status.PROPOSED)

    def test_allowed_table_keys(self):
        self.assertEqual(ALLOWED[Status.PROPOSED], {Status.REVIEW})

from django.contrib.auth.models import AnonymousUser, Group
from django.test import TestCase

from projects.models import Status
from projects.permissions import can_edit, can_transition, can_view

from .factories import make_project, make_user

CASES = [  # (역할, from, to, 기대)
    ("assignee", "approved", "developing", True),
    ("assignee", "developing", "operating", True),
    ("assignee", "review", "approved", False),
    ("proposer", "rejected", "proposed", True),
    ("proposer", "operating", "closed", False),
    ("other", "approved", "developing", False),
    ("admin", "review", "approved", True),
]


class PermissionTests(TestCase):
    def setUp(self):
        self.admin = make_user(is_superuser=True)
        self.other = make_user()
        self.assignee = make_user()
        self.p = make_project()
        self.proposer = self.p.proposer
        self.p.assignees.add(self.assignee)

    def actors(self):
        return {"admin": self.admin, "other": self.other,
                "assignee": self.assignee, "proposer": self.proposer}

    def test_transition_table(self):
        for role, frm, to, expected in CASES:
            with self.subTest(role=role, frm=frm, to=to):
                self.p.status = frm
                self.assertIs(can_transition(self.actors()[role], self.p, to), expected)

    def test_transition_denied_on_deleted_project_even_for_admin(self):
        self.p.status = Status.REVIEW
        self.p.is_deleted = True
        self.assertFalse(can_transition(self.admin, self.p, Status.APPROVED))

    def test_edit_rules(self):
        self.assertTrue(can_edit(self.proposer, self.p))
        self.assertTrue(can_edit(self.assignee, self.p))
        self.assertFalse(can_edit(self.other, self.p))
        self.p.status = Status.CLOSED
        self.assertFalse(can_edit(self.proposer, self.p))
        self.assertFalse(can_edit(self.assignee, self.p))
        self.assertTrue(can_edit(self.admin, self.p))

    def test_group_admin_counts(self):
        u = make_user()
        u.groups.add(Group.objects.get_or_create(name="관리자")[0])
        self.assertTrue(can_edit(u, self.p))

    def test_deleted_hidden_from_users(self):
        self.assertTrue(can_view(self.other, self.p))
        self.p.is_deleted = True
        self.assertFalse(can_view(self.other, self.p))
        self.assertTrue(can_view(self.admin, self.p))

    def test_view_requires_active_authenticated(self):
        self.assertFalse(can_view(AnonymousUser(), self.p))
        self.other.is_active = False
        self.assertFalse(can_view(self.other, self.p))
        self.assertFalse(can_edit(AnonymousUser(), self.p))
        self.assertFalse(can_edit(self.other, self.p))

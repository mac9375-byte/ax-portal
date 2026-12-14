from django.test import TestCase
from django.urls import reverse

from projects.models import Status
from projects.tests.factories import make_division, make_project, make_user


class HomeTests(TestCase):
    def setUp(self):
        self.div = make_division()
        self.user = make_user(division=self.div)
        self.client.force_login(self.user)

    def test_home_groups_my_projects_and_division_counts(self):
        make_project(proposer=self.user, division=self.div, title="내가제안")
        mine = make_project(division=self.div, title="내가담당", status=Status.REVIEW)
        mine.assignees.add(self.user)
        make_project(title="남의과제")
        make_project(division=self.div, title="삭제됨", is_deleted=True, proposer=self.user)
        r = self.client.get(reverse("home"))
        self.assertContains(r, "내가제안")
        self.assertContains(r, "내가담당")
        self.assertNotContains(r, "남의과제")
        self.assertNotContains(r, "삭제됨")
        counts = {s.value: n for s, n in r.context["division_counts"]}
        self.assertEqual(counts["proposed"], 1)
        self.assertEqual(counts["review"], 1)

    def test_home_without_division(self):
        u = make_user()
        self.client.force_login(u)
        self.assertEqual(self.client.get(reverse("home")).status_code, 200)

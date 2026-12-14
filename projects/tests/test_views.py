from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from accounts.roles import ADMIN_GROUP
from audit.models import Action, AuditLog
from projects.filters import filter_projects
from projects.models import Project, Status, StatusHistory, TechType

from .factories import make_division, make_project, make_user


class ViewBase(TestCase):
    def setUp(self):
        self.div = make_division()
        self.user = make_user(division=self.div)
        self.client.force_login(self.user)

    def admin(self):
        a = make_user()
        a.groups.add(Group.objects.get_or_create(name=ADMIN_GROUP)[0])
        return a


class CreateTests(ViewBase):
    def test_create_requires_only_four_fields(self):
        r = self.client.post(reverse("projects:create"),
                             {"title": "t", "division": self.div.pk, "as_is": "a", "to_be": "b"})
        p = Project.objects.get()
        self.assertRedirects(r, reverse("projects:detail", args=[p.pk]))
        self.assertEqual((p.proposer, p.status), (self.user, Status.PROPOSED))
        self.assertTrue(AuditLog.objects.filter(action=Action.CREATE).exists())

    def test_missing_required_field_rejected(self):
        r = self.client.post(reverse("projects:create"), {"title": "t", "division": self.div.pk, "as_is": "a"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Project.objects.count(), 0)

    def test_proposer_division_default_is_user_division(self):
        r = self.client.get(reverse("projects:create"))
        self.assertEqual(r.context["form"].initial["division"], self.div.pk)


class EditTests(ViewBase):
    def test_other_user_cannot_edit(self):
        p = make_project()
        data = {"title": "x", "division": p.division.pk, "as_is": "a", "to_be": "b"}
        self.assertEqual(self.client.post(reverse("projects:edit", args=[p.pk]), data).status_code, 403)
        self.assertEqual(self.client.get(reverse("projects:edit", args=[p.pk])).status_code, 403)

    def test_edit_audits_before_after(self):
        p = make_project(proposer=self.user, division=self.div)
        tt = TechType.objects.create(name="RPA")
        data = {"title": "새 제목", "division": self.div.pk, "as_is": p.as_is, "to_be": p.to_be,
                "tech_type": tt.pk, "assignees": [self.user.pk], "expected_hours_per_month": "12.5"}
        r = self.client.post(reverse("projects:edit", args=[p.pk]), data)
        self.assertEqual(r.status_code, 302)
        p.refresh_from_db()
        self.assertEqual(p.title, "새 제목")
        log = AuditLog.objects.get(action=Action.UPDATE)
        self.assertEqual(log.before["title"], "테스트 과제")
        self.assertEqual(log.after["title"], "새 제목")
        self.assertEqual(log.after["tech_type"], tt.pk)
        self.assertEqual(log.after["assignees"], [self.user.pk])
        self.assertEqual(log.after["expected_hours_per_month"], "12.5")
        self.assertNotIn("as_is", log.after)

    def test_edit_cannot_change_status(self):
        p = make_project(proposer=self.user, division=self.div)
        self.client.post(reverse("projects:edit", args=[p.pk]),
                         {"title": "t", "division": self.div.pk, "as_is": "a", "to_be": "b", "status": "closed"})
        p.refresh_from_db()
        self.assertEqual(p.status, Status.PROPOSED)

    def test_deleted_project_404_for_user(self):
        p = make_project(proposer=self.user, is_deleted=True)
        for name in ("detail", "edit"):
            self.assertEqual(self.client.get(reverse(f"projects:{name}", args=[p.pk])).status_code, 404, name)
        self.assertEqual(self.client.post(reverse("projects:transition", args=[p.pk]), {"to_status": "review"}).status_code, 404)


class ListTests(ViewBase):
    def test_list_visible_across_divisions_and_filters(self):
        other = make_division()
        make_project(division=other, title="외관검사 자동화", as_is="검사 수작업")
        make_project(division=other, title="다른 과제")
        r = self.client.get(reverse("projects:list"), {"division": other.pk, "q": "검사"})
        self.assertContains(r, "외관검사 자동화")
        self.assertNotContains(r, "다른 과제")

    def test_deleted_hidden_and_paginated(self):
        make_project(title="삭제된것", is_deleted=True)
        d = make_division()
        for i in range(21):
            make_project(division=d, title=f"과제번호{i}")
        r = self.client.get(reverse("projects:list"))
        self.assertNotContains(r, "삭제된것")
        self.assertEqual(len(r.context["page_obj"]), 20)

    def test_bad_params_do_not_500(self):
        r = self.client.get(reverse("projects:list"), {"division": "abc", "from": "zz", "page": "x"})
        self.assertEqual(r.status_code, 200)

    def test_filter_projects_params(self):
        a = make_project(status=Status.REVIEW)
        make_project()
        self.assertEqual(list(filter_projects({"status": "review"})), [a])
        self.assertEqual(filter_projects({"status": "bogus", "tech_type": "x", "to": "nope"}).count(), 2)
        self.assertEqual(filter_projects({"from": "2999-01-01"}).count(), 0)
        self.assertEqual(filter_projects({"from": "2000-01-01", "to": "2999-01-01"}).count(), 2)

    def test_filter_nul_in_q_does_not_error(self):
        make_project(title="ab")
        self.assertEqual(filter_projects({"q": "a\x00b"}).count(), 1)
        self.assertEqual(filter_projects({"q": "\x00"}).count(), 1)
        r = self.client.get(reverse("projects:list"), {"q": "a\x00b"})
        self.assertEqual(r.status_code, 200)

    def test_filter_ignores_out_of_range_or_nonpositive_ints(self):
        make_project()
        for k in ("division", "tech_type"):
            for v in ("99999999999999999999", "0", "-1"):
                self.assertEqual(filter_projects({k: v}).count(), 1, (k, v))


class TransitionViewTests(ViewBase):
    def test_transition_post_illegal_shows_error_not_500(self):
        p = make_project(proposer=self.user, division=self.div)
        r = self.client.post(reverse("projects:transition", args=[p.pk]), {"to_status": "closed"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Project.objects.get(pk=p.pk).status, "proposed")
        self.assertEqual(StatusHistory.objects.count(), 0)

    def test_admin_transition_ok(self):
        p = make_project()
        self.client.force_login(self.admin())
        self.client.post(reverse("projects:transition", args=[p.pk]), {"to_status": "review"})
        self.assertEqual(Project.objects.get(pk=p.pk).status, "review")

    def test_transition_requires_post(self):
        p = make_project()
        self.assertEqual(self.client.get(reverse("projects:transition", args=[p.pk])).status_code, 405)


class DetailTests(ViewBase):
    def test_detail_shows_only_allowed_buttons(self):
        p = make_project()
        r = self.client.get(reverse("projects:detail", args=[p.pk]))
        self.assertNotContains(r, 'name="to_status"')
        self.client.force_login(self.admin())
        r = self.client.get(reverse("projects:detail", args=[p.pk]))
        self.assertContains(r, 'value="review"')
        self.assertContains(r, reverse("projects:delete", args=[p.pk]))

    def test_detail_escapes_user_content(self):
        p = make_project(title="<script>alert(1)</script>")
        r = self.client.get(reverse("projects:detail", args=[p.pk]))
        self.assertNotContains(r, "<script>alert(1)</script>")

    def test_admin_can_view_deleted(self):
        p = make_project(is_deleted=True)
        self.client.force_login(self.admin())
        self.assertEqual(self.client.get(reverse("projects:detail", args=[p.pk])).status_code, 200)


class DeleteTests(ViewBase):
    def test_non_admin_403(self):
        p = make_project(proposer=self.user)
        self.assertEqual(self.client.post(reverse("projects:delete", args=[p.pk])).status_code, 403)
        self.assertFalse(Project.objects.get(pk=p.pk).is_deleted)

    def test_admin_soft_deletes_with_audit(self):
        p = make_project()
        self.client.force_login(self.admin())
        r = self.client.post(reverse("projects:delete", args=[p.pk]))
        self.assertRedirects(r, reverse("projects:list"))
        self.assertTrue(Project.objects.get(pk=p.pk).is_deleted)
        self.assertTrue(AuditLog.objects.filter(action=Action.DELETE).exists())

    def test_delete_twice_audits_once(self):
        p = make_project()
        self.client.force_login(self.admin())
        self.client.post(reverse("projects:delete", args=[p.pk]))
        r = self.client.post(reverse("projects:delete", args=[p.pk]))
        self.assertRedirects(r, reverse("projects:list"))
        self.assertEqual(AuditLog.objects.filter(action=Action.DELETE).count(), 1)

    def test_delete_requires_post(self):
        p = make_project()
        self.client.force_login(self.admin())
        self.assertEqual(self.client.get(reverse("projects:delete", args=[p.pk])).status_code, 405)


class InputLimitTests(ViewBase):
    def test_overlong_reason_rejected(self):
        p = make_project()
        self.client.force_login(self.admin())
        r = self.client.post(reverse("projects:transition", args=[p.pk]),
                             {"to_status": "review", "reason": "가" * 1001}, follow=True)
        self.assertEqual(Project.objects.get(pk=p.pk).status, "proposed")
        self.assertContains(r, "1000자")

    def test_reason_nul_stripped(self):
        p = make_project()
        self.client.force_login(self.admin())
        self.client.post(reverse("projects:transition", args=[p.pk]), {"to_status": "review", "reason": "a\x00b"})
        self.assertEqual(StatusHistory.objects.get().reason, "ab")

    def test_overlong_comment_rejected_and_nul_stripped(self):
        from projects.models import Comment
        p = make_project()
        url = reverse("projects:comment_add", args=[p.pk])
        r = self.client.post(url, {"body": "a" * 5001}, follow=True)
        self.assertEqual(Comment.objects.count(), 0)
        self.assertContains(r, "5000자")
        self.client.post(url, {"body": "x\x00y"})
        self.assertEqual(Comment.objects.get().body, "xy")


class ActiveChoiceTests(ViewBase):
    def test_propose_form_only_active_choices(self):
        off = make_division(is_active=False)
        TechType.objects.create(name="구형", is_active=False)
        r = self.client.get(reverse("projects:create"))
        f = r.context["form"]
        self.assertNotIn(off, f.fields["division"].queryset)
        self.assertNotIn("구형", [t.name for t in f.fields["tech_type"].queryset])
        r = self.client.post(reverse("projects:create"),
                             {"title": "t", "division": off.pk, "as_is": "a", "to_be": "b"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Project.objects.count(), 0)

    def test_edit_keeps_current_inactive_values(self):
        off = make_division(is_active=False)
        old_t = TechType.objects.create(name="구형", is_active=False)
        gone = make_user(is_active=False)
        p = make_project(division=off, proposer=self.user, tech_type=old_t)
        p.assignees.add(gone)
        f = self.client.get(reverse("projects:edit", args=[p.pk])).context["form"]
        self.assertIn(off, f.fields["division"].queryset)
        self.assertIn(old_t, f.fields["tech_type"].queryset)
        self.assertIn(gone, f.fields["assignees"].queryset)
        other_off = make_division(is_active=False)
        self.assertNotIn(other_off, f.fields["division"].queryset)

    def test_edit_assignees_only_active(self):
        gone = make_user(is_active=False)
        p = make_project(division=self.div, proposer=self.user)
        f = self.client.get(reverse("projects:edit", args=[p.pk])).context["form"]
        self.assertNotIn(gone, f.fields["assignees"].queryset)

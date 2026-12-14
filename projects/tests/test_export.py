from io import BytesIO

from django.test import TestCase
from django.urls import reverse
from openpyxl import load_workbook

from audit.models import Action, AuditLog
from projects.export import build_workbook, safe_cell
from projects.models import Project

from .factories import make_division, make_project, make_user


class SafeCellTests(TestCase):
    def test_formula_prefix_escaped(self):
        self.assertEqual(safe_cell("=HYPERLINK(\"http://x\")"), "'=HYPERLINK(\"http://x\")")
        for ch in "=+-@":
            self.assertEqual(safe_cell(ch + "a"), "'" + ch + "a")

    def test_other_values_unchanged(self):
        self.assertEqual(safe_cell("abc"), "abc")
        self.assertEqual(safe_cell(-5), -5)
        self.assertIsNone(safe_cell(None))


class ExportViewTests(TestCase):
    def setUp(self):
        self.div = make_division()
        self.user = make_user(division=self.div)
        self.client.force_login(self.user)

    def _rows(self, resp):
        ws = load_workbook(BytesIO(resp.content)).active
        return [[c.value for c in row] for row in ws.iter_rows()]

    def test_illegal_control_chars_stripped(self):
        self.assertEqual(safe_cell("a\x0bb"), "ab")
        self.assertEqual(safe_cell("\x0b=x"), "'=x")

    def test_export_with_control_char_title(self):
        make_project(title="a\x0bb", division=self.div, proposer=self.user)
        r = self.client.get(reverse("projects:export"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self._rows(r)[1][0], "ab")

    def test_requires_login(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("projects:export")).status_code, 302)

    def test_response_headers_and_content(self):
        p = make_project(title="=악성", division=self.div, proposer=self.user)
        p.assignees.add(self.user, make_user())
        r = self.client.get(reverse("projects:export"))
        self.assertEqual(r["Content-Type"],
                         "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        self.assertIn("attachment", r["Content-Disposition"])
        self.assertRegex(r["Content-Disposition"], r"ax_projects_\d{8}\.xlsx")
        rows = self._rows(r)
        self.assertEqual(rows[0][:3], ["과제명", "분야", "상태"])
        self.assertEqual(len(rows[0]), 11)
        self.assertEqual(rows[1][0], "'=악성")
        self.assertEqual(rows[1][2], "제안")
        self.assertIn(", ", rows[1][4])

    def test_export_respects_filters(self):
        make_project(title="A", status="review")
        make_project(title="B")
        rows = self._rows(self.client.get(reverse("projects:export"), {"status": "review"}))
        self.assertEqual([r[0] for r in rows[1:]], ["A"])

    def test_export_excludes_deleted(self):
        make_project(title="살아있음")
        make_project(title="삭제됨", is_deleted=True)
        rows = self._rows(self.client.get(reverse("projects:export")))
        self.assertEqual([r[0] for r in rows[1:]], ["살아있음"])

    def test_export_audited(self):
        make_project()
        make_project(status="review")
        self.client.get(reverse("projects:export"), {"status": "review"})
        log = AuditLog.objects.get(action=Action.EXPORT)
        self.assertEqual(log.actor, self.user)
        self.assertEqual(log.after["count"], 1)
        self.assertEqual(log.after["filters"]["status"], "review")

    def test_build_workbook_dates_are_dates(self):
        make_project()
        ws = build_workbook(Project.active.all()).active
        self.assertEqual(ws.cell(2, 9).value.__class__.__name__, "datetime")

    def test_export_audit_filters_whitelisted_and_nul_free(self):
        make_project(title="ab")
        r = self.client.get(reverse("projects:export") + "?q=a%00b&junk=x%00y&status=")
        self.assertEqual(r.status_code, 200)
        log = AuditLog.objects.get(action=Action.EXPORT)
        self.assertEqual(log.after["filters"], {"q": "ab"})

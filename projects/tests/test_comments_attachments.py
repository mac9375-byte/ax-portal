import os
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from audit.models import Action, AuditLog
from projects.models import Attachment, Comment

from .factories import make_project, make_user


class MediaTestCase(TestCase):
    def setUp(self):
        self.media = tempfile.mkdtemp()
        o = override_settings(MEDIA_ROOT=self.media)
        o.enable()
        self.addCleanup(o.disable)
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
        self.project = make_project()
        self.owner = self.project.proposer
        self.client.force_login(self.owner)

    def upload(self, name="a.pdf", content=b"x", user=None):
        if user:
            self.client.force_login(user)
        return self.client.post(
            reverse("projects:attachment_upload", args=[self.project.pk]),
            {"file": SimpleUploadedFile(name, content)})


class UploadTests(MediaTestCase):
    def test_upload_ok_and_audited(self):
        r = self.upload("보고서.PDF")
        self.assertRedirects(r, reverse("projects:detail", args=[self.project.pk]))
        a = Attachment.objects.get()
        self.assertEqual(a.original_name, "보고서.PDF")
        self.assertRegex(os.path.basename(a.file.name), r"^[0-9a-f]{32}\.pdf$")
        self.assertTrue(AuditLog.objects.filter(
            action=Action.CREATE, target_type="projects.attachment", target_id=str(a.pk)).exists())

    def test_upload_rejects_exe(self):
        self.upload("evil.exe")
        self.assertEqual(Attachment.objects.count(), 0)

    def test_upload_rejects_no_extension(self):
        self.upload("README")
        self.assertEqual(Attachment.objects.count(), 0)

    def test_upload_rejects_over_20mb(self):
        self.upload("big.pdf", b"x" * (20 * 1024 * 1024 + 1))
        self.assertEqual(Attachment.objects.count(), 0)

    def test_korean_filename_with_path_chars_saved_safely(self):
        for name in ("../보고서.pdf", "..\\보고서.pdf"):
            self.upload(name)
        for a in Attachment.objects.all():
            self.assertEqual(a.original_name, "보고서.pdf")
            path = os.path.realpath(a.file.path)
            self.assertTrue(path.startswith(os.path.realpath(self.media) + os.sep))
        self.assertEqual(Attachment.objects.count(), 2)

    def test_upload_requires_can_edit(self):
        self.upload(user=make_user())
        self.assertEqual(Attachment.objects.count(), 0)

    def test_upload_without_file_is_not_500(self):
        r = self.client.post(reverse("projects:attachment_upload", args=[self.project.pk]))
        self.assertEqual(r.status_code, 302)


class DownloadTests(MediaTestCase):
    def setUp(self):
        super().setUp()
        self.upload("보고서.pdf", b"hello")
        self.att = Attachment.objects.get()
        self.url = reverse("projects:attachment_download", args=[self.att.pk])

    def test_download_requires_login(self):
        self.client.logout()
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 302)

    def test_download_returns_original_name(self):
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(b"".join(r.streaming_content), b"hello")
        cd = r["Content-Disposition"]
        self.assertTrue(cd.startswith("attachment"))
        self.assertIn("filename*=utf-8''%EB%B3%B4%EA%B3%A0%EC%84%9C.pdf", cd)

    def test_other_viewer_can_download(self):
        self.client.force_login(make_user())
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_deleted_project_404_for_non_admin(self):
        self.project.is_deleted = True
        self.project.save()
        self.client.force_login(make_user())
        self.assertEqual(self.client.get(self.url).status_code, 404)


class CommentTests(MediaTestCase):
    def test_comment_added_by_any_viewer(self):
        other = make_user()
        self.client.force_login(other)
        r = self.client.post(reverse("projects:comment_add", args=[self.project.pk]), {"body": "진행 중"})
        self.assertRedirects(r, reverse("projects:detail", args=[self.project.pk]))
        c = Comment.objects.get()
        self.assertEqual((c.author, c.body), (other, "진행 중"))

    def test_blank_comment_rejected(self):
        url = reverse("projects:comment_add", args=[self.project.pk])
        self.client.post(url, {"body": "   \n "})
        self.client.post(url, {})
        self.assertEqual(Comment.objects.count(), 0)

    def test_comment_requires_login(self):
        self.client.logout()
        r = self.client.post(reverse("projects:comment_add", args=[self.project.pk]), {"body": "x"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Comment.objects.count(), 0)

    def test_comments_and_attachments_render_on_detail(self):
        Comment.objects.create(project=self.project, author=self.owner, body="메모내용")
        self.upload("a.pdf")
        r = self.client.get(reverse("projects:detail", args=[self.project.pk]))
        self.assertContains(r, "메모내용")
        self.assertContains(r, "a.pdf")

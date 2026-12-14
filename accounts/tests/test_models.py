from django.contrib.auth.models import Group
from django.db import IntegrityError
from django.test import TestCase

from accounts.models import User
from accounts.roles import is_portal_admin


class RoleTests(TestCase):
    def test_groups_exist_after_migrate(self):
        self.assertTrue(Group.objects.filter(name="관리자").exists())
        self.assertTrue(Group.objects.filter(name="사용자").exists())

    def test_is_portal_admin(self):
        u = User.objects.create_user("a")
        self.assertFalse(is_portal_admin(u))
        u.groups.add(Group.objects.get(name="관리자"))
        self.assertTrue(is_portal_admin(u))
        self.assertTrue(is_portal_admin(User.objects.create_superuser("s", password="x")))

    def test_employee_no_optional_but_unique(self):
        User.objects.create_user("a")
        User.objects.create_user("b")  # 둘 다 None 허용
        User.objects.create_user("c", employee_no="1001")
        with self.assertRaises(IntegrityError):
            User.objects.create_user("d", employee_no="1001")

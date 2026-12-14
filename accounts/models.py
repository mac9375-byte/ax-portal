from django.contrib.auth.models import AbstractUser
from django.db import models


class Division(models.Model):
    name = models.CharField("분야", max_length=100, unique=True)
    sort_order = models.IntegerField("정렬 순서", default=0)
    is_active = models.BooleanField("사용", default=True)
    headcount = models.PositiveIntegerField("인원", default=0)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name = "분야"
        verbose_name_plural = "분야"

    def __str__(self):
        return self.name


class User(AbstractUser):
    employee_no = models.CharField("사번", max_length=20, null=True, blank=True, unique=True)
    division = models.ForeignKey(
        Division, verbose_name="분야", null=True, blank=True,
        on_delete=models.PROTECT, related_name="users",
    )

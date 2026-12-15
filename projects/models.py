from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class TechType(models.Model):
    name = models.CharField("기술 유형", max_length=100, unique=True)
    sort_order = models.IntegerField("정렬 순서", default=0)
    is_active = models.BooleanField("사용", default=True)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name = "기술 유형"
        verbose_name_plural = "기술 유형"

    def __str__(self):
        return self.name


class Status(models.TextChoices):
    PROPOSED = "proposed", "제안"
    REVIEW = "review", "검토중"
    APPROVED = "approved", "승인"
    REJECTED = "rejected", "반려"
    DEVELOPING = "developing", "개발중"
    OPERATING = "operating", "운영중"
    CLOSED = "closed", "종료"
    ON_HOLD = "on_hold", "보류"


class ActiveProjectManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(is_deleted=False)


class Project(models.Model):
    title = models.CharField("과제명", max_length=200)
    division = models.ForeignKey(
        "accounts.Division", verbose_name="분야", on_delete=models.PROTECT, related_name="projects",
    )
    proposer = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="제안자", on_delete=models.PROTECT,
        related_name="proposed_projects",
    )
    assignees = models.ManyToManyField(
        settings.AUTH_USER_MODEL, verbose_name="담당자", blank=True, related_name="assigned_projects",
    )
    as_is = models.TextField("현재 문제")
    to_be = models.TextField("개선안")
    tech_type = models.ForeignKey(
        TechType, verbose_name="기술 유형", null=True, blank=True, on_delete=models.SET_NULL,
    )
    expected_hours_per_month = models.DecimalField(
        "월 예상 절감 시간", max_digits=8, decimal_places=1, null=True, blank=True,
    )
    expected_cost_per_year = models.PositiveBigIntegerField("연 예상 절감 비용", null=True, blank=True)
    qualitative_effect = models.TextField("정성 효과", blank=True)
    target_date = models.DateField("목표일", null=True, blank=True)
    completed_date = models.DateField("완료일", null=True, blank=True)
    status = models.CharField("상태", max_length=20, choices=Status.choices, default=Status.PROPOSED)
    is_deleted = models.BooleanField("삭제됨", default=False)
    created_at = models.DateTimeField("등록일시", auto_now_add=True)
    updated_at = models.DateTimeField("수정일시", auto_now=True)

    objects = models.Manager()  # 먼저 선언해 기본 매니저로 유지
    active = ActiveProjectManager()

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "과제"
        verbose_name_plural = "과제"

    def __str__(self):
        return self.title


class StatusHistory(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="history")
    from_status = models.CharField("이전 상태", max_length=20, choices=Status.choices)
    to_status = models.CharField("변경 상태", max_length=20, choices=Status.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    reason = models.TextField("사유", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]


class EffectRecord(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="effects")
    year = models.PositiveSmallIntegerField("연도")
    quarter = models.PositiveSmallIntegerField(
        "분기", validators=[MinValueValidator(1), MaxValueValidator(4)],
    )
    saved_hours = models.DecimalField("절감 시간", max_digits=8, decimal_places=1)
    saved_cost = models.PositiveBigIntegerField("절감 비용")
    memo = models.TextField("메모", blank=True)
    entered_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["project", "year", "quarter"], name="uniq_effect_project_quarter"),
        ]


class Comment(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    body = models.TextField("내용")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]


class EffectReminder(models.Model):
    """분기 실적 입력 요청 메일 발송 기록. 같은 분기 재발송을 막는다."""
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="+")
    year = models.PositiveSmallIntegerField()
    quarter = models.PositiveSmallIntegerField()
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["project", "year", "quarter"],
                                               name="uniq_effect_reminder")]


class Attachment(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="attachments")
    file = models.FileField(upload_to="attachments/%Y/%m/")
    original_name = models.CharField("원본 파일명", max_length=255)
    size = models.PositiveBigIntegerField("크기")
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

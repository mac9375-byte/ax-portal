from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class DashboardSetting(models.Model):
    threshold = models.DecimalField(
        "개선 필요 기준(중앙값 대비 배율)", max_digits=3, decimal_places=2, default=Decimal("0.50"),
        validators=[MinValueValidator(Decimal("0.01")), MaxValueValidator(Decimal("1.00"))],
        help_text="지표가 전사 중앙값 × 이 값 미만이면 '개선 필요'. 0 초과 1 이하.",
    )

    class Meta:
        verbose_name = "대시보드 설정"
        verbose_name_plural = "대시보드 설정"

    @classmethod
    def get(cls) -> "DashboardSetting":
        # ponytail: 단일 행 관례(첫 행 사용), 동시 최초 생성 경합은 무시
        return cls.objects.order_by("pk").first() or cls.objects.create()

    def __str__(self):
        return f"기준 {self.threshold}"

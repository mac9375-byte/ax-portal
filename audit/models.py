from django.conf import settings
from django.db import models


class Action(models.TextChoices):
    LOGIN = "login", "로그인"
    LOGIN_FAILED = "login_failed", "로그인 실패"
    LOGOUT = "logout", "로그아웃"
    CREATE = "create", "생성"
    UPDATE = "update", "수정"
    DELETE = "delete", "삭제"
    STATUS_CHANGE = "status_change", "상태 변경"
    EFFECT_SAVE = "effect_save", "효과 실적 저장"
    ROLE_CHANGE = "role_change", "역할 변경"
    MASTER_CHANGE = "master_change", "기준정보 변경"
    EXPORT = "export", "엑셀 다운로드"


class AuditLog(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="+",
    )
    action = models.CharField(max_length=20, choices=Action.choices)
    target_type = models.CharField(max_length=100, blank=True)
    target_id = models.CharField(max_length=50, blank=True)
    before = models.JSONField(null=True, blank=True)
    after = models.JSONField(null=True, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionError("감사로그는 수정할 수 없다.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("감사로그는 삭제할 수 없다.")

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.action} {self.target_type}#{self.target_id}"

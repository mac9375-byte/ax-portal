import logging

from django.conf import settings
from django.core.mail import send_mail
from django.urls import reverse

from .models import Status

logger = logging.getLogger(__name__)


def project_url(project) -> str:
    return settings.SITE_URL + reverse("projects:detail", args=[project.pk])


def _emails(users) -> list[str]:
    seen = []
    for u in users:
        if u.is_active and u.email and u.email not in seen:
            seen.append(u.email)
    return seen


def send_safely(subject, body, recipients) -> int:
    """메일 실패는 로그만 남기고 0을 돌려준다(호출한 업무는 중단하지 않는다)."""
    if not recipients:
        return 0
    subject = " ".join(subject.split())  # 헤더에 개행이 있으면 send_mail이 BadHeaderError를 낸다
    try:
        send_mail(subject, body, None, recipients, fail_silently=False)
    except Exception:
        logger.exception("메일 발송 실패: %s", subject)
        return 0
    return len(recipients)


def notify_status_change(history) -> int:
    project = history.project
    recipients = _emails([project.proposer, *project.assignees.all()])
    label = Status(history.to_status).label
    subject = f"[AX Portal] '{project.title}' 상태가 {label}(으)로 변경되었습니다"
    body = f"사유: {history.reason or '-'}\n상세: {project_url(project)}\n"
    return send_safely(subject, body, recipients)

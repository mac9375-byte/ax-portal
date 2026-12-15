from datetime import date

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from projects.models import EffectReminder
from projects.notifications import _emails, project_url, send_safely
from projects.quarters import missing_effect_projects, previous_quarter


class Command(BaseCommand):
    help = "직전 분기 효과 실적이 없는 운영중 과제의 담당자에게 입력 요청 메일을 보낸다."

    def add_arguments(self, parser):
        parser.add_argument("--date", help="기준일 YYYY-MM-DD (기본: 오늘)")

    def handle(self, *args, **opts):
        try:
            today = date.fromisoformat(opts["date"]) if opts["date"] else timezone.localdate()
        except ValueError:
            raise CommandError("--date는 YYYY-MM-DD 형식이어야 합니다.")
        year, quarter = previous_quarter(today)
        sent = 0
        for p in missing_effect_projects(today).select_related("proposer"):
            if EffectReminder.objects.filter(project=p, year=year, quarter=quarter).exists():
                continue  # 같은 분기에 이미 보낸 과제는 다시 보내지 않는다
            to = _emails(p.assignees.all()) or _emails([p.proposer])
            body = (f"'{p.title}' 과제의 {year}년 {quarter}분기 효과 실적이 입력되지 않았습니다.\n"
                    f"상세: {project_url(p)}\n")
            n = send_safely(f"[AX Portal] {year}년 {quarter}분기 효과 실적을 입력해 주세요", body, to)
            if n:  # 발송 실패는 기록하지 않아 다음 실행 때 다시 시도한다
                EffectReminder.objects.create(project=p, year=year, quarter=quarter)
            sent += n
        self.stdout.write(f"발송 {sent}건")

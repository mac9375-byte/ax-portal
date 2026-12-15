"""로컬 검증용 샘플 데이터. 운영(DJANGO_ENV=production)에서는 실행되지 않는다.

계정 비밀번호는 모두 DEMO_PASSWORD. 상태는 transition()으로만 바꾼다.
"""
import os
from datetime import date, datetime, time
from decimal import Decimal

from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.test.utils import override_settings
from django.utils import timezone

from accounts.models import Division, User
from accounts.roles import ADMIN_GROUP, USER_GROUP
from audit.models import Action
from audit.services import record
from projects.models import Comment, EffectRecord, Project, Status, TechType
from projects.services import transition

DEMO_PASSWORD = "Demo-1234!"  # ponytail: 로컬 검증 전용 고정값, 운영에서는 명령 자체가 거부됨

# (분야, 인원)
DIVISIONS = [("생산", 30), ("품질", 15), ("구매", 10), ("영업", 25), ("경영지원", 20)]
TECH_TYPES = ["RPA", "생성형 AI", "머신러닝·예측", "데이터 분석·BI", "비전 검사"]
# (아이디, 이름, 분야)
USERS = [
    ("prod1", "김생산", "생산"), ("prod2", "이공정", "생산"),
    ("qual1", "박품질", "품질"), ("qual2", "최검사", "품질"),
    ("purc1", "정구매", "구매"),
    ("sale1", "한영업", "영업"), ("sale2", "윤고객", "영업"),
    ("mgmt1", "강지원", "경영지원"),
]

S = Status
# 각 상태까지 가는 경로(사유가 필요한 단계는 사유 포함)
PATHS = {
    S.PROPOSED: [],
    S.REVIEW: [S.REVIEW],
    S.APPROVED: [S.REVIEW, S.APPROVED],
    S.DEVELOPING: [S.REVIEW, S.APPROVED, S.DEVELOPING],
    S.OPERATING: [S.REVIEW, S.APPROVED, S.DEVELOPING, S.OPERATING],
    S.CLOSED: [S.REVIEW, S.APPROVED, S.DEVELOPING, S.OPERATING, S.CLOSED],
    S.REJECTED: [S.REVIEW, S.REJECTED],
    S.ON_HOLD: [S.REVIEW, S.APPROVED, S.ON_HOLD],
}
REASONS = {
    S.REJECTED: "기존 MES 기능으로 해결 가능하여 반려합니다.",
    S.ON_HOLD: "예산 확보 후 재개 예정입니다.",
    S.CLOSED: "설비 교체로 대상 업무가 없어져 종료합니다.",
}

# (과제명, 분야, 제안자, 기술유형, 목표 상태, 등록월, 월 절감시간, 연 절감비용, 실적 분기들)
# 실적 분기: 2026년 분기 목록. 운영중인데 3분기가 빠진 과제는 '실적 미입력'에 나온다.
PROJECTS = [
    ("설비 이상 징후 예측", "생산", "prod1", "머신러닝·예측", S.OPERATING, 1, 40, 36_000_000, [1, 2, 3]),
    ("생산일보 자동 집계", "생산", "prod2", "RPA", S.OPERATING, 2, 25, 18_000_000, [2, 3]),
    ("작업지시서 자동 생성", "생산", "prod1", "생성형 AI", S.OPERATING, 3, 15, 12_000_000, [2]),
    ("불량 사진 비전 판정", "생산", "prod2", "비전 검사", S.DEVELOPING, 6, 30, 30_000_000, []),
    ("자재 소요량 예측", "생산", "prod1", "머신러닝·예측", S.APPROVED, 9, 12, 9_000_000, []),
    ("라인 밸런싱 분석", "생산", "prod2", "데이터 분석·BI", S.CLOSED, 2, 8, 5_000_000, [1, 2]),
    ("성적서 자동 발행", "품질", "qual1", "RPA", S.OPERATING, 2, 20, 15_000_000, [1, 2, 3]),
    ("고객 클레임 분류", "품질", "qual2", "생성형 AI", S.DEVELOPING, 7, 10, 8_000_000, []),
    ("측정 데이터 SPC 대시보드", "품질", "qual1", "데이터 분석·BI", S.REVIEW, 11, 6, 4_000_000, []),
    ("구매 요청서 검토 보조", "구매", "purc1", "생성형 AI", S.ON_HOLD, 5, 10, 7_000_000, []),
    ("협력사 단가 비교표", "구매", "purc1", "RPA", S.REJECTED, 8, 4, 2_000_000, []),
    ("견적서 초안 자동 작성", "영업", "sale1", "생성형 AI", S.OPERATING, 4, 18, 14_000_000, [2, 3]),
    ("수주 예측 모델", "영업", "sale2", "머신러닝·예측", S.APPROVED, 10, 10, 10_000_000, []),
    ("고객 문의 메일 요약", "영업", "sale1", "생성형 AI", S.PROPOSED, 12, 8, 6_000_000, []),
    ("영업 실적 주간 보고", "영업", "sale2", "RPA", S.REVIEW, 12, 5, 3_000_000, []),
    ("경비 영수증 자동 처리", "경영지원", "mgmt1", "RPA", S.PROPOSED, 12, 10, 6_000_000, []),
]
COMPLETED_MONTH = {1: 3, 2: 4, 3: 5}  # 등록월 → 완료월(운영 시작)


class Command(BaseCommand):
    help = "로컬 검증용 샘플 데이터(분야·사용자·과제·실적)를 넣는다. 빈 DB에서 한 번만 실행."

    def handle(self, *args, **options):
        if os.environ.get("DJANGO_ENV") == "production":
            raise CommandError("운영 환경에서는 샘플 데이터를 넣을 수 없습니다.")
        if Division.objects.exists() or Project.objects.exists():
            raise CommandError("분야나 과제가 이미 있습니다. 빈 DB에서만 실행하세요.")
        # 상태 변경 알림 메일이 콘솔을 뒤덮지 않게 이 명령 안에서는 메모리로만 보낸다.
        with override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend"):
            with transaction.atomic():
                counts = self._seed()
        self.stdout.write(self.style.SUCCESS(
            "샘플 데이터 생성 완료: 분야 {div}, 사용자 {usr}, 과제 {prj}, 실적 {eff}건".format(**counts)))
        self.stdout.write("관리자 아이디 it_admin / 사용자 아이디 prod1, qual1, sale1 등. "
                          "비밀번호는 core/management/commands/seed_demo.py 의 DEMO_PASSWORD")

    def _seed(self):
        admin_group = Group.objects.get(name=ADMIN_GROUP)
        user_group = Group.objects.get(name=USER_GROUP)
        divs = {name: Division.objects.create(name=name, headcount=hc, sort_order=i)
                for i, (name, hc) in enumerate(DIVISIONS)}
        techs = {name: TechType.objects.create(name=name, sort_order=i)
                 for i, name in enumerate(TECH_TYPES)}

        it_admin = User.objects.create_user(
            "it_admin", password=DEMO_PASSWORD, first_name="전산팀", email="it_admin@example.com",
            is_staff=True, division=divs["경영지원"])
        it_admin.groups.add(admin_group)
        users = {}
        for username, name, div in USERS:
            u = User.objects.create_user(username, password=DEMO_PASSWORD, first_name=name,
                                         email=f"{username}@example.com", division=divs[div])
            u.groups.add(user_group)
            users[username] = u

        eff_count = 0
        for i, (title, div, proposer, tech, target, month, hours, cost, quarters) in enumerate(PROJECTS):
            p = Project.objects.create(
                title=title, division=divs[div], proposer=users[proposer], tech_type=techs[tech],
                as_is=f"{title} 업무를 수작업으로 처리해 시간이 많이 든다.",
                to_be=f"{tech} 기술로 {title} 업무를 자동화한다.",
                expected_hours_per_month=Decimal(hours), expected_cost_per_year=cost,
                qualitative_effect="반복 업무 감소, 처리 품질 균일화",
                target_date=date(2027, 6, 30),
            )
            p.assignees.add(users[proposer])
            record(users[proposer], Action.CREATE, target=p, after={"title": title})
            for step in PATHS[target]:
                transition(p, step, it_admin, reason=REASONS.get(step, ""))

            # 추이 차트·기간 필터가 의미 있도록 등록일을 과거로 옮긴다(상태와 무관한 표시용 날짜).
            created = timezone.make_aware(datetime.combine(date(2026, month, 1 + i % 20), time(9)))
            fields = {"created_at": created}
            if target in (S.OPERATING, S.CLOSED):
                fields["completed_date"] = date(2026, COMPLETED_MONTH.get(month, 6), 15)
            Project.objects.filter(pk=p.pk).update(**fields)

            for q in quarters:
                EffectRecord.objects.create(
                    project=p, year=2026, quarter=q, entered_by=users[proposer],
                    saved_hours=Decimal(hours * 3), saved_cost=cost // 4,
                    memo=f"{q}분기 실측 기준")
                eff_count += 1

            if target in (S.REVIEW, S.DEVELOPING):
                Comment.objects.create(project=p, author=it_admin,
                                       body="기대효과 산정 근거를 보완해 주세요.")
                Comment.objects.create(project=p, author=users[proposer],
                                       body="현업 측정값으로 보완했습니다.")

        return {"div": len(divs), "usr": len(users) + 1, "prj": len(PROJECTS), "eff": eff_count}

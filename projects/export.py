from django.utils import timezone
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

HEADERS = ["과제명", "분야", "상태", "제안자", "담당자", "기술유형",
           "기대 월 절감시간", "기대 연 절감비용", "등록일", "목표일", "완료일"]


def safe_cell(value):
    """수식 주입 방지: = + - @ 로 시작하는 문자열 앞에 '를 붙인다."""
    if isinstance(value, str):
        value = ILLEGAL_CHARACTERS_RE.sub("", value)
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def _name(user):
    return user.get_full_name() or user.username


def build_workbook(projects):
    wb = Workbook()
    ws = wb.active
    ws.title = "과제"
    ws.append(HEADERS)
    for p in projects.prefetch_related("assignees"):
        ws.append([safe_cell(v) for v in (
            p.title, p.division.name, p.get_status_display(), _name(p.proposer),
            ", ".join(_name(u) for u in p.assignees.all()),
            p.tech_type.name if p.tech_type else "",
            float(p.expected_hours_per_month) if p.expected_hours_per_month is not None else None,
            p.expected_cost_per_year,
            timezone.localtime(p.created_at).replace(tzinfo=None) if p.created_at else None,
            p.target_date, p.completed_date,
        )])
    return wb

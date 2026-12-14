# AX Portal — 프로젝트 지침

## 개요
사내 AX(AI Transformation) 과제 관리 포털. 종업원(약 100명)이 분야별 AX 과제를 조회·제안·진행하고, 전산팀(관리자)이 전 분야 현황을 평가해 개선 필요 분야를 찾는다.
- 설계: `docs/superpowers/specs/2026-12-14-ax-portal-design.md`
- 계획·실행·평가 기록: `PLAN.md` (한 곳에만 이어 쓴다)

## 기술 스택
- Python 3.12+, Django 5.x, PostgreSQL 16 (psycopg 3)
- 서버 렌더링(Django 템플릿) + Chart.js(정적 파일, CDN 금지)
- `openpyxl`(엑셀), `django-auth-ldap`(AD 연동 시에만 활성)
- 테스트: `python manage.py test`

## 코딩 규칙
- 앱 구성: `accounts`(사용자·분야), `audit`(감사로그), `projects`(과제·상태·실적), `dashboard`(평가 지표)
- 상태 변경은 반드시 `projects.services.transition()`을 거친다. 뷰나 admin에서 `project.status`를 직접 대입하지 않는다.
- 감사 대상 행위는 `audit.services.record()`로 남긴다.
- 권한 판정은 `projects.permissions`의 함수로 서버에서 한다. 템플릿에서 버튼을 숨기는 것은 보조 수단이다.
- UI 문구는 한국어, 코드 식별자는 영어.
- 의존성은 위 목록 외에 추가하지 않는다(추가 시 PLAN.md에 사유 기록).

## Constraints
- 설정값·비밀값은 환경변수로 읽는다. `.env`나 비밀값을 커밋하지 않는다.
- `AuditLog`는 수정·삭제 경로를 만들지 않는다(admin 포함).
- 과제는 물리 삭제하지 않는다(`is_deleted` 플래그).

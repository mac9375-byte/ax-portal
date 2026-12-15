# AX Portal Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 종업원 약 100명이 분야별 AX 과제를 조회·제안·진행하고, 전산팀이 분야별 지표로 개선 필요 분야를 찾는 사내 웹 포털을 구축한다.

**Architecture:** Django 단일 프로젝트, 4개 앱(`accounts`, `audit`, `projects`, `dashboard`)으로 구성한다. 서버 렌더링 템플릿을 쓴다. 상태 변경은 `projects.services.transition()` 한 곳, 감사 기록은 `audit.services.record()` 한 곳, 권한 판정은 `projects.permissions` 한 곳으로 모은다. 사용자·분야·기준정보 관리는 Django admin으로 처리한다.

**Tech Stack:** Python 3.12+, Django 5.x, PostgreSQL 16(psycopg 3), openpyxl, django-auth-ldap(선택), Chart.js(정적 파일)

**Spec:** `docs/superpowers/specs/2026-12-14-ax-portal-design.md`

## 목표 → 검증 방법
| 단계 | 목표 | 검증 |
|---|---|---|
| 1차 오픈 (Task 1–9) | 로그인·감사로그·과제 등록/조회/승인·권한·엑셀 | `python manage.py test` 전부 통과 + 수동 시나리오 A |
| 2차 오픈 (Task 10–14) | 효과 실적·대시보드·메일·운영 | 전체 테스트 통과 + 수동 시나리오 B + 백업/복구 리허설 1회 |
| 리뷰 | 7대 요소 누락 없음 | 아래 "7대 요소 추적표"의 모든 행에 완료 표시 |

- **수동 시나리오 A**: 사용자 2명과 관리자 1명으로 진행한다. 제안 → 검토중 → 반려 → 재제안 → 승인 → 개발중을 거친다. 이 과정에서 타인 과제 수정 시도가 403으로 막히는지 확인한다. 엑셀을 다운로드하고, 감사로그에 각 행위가 남았는지 확인한다.
- **수동 시나리오 B**: 운영중 과제에 분기 실적을 입력한다. 대시보드에서 지표와 "개선 필요" 표시가 맞는지 확인한다. 실적 미입력 목록이 맞는지, 메일 명령이 콘솔 백엔드로 출력되는지 확인한다.

## Global Constraints
- Python 3.12+, Django 5.x, PostgreSQL 16. 의존성은 `Django`, `psycopg[binary]`, `openpyxl`, `django-auth-ldap`만 쓴다.
- 역할은 2개다. Group 이름은 `"사용자"`, `"관리자"`이고, superuser도 관리자로 취급한다.
- 상태 값과 라벨: `proposed`=제안, `review`=검토중, `approved`=승인, `rejected`=반려, `developing`=개발중, `operating`=운영중, `closed`=종료, `on_hold`=보류
- 사유 필수 전이 대상: 반려, 보류, 종료
- 제안 폼 필수 항목은 4개(과제명·분야·현재 문제·개선안)뿐이다.
- 조회: 로그인한 활성 사용자 전원이 삭제되지 않은 모든 과제를 볼 수 있다.
- 분기는 달력 분기(1~3월 = Q1)다. 지표는 과제의 분야 기준이다.
- 개선 필요 기준은 지표가 전사 중앙값 × 0.50 미만인 경우다(관리자가 조정 가능). 대상 지표는 과제 수·전환율·참여율이다.
- 첨부파일: 20MB 이하, 확장자는 `pdf docx xlsx pptx hwp hwpx png jpg txt`만 허용, 앱을 통해서만 다운로드한다.
- 감사로그는 수정·삭제가 불가능하다. 과제는 물리 삭제하지 않는다(`is_deleted`).
- 설정·비밀값은 환경변수로 받는다. Chart.js는 `static/vendor/`에 포함한다(CDN 금지).
- UI 문구는 한국어, 시간대는 `Asia/Seoul`이다.

## Review Focus
1. **분야 인원 0 또는 미입력**: 참여율 계산 시 0으로 나누지 않고 "—"(None)로 표시한다. 중앙값 계산과 경고 판정에서는 제외한다. → Task 11 `test_participation_none_when_headcount_zero`
2. **동시·위조 상태 전이**: 관리자 둘이 같은 과제를 동시에 승인하거나, 허용되지 않은 전이를 POST로 직접 보내는 경우다. `TransitionError`가 나고 이력은 하나만 남아야 한다. → Task 5 `test_second_transition_from_stale_state_fails`, `test_illegal_transition_rejected`
3. **퇴사(비활성)·부서이동 사용자**: 과제 분야와 이력은 그대로 유지되고, 비활성 사용자는 로그인할 수 없다. → Task 4 `test_project_division_unchanged_when_proposer_moves`
4. **위험 첨부파일**: 허용되지 않은 확장자, 20MB 초과, 경로 문자가 섞인 한글 파일명은 거부하거나 안전한 이름으로 저장한다. 비로그인 사용자는 다운로드할 수 없다. → Task 8 `test_upload_rejects_exe`, `test_upload_rejects_over_20mb`, `test_download_requires_login`
5. **엑셀 수식 주입**: `=`, `+`, `-`, `@`로 시작하는 셀 값 앞에 `'`를 붙인다. → Task 9 `test_formula_prefix_escaped`

## 파일 구조
```
manage.py
requirements.txt
config/            settings.py, urls.py, wsgi.py
accounts/          models.py(User, Division), roles.py, admin.py, migrations/
audit/             models.py(AuditLog, Action), services.py(record), signals.py, admin.py
projects/          models.py, services.py(transition), permissions.py, forms.py, views.py,
                   urls.py, export.py, quarters.py, notifications.py, uploads.py,
                   management/commands/send_effect_reminders.py, admin.py
dashboard/         models.py(DashboardSetting), metrics.py, views.py, urls.py
core/              views.py(healthz, home)
templates/         base.html, registration/login.html, projects/*, dashboard/*
static/vendor/     chart.umd.min.js
scripts/           backup.ps1
docs/              deploy.md
```
테스트는 각 앱의 `tests/` 패키지에 둔다(`accounts/tests/test_models.py` 등).

## 7대 요소 추적표
| 요소 | Task |
|---|---|
| 1 사용자 | 1, 3 |
| 2 역할·조직 | 1, 13 |
| 3 데이터·상태 | 4, 5, 8, 10 |
| 4 권한 | 6, 7 |
| 5 감사로그 | 2, 3, 5, 7, 9, 10, 13 |
| 6 화면 | 7, 8, 11 |
| 7 Operation & Evaluation | 10, 11, 12, 14 |

---

# 1차 오픈

### Task 1: 프로젝트 골격 + 사용자·분야·역할

**Files:**
- Create: `requirements.txt`, `manage.py`, `config/settings.py`, `config/urls.py`, `accounts/models.py`, `accounts/roles.py`, `accounts/admin.py`, `accounts/migrations/0002_create_groups.py`, `.gitignore`
- Test: `accounts/tests/test_models.py`

**Interfaces:**
- Produces:
  - `accounts.models.Division(name: str unique, sort_order: int=0, is_active: bool=True, headcount: PositiveInteger=0)`
  - `accounts.models.User(AbstractUser)` 추가 필드: `employee_no: CharField(null=True, unique=True)`, `division: FK(Division, null=True, on_delete=PROTECT)`
  - `AUTH_USER_MODEL = "accounts.User"`
  - `accounts.roles.ADMIN_GROUP = "관리자"`, `USER_GROUP = "사용자"`, `is_portal_admin(user) -> bool`

- [ ] **Step 1:** `git init`. `.gitignore`에 `.env`, `media/`, `__pycache__/`, `*.sqlite3`를 넣는다. `django-admin startproject config .` 후 `accounts` 앱을 만든다. `requirements.txt`에 Global Constraints의 4개 패키지를 적는다.
- [ ] **Step 2: 실패 테스트 작성**
```python
class RoleTests(TestCase):
    def test_groups_exist_after_migrate(self):
        self.assertTrue(Group.objects.filter(name="관리자").exists())
        self.assertTrue(Group.objects.filter(name="사용자").exists())
    def test_is_portal_admin(self):
        u = User.objects.create_user("a"); self.assertFalse(is_portal_admin(u))
        u.groups.add(Group.objects.get(name="관리자")); self.assertTrue(is_portal_admin(u))
        self.assertTrue(is_portal_admin(User.objects.create_superuser("s", password="x")))
    def test_employee_no_optional_but_unique(self):
        User.objects.create_user("a"); User.objects.create_user("b")  # 둘 다 None 허용
        User.objects.create_user("c", employee_no="1001")
        with self.assertRaises(IntegrityError): User.objects.create_user("d", employee_no="1001")
```
- [ ] **Step 3:** `python manage.py test accounts` 실행 → FAIL 확인
- [ ] **Step 4:** 모델, `roles.py`, 그룹 생성 데이터 마이그레이션을 구현한다. settings는 다음과 같이 구성한다.
  - `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `POSTGRES_*`를 `os.environ`에서 읽는다.
  - `POSTGRES_DB`가 없으면 SQLite를 쓰고 `# ponytail: 개발 편의용 SQLite, 운영은 PostgreSQL 필수` 주석을 남긴다.
  - `LANGUAGE_CODE="ko-kr"`, `TIME_ZONE="Asia/Seoul"`
  - `accounts/admin.py`에 `UserAdmin`(employee_no, division 필드 포함)과 `DivisionAdmin`을 등록한다.
- [ ] **Step 5:** 테스트 실행 → PASS
- [ ] **Step 6:** Commit `feat: 프로젝트 골격, 사용자·분야·역할`

### Task 2: 감사로그

**Files:**
- Create: `audit/models.py`, `audit/services.py`, `audit/admin.py`
- Test: `audit/tests/test_audit.py`

**Interfaces:**
- Produces:
  - `audit.models.Action(TextChoices)`: `LOGIN, LOGIN_FAILED, LOGOUT, CREATE, UPDATE, DELETE, STATUS_CHANGE, EFFECT_SAVE, ROLE_CHANGE, MASTER_CHANGE, EXPORT`
  - `AuditLog(created_at, actor: FK User null, action, target_type: str, target_id: str, before: JSON null, after: JSON null, ip: GenericIPAddress null)`
  - `audit.services.record(actor, action: Action, target=None, before: dict|None=None, after: dict|None=None, request=None) -> AuditLog`
    - `target`가 모델 인스턴스면 `target_type = f"{app_label}.{model_name}"`, `target_id = str(pk)`로 기록한다.
    - IP는 `request.META["REMOTE_ADDR"]`에서 가져온다.

- [ ] **Step 1: 실패 테스트**
```python
def test_record_stores_target_and_diff(self):
    log = record(self.user, Action.UPDATE, target=self.user, before={"a": 1}, after={"a": 2})
    self.assertEqual((log.target_type, log.target_id), ("accounts.user", str(self.user.pk)))
    self.assertEqual(log.after, {"a": 2})
def test_log_cannot_be_updated(self):
    log = record(self.user, Action.LOGIN); log.action = Action.LOGOUT
    with self.assertRaises(PermissionError): log.save()
def test_log_cannot_be_deleted(self):
    with self.assertRaises(PermissionError): record(self.user, Action.LOGIN).delete()
def test_admin_has_no_change_or_delete(self):  # AuditLogAdmin
    self.assertFalse(AuditLogAdmin(AuditLog, site).has_change_permission(req))
    self.assertFalse(AuditLogAdmin(AuditLog, site).has_delete_permission(req))
```
- [ ] **Step 2:** 실행 → FAIL
- [ ] **Step 3:** 구현한다.
  - `AuditLog.save()`: `self._state.adding`이 아니면 `PermissionError`를 낸다.
  - `AuditLog.delete()`: 항상 `PermissionError`를 낸다.
  - `AuditLogAdmin`: add/change/delete를 모두 False로 막고, `list_filter`는 `action`, `created_at`, `search_fields`는 `actor__username`, `target_id`로 둔다.
  - `docs/deploy.md`에 "DB 앱 계정에서 `audit_auditlog` UPDATE/DELETE 권한 회수" SQL을 적는다(`REVOKE UPDATE, DELETE ON audit_auditlog FROM <app_user>;`).
- [ ] **Step 4:** 실행 → PASS
- [ ] **Step 5:** Commit `feat: 수정 불가 감사로그`

### Task 3: 로그인(기본 + AD 선택)과 로그인 감사

**Files:**
- Create: `audit/signals.py`, `audit/apps.py`(ready에서 signals import), `templates/base.html`, `templates/registration/login.html`, `core/views.py`
- Modify: `config/settings.py`, `config/urls.py`
- Test: `audit/tests/test_login_audit.py`

**Interfaces:**
- Consumes: `record()`, `Action`
- Produces:
  - URL `login`, `logout`(django.contrib.auth.urls), `home`(`/`, 로그인 필수)
  - settings: `AUTH_LDAP_SERVER_URI`가 있으면 `AUTHENTICATION_BACKENDS` 앞에 `django_auth_ldap.backend.LDAPBackend`를 붙인다. `AUTH_LDAP_USER_SEARCH`, `AUTH_LDAP_BIND_DN`, `AUTH_LDAP_BIND_PASSWORD` 등도 모두 환경변수로 받는다.
  - 신규 AD 사용자는 자동 생성되고 "사용자" 그룹에 들어간다(`populate_user` 시그널).

- [ ] **Step 1: 실패 테스트**
```python
def test_login_success_audited(self):
    self.client.post(reverse("login"), {"username": "u", "password": "pw"})
    self.assertTrue(AuditLog.objects.filter(action=Action.LOGIN, actor=self.u).exists())
def test_login_failure_audited_without_password(self):
    self.client.post(reverse("login"), {"username": "u", "password": "bad"})
    log = AuditLog.objects.get(action=Action.LOGIN_FAILED)
    self.assertEqual(log.after, {"username": "u"})  # 비밀번호는 기록하지 않음
def test_inactive_user_cannot_login(self):
    self.u.is_active = False; self.u.save()
    self.assertFalse(self.client.login(username="u", password="pw"))
def test_home_requires_login(self):
    self.assertEqual(self.client.get("/").status_code, 302)
```
- [ ] **Step 2:** 실행 → FAIL
- [ ] **Step 3:** `user_logged_in`, `user_login_failed`, `user_logged_out` 시그널에 `record()`를 연결한다. `base.html`에는 상단 메뉴(과제 목록, 신규 제안, 관리자에게만 대시보드·승인 대기·admin 링크)를 둔다. `LOGIN_URL`, `LOGIN_REDIRECT_URL="/"`로 설정한다.
- [ ] **Step 4:** 실행 → PASS
- [ ] **Step 5:** Commit `feat: 로그인, AD 선택 연동, 로그인 감사`

### Task 4: 과제 데이터 모델

**Files:**
- Create: `projects/models.py`, `projects/admin.py`(TechType만 등록)
- Test: `projects/tests/test_models.py`

**Interfaces:**
- Produces:
  - `TechType(name unique, sort_order=0, is_active=True)`
  - `Status(TextChoices)`: Global Constraints의 8개 값과 라벨
  - `Project`
    - `title(200)`, `division FK Division PROTECT`, `proposer FK User PROTECT`, `assignees M2M User blank`
    - `as_is Text`, `to_be Text`, `tech_type FK null`
    - `expected_hours_per_month Decimal(8,1) null`, `expected_cost_per_year PositiveBigInteger null`, `qualitative_effect Text blank`
    - `target_date null`, `completed_date null`, `status default=proposed`, `is_deleted=False`, `created_at`, `updated_at`
    - 매니저: `Project.objects`(전체), `Project.active`(`is_deleted=False`)
  - `StatusHistory(project FK, from_status, to_status, actor FK User, reason Text blank, created_at)`, ordering `created_at`
  - `EffectRecord(project FK, year, quarter 1–4, saved_hours Decimal(8,1), saved_cost PositiveBigInteger, memo blank, entered_by FK, updated_at)`, `UniqueConstraint(project, year, quarter)`
  - `Comment(project FK, author FK, body, created_at)`
  - `Attachment(project FK, file FileField(upload_to="attachments/%Y/%m/"), original_name, size, uploaded_by FK, created_at)`

- [ ] **Step 1: 실패 테스트**
```python
def test_default_status_is_proposed(self):
    self.assertEqual(make_project().status, Status.PROPOSED)
def test_active_manager_excludes_deleted(self):
    p = make_project(); p.is_deleted = True; p.save()
    self.assertNotIn(p, Project.active.all())
def test_project_division_unchanged_when_proposer_moves(self):
    p = make_project(division=self.prod); p.proposer.division = self.qual; p.proposer.save()
    p.refresh_from_db(); self.assertEqual(p.division, self.prod)
def test_effect_record_unique_per_quarter(self):
    EffectRecord.objects.create(project=p, year=2026, quarter=4, saved_hours=1, saved_cost=0, entered_by=u)
    with self.assertRaises(IntegrityError): EffectRecord.objects.create(project=p, year=2026, quarter=4, saved_hours=2, saved_cost=0, entered_by=u)
def test_quarter_range_validated(self):
    with self.assertRaises(ValidationError): EffectRecord(project=p, year=2026, quarter=5, saved_hours=0, saved_cost=0, entered_by=u).full_clean()
```
`make_project`는 `projects/tests/factories.py`에 둔다. 이후 Task들이 재사용한다.
- [ ] **Step 2:** 실행 → FAIL
- [ ] **Step 3:** 모델과 마이그레이션을 구현한다(`quarter` validators: Min 1, Max 4).
- [ ] **Step 4:** 실행 → PASS
- [ ] **Step 5:** Commit `feat: 과제 데이터 모델`

### Task 5: 상태 전이 서비스

**Files:**
- Create: `projects/services.py`
- Test: `projects/tests/test_transitions.py`

**Interfaces:**
- Consumes: `Project`, `StatusHistory`, `Status`, `record()`, `projects.permissions.can_transition`(Task 6에서 만든다. 이 Task에서는 같은 이름의 함수를 `permissions.py`에 먼저 만들고 Task 6에서 확장한다)
- Produces:
  - `class TransitionError(Exception)`
  - `ALLOWED: dict[str, set[str]]`
    - proposed→{review}
    - review→{approved, rejected, on_hold}
    - approved→{developing, on_hold}
    - developing→{operating, on_hold}
    - operating→{closed}
    - rejected→{proposed}
    - on_hold→{보류 직전 상태 하나}
  - `REASON_REQUIRED = {rejected, on_hold, closed}`
  - `allowed_targets(project) -> set[str]`: on_hold면 마지막 `to_status=on_hold` 이력의 `from_status` 하나를 돌려준다.
  - `transition(project, to_status, actor, reason="") -> StatusHistory`

- [ ] **Step 1: 실패 테스트**
```python
def test_admin_full_path(self):  # proposed→review→approved→developing→operating→closed(사유)
    ...; self.assertEqual(StatusHistory.objects.filter(project=p).count(), 5)
def test_illegal_transition_rejected(self):
    with self.assertRaises(TransitionError): transition(p, Status.OPERATING, self.admin)
def test_reason_required_for_reject(self):
    transition(p, Status.REVIEW, self.admin)
    with self.assertRaises(TransitionError): transition(p, Status.REJECTED, self.admin, reason="  ")
def test_on_hold_resumes_to_previous(self):
    ...approved; transition(p, Status.ON_HOLD, self.admin, "예산")
    self.assertEqual(allowed_targets(p), {Status.APPROVED})
def test_second_transition_from_stale_state_fails(self):
    stale = Project.objects.get(pk=p.pk)          # status=review
    transition(p, Status.APPROVED, self.admin)
    with self.assertRaises(TransitionError): transition(stale, Status.REJECTED, self.admin, "x")
    self.assertEqual(StatusHistory.objects.filter(to_status=Status.REJECTED).count(), 0)
def test_transition_writes_audit(self):
    transition(p, Status.REVIEW, self.admin)
    log = AuditLog.objects.get(action=Action.STATUS_CHANGE)
    self.assertEqual((log.before, log.after), ({"status": "proposed"}, {"status": "review"}))
def test_regular_user_cannot_approve(self):
    with self.assertRaises(TransitionError): transition(p_in_review, Status.APPROVED, self.proposer)
```
- [ ] **Step 2:** 실행 → FAIL
- [ ] **Step 3:** `transition()`을 구현한다. 순서는 다음과 같다.
  1. `transaction.atomic()` 안에서 `select_for_update()`로 DB 최신 상태를 다시 읽는다.
  2. 허용 전이인지, `can_transition`을 통과하는지, 사유가 있는지 검사한다.
  3. 저장하고, 상태가 `operating`이면 `completed_date`를 오늘로 둔다(비어 있을 때만).
  4. `StatusHistory`를 만들고 `record()`를 남긴다.
  5. 전달받은 `project` 객체의 `status`도 갱신한다.

  `can_transition` 임시 구현: `is_portal_admin(user)`
- [ ] **Step 4:** 실행 → PASS
- [ ] **Step 5:** Commit `feat: 과제 상태 전이 서비스`

### Task 6: 권한 규칙

**Files:**
- Modify: `projects/permissions.py`
- Test: `projects/tests/test_permissions.py`

**Interfaces:**
- Produces:
  - `can_view(user, project) -> bool`: 활성 로그인 사용자이고, 과제가 삭제되지 않았거나 사용자가 관리자
  - `can_edit(user, project) -> bool`: 관리자, 또는 (`status != closed` 이고 user가 제안자이거나 담당자)
  - `can_transition(user, project, to_status) -> bool`: 관리자는 허용 전이를 모두 할 수 있다. 담당자는 approved→developing, developing→operating만, 제안자는 rejected→proposed만 할 수 있다.
  - `is_portal_admin`은 `accounts.roles`의 것을 쓴다.

- [ ] **Step 1: 실패 테스트**: 표 기반으로 하나의 테스트에 `subTest`를 쓴다.
```python
CASES = [  # (역할, from, to, 기대)
  ("assignee", "approved", "developing", True), ("assignee", "developing", "operating", True),
  ("assignee", "review", "approved", False), ("proposer", "rejected", "proposed", True),
  ("proposer", "operating", "closed", False), ("other", "approved", "developing", False),
  ("admin", "review", "approved", True)]
def test_edit_rules(self):
    self.assertTrue(can_edit(proposer, p)); self.assertFalse(can_edit(other, p))
    p.status = Status.CLOSED; self.assertFalse(can_edit(proposer, p)); self.assertTrue(can_edit(admin, p))
def test_deleted_hidden_from_users(self):
    p.is_deleted = True; self.assertFalse(can_view(other, p)); self.assertTrue(can_view(admin, p))
```
- [ ] **Step 2:** 실행 → FAIL
- [ ] **Step 3:** 구현한다.
- [ ] **Step 4:** `python manage.py test projects` → PASS (Task 5 테스트 포함)
- [ ] **Step 5:** Commit `feat: 과제 권한 규칙`

### Task 7: 과제 화면 — 목록·상세·제안·수정·상태 변경

**Files:**
- Create: `projects/forms.py`, `projects/views.py`, `projects/urls.py`, `templates/projects/list.html`, `detail.html`, `form.html`
- Modify: `config/urls.py`, `core/views.py`(home)
- Test: `projects/tests/test_views.py`

**Interfaces:**
- Consumes: Task 4–6 전부, `record()`
- Produces:
  - URL 이름
    - `projects:list` `/projects/`
    - `projects:detail` `/projects/<pk>/`
    - `projects:create` `/projects/new/`
    - `projects:edit` `/projects/<pk>/edit/`
    - `projects:transition` `/projects/<pk>/transition/`(POST: `to_status`, `reason`)
  - `ProjectProposeForm`: 필드 `title, division, as_is, to_be`(모두 필수), `tech_type`(선택)
  - `ProjectEditForm`: 상태를 제외한 편집 필드 전부, `assignees` 포함
  - 목록 필터 GET 파라미터: `division`, `status`, `tech_type`, `from`, `to`(created_at 날짜), `q`(title·as_is·to_be icontains). 페이지당 20건.
  - home: 내 과제(제안자 또는 담당자, 상태별 묶음)와 내 분야 상태별 건수

- [ ] **Step 1: 실패 테스트**
```python
def test_create_requires_only_four_fields(self):
    r = self.client.post(reverse("projects:create"), {"title": "t", "division": d.pk, "as_is": "a", "to_be": "b"})
    p = Project.objects.get(); self.assertEqual((p.proposer, p.status), (self.user, Status.PROPOSED))
    self.assertTrue(AuditLog.objects.filter(action=Action.CREATE).exists())
def test_proposer_division_default_is_user_division(self): ...  # 폼 initial
def test_other_user_cannot_edit(self):
    self.assertEqual(self.client.post(reverse("projects:edit", args=[p.pk]), {...}).status_code, 403)
def test_edit_audits_before_after(self): ...  # 바뀐 필드만 before/after에
def test_list_visible_across_divisions_and_filters(self):
    r = self.client.get(reverse("projects:list"), {"division": other_div.pk, "q": "검사"})
    self.assertContains(r, "외관검사 자동화")
def test_transition_post_illegal_shows_error_not_500(self):
    r = self.client.post(reverse("projects:transition", args=[p.pk]), {"to_status": "closed"})
    self.assertEqual(r.status_code, 302); self.assertEqual(Project.objects.get(pk=p.pk).status, "proposed")
def test_deleted_project_404_for_user(self): ...
```
- [ ] **Step 2:** 실행 → FAIL
- [ ] **Step 3:** 함수형 뷰와 `@login_required`로 구현한다.
  - `can_edit`·`can_view`가 False면 `PermissionDenied`(403), 삭제된 과제는 404를 낸다.
  - 전이 실패는 `messages.error` 후 상세로 리다이렉트한다.
  - 상세 화면 구성
    - 기본정보와 효과
    - 상태 이력 타임라인
    - `allowed_targets()` 중 `can_transition`이 True인 버튼만 노출(사유 입력란 포함)
    - 진행 메모·첨부·실적 영역은 자리만 둔다
  - 수정 감사는 `form.changed_data` 기준으로 before/after를 만든다.
  - 관리자 삭제(`is_deleted=True`, Action.DELETE)는 상세의 관리자 전용 POST `projects:delete`로 한다.
- [ ] **Step 4:** 실행 → PASS
- [ ] **Step 5:** Commit `feat: 과제 목록·상세·제안·수정·상태 변경 화면`

### Task 8: 진행 메모와 첨부파일

**Files:**
- Create: `projects/uploads.py`
- Modify: `projects/views.py`, `projects/urls.py`, `templates/projects/detail.html`, `config/settings.py`(`MEDIA_ROOT` = 환경변수, `DATA_UPLOAD_MAX_MEMORY_SIZE`)
- Test: `projects/tests/test_comments_attachments.py`

**Interfaces:**
- Produces:
  - `projects.uploads.MAX_BYTES = 20 * 1024 * 1024`, `ALLOWED_EXT = {"pdf","docx","xlsx","pptx","hwp","hwpx","png","jpg","txt"}`
  - `validate_upload(f) -> None`: 위반 시 `ValidationError`
  - URL `projects:comment_add`(POST `body`), `projects:attachment_upload`(POST `file`), `projects:attachment_download` `/attachments/<pk>/`
  - 권한: 메모는 `can_view`가 True인 사용자, 업로드는 `can_edit`, 다운로드는 `can_view`

- [ ] **Step 1: 실패 테스트**: `test_upload_rejects_exe`, `test_upload_rejects_over_20mb`, `test_korean_filename_with_path_chars_saved_safely`(`"../보고서.pdf"` → `original_name == "보고서.pdf"`, 저장 경로가 `MEDIA_ROOT` 밖으로 나가지 않음), `test_download_requires_login`(302), `test_download_returns_original_name`(Content-Disposition), `test_comment_added_by_any_viewer`
- [ ] **Step 2:** 실행 → FAIL
- [ ] **Step 3:** 구현한다.
  - 저장 파일명은 `uuid4().hex + 확장자`로 하고, `original_name = os.path.basename(name)`으로 받는다.
  - 다운로드는 `FileResponse(as_attachment=True, filename=original_name)`로 내려준다.
  - 업로드 시 `record(Action.CREATE, target=attachment)`를 남긴다.
  - 테스트는 `override_settings(MEDIA_ROOT=임시폴더)`로 실행한다.
- [ ] **Step 4:** 실행 → PASS
- [ ] **Step 5:** Commit `feat: 진행 메모, 안전한 첨부파일`

### Task 9: 엑셀 다운로드

**Files:**
- Create: `projects/export.py`
- Modify: `projects/views.py`, `projects/urls.py`, `templates/projects/list.html`
- Test: `projects/tests/test_export.py`

**Interfaces:**
- Produces:
  - `safe_cell(value) -> value`: 문자열이 `= + - @`로 시작하면 앞에 `'`를 붙인다.
  - `build_workbook(projects: QuerySet[Project]) -> openpyxl.Workbook`. 열은 과제명, 분야, 상태(라벨), 제안자, 담당자, 기술유형, 기대 월 절감시간, 기대 연 절감비용, 등록일, 목표일, 완료일이다.
  - URL `projects:export`: 현재 목록 필터를 그대로 적용하고 `record(Action.EXPORT, after={"filters": dict(request.GET), "count": n})`를 남긴다.

- [ ] **Step 1: 실패 테스트**: `test_formula_prefix_escaped`(`"=HYPERLINK(...)"` → `"'=HYPERLINK(...)"`), `test_export_respects_filters`, `test_export_audited`, `test_export_excludes_deleted`
- [ ] **Step 2:** 실행 → FAIL
- [ ] **Step 3:** 구현한다. 목록 필터 로직은 Task 7의 `filter_projects(request.GET) -> QuerySet` 함수로 추출해 목록과 다운로드가 함께 쓴다.
- [ ] **Step 4:** 실행 → PASS
- [ ] **Step 5:** Commit `feat: 과제 엑셀 다운로드`
- [ ] **Step 6: 1차 검증**: `python manage.py test` 전체 PASS. 수동 시나리오 A를 수행하고 결과를 아래 "실행 기록"에 적는다.

---

# 2차 오픈

### Task 10: 효과 실적 입력

**Files:**
- Create: `projects/quarters.py`
- Modify: `projects/views.py`, `projects/forms.py`, `projects/urls.py`, `templates/projects/detail.html`
- Test: `projects/tests/test_effects.py`

**Interfaces:**
- Produces:
  - `quarter_of(d: date) -> tuple[int, int]`, `previous_quarter(d: date) -> tuple[int, int]`
  - `missing_effect_projects(today: date) -> QuerySet[Project]`: 운영중이고 삭제되지 않았으며 `previous_quarter(today)` 실적이 없는 과제. 단, 그 분기 말일 이전에 운영중이 된 과제만 대상이다(`completed_date <= 분기 말일`).
  - URL `projects:effect_save` POST(`year, quarter, saved_hours, saved_cost, memo`): 같은 분기 실적이 있으면 갱신한다. `can_edit`가 필요하다. `record(Action.EFFECT_SAVE, before, after)`를 남긴다.

- [ ] **Step 1: 실패 테스트**: `test_quarter_of_boundaries`(3/31→Q1, 4/1→Q2), `test_previous_quarter_wraps_year`(2027-01-15 → (2026, 4)), `test_effect_upsert_audited`, `test_other_user_cannot_save_effect`(403), `test_missing_effect_projects`(운영중·실적없음 포함, 실적있음 제외, 이번 분기에 운영 시작한 과제 제외)
- [ ] **Step 2:** 실행 → FAIL
- [ ] **Step 3:** 구현한다. 상세 화면에 분기별 실적 표와 입력 폼을 넣는다(운영중·종료 상태에서만 노출).
- [ ] **Step 4:** 실행 → PASS
- [ ] **Step 5:** Commit `feat: 분기 효과 실적 입력`

### Task 11: 분야별 평가 지표와 관리자 대시보드

**Files:**
- Create: `dashboard/models.py`, `dashboard/metrics.py`, `dashboard/views.py`, `dashboard/urls.py`, `templates/dashboard/index.html`, `approval_queue.html`, `missing_effects.html`, `static/vendor/chart.umd.min.js`
- Test: `dashboard/tests/test_metrics.py`, `dashboard/tests/test_views.py`

**Interfaces:**
- Consumes: `Project`, `EffectRecord`, `Division`, `missing_effect_projects`, `is_portal_admin`
- Produces:
  - `DashboardSetting(threshold Decimal(3,2) default 0.50)`: 단일 행, `DashboardSetting.get() -> DashboardSetting`(없으면 생성). admin에 등록하고 변경 시 `record(Action.MASTER_CHANGE)`를 남긴다.
  - `@dataclass DivisionMetrics(division, total: int, by_status: dict[str,int], conversion: float|None, saved_hours: Decimal, saved_cost: int, participation: float|None)`
  - `division_metrics(start: date|None=None, end: date|None=None, include_closed: bool=True) -> list[DivisionMetrics]`: 활성 분야 전부를 대상으로 하고, 과제가 없는 분야도 0으로 포함한다.
    - 기간은 `created_at` 기준이다.
    - `conversion = (operating+closed) / (total − rejected)`, 분모가 0이면 None
    - `participation = 기간 내 서로 다른 제안자 수 / headcount`, headcount가 0이면 None
    - 효과는 기간과 무관하게 누적 합계다.
  - `flag_divisions(rows, threshold: float) -> dict[int, set[str]]`: 키는 division_id, 값은 `{"total","conversion","participation"}`의 부분집합이다. 각 지표에서 None을 뺀 값들의 `statistics.median` × threshold 미만이면 표시한다. None 값은 표시하지 않는다.
  - URL(관리자 전용, 아니면 403): `dashboard:index` `/dashboard/`(GET `from`, `to`, `include_closed`), `dashboard:approvals`(검토중 목록), `dashboard:missing_effects`

- [ ] **Step 1: 실패 테스트(metrics)**
```python
def test_conversion_excludes_rejected(self):  # proposed1, rejected1, operating1, closed1 → 2/3
    self.assertAlmostEqual(row(prod).conversion, 2/3)
def test_participation_none_when_headcount_zero(self):
    self.assertIsNone(row(div_zero).participation)
def test_division_without_projects_included_as_zero(self): ...
def test_flag_below_half_median(self):
    rows = [m(total=10), m(total=8), m(total=2)]   # 중앙값 8 → 4 미만인 2만 표시
    self.assertEqual(flag_divisions(rows, 0.5), {3: {"total"}})
def test_flag_ignores_none(self): ...
def test_period_filter_by_created_at(self): ...
```
- [ ] **Step 2:** `test_views`: 일반 사용자 403, 관리자 200, `threshold` 변경 시 표시 결과가 바뀌는지 확인한다.
- [ ] **Step 3:** 실행 → FAIL
- [ ] **Step 4:** 구현한다. 대시보드 화면 구성은 다음과 같다.
  - ① 분야×상태 매트릭스 표(셀 색 농도 = 건수)
  - ② 분야별 지표 표(경고 지표는 빨간 배지 "개선 필요")
  - ③ 분기별 제안 건수 추이 Chart.js 선 그래프. 데이터는 `json_script`로 넘긴다.
- [ ] **Step 5:** 실행 → PASS
- [ ] **Step 6:** Commit `feat: 분야별 평가 지표와 관리자 대시보드`

### Task 12: 메일 알림

**Files:**
- Create: `projects/notifications.py`, `projects/management/commands/send_effect_reminders.py`
- Modify: `projects/services.py`(전이 성공 후 `transaction.on_commit`으로 알림 호출), `config/settings.py`(`EMAIL_*` 환경변수, 미설정 시 console 백엔드)
- Test: `projects/tests/test_notifications.py`

**Interfaces:**
- Produces:
  - `notify_status_change(history: StatusHistory) -> int`: 제안자와 담당자 중 이메일이 있는 사람에게 보내고, 보낸 수를 돌려준다.
    - 제목: `[AX Portal] '{title}' 상태가 {라벨}(으)로 변경되었습니다`
    - 본문: 사유와 상세 URL(`settings.SITE_URL` + reverse)
  - 명령 `python manage.py send_effect_reminders [--date YYYY-MM-DD]`: `missing_effect_projects(date)`의 담당자(없으면 제안자)에게 과제별 1통씩 보낸다.
    - 제목: `[AX Portal] {year}년 {quarter}분기 효과 실적을 입력해 주세요`
  - 메일 실패는 로그만 남긴다(`fail_silently=False` + try/except `logger.exception`). 상태 전이 자체는 롤백하지 않는다.

- [ ] **Step 1: 실패 테스트**: `test_status_change_sends_mail`(`mail.outbox` 1건, 제목 정확), `test_no_mail_when_no_email`, `test_mail_failure_does_not_break_transition`(`send_mail` patch로 예외 → 상태는 변경됨), `test_reminder_command_targets_missing_only`. `TestCase.captureOnCommitCallbacks(execute=True)`를 사용한다.
- [ ] **Step 2:** 실행 → FAIL
- [ ] **Step 3:** 구현한다.
- [ ] **Step 4:** 실행 → PASS
- [ ] **Step 5:** Commit `feat: 상태 변경·실적 입력 메일 알림`

### Task 13: 관리 화면(사용자·분야·기준정보) 감사

**Files:**
- Modify: `accounts/admin.py`, `projects/admin.py`, `dashboard/admin.py`
- Create: `core/admin_audit.py`
- Test: `accounts/tests/test_admin_audit.py`

**Interfaces:**
- Produces:
  - `class AuditedAdminMixin`: `save_model`에서 `form.changed_data`를 기준으로 before/after를 만든다. 대상이 User의 groups·is_active·division이면 `Action.ROLE_CHANGE`, 그 밖에는 `Action.MASTER_CHANGE`로 `record()`를 남긴다. `save_related`에서 groups M2M 변경도 기록한다.
  - `UserAdmin`, `DivisionAdmin`, `TechTypeAdmin`, `DashboardSettingAdmin`에 이 mixin을 적용한다. `ProjectAdmin`은 등록하지 않는다(상태 우회 방지). admin 접근은 `is_staff`이므로 관리자 그룹 사용자는 `is_staff=True`로 운영한다(`docs/deploy.md`에 적는다).

- [ ] **Step 1: 실패 테스트**: `test_group_change_logged_as_role_change`, `test_deactivate_user_logged`, `test_division_headcount_change_logged`, `test_project_not_in_admin`
- [ ] **Step 2:** 실행 → FAIL
- [ ] **Step 3:** 구현한다.
- [ ] **Step 4:** 실행 → PASS
- [ ] **Step 5:** Commit `feat: 관리 화면 변경 감사`

### Task 14: 운영 — 헬스체크·백업·배포 문서

**Files:**
- Create: `scripts/backup.ps1`, `docs/deploy.md`(Task 2·13 내용과 합침)
- Modify: `core/views.py`(`healthz`), `config/urls.py`, `config/settings.py`(운영 보안 설정)
- Test: `core/tests/test_ops.py`

**Interfaces:**
- Produces:
  - `/healthz`: 로그인 불필요. DB에 `SELECT 1`을 보내 성공하면 200 `ok`, 실패하면 503.
  - `DEBUG=False`일 때 `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, `SECURE_CONTENT_TYPE_NOSNIFF`, `X_FRAME_OPTIONS="DENY"`, `SESSION_COOKIE_AGE=8*3600`을 적용한다.
  - `backup.ps1`
    - `pg_dump -Fc`를 `backup\ax_YYYYMMDD.dump`로 저장한다.
    - `MEDIA_ROOT`를 `backup\media_YYYYMMDD.zip`으로 압축한다.
    - 30일 지난 파일을 삭제한다.
    - 실패 시 종료 코드는 1이다.

- [ ] **Step 1: 실패 테스트**: `test_healthz_ok_without_login`, `test_healthz_503_when_db_down`(`connection.cursor` patch), `python manage.py check --deploy`가 경고 없이 끝나는지 확인한다(운영 환경변수로 실행).
- [ ] **Step 2:** 실행 → FAIL
- [ ] **Step 3:** 구현한다. `docs/deploy.md`에 들어갈 내용은 다음과 같다.
  - 서버 구성(waitress 또는 gunicorn, 리버스 프록시)
  - 환경변수 목록
  - 감사로그 권한 회수 SQL
  - 작업 스케줄러 등록: 일 1회 백업, 1·4·7·10월 1일 `send_effect_reminders`. 메모리 지침에 따라 `.exe`를 직접 지정한다.
  - 헬스체크 실패 시 알림 설정
  - 복구 절차(`pg_restore`)
- [ ] **Step 4:** 실행 → PASS
- [ ] **Step 5: 2차 검증**: `python manage.py test` 전체 PASS. 수동 시나리오 B를 수행하고, 백업 → 빈 DB 복구 → 로그인·과제 조회 리허설을 1회 한다.
- [ ] **Step 6:** Commit `feat: 헬스체크, 백업, 배포 문서`

---

## 미확인 항목 (답에 따라 Task 추가)
- **비공개 과제 필요 여부**: 필요하면 Task 6 이후에 "과제 공개 범위" Task를 추가한다(조회·엑셀·첨부 권한 분기).
- **기존 과제 데이터 이관 여부**: 필요하면 Task 9 이후에 "엑셀 가져오기 명령" Task를 추가한다(분야·상태 매핑, 이관 감사 표시).
- **사내 AD / SMTP 사용 가능 여부**: 없으면 기본 로그인과 console 메일로 운영할 수 있다(코드 변경 없음).

## 실행 기록
(구현하면서 Task별 결과, 검증 결과, 발생한 문제를 여기에 이어 쓴다.)

- 2026-12-14 Task 9 완료(엑셀 다운로드, Ruling 11 반영). 1차 오픈(Task 1–9) 자동 테스트 결과: 88개 통과; 수동 시나리오 A: 미수행(사용자 확인 필요)
- 2026-12-14 Task 14 완료(헬스체크·운영 보안 설정·backup.ps1·deploy.md). 2차 오픈(Task 10–14) 자동 테스트 결과: 144개 통과; 수동 시나리오 B·백업/복구 리허설: 미수행(운영 서버에서 사용자 확인 필요). waitress는 requirements 미포함(배포 서버에서 별도 설치).
- 2026-12-14 최종 리뷰(전체 브랜치) → Important 4건 + 저비용 Minor 9건 수정(89ee304), 재리뷰 승인. 전체 자동 테스트 169개 통과, makemigrations/check 이상 없음.

### 구현 중 설계자 판단(Ruling)
1. git init·.gitignore는 착수 시 수행, 작업 브랜치 `ax-portal-impl`
2. 목록 필터는 `projects/filters.py`의 `filter_projects()` 하나로 목록·엑셀이 공유
3. 관리자 전용 과제 삭제(`projects:delete`, 소프트 삭제 + 감사)
4. DashboardSetting 감사는 Task 13의 공통 mixin으로 통합
5. `check --deploy`는 ERROR 0건 기준. HSTS·SSL redirect 경고는 환경변수로 켜며 deploy.md에 사유 기록 — 사내 HTTPS 여부 미확인
6. 개발·테스트는 SQLite. PostgreSQL 고유 동작(select_for_update, REVOKE, jsonb)은 배포 리허설에서 확인 필요
7. 가상환경은 `.venv`
8. django-auth-ldap은 `requirements-ldap.txt`로 분리(Windows에서 python-ldap 빌드 불가). AD 서버에서만 설치
9. Django 5.2 LTS로 고정
10. 삭제된 과제는 관리자도 상태 전이 불가
11. 재삭제 시 감사 중복 방지, 검색어 NUL·거대 정수 무시
12. 최종 리뷰 Minor 9건을 병합 전에 함께 처리
    - 비밀번호 재설정 URL 제거(계정은 관리자가 발급)
    - 반려 포함/제외 토글 추가
    - Group 관리 감사, 관리자 비밀번호 변경 감사 등
13. 감사 IP는 `TRUSTED_PROXIES` 환경변수 기준. 신뢰 프록시 1단 가정

### 남은 후속 항목(병합을 막지 않음)
- 운영 확인 필요
  - 수동 시나리오 A·B
  - PostgreSQL 배포 리허설과 백업/복구 리허설
  - AD 연동 실테스트(첫 AD 로그인마다 "사용자" 그룹이 다시 부여됨 — 권한 판정에는 영향 없음)
- 데이터·감사 보강
  - AuditLog.actor를 SET_NULL에서 PROTECT로 바꾸는 것 검토
  - 자식 모델의 CASCADE 검토
  - 업로드와 감사 기록을 한 트랜잭션으로 묶기
  - 메모 작성 감사
- 메일
  - 과제명에 개행이 있으면 메일이 누락됨(로그만 남음)
  - 수신자 조회가 try 밖에 있음
  - 이메일 대소문자 중복
  - 리마인더 재실행 시 재발송
- 지표
  - 참여율이 현재 인원 기준이라 100%를 넘을 수 있음
  - 추이 차트는 포함/제외 토글을 반영하지 않음
- 테스트 공백(작업별 리뷰 지적)과 스타일 정리(import 순서, E302 등)

## 화면 디자인 개선 (2026-12-15)
- 목표: 기본 HTML 모양의 화면을 업무 포털답게 정돈한다. 기능·URL·권한 판정은 바꾸지 않는다.
- 참고: getdesign.md의 Notion DESIGN.md(따뜻한 오프화이트 바탕, 진한 잉크색 글자, 강조색은 파랑 하나, 1px 테두리 카드, 12px 둥근 모서리, 알약형 배지)
- 방법: `static/css/portal.css` 한 파일 + 템플릿에 class만 추가. 웹폰트/CDN 없이 시스템 글꼴(맑은 고딕 등) 사용
- 검증: 전체 테스트 통과, 주요 화면(로그인·홈·목록·상세·폼·대시보드·승인 대기·실적 미입력) 브라우저 확인
- 결과: 테스트 173개 통과. 로그인·홈·목록·상세·폼·대시보드·승인 대기 화면 확인(커밋 `033af10`)
- 참고: getdesign.com은 응답이 없어 getdesign.md를 사용

## 후속 1순위 보완 (2026-12-15)
- 목표: 운영 전에 기존 결함 6건과 표시 문제 2건을 고친다. 건마다 재현 테스트를 먼저 작성한다(`projects/tests/test_followups.py`, `dashboard/tests` 추가분)
- 처리 내역
  1. 실적 리마인더 중복 발송 → `EffectReminder`(과제·연도·분기 고유) 발송 기록. 발송에 실패하면 기록하지 않아 다음 실행 때 재시도
  2. 과제명 개행 시 메일 누락 → `send_safely`가 제목의 공백·개행을 한 칸으로 정리
  3. 참여율 100% 초과 → 상한 1.0 (ponytail 주석: 인원은 수기 관리값)
  4. 추이 그래프가 종료·반려 토글 무시 → `quarterly_trend`에 토글 반영
  5. 첨부 업로드와 감사 기록 분리 → 한 트랜잭션으로 묶고, 실패하면 저장한 파일도 삭제
  6. 진행 메모 감사 없음 → `Action.CREATE`로 기록(메모 본문 대신 글자 수만 남김)
  7. 금액·시간에 천 단위 쉼표 → `django.contrib.humanize`(Django 내장, 새 의존성 아님)
  8. 추이 그래프 곡선이 0 아래로 내려감 → 직선 연결(tension 0)
  - 덤: 좁은 창에서 상단 메뉴 글자가 두 줄로 꺾이는 문제 수정
- 검증: 전체 테스트 181개 통과, `makemigrations --check` 변경 없음, 로컬 DB에 `0002_effect_reminder` 적용, 대시보드 화면 확인
- 운영 반영 시: `migrate` 필요(새 테이블 1개)

## 화면 구조 개편 — 사이드바 업무앱형 (2026-12-15)
- 배경: 1차 디자인 개선(색·카드 정리)이 사용자 기대에 못 미침. 사용자가 "사이드바 업무앱형"을 선택
- 목표: 왼쪽 고정 사이드바(아이콘+메뉴), 넓은 본문, 대시보드 상단 KPI 카드 4개(과제 수·운영중·누적 절감 비용·승인 대기). 기능·URL·권한 판정은 바꾸지 않는다
- 아이콘: 로컬 Lucide SVG를 `static/icons.svg` 스프라이트 하나로 묶어 사용(외부 요청 없음)
- 검증: KPI 값 뷰 테스트 추가, 전체 테스트 통과, 주요 화면 브라우저 확인(넓은 창·좁은 창)
- 결과: 왼쪽 고정 사이드바(아이콘 메뉴, 사용자·로그아웃), 페이지 제목+설명 머리말, 대시보드 KPI 카드 4개, 상태 배지에 점 표시, 로그인 화면 배경·로고 정리. 좁은 화면(900px 미만)에서는 사이드바가 상단 가로 막대로 바뀜
- 검증: 전체 테스트 182개 통과(KPI 테스트 1개 추가), 넓은 창(1440)·모바일(375)에서 대시보드·목록·상세·홈·로그인 확인

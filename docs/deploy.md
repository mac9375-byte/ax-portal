# 배포 가이드

## 감사로그 변조 방지 (DB 권한)

앱 코드는 `AuditLog` 수정·삭제를 막지만, DB 수준에서도 앱 계정의 권한을 회수한다.
마이그레이션 후 DB 관리자 계정으로 실행한다.

```sql
REVOKE UPDATE, DELETE ON audit_auditlog FROM <app_user>;
```

`<app_user>`는 Django가 접속하는 DB 계정이다.

## 관리 화면(admin) 접근

admin은 `is_staff=True`인 사용자만 들어갈 수 있다. "관리자" 그룹 사용자는 `is_staff`를 켜고,
사용자·분야·기술 유형·대시보드 설정의 모델 권한을 주거나 superuser로 운영한다.
`is_staff`가 없으면 관리자 그룹이어도 admin에 접근할 수 없다.
superuser가 아닌 "관리자" 그룹 사용자에게는 아래 권한이 필요하다(admin > 그룹 > 관리자 > 권한 선택):
`audit | 감사 로그 | Can view audit log`(`audit.view_auditlog`, 감사로그 조회),
`accounts | 사용자 | Can view/change user`, `accounts | 분야 | Can view/change division`(및 추가 시 add),
`projects | 기술 유형 | Can view/change/add tech type`,
`dashboard | 대시보드 설정 | Can view/change dashboard setting`.
절차: ① superuser로 admin 로그인 → ② 인증 및 권한 > 그룹 > "관리자" → ③ 위 권한을 선택해 저장 → ④ 대상 사용자에서 `is_staff` 체크 + 그룹 "관리자" 지정.
그룹 이름·권한 변경도 감사로그(역할 변경)에 남고, 그룹 삭제는 막혀 있다.
사용자·분야·기술 유형은 삭제하지 않고 `is_active`로 비활성화한다(admin 삭제는 막혀 있다).
변경은 감사로그(역할 변경/기준정보 변경)에 남는다.

## 서버 구성

- Windows: `waitress`(`pip install waitress`, requirements.txt에는 넣지 않았다. 배포 서버에서 별도 설치) +
  IIS(ARR) 또는 nginx 리버스 프록시. 실행: `python -m waitress --listen=127.0.0.1:8000 config.wsgi:application`
- Linux: `gunicorn config.wsgi:application`(역시 별도 설치) + nginx.
- 정적 파일: `python manage.py collectstatic` 후 프록시가 서비스한다(`STATIC_ROOT` 환경변수로 경로 지정, 기본 `staticfiles/`).
- 프록시는 HTTPS를 종료하고 `X-Forwarded-Proto`를 **반드시 설정(클라이언트 값 덮어쓰기)** 한다.
  `SECURE_PROXY_SSL_HEADER`가 이 헤더를 신뢰한다.
- 첨부 20MB 제한을 위해 프록시 본문 한도를 25MB 정도로 둔다: nginx `client_max_body_size 25m;`,
  IIS `maxAllowedContentLength`(바이트, 예: 26214400). 프록시 한도가 20MB보다 작으면 업로드가 413으로 막힌다.
- 업로드 파일(`MEDIA_ROOT`)은 웹 서버가 직접 서비스하지 않는다(앱 다운로드 뷰만 사용).

## 로컬 개발

`DEBUG`의 기본값은 꺼짐이다. 로컬에서는 `DEBUG=1`을 지정한다.
DB 환경변수가 없으면 SQLite를 쓰고 메일은 콘솔로 출력된다.

```
set DEBUG=1
python manage.py migrate
python manage.py runserver
```

## 환경변수 목록

| 변수 | 기본값 | 설명 |
|---|---|---|
| `DJANGO_ENV` | (없음) | `production`이면 기본(개발용) `SECRET_KEY`로는 기동하지 않는다 |
| `SECRET_KEY` | 개발용 값 | 운영 필수. 50자 이상 무작위 |
| `DEBUG` | `0` | `1`이면 디버그. 운영에서는 설정하지 않는다 |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | 쉼표 구분. 운영에서도 로컬 헬스 프로브용으로 `127.0.0.1`,`localhost`를 포함한다 |
| `POSTGRES_DB` `POSTGRES_USER` `POSTGRES_PASSWORD` `POSTGRES_HOST` `POSTGRES_PORT` | - / - / - / localhost / 5432 | `POSTGRES_DB`가 없으면 SQLite(개발 전용) |
| `STATIC_ROOT` | `<프로젝트>/staticfiles` | `collectstatic` 출력 경로(프록시가 서비스) |
| `MEDIA_ROOT` | `<프로젝트>/media` | 첨부파일 저장 경로 |
| `TRUSTED_PROXIES` | (빈 값) | 리버스 프록시 IP, 쉼표 구분. `REMOTE_ADDR`가 여기 있을 때만 `X-Forwarded-For`의 **마지막 홉**을 감사로그 IP로 쓴다. 비우면 항상 `REMOTE_ADDR`. 프록시는 `X-Forwarded-For`를 덮어쓰거나 접속자 IP를 끝에 덧붙여야 한다(클라이언트가 보낸 값을 그대로 전달하면 안 됨) |
| `SITE_URL` | `http://localhost:8000` | 메일 본문 링크의 기준 주소 |
| `EMAIL_HOST` `EMAIL_PORT` `EMAIL_HOST_USER` `EMAIL_HOST_PASSWORD` `EMAIL_USE_TLS` `DEFAULT_FROM_EMAIL` | - / 25 / - / - / 0 / ax-portal@localhost | `EMAIL_HOST` 미설정 시 콘솔 출력 |
| `AUTH_LDAP_SERVER_URI` `AUTH_LDAP_BIND_DN` `AUTH_LDAP_BIND_PASSWORD` `AUTH_LDAP_USER_SEARCH_BASE` `AUTH_LDAP_USER_SEARCH_FILTER` | - | AD 연동 시에만(`requirements-ldap.txt` 설치) |
| `SECURE_HSTS_SECONDS` | `0` | HTTPS 운영 확정 후 단계적으로 올린다(예: 3600 → 31536000) |
| `SECURE_SSL_REDIRECT` | `0` | Django가 HTTP→HTTPS 리디렉션을 할 때만 `1`. 프록시가 하면 `0` |
| `PGHOST` `PGUSER` `PGDATABASE` `PGPASSFILE` `BACKUP_DIR` | - | `scripts/backup.ps1`용(비밀번호는 pgpass 파일) |

`DEBUG=False`에서 자동 적용: `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, `SECURE_CONTENT_TYPE_NOSNIFF`,
`SECURE_PROXY_SSL_HEADER`. 항상 적용: `X_FRAME_OPTIONS="DENY"`, `SESSION_COOKIE_AGE=8시간`.

### `check --deploy` 남는 경고

운영 환경변수로 `python manage.py check --deploy`를 실행하면 아래 경고가 남을 수 있다. 의도된 것이다.

- `security.W004`(HSTS): `SECURE_HSTS_SECONDS=0`이 기본. 잘못 켜면 되돌리기 어려워 HTTPS 확인 후 운영자가 올린다.
- `security.W008`(SSL redirect): 프록시가 리디렉션을 처리하면 `0` 유지. Django가 처리하면 `SECURE_SSL_REDIRECT=1`.
- `security.W005`/`W021`(HSTS 서브도메인·preload): 도메인 정책 결정이 필요해 설정하지 않았다.

자동 테스트는 `--fail-level ERROR`로 오류가 없음을 검증한다.

## 작업 스케줄러 (Windows)

`.bat/.cmd` 대신 실행 파일(`.exe`)을 직접 등록하고, 동작 폴더(시작 위치)를 프로젝트 루트로 지정한다.
환경변수는 반드시 시스템(머신) 수준 환경변수로 설정한다(사용자 수준 변수는 스케줄러 작업에 전달되지 않을 수 있다).

1. 일 1회 백업 (매일 02:00)
   - 프로그램: `powershell.exe`
   - 인수: `-NoProfile -ExecutionPolicy Bypass -File "C:\ax-portal\scripts\backup.ps1"`
   - 시작 위치: `C:\ax-portal`
   - DB 비밀번호는 `%APPDATA%\postgresql\pgpass.conf` 또는 `PGPASSFILE`로 제공한다(스크립트에 넣지 않는다).
   - 실패 시 종료 코드 1 → 작업 스케줄러 "마지막 실행 결과"로 확인.
2. 효과 실적 입력 알림: 1·4·7·10월 1일 09:00 (트리거: 월별, 해당 월만 선택, 1일)
   - 프로그램: `C:\ax-portal\.venv\Scripts\python.exe`
   - 인수: `manage.py send_effect_reminders`
   - 시작 위치: `C:\ax-portal`

## 헬스체크 알림

`GET /healthz`는 로그인 없이 DB에 `SELECT 1`을 보내 200 `ok` 또는 503 `db error`를 반환한다.
외부 모니터(예: Uptime Kuma, Zabbix, 사내 모니터링)에서 1~5분 간격으로 호출하고, 연속 2~3회 실패하면
전산팀 메일/메신저로 알린다. 모니터가 없으면 작업 스케줄러에 `powershell.exe`로
`-Command "if ((Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/healthz).StatusCode -ne 200) { exit 1 }"`를
5분 간격으로 등록하고 실패 시 메일 전송 작업을 연결한다.
`ALLOWED_HOSTS`에 `127.0.0.1`이 있어야 하며, `/healthz`는 `SECURE_SSL_REDIRECT`에서 제외되어 HTTP로 호출해도 301이 되지 않는다.

## 복구 절차

백업 위치: `backup\ax_YYYYMMDD.dump`(DB), `backup\media_YYYYMMDD.zip`(첨부파일).

1. 앱 서버를 중지한다.
2. 빈 DB를 만든다: `createdb -h <host> -U <admin> <dbname>` (기존 DB를 덮어쓸 때의 `dropdb`는 운영 데이터를 지우므로 반드시 사전 확인).
3. DB 복원: `pg_restore -h <host> -U <admin> -d <dbname> --no-owner backup\ax_YYYYMMDD.dump`
4. 첨부 복원: `Expand-Archive -Path backup\media_YYYYMMDD.zip -DestinationPath <MEDIA_ROOT> -Force`
5. 권한 재적용: 위 "감사로그 변조 방지" REVOKE SQL(`--no-owner` 복원 후 앱 계정 권한 확인).
6. `python manage.py migrate`로 마이그레이션 상태를 확인하고 앱을 시작한다.
7. `/healthz` 200, 로그인, 과제 목록 조회를 확인한다.

백업 → 빈 DB 복구 → 로그인·과제 조회 리허설은 2차 오픈 전 운영 서버에서 1회 수행한다.

## 로컬 검증용 샘플 데이터

빈 DB에서 `python manage.py seed_demo`를 실행하면 분야 5개, 사용자 9명(관리자 `it_admin` 포함), 과제 16건(8개 상태 모두), 효과 실적이 들어간다.
비밀번호는 `core/management/commands/seed_demo.py`의 `DEMO_PASSWORD`. `DJANGO_ENV=production`에서는 실행이 거부된다.

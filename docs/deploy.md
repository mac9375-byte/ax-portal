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
사용자·분야·기술 유형은 삭제하지 않고 `is_active`로 비활성화한다(admin 삭제는 막혀 있다).
변경은 감사로그(역할 변경/기준정보 변경)에 남는다.

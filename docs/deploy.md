# 배포 가이드

## 감사로그 변조 방지 (DB 권한)

앱 코드는 `AuditLog` 수정·삭제를 막지만, DB 수준에서도 앱 계정의 권한을 회수한다.
마이그레이션 후 DB 관리자 계정으로 실행한다.

```sql
REVOKE UPDATE, DELETE ON audit_auditlog FROM <app_user>;
```

`<app_user>`는 Django가 접속하는 DB 계정이다.

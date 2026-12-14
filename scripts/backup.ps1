<#
 AX Portal 백업: pg_dump(-Fc) + MEDIA_ROOT zip, 30일 지난 백업 삭제.
 DB 비밀번호는 스크립트/인자에 넣지 않는다. PGPASSFILE(pgpass.conf)로 제공한다.
 환경변수: PGHOST PGUSER PGDATABASE BACKUP_DIR(기본 backup) MEDIA_ROOT(기본 media)
 실패 시 종료 코드 1.
#>
param(
    [string]$PgHost = $(if ($env:PGHOST) { $env:PGHOST } else { "localhost" }),
    [string]$PgUser = $env:PGUSER,
    [string]$PgDatabase = $env:PGDATABASE,
    [string]$BackupDir = $(if ($env:BACKUP_DIR) { $env:BACKUP_DIR } else { "backup" }),
    [string]$MediaRoot = $(if ($env:MEDIA_ROOT) { $env:MEDIA_ROOT } else { "media" }),
    [int]$KeepDays = 30
)

$ErrorActionPreference = "Stop"
try {
    if (-not $PgUser -or -not $PgDatabase) { throw "PGUSER와 PGDATABASE가 필요합니다." }
    $stamp = Get-Date -Format "yyyyMMdd"
    New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null

    $dump = Join-Path $BackupDir "ax_$stamp.dump"
    $tmp = "$dump.tmp"
    & pg_dump -w -Fc -h $PgHost -U $PgUser -f $tmp $PgDatabase
    if ($LASTEXITCODE -ne 0) {
        Remove-Item -Force -ErrorAction SilentlyContinue $tmp
        throw "pg_dump 실패 (exit $LASTEXITCODE)"
    }
    Move-Item -Force -Path $tmp -Destination $dump

    if ((Test-Path $MediaRoot) -and (Get-ChildItem $MediaRoot -Force | Select-Object -First 1)) {
        $zip = Join-Path $BackupDir "media_$stamp.zip"
        Compress-Archive -Path (Join-Path $MediaRoot "*") -DestinationPath $zip -Force
    } else {
        Write-Output "MEDIA_ROOT($MediaRoot)가 없거나 비어 있어 첨부파일 백업을 건너뜁니다."
    }

    $limit = (Get-Date).AddDays(-$KeepDays)
    Get-ChildItem -Path $BackupDir -File |
        Where-Object { $_.Name -match '^(ax_\d{8}\.dump|media_\d{8}\.zip)$' -and $_.LastWriteTime -lt $limit } |
        Remove-Item -Force
    Write-Output "백업 완료: $dump"
    exit 0
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}

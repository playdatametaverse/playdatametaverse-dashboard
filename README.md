# 이벤트 매니저 대시보드

메타버스 관리자용 계정 발급·이벤트 달성 조회·보상 수령 관리 앱. 메타버스 서버와 별도 프로세스로 실행함.

## 기능과 저장 구조

- 게임의 활성 관리자 계정으로 로그인하며 일반 계정의 접근 차단.
- MLO·SKN·AIO 과정·기수별 계정 일괄 생성, 진행 상태 조회 및 중복 요청 방지.
- 참가자 이름·가명 관리, 미션·이스터에그 달성 조회, 보상 수령·취소 이력 관리.
- 현황 CSV, 과정·기수별 배포 CSV·ZIP 제공. 배포용 비밀번호 사본은 암호화 저장.
- 게임 PostgreSQL: 계정·가명·과정·미션·업적 기록. 기존 테이블에 직접 연결하며 API 연동 방식은 아님.
- 매니저 PC SQLite: 실명 명단·보상 수령·변경 이력·배포 비밀번호 암호문. 계정 UUID로 게임 기록과 연결.

현재 이벤트 판정은 `dashboard/catalog.py`의 빼빼로 이벤트 UUID와 단계에 맞춰져 있음. 다른 이벤트 적용 시 계약과 화면 안내를 함께 변경해야 함.

## 설치와 실행

Python 3.11 이상과 접속 가능한 게임 PostgreSQL이 필요함. PowerShell 기준:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

`.env`에서 다음 값을 설정함.

- `DASHBOARD_SECRET_KEY`: 대시보드 전용 무작위 키.
- `POSTGRES_*`: 실제 게임 DB 접속 정보. 테스트 DB와 구분.
- `DASHBOARD_CREDENTIAL_KEY`: 아래 명령으로 한 번 생성한 Fernet 키. 기존 DB 이전 시 기존 키 유지.
- `GAME_ORIGIN`: 메타버스 접속 주소.
- `DASHBOARD_ALLOWED_HOSTS`, `DASHBOARD_TRUSTED_ORIGINS`: 실제 대시보드 주소. 다른 PC에서 접근하면 해당 호스트·포트를 추가.

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
.\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
New-Item -ItemType Directory -Force private
.\.venv\Scripts\python.exe manage.py migrate --database default --noinput
.\start.ps1
```

접속: <http://127.0.0.1:14045/>. 게임 DB에 등록된 활성 `is_staff` 관리자 계정 사용. 이 저장소의 마이그레이션으로 게임 테이블을 생성하지 않음.

다른 Python 환경을 사용하면 `-PythonPath` 또는 `DASHBOARD_PYTHON`으로 지정할 수 있음. 포트·바인딩도 선택 가능.

```powershell
.\start.ps1 -PythonPath 'C:\PythonEnv\Scripts\python.exe' -Port 14045 -BindAddress 127.0.0.1
```

현재 실행기는 내부망용 Django 개발 서버·단일 프로세스 기준. 여러 워커로 확장하려면 계정 생성 작업을 공유 작업 큐로 옮겨야 함. 작업 중 재시작 시 자동 재실행 대신 저장된 배치로 결과를 복구하거나 중단 상태를 표시함.

## 테스트

아래 설정은 `default`와 `game`을 별도의 메모리 SQLite로 바꾸므로 실제 게임 DB에 쓰지 않음. 실제 PostgreSQL 연동 검증은 별도 테스트 DB에서 수행해야 함.

```powershell
.\.venv\Scripts\python.exe manage.py test dashboard --settings dashboard.test_settings
```

## 데이터 보관과 코드 관리

- `.env`, `private/`, DB·백업·CSV·ZIP은 Git 업로드 제외. 실제 명단과 계정 배포 파일은 `private/` 아래 보관.
- PC 이전 시 대시보드를 중지하고 `private/manager.sqlite3`와 `.env`를 별도로 안전하게 이전. 암호화 키를 잃으면 배포용 비밀번호를 복호화할 수 없음.
- 게임 쪽 추가 기수 아바타 처리·발급 계정 가명 검증은 메타버스 저장소에서 별도로 반영해야 함.
- `main`: 검토 완료 버전, `dev`: 개발 통합, `feat/이슈번호`: 작업 브랜치. 작업 PR의 대상은 `dev`.
- [상세 사용·저장 구조·이전 설명서](매니저-대시보드-설명서.md)

# 이벤트 매니저 대시보드

매니저 PC에서 실행하는 이벤트 달성 조회 앱. 기본 API 모드는 관리자 로그인·참가자 계정 생성·배포·달성 조회를 지원한다. 수령 처리·게임 닉네임 변경은 비활성화한다.

## 기능과 저장 구조

- 게임의 활성 관리자 계정으로 로그인하며 일반 계정의 접근 차단.
- MLO·SKN·AIO 과정·기수별 진행 상태 조회 및 중복 요청 방지.
- PC의 참가자 이름과 게임의 가명·미션·이스터에그 현황을 UUID로 결합. 기존 수령 이력 표시.
- 현황 CSV, 계정 생성 및 배포 CSV/ZIP, 로컬 이름 수정 제공. 게임 가명·수령 변경·기존 비밀번호 CSV 가져오기는 API 모드에서 차단.
- 게임 정보: EC2 HTTPS API를 통해 조회. PC는 PostgreSQL에 직접 연결하지 않음.
- 매니저 PC SQLite: 실명 명단·보상 수령·변경 이력·배포 비밀번호 암호문. 계정 UUID로 게임 기록과 연결.

현재 이벤트 판정은 `dashboard/catalog.py`의 빼빼로 이벤트 UUID와 단계에 맞춰져 있음. 다른 이벤트 적용 시 계약과 화면 안내를 함께 변경해야 함.

## 조회와 새로고침

- 화면 진입, 새로고침, 기수·검색·상태·페이지 변경, 상세 보기에서 필요한 정보를 조회함. 닫힌 상세 창은 갱신하지 않음.
- `5초 자동 갱신`은 기본 꺼짐. 켜면 조회 완료 후 5초 뒤 다음 조회를 시도함. 숨긴 탭, 수령 저장 중, 목록의 이름 편집 중에는 자동 조회를 건너뜀.
- 브라우저에서 같은 조회 URL의 진행 중 요청과 완료 응답을 재사용함. 완료 후 5초 동안 연속 클릭해도 같은 요청을 추가 전송하지 않음. 실패도 5초간 재시도를 억제함. 서로 다른 조회 조건은 필요한 별도 요청을 보낼 수 있음.
- 대시보드 서버는 참가자 UUID별 게임 정보만 메모리에 5초 보관함. 목록·상세·검색·CSV가 같은 참가자를 읽으면 결과를 공유하며, 진행 중인 게임 조회는 잠금으로 중복 실행을 막음. 실명·수령 이력은 이 게임 정보 캐시에 넣지 않음.
- 브라우저 응답 재사용과 서버 게임 정보 재사용은 별개이므로 화면은 실시간이 아니며, 조회 시점에 따라 게임 변경 반영까지 두 재사용 구간이 겹칠 수 있음. 수령 처리의 자격 검사는 현재 DB를 다시 읽으며, 게임 닉네임 저장 후에는 서버 캐시를 비움. 저장 완료 후 브라우저 캐시도 비워 변경 결과를 반영함.
- 이 제한은 현황 조회 대상임. 로그인 권한 검사와 기존 계정 발급·배포·저장 기능의 조회는 별개임. 현재 단일 서버 프로세스 내에서 여러 탭의 게임 정보 캐시가 공유되며, 여러 워커·PC 사이에서는 공유되지 않음.
- 현재 기본 데이터 경로는 **대시보드 → HTTPS API → 배스천 → 홈서버 DB**임. API 로그인과 기수 범위 검증을 사용하며 게임 정보 캐시는 토큰·기수 권한별로 분리함.

조회 변경 파일은 [라우팅 목록](docs/manager-routing/README-ROUNTING.md)에서 확인할 수 있음.

## 설치와 실행

Python 3.11 이상과 HTTPS API에 접속 가능한 네트워크가 필요함. PowerShell 기준:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

`.env`에서 다음 값을 설정함.

- `DASHBOARD_SECRET_KEY`: 대시보드 전용 무작위 키.
- `DASHBOARD_CONNECTION_MODE=api`, `MANAGER_API_URL=https://manager-api.bootcampmetaverse.site`: 기본 연결 설정. API 모드에서 POSTGRES_*는 사용하지 않음.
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

현재 실행기는 매니저 PC의 loopback Django 서버·단일 프로세스 기준. 여러 워커로 확장하려면 계정 생성 작업을 공유 작업 큐로 옮겨야 함. 작업 중 재시작 시 자동 재실행 대신 저장된 배치로 결과를 복구하거나 중단 상태를 표시함.

## 테스트

아래 설정은 `default`와 `game`을 별도의 메모리 SQLite로 바꾸므로 실제 게임 DB에 쓰지 않음. 실제 PostgreSQL 연동 검증은 별도 테스트 DB에서 수행해야 함.

```powershell
.\.venv\Scripts\python.exe manage.py test dashboard --settings dashboard.test_settings
node --test dashboard/js_tests/read-gate.test.cjs dashboard/js_tests/event-rewards.test.cjs
```

## 데이터 보관과 코드 관리

- `.env`, `private/`, DB·백업·CSV·ZIP은 Git 업로드 제외. 실제 명단과 계정 배포 파일은 `private/` 아래 보관.
- PC 이전 시 대시보드를 중지하고 `private/manager.sqlite3`와 `.env`를 별도로 안전하게 이전. 암호화 키를 잃으면 배포용 비밀번호를 복호화할 수 없음.
- 게임 쪽 추가 기수 아바타 처리·발급 계정 가명 검증은 메타버스 저장소에서 별도로 반영해야 함.
- `main`: 검토 완료 버전, `dev`: 개발 통합, `feat/이슈번호`: 작업 브랜치. 작업 PR의 대상은 `dev`.
- [상세 사용·저장 구조·이전 설명서](매니저-대시보드-설명서.md)

## 매니저 PC로 이전

[이전 및 업데이트 안내](docs/MANAGER-HANDOFF.md)를 따른다. 코드는 그대로 사용하고 운영 측의 허용 공인 IP를 Terraform과 Nginx에 함께 반영한다. 기존 데이터 이전 시 .env 키와 private/manager.sqlite3를 유지한다. .venv는 새 PC에서 다시 설치한다. 빈 로컬 DB에는 참가자 명단이 없으므로 목록이 0명으로 표시되는 것이 정상이다. 계정이 있다고 참가자 전체를 자동으로 가져오지 않는다.

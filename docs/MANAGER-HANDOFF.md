# 매니저 PC 이전·업데이트

기본 경로는 브라우저 → PC의 127.0.0.1:14045 → HTTPS manager-api.bootcampmetaverse.site → EC2 → 배스천 → 홈서버다. PC에 WireGuard/Tailscale을 설치하지 않는다. 모든 기능을 인터넷에 공개하는 구성이 아니라, 지정한 공인 IP와 게임 관리자 로그인으로 조회한다.

## 기존 설치 업데이트

배포 ZIP에는 소스·정적 파일·문서·.env.example만 있다. .env, private/, 명단·DB·비밀번호·가상환경은 포함하지 않는다. 기존 .env와 private/manager.sqlite3를 별도로 보관하고 대시보드를 종료한 뒤 소스만 덮어쓴다. ZIP 안에 위 비공개 파일이 없는지 확인한다.

```powershell
Expand-Archive -LiteralPath "$env:USERPROFILE\Downloads\manager-dashboard-update.zip" -DestinationPath 'C:\playdatametaverse-dashboard' -Force
cd C:\playdatametaverse-dashboard
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

기존 .env의 시크릿키·암호화 키는 그대로 유지한다. 아래 두 설정만 확인한다. 없으면 추가하며 같은 키를 중복해서 적지 않는다.

```dotenv
DASHBOARD_CONNECTION_MODE=api
MANAGER_API_URL=https://manager-api.bootcampmetaverse.site
```

API 모드에서는 POSTGRES_* 설정을 읽어 게임 DB에 직접 연결하지 않는다. 로컬 SQLite만 준비하고 실행한다.

```powershell
New-Item -ItemType Directory -Force private
.\.venv\Scripts\python.exe manage.py migrate --database default --noinput
.\start.ps1 -BindAddress 127.0.0.1 -Port 14045
```

브라우저에서 http://127.0.0.1:14045/를 열고 게임 관리자 계정으로 로그인한다. 로그인 비밀번호는 .env의 시크릿키와 별개다. 실행기는 설정 오류·프로세스 종료·수신 실패 시 성공 메시지를 내지 않는다. 오류 로그는 private/server.err.log다.

Windows 가상환경 Python이 자식 프로세스에서 서버를 실행하는 경우도 수신 확인에 포함한다. `private/server.pid`에는 실제 수신 프로세스 번호를 저장하며 마지막 실행의 번호이므로 서로 다른 포트로 연속 실행한 서버와 혼동하지 않는다. 15045를 선택하면 접속 주소와 DASHBOARD_TRUSTED_ORIGINS도 해당 포트로 맞춘다.

## 매니저 PC로 그대로 이전

1. 이전 PC의 대시보드를 종료하고 private/manager.sqlite3와 .env를 함께 안전하게 옮긴다. 기존 암호화 데이터를 쓴다면 DASHBOARD_CREDENTIAL_KEY를 새로 생성하지 않는다. 복사한 .env를 공개 저장소나 공용 채팅에 올리지 않는다.
2. 소스는 같은 버전을 복사한다. .venv는 복사하지 않고 새 PC에서 Python 가상환경과 requirements.txt를 설치한다.
3. 운영 측에서 Terraform의 https_client_cidrs를 매니저 네트워크 공인 IPv4/32로 변경하고 Apply한다. 이어 현재 HTTPS Vault로 Ansible Apply하여 Nginx 허용 IP도 같이 바꾼다. 자세한 경로는 manager-infra/docs/ansible/HTTPS-LOGIN.md다.
4. 같은 도메인·같은 게임 로그인 계정·같은 로컬 DB로 실행한다. 초기 이전 뒤 기존 로컬 로그인 세션은 로그아웃하고 새로 로그인한다.

계정의 조회 기수 권한을 바꿀 때는 API의 MANAGER_API_SCOPES도 별도 수정한다. 새 기수는 자동 허용하지 않는다. EC2 EIP를 유지하는 한 클라이언트 도메인 설정을 바꾸지 않는다. EIP를 반납하고 교체하면 manager-api A 레코드만 새 주소로 변경한다.

## 조회 범위

화면은 이 PC의 기존 참가자 명단에 있는 UUID를 조회한다. 빈 SQLite로 시작하면 로그인은 가능하지만 참가자 목록은 0명이다. 게임 전체 회원·실명 명단을 자동 수집하지 않는다. 기존 명단 DB가 있다면 그 DB와 기존 키를 함께 이전해야 한다.

현재 API 모드는 로그인·기수/달성 조회·현황 CSV와 참가자 계정 생성·로컬 이름 수정·배포 CSV/ZIP을 연결한다. [계정 생성 업데이트](ACCOUNT-CREATION.md)를 따른다. 게임 가명·수령 변경·기존 비밀번호 CSV 가져오기는 차단한다. 기존 데이터베이스 직접 연결 모드는 별도 기존 환경 유지용이며, 매니저 PC 인수 설정은 api를 사용한다.

## 검증 범위

가짜 HTTPS 응답·메모리 SQLite로 게임 DB 직접 쿼리 0회, 실명 미전송, 계정 생성·부분 실패 복구·배포 CSV·미지원 쓰기 차단을 검사한다. JavaScript는 기존 조회 8개와 생성 이어하기 1개를 검사한다. 실제 EC2 적용과 사용자 집 PC 실행 결과는 별도로 구분한다.

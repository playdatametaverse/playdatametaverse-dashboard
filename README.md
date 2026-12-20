# Playdata Metaverse Dashboard

매니저가 과정·기수별로 메타버스 계정을 발급하고, 참가자에게 전달할 로그인 정보를 내려받고, 이벤트 달성 여부를 확인하는 Django 앱입니다.

**[구현 코드 보기](https://github.com/playdatametaverse/playdatametaverse-dashboard/tree/dev) · [설치와 실행](https://github.com/playdatametaverse/playdatametaverse-dashboard/blob/dev/README.md#설치와-실행) · [계정 발급 가이드](https://github.com/playdatametaverse/playdatametaverse-dashboard/blob/dev/docs/ACCOUNT-CREATION.md)**

## 매니저가 사용하는 순서

1. **명단 등록** — 게임 관리자 계정으로 로그인한 뒤 ‘기수별 계정 생성’에서 허용된 기수를 선택하고 인원과 이름을 입력합니다.
2. **계정 발급** — 생성 진행률을 확인합니다. 도중에 연결이 끊기면 ‘중단한 생성 이어하기’로 기존 작업을 재개합니다.
3. **배포** — ‘배포용 계정 목록’에서 기수별 CSV를 내려받습니다. 이름과 ID를 대조하고 각 참가자에게 본인의 ID와 비밀번호만 전달합니다.
4. **달성 확인** — 이름으로 검색해 게임 가명과 메인 미션·이스터에그 기록을 확인합니다. 기본 API 모드에서는 기존 보상 수령 이력을 볼 수 있고, 수령 처리와 게임 닉네임 변경은 비활성화됩니다.

## 이름과 게임 기록은 어떻게 연결할까요?

게임에서는 가명을 쓰고 매니저는 실명으로 참가자를 찾습니다. 두 기록을 연결하는 값은 **계정 UUID**입니다. 동명이인이 있어도 각 계정의 기록을 구분할 수 있습니다.

| 저장 위치 | 관리하는 정보 |
| --- | --- |
| 매니저 PC의 SQLite | 실명과 계정 UUID의 연결 정보, 암호화한 배포용 비밀번호와 발급 요청, 수령 이력 |
| 메타버스 서버 | 게임 계정, 가명, 기수, 미션 진행과 이스터에그 달성 기록 |

기본 설정에서 대시보드는 HTTPS API로 게임 서버와 통신합니다. 아래는 [계정 발급 코드](https://github.com/playdatametaverse/playdatametaverse-dashboard/blob/dev/dashboard/api_accounts.py)의 일부입니다. 발급 요청에는 참가자의 실명이 들어가지 않습니다.

```python
request_id = UUID(state['request_ids'][index])
user_id = request_id
# 로컬에 발급 결과가 없는 계정만 요청
reply = api_client.call('accounts/', data={
    'request_id': str(request_id), 'cohort': data['cohort'], 'password': password
})
```

발급 전에 참가자별 요청 번호와 비밀번호를 암호화해 저장합니다. 통신이 끊겨도 같은 값으로 재시도할 수 있습니다. PC를 옮길 때는 앱을 종료하고 `private/manager.sqlite3`와 기존 `.env`의 암호화 키를 함께 보존하세요. 명단과 배포 파일은 저장소에 올리지 않습니다.

## 개발 시작하기

현재 실행 코드는 `dev`에 있습니다. Python 3.11 이상과 매니저 API 접속 권한이 필요합니다.

```powershell
git clone --branch dev https://github.com/playdatametaverse/playdatametaverse-dashboard.git
cd playdatametaverse-dashboard
```

[설치 안내](https://github.com/playdatametaverse/playdatametaverse-dashboard/blob/dev/README.md#설치와-실행)에 따라 환경 설정과 로컬 DB 초기화를 마친 뒤 `.\start.ps1`을 실행하고 [대시보드](http://127.0.0.1:14045/)를 엽니다.

| 기능 | 구현 파일 |
| --- | --- |
| 발급 진행률과 중단 복구 | [account_jobs.py](https://github.com/playdatametaverse/playdatametaverse-dashboard/blob/dev/dashboard/account_jobs.py) · [api_accounts.py](https://github.com/playdatametaverse/playdatametaverse-dashboard/blob/dev/dashboard/api_accounts.py) |
| 배포 파일과 로컬 저장 | [distribution.py](https://github.com/playdatametaverse/playdatametaverse-dashboard/blob/dev/dashboard/distribution.py) · [models.py](https://github.com/playdatametaverse/playdatametaverse-dashboard/blob/dev/manager_store/models.py) |
| 게임 기록 조회와 이벤트 판정 | [services.py](https://github.com/playdatametaverse/playdatametaverse-dashboard/blob/dev/dashboard/services.py) · [catalog.py](https://github.com/playdatametaverse/playdatametaverse-dashboard/blob/dev/dashboard/catalog.py) |

작업 브랜치는 `feat/이슈번호`로 만들고 `dev`에 PR을 보냅니다. 검토가 끝난 버전은 `main`에 반영합니다.

## 꾸왕이의 감사 편지 🍫

2026년 11월 11일부터 12일 오후 2시까지 **66명**이 캠퍼스에서 공개 채팅 **883건**을 주고받았어요. 11일 메인 미션에 도전한 63명 중 **49명**이 사건을 해결했고, 곳곳에 숨겨 둔 이스터에그 **11개**도 모두 발견됐어요!

아래는 행사 종료 후 별도로 만든 이벤트 결과 대시보드의 첫 화면입니다.

![꾸왕이의 감사 편지와 행사 집계 카드. 11일 메인 미션 달성률 77.8%, 이스터에그 11개 발견](docs/results-1111.jpg)

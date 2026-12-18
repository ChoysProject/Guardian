# GoodMorningCheck

로컬에 Python만 있으면 기동하는 웹 서비스입니다. 서버 로그 이상징후와 리소스·성능을 모으고, 지정 시각에 보고서를 만듭니다.

왜 만들었는지, 화면 흐름, 서버 등록, 플러그인, AI 총평이 붙는 시점은 [SYSTEM.md](SYSTEM.md) 를 봅니다.

폐쇄망 반입을 전제로 합니다. Docker, PostgreSQL, Redis, 외부망은 기본 동작에 필요 없습니다.

## 기동

브라우저: http://127.0.0.1:8080

`seed_demo` 는 기본 `false` 입니다. 켜면 데모 서버와 샘플 로그가 다시 들어갑니다.

**폐쇄망(내부)** 은 아래 [폐쇄망 반입](#폐쇄망-반입) 만 보면 됩니다. pip, venv 없습니다.

**인터넷이 되는 개발 PC** (이 저장소를 고칠 때):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy config.example.yaml config.yaml
python -m app
```

Linux/macOS는 `scripts/run.sh`, Windows는 `scripts/run.ps1` 로도 됩니다. `lib/` 가 있으면 스크립트는 venv 없이 그걸 씁니다.

## 무엇을 하나

| 구분 | 하는 일 |
| --- | --- |
| 감시 현황 | 등록한 로그·리소스 서버를 한눈에 보고, 켜 두면 AI 전체 총평을 한 번 붙임 |
| 로그 | 대상 서버에서 증분 수집 → 규칙 플러그인으로 징후(Finding) → 일일·서버별 보고서 |
| 리소스 및 성능 | 대상 서버에서 셸 스크립트로 일자별 JSON → GoodMorningCheck에 넣기 → 서버별 추이 보고서 |
| 서비스 생존 감시 | 등록한 주소를 주기로 찍어 UP/DOWN 을 보고, 상태가 바뀔 때만 폰·웹훅으로 알림 |
| 서비스 목록 | 서버에 떠 있는 pm2 프로세스를 읽어 상태·재시작 횟수·메모리를 표로 (읽기 전용) |

탐지의 정답은 규칙/플러그인입니다. AI는 추린 결과만 해석하며, 원본 로그 전체를 넣지 않습니다. AI가 꺼져 있거나 실패해도 규칙 보고서는 그대로 나옵니다.

## 리소스 및 성능

1. **플러그인 → 리소스 및 성능 쉘 스크립트**에서 모듈을 고르고 스크립트를 받습니다.
2. 리눅스 서버(또는 WSL)에서 실행하면 `DailyData/YYYY-MM-DD.json` 이 생깁니다.
3. **서버 → 리소스 및 성능 수집 대상 서버**에 서버를 등록합니다. 검색창 오른쪽 **전체 수집하기** 또는 행의 **수집**으로 가져오거나, JSON을 직접 넣습니다.
4. **보고서 → 리소스 및 성능 보고서**에서 설명 오른쪽 **전체 보고서 생성**을 누르거나, 서버 박스를 눌러 목록을 고르면 상세가 열립니다.

박스에는 CPU · 메모리 · 디스크(필요하면 인스턴스)만 보입니다. 메모리는 캐시를 뺀 실사용(available 기준)과 스왑을 같이 표시합니다. WSL에서 돌리면 윈도 작업 관리자가 아니라 **그 리눅스 환경** 숫자가 맞습니다.

`df -i` 가 `-` 를 내는 마운트(Windows 드라이브 등)는 JSON을 깨지 않게 빈 값으로 읽습니다.

## 서비스 목록

**서비스 목록** 화면은 SSH 로 연결하는 서버마다 `pm2 jlist` 를 읽어 떠 있는 프로세스를 보여줍니다.
이름, 상태, 재시작 횟수, 기동 시각, 메모리, CPU 까지입니다.

- **읽기만 합니다.** 재시작·중지 버튼은 없습니다. 서버에서 `pm2 restart 이름` 으로 직접 하셔야 합니다.
- **저장하지 않습니다.** 화면을 열 때마다 물어보므로 늘 지금 상태입니다. 이력이 필요하면 생존 감시를 쓰세요.
- `pm2 jlist` 는 `pm2_env.env` 에 프로세스 환경변수를 통째로 담습니다(.env 값 포함).
  그래서 서버 쪽에서 쓸 6개 필드만 추려 보냅니다 — 환경변수는 Guardian 으로 넘어오지 않습니다.
- pm2 가 없는 서버는 빈 칸으로 둡니다. 연결이 안 되면 그 서버 칸에만 사유가 뜹니다.

## 서비스 생존 감시

**서비스 생존 감시** 화면에서 주소를 등록하면 `health.interval_seconds` 마다 찍습니다.

- HTTP 200 이면 정상입니다. **기대 JSON** 을 넣으면 응답 본문의 그 값까지 맞아야 정상입니다. 예: `{"mongo": true}`
- `health.fail_threshold` 번 **연속** 실패해야 장애로 봅니다. 재부팅이나 순간 끊김에 알림이 가지 않게 하려는 값입니다.
- 알림은 **상태가 바뀔 때만 한 번** 갑니다. 장애가 이어지는 동안 다시 보내지 않습니다. 처음 등록하고 정상으로 확인된 것은 사건이 아니라 알리지 않습니다.
- 계획된 작업 중에는 그 줄의 **끄기** 로 잠시 멈춥니다. 다시 켜면 실패 횟수는 0부터 셉니다.

알림 채널은 `config.yaml` 의 `notify` 에서 켭니다. 토큰이나 웹훅 주소 같은 개인 값은 코드가 아니라 이 파일에만 둡니다.

| 채널 | 설정 | 비고 |
| --- | --- | --- |
| Expo 푸시 | `notify.expo.tokens` 에 `ExponentPushToken[...]` | 이미 쓰는 Expo 앱으로 받습니다. 새 앱 설치가 필요 없습니다 |
| 웹훅 | `notify.webhook.url` | `{"title", "body"}` 를 POST 합니다 |

채널을 켜지 않아도 감시는 돕니다. 상태 변화는 화면의 **최근 장애·복구 기록** 에 남습니다.

Guardian 자신이 멈추면 Guardian 은 알리지 못합니다. 같은 장비가 통째로 꺼지는 경우도 그렇습니다. 그때까지 잡으려면 다른 장비에서 이 서비스의 `/health` 를 찍어야 합니다 (`/health` 는 로그인 없이 열립니다).

## 징후 조치 가이드

플러그인 manifest 의 룰에 `solution:` 을 적으면 **징후 상세**에 그 문구가 그대로 나옵니다.

```yaml
rules:
  - pattern: "No space left on device"
    severity: error
    signature: disk.full
    solution: df -h 로 가득 찬 마운트를 찾고, 오래된 로그·임시 파일부터 지웁니다.
```

DB에 저장하지 않고 manifest 를 그때 읽습니다. 문구를 고치면 다시 수집하지 않아도 바로 반영됩니다.

## 데이터가 쌓이는 곳

| 위치 | 내용 |
| --- | --- |
| `data/goodmorningcheck.db` | SQLite. 서버 등록, 징후, 보고서 목록 등 시스템 데이터 |
| `data/resources/{서버}/{날짜}.json` | 리소스 일자별 원자료 |
| `data/reports/` | 보고서 HTML · Markdown 본문 |
| `data/overview_review.json` | 감시 현황 AI 전체 총평 |

생존 감시 대상과 장애 기록도 같은 SQLite 에 들어갑니다 (`monitors`, `monitor_events`).

SQLite는 별도 DB 서버가 없습니다. GoodMorningCheck를 꺼도 파일은 남고, 다시 켜면 그대로 읽습니다.

## 설정

`config.example.yaml` 을 `config.yaml` 로 복사합니다. 경로를 바꾸려면 환경변수 `GUARDIAN_CONFIG` 를 씁니다.

로컬 기본값:

- `app.host: 127.0.0.1`
- `database.url: sqlite:///data/goodmorningcheck.db`
- `auth.enabled: false`
- `openai.enabled` / `dify.enabled` 로 AI 경로 선택

사내·폐쇄망:

1. `app.host: 0.0.0.0`
2. `auth.enabled: true` 와 비밀번호 변경
3. `openai.enabled: false`
4. 망 안에 Dify가 있으면 `dify.enabled: true` 와 `base_url`, `api_key`, `workflow_id`
5. 필요하면 `database.url` 을 PostgreSQL 로 변경

Linux 상주: `scripts/guardian.service`  
Windows 시작 시 기동: `scripts/install-windows-service.ps1`

## 폐쇄망 반입

안쪽은 pip 를 못 씁니다. **바깥에서 패키지를 `lib/` 로 풀어 zip 에 넣고**, 안에서는 Python 만으로 기동합니다. 손대는 설정은 **Dify IP(`dify.base_url`)** 입니다.

안쪽 파이썬은 Windows 64bit **3.13** 기준입니다. 버전 확인은 `python -V` 가 아니라 `py -V` 입니다.

**1. 바깥에서 묶기** (인터넷이 되는 PC)

```powershell
.\scripts\pack-import.ps1
```

`dist/goodmorningcheck-import-날짜.zip` 에 코드와 **이미 풀린 `lib/`** 가 들어갑니다. `data/`, `.venv`, `config.yaml` 은 넣지 않습니다.

이 개발 PC가 3.10 이어도, pip 가 3.13 Windows 휠만 받아 `lib/` 에 풉니다. 실패하면 안쪽과 같은 3.13 Windows 에서 스크립트를 다시 돌리면 됩니다.

**2. 내부에서 풀고 기동** (pip · venv 없음)

zip 을 풀고:

```powershell
copy config.example.yaml config.yaml
```

`config.yaml` 에서 `dify.base_url` 의 호스트만 내부 Dify IP로 바꿉니다. 예: `http://10.0.0.12/v1`

그다음:

```powershell
py -m app
```

또는 `.\scripts\run.ps1` (`lib/` 가 있으면 pip 를 돌리지 않습니다).

`python` 명령은 Windows 스토어 스텁인 경우가 있어 `Python` 만 찍히고 끝납니다. 반드시 `py` 를 쓰세요.

## 플러그인

- Stage 1: 로그 레벨 등 공통
- Stage 2: 서버별 로그 규칙
- Stage 3: 로그 보고서
- Stage 4: 리소스 수집 셸 스크립트 (`plugins/stage4/resource_basic` 이 기본본)

새 리소스 스크립트는 화면에서 모듈을 고르면 만들어집니다.

## 테스트

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

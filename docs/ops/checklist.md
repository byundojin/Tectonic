# 운영 체크리스트

**목적**: 시스템을 처음 세팅하고 일상 운영할 때 필요한 러너블 절차. 구현 설계서를 다 읽지 않아도 이 문서만 보고 돌릴 수 있게.
**독자**: 구현자·회장(운영자).
**관련**: TD-001·002·003, 구현 설계서 §1~§7.

---

## 1. 선결 조건 점검

시스템 기동 전, 머신에 다음이 준비되어 있어야 한다.

### 1.1 OS·런타임

```bash
# Linux 커널 확인 (5.15+ 권장)
uname -r

# Python 3.11+ 확인
python3 --version
# 3.11 미만이면 업그레이드:
#   Ubuntu: sudo apt install python3.11
#   WSL2: 같은 경로

# git 2.40+ 확인
git --version
```

### 1.2 외부 도구

```bash
# Claude Code CLI
claude --version
# 없으면 공식 배포 경로로 설치 후 `claude login`

# GitHub CLI
gh --version
# 없으면 https://cli.github.com/ 참조
```

### 1.3 Claude 구독 인증

```bash
# 이미 로그인되어 있는지 확인
claude /status   # 또는 claude --version 으로 interactive 진입

# 안 되어 있으면
claude login
# 브라우저 열림 → Claude Max 5x 계정으로 로그인
```

확인 사항: 로그인 후 생성되는 credential 파일이 `~/.claude/` 하위에 있는지. 이 경로는 3 Organt가 공유 (단일 구독).

### 1.4 회장 사전 제공 항목 확인

```
[ ] Claude Max 5x 구독 활성
[ ] Discord 서버 1개 (Community 활성화)
[ ] Discord 봇 앱 3개 (편집장·리서처-라이터·인터랙티브 엔지니어) + 토큰 3개
[ ] GitHub 조직/개인 계정 + tectonic-editorial 저장소 미생성 상태 (이 문서에서 생성)
[ ] Organt별 GitHub PAT 3개 (scope: repo) — tectonic-editorial 권한만
[ ] 도메인·정적 사이트 배포 파이프라인 (GitHub Pages 또는 Vercel)
```

위 항목 중 미완 항목은 최초 세팅(§2) 중 해당 단계에서 준비.

---

## 2. 최초 세팅 순서

### 2.1 팀 저장소 `tectonic-editorial` 생성 (회장)

```bash
# 로컬 초기 구조 만들기
mkdir tectonic-editorial
cd tectonic-editorial
git init
mkdir manual decisions articles team-context spec
touch team-context/.gitkeep

# 기존 docs/menual/ docs/spec/ 내용 이관
# (tectonic-infra 현재 docs 에서 복사)
cp /path/to/tectonic-infra/docs/menual/*.md manual/
cp /path/to/tectonic-infra/docs/spec/*.md spec/

# README 작성 (Organt용 진입점)
cat > README.md <<'EOF'
# tectonic-editorial

편집실 공유 상태. 매뉴얼·결정·아티클·팀 컨텍스트·시스템 설계서.

- manual/ — 편집실 운영 매뉴얼 (매뉴얼 00~05)
- decisions/ — ADR
- articles/ — 아티클 작업 공간 (A-XXX/)
- team-context/ — 편집실 스냅샷
- spec/ — 시스템 설계서 (v0.1)
EOF

# .gitignore
cat > .gitignore <<'EOF'
# OS
.DS_Store
# IDE
.vscode/
.idea/
EOF

git add .
git commit -m "Initial: manual, spec, empty workspaces"

# GitHub에 push
gh repo create tectonic-editorial --private --source=. --remote=origin --push
```

### 2.2 Organt PAT 3개 발급 (회장)

GitHub Settings → Developer settings → Personal access tokens → Fine-grained tokens:

각 Organt별로 1개씩 발급:
- **이름**: `tectonic-editor-organt` / `tectonic-researcher-organt` / `tectonic-engineer-organt`
- **Repository access**: `tectonic-editorial` 하나만 선택
- **Repository permissions**: Contents=Read/Write, Metadata=Read, Pull requests=Read/Write
- **만료**: 90일 (회장 관리 편의)

3개 토큰을 안전한 곳에 보관 (비밀번호 매니저 권장).

### 2.3 Discord 서버 구조 (회장)

**2.3.1 서버·카테고리·채널**

매뉴얼 03 §1 채널 지도 대로:

```
서버 "Tectonic"
├─ 카테고리 "편집실"
│   ├─ #announce               (편집장만 쓰기, 전원 읽기)
│   ├─ #general
│   └─ #decisions-log
├─ 카테고리 "작업"
│   ├─ #pitches                (포럼 채널)
│   ├─ #articles               (포럼 채널)
│   └─ #handoffs
├─ 카테고리 "공유"
│   ├─ #refs
│   └─ #inspiration
├─ 카테고리 "긴급"
│   └─ #urgent
└─ 카테고리 "회장실"  (비공개)
    └─ #chairman-editor        (회장·편집장봇만 접근)
```

`#pitches`·`#articles`는 채널 생성 후 우클릭 → "Edit Channel" → Forum으로 변경.

**2.3.2 봇 초대 URL 생성 (Discord Developer Portal에서)**

편집장 봇:
```
https://discord.com/api/oauth2/authorize?client_id={EDITOR_BOT_ID}&permissions=8&scope=bot
```
(`permissions=8` = Administrator)

리서처-라이터 봇 / 인터랙티브 엔지니어 봇:
```
https://discord.com/api/oauth2/authorize?client_id={BOT_ID}&permissions=377957279296&scope=bot
```
(설계서 §6.2.2 권한 비트 합)

각 URL을 브라우저에서 열고 Tectonic 서버 선택 → 승인.

**2.3.3 Message Content Intent 활성화 (봇마다)**

Discord Developer Portal → 각 봇 → Bot 탭 → "Privileged Gateway Intents" → "MESSAGE CONTENT INTENT" ON.

**2.3.4 회장-편집장 전용 채널 권한**

`#chairman-editor` 채널 권한 편집:
- `@everyone`: View Channel OFF
- 편집장 봇: View Channel ON
- 회장 계정: View Channel ON

### 2.4 인프라 저장소 세팅 (구현자)

```bash
# 현재 Tectonic/ 디렉토리를 tectonic-infra의 초기 상태로 간주
cd /home/ssafy/workspace/Tectonic/

# git 초기화
git init
git add docs/
git commit -m "docs: initial TD, design, checklist"

# GitHub에 infra 저장소 생성
gh repo create tectonic-infra --private --source=. --remote=origin --push
```

### 2.5 봇-런너 코드 스캐폴딩 (구현자)

```bash
cd /home/ssafy/workspace/Tectonic/

# Python 환경
python3.11 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip

# 패키지 스캐폴드
mkdir -p botrunner supervisor organts workspace logs

# pyproject.toml (최소)
cat > pyproject.toml <<'EOF'
[project]
name = "tectonic-infra"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = [
    "discord.py>=2.3.2",
    "python-dotenv>=1.0.1",
]
EOF

pip install -e .

# tectonic.toml (팀 공용 설정)
cat > tectonic.toml <<'EOF'
[team]
discord_guild_id = ""
github_repo_owner = ""
github_repo_name = "tectonic-editorial"

[runtime]
log_level = "INFO"
workspace_dir = "workspace"
EOF

# .gitignore (설계서 §5.5)
cat > .gitignore <<'EOF'
organts/*/.env
organts/*/session_id.txt
organts/*/recent_context*.jsonl
workspace/
logs/
*.log
__pycache__/
*.pyc
.venv/
venv/
*.egg-info/
dist/
build/
.vscode/settings.json
.idea/
.DS_Store
Thumbs.db
EOF

git add pyproject.toml tectonic.toml .gitignore
git commit -m "infra: scaffolding"
```

### 2.6 각 Organt의 `.env` 작성

편집장 Organt부터 세팅:

```bash
# 편집장 Organt 디렉토리는 편집장 산출물로 편집장이 생성 (이름은 편집장 재량)
# 편집장이 persona.md·config.toml·.env.example을 두면, 회장이 토큰 채워 .env 생성

cd organts/Lior      # 또는 편집장이 지정한 이름
cp .env.example .env
chmod 600 .env
# 편집기로 DISCORD_TOKEN·GITHUB_TOKEN 채움
```

나머지 Organt도 동일 패턴. 비밀은 **각 Organt 디렉토리 안**에만 있음.

### 2.7 팀 저장소 clone (구현자 — 후속 GitHub 통합 단계)

공통 작업공간 `workspace/`에 팀 저장소 단일 clone. TD-001 핵심 런타임 검증 단계에선 스킵 가능 (cwd는 빈 `workspace/`).

```bash
cd workspace
GITHUB_TOKEN=<적절한 PAT> gh repo clone <OWNER>/tectonic-editorial
cd tectonic-editorial
gh auth setup-git
# local git config는 비워두거나 공통값. 실제 커밋 주체는 봇-런너가 subprocess env로 덮어써 기록
```

각 Claude 호출 시 주입되는 env는 봇-런너가 관리 (§설계서 6.3.2):
- `GIT_AUTHOR_NAME`·`GIT_AUTHOR_EMAIL`·`GIT_COMMITTER_NAME`·`GIT_COMMITTER_EMAIL` — Organt별 값
- `GITHUB_TOKEN` — 해당 Organt의 `.env`에서

한 작업 트리·한 git 이력에 여러 Organt의 커밋이 혼재되지만 author/committer로 구분됨 (spec-03 §4.5).

### 2.8 페르소나 파일 (편집장 산출물)

편집장 Organt부터 각 Organt의 `organts/{name}/persona.md`·`config.toml` 작성. 내용·구조는 편집장 재량 (구현자가 접근하는 건 파일 존재와 로드 가능성뿐 — 설계서 §5.2).

---

## 3. 기동·정지

### 3.1 기동

```bash
cd /home/ssafy/workspace/Tectonic/
source .venv/bin/activate
python -m supervisor.main
```

**기대 로그 순서**:
```
[supervisor] starting
[supervisor] spawned organt=editor pid=12345
[supervisor] spawned organt=researcher pid=12346
[supervisor] spawned organt=engineer pid=12347
[botrunner organt=editor] ready  (discord.py on_ready 수신)
[botrunner organt=researcher] ready
[botrunner organt=engineer] ready
```

3 Organt가 "ready" 로그를 남기면 Discord에서도 3봇 온라인 상태 표시.

### 3.2 백그라운드 실행 (선택)

```bash
nohup python -m supervisor.main > logs/supervisor.stdout.log 2>&1 &
```

또는 systemd user service로 등록 (v0.2 옵션 — MVP 필수 아님).

### 3.3 정지

```bash
# supervisor PID 찾기
ps aux | grep supervisor.main

# SIGTERM 보내기
kill -TERM <PID>
```

기대 로그:
```
[supervisor] shutdown signal received
[botrunner organt=editor] shutdown complete
[botrunner organt=researcher] shutdown complete
[botrunner organt=engineer] shutdown complete
[supervisor] shutdown complete
```

강제 종료가 필요할 때만 `kill -9`. grace가 30초 이상 걸리면 supervisor가 자동으로 SIGKILL 전파.

### 3.4 연기 테스트 (선결 확인)

`#chairman-editor` 채널에서 회장 계정이 편집장 봇에게:

```
@편집장 ping
```

편집장 봇이 응답하면 Organt 런타임 동작 확인 완료.
응답 없으면 §4 증상별 진단.

### 3.5 Organt 추가·제거

**편집장 action 범위는 `organts/` 디렉토리에 한정**. supervisor가 부팅 시 이 디렉토리를 스캔하여 자식 리스트를 결정한다. 코드 수정 필요 없음.

**이름 규칙**: 편집장 재량. 영숫자·하이픈·언더스코어 권장. 고유명(예: `Lior`)·역할명(예: `editor`) 모두 가능. 동일 머신 Linux 파일시스템은 case-sensitive이므로 `Lior`와 `lior`는 별개 Organt로 취급.

**추가 절차**:

```bash
# 1. supervisor 정지
kill -TERM <supervisor_pid>

# 2. Organt 디렉토리 생성·구성 (편집장)
mkdir organts/factchecker
vim organts/factchecker/persona.md      # 편집장 산출물. 구조·내용은 편집장 재량
vim organts/factchecker/config.toml     # organt_name·display_name·role_mentions·claude_timeout_sec·event_queue_maxsize

# 3. 자격증명·Discord 세팅 (회장)
#    - Discord Developer Portal에서 봇 앱 생성·토큰 발급
#    - Message Content Intent 활성화
#    - Discord 서버에 봇 초대 (매뉴얼 03 §1 권한)
cat > organts/factchecker/.env.example <<'EOF'
DISCORD_TOKEN=
GITHUB_TOKEN=
EOF
cp organts/factchecker/.env.example organts/factchecker/.env
chmod 600 organts/factchecker/.env
# 편집기로 실제 토큰 채움

# 4. supervisor 재기동
python -m supervisor.main
# 기대 로그: [supervisor] discovered organts=[..., 'factchecker']
```

**제거 절차**:

```bash
# 1. supervisor 정지
kill -TERM <supervisor_pid>

# 2. Organt 디렉토리 삭제 또는 config.toml만 제거
rm -rf organts/factchecker
# 또는: rm organts/factchecker/config.toml   # 디렉토리 유지하되 discover에서 제외

# 3. (선택) Discord 서버에서 봇 kick
# 4. supervisor 재기동 — 발견 리스트에서 factchecker 사라짐
```

이 두 절차에서 **`botrunner/`·`supervisor/` 코드·루트 `tectonic.toml`·루트 `.gitignore`을 편집하지 않는다**. Organt의 모든 자원이 `organts/{name}/` 안에 있기 때문. 편집장의 작업 경계는 해당 디렉토리 + 봇 발급 요청(회장)까지.

---

## 4. 증상별 진단

### 4.1 증상: supervisor가 시작되지 않음

| 확인 | 명령 |
|------|-----|
| Python 버전 | `python --version` |
| tectonic.toml 존재 | `ls tectonic.toml` |
| 각 Organt의 .env 존재 | `ls -la organts/*/.env` |
| 가상환경 활성 | `which python` |
| 패키지 설치 | `pip list \| grep discord` |

로그: `logs/supervisor.log` 마지막 50줄 `tail -50`.

### 4.2 증상: 특정 Organt 봇이 "ready" 안 나옴

| 확인 | 파일 |
|------|-----|
| 봇 토큰 올바른지 | `organts/{name}/.env`의 `DISCORD_TOKEN` |
| 봇이 서버에 초대됐는지 | Discord 서버 멤버 리스트 |
| Message Content Intent 활성 | Discord Developer Portal |
| 페르소나 파일 존재 | `organts/{name}/persona.md` |
| config.toml 존재·필수 필드 | `organts/{name}/config.toml` |

로그: `logs/botrunner-{name}.log`. `LoginFailure`·`FileNotFoundError` 같은 예외 검색.

### 4.3 증상: 봇은 온라인이지만 멘션 응답 없음

```bash
# 해당 Organt 로그 tail
tail -f logs/botrunner-editor.log

# Discord에서 @편집장 ping 테스트
# 예상 로그:
#   event_received channel=... author=...
#   event_for_self=true
#   claude_spawn session_id=...
#   claude_result duration=Xs
#   discord_send bytes=Y
```

중간에 끊기면 그 직전 로그가 원인 지점.

### 4.4 증상: Claude 실행 실패

`logs/botrunner-{name}.log`에서 `ClaudeExecError` 검색:

- `"rate limit"` → Claude Max 한도 도달. §5.4 참조
- `"session not found"` → Path B fallback 경로 진입 (정상)
- `"permission"` → `--permission-mode acceptEdits` 누락 또는 승인되지 않은 도구 호출 시도
- `timeout` → 10분 초과. Claude가 hang — 해당 세션 `organts/{name}/session_id.txt` 삭제 후 재시작 (Path B로 새 세션)

### 4.5 증상: GitHub 커밋 실패

Discord에서 Organt가 "GitHub 작업 실패" 보고. 원인 확인:

```bash
cd organts/{organt}/repo/tectonic-editorial
git status
git log -1
gh auth status
```

- PAT 만료 → §5.3 교체 절차
- 네트워크 문제 → 일시적, 재시도
- 충돌 (conflict) → 수동 해결. 운영 중 드물게 발생 (Organt마다 별도 작업 트리라 push 경합만 문제)

### 4.6 증상: 봇-런너 crash

```bash
# 죽은 프로세스 확인
ps aux | grep botrunner
# supervisor 로그에서
grep "child exited" logs/supervisor.log
```

**MVP는 자동 재시작 없음** (spec-01 §2.1). 판단 절차:

1. 마지막 로그 10줄 확인 — 원인 파악
2. 일시적 원인(Discord 일시 장애 등)이면 supervisor 전체 재시작: `kill <supervisor_pid>` 후 `python -m supervisor.main`
3. 구조적 원인(페르소나 오류 등)이면 원인 해결 후 재시작
4. 반복 crash 시 회장에게 보고

---

## 5. 자격증명 관리

### 5.1 Discord 봇 토큰 교체

1. Discord Developer Portal → 해당 봇 → Bot → Reset Token
2. `organts/{name}/.env`의 `DISCORD_TOKEN` 업데이트
3. 봇-런너 재시작 (전체 또는 해당 Organt만)

### 5.2 GitHub PAT 만료·교체

1. GitHub Settings → Developer settings → Personal access tokens → 해당 토큰 Regenerate
2. `organts/{name}/.env`의 `GITHUB_TOKEN` 업데이트
3. `gh auth setup-git` 재실행 (`workspace/tectonic-editorial/` 에서)
4. 봇-런너 재시작

### 5.3 토큰 누출 의심 시

**즉시**:
1. Discord Developer Portal / GitHub에서 해당 토큰 Revoke
2. `.env` 수정
3. 재발급 후 업데이트
4. 봇-런너 재시작
5. 사용 로그 점검: 누출 의심 시간부터 비정상 커밋·메시지 없는지

---

## 6. 정기 점검 (주 1회)

```bash
# 디스크 사용량
du -sh organts/ logs/

# 로그 회전 확인
ls -la logs/

# recent_context.jsonl 크기 확인
ls -la organts/*/recent_context*.jsonl

# session_id 건강성 — 각 Organt가 최근 1주 내 이벤트 처리했는지
grep "resume_path=" logs/botrunner-*.log | tail -20

# GitHub PAT 만료 임박 확인 (90일 주기)
# GitHub Settings에서 수동 확인
```

---

## 7. 시스템 완전 리셋 (최후 수단)

모든 상태 초기화하고 처음부터:

```bash
# supervisor 정지
kill -TERM <supervisor_pid>

# 로컬 상태 백업
tar czf backup-$(date +%Y%m%d).tar.gz organts/ logs/

# 상태 삭제 (persona·config는 보존)
rm -rf organts/*/session_id.txt
rm -rf organts/*/recent_context*.jsonl
rm -rf organts/*/workspace
rm -rf organts/*/notes
rm -rf logs/*.log

# 페르소나는 보존
# Claude 세션은 삭제됐으므로 다음 기동 시 모든 Organt가 새 세션으로 시작

# 재기동
python -m supervisor.main
```

**언제 쓰나**: Path B fallback도 실패해서 모든 세션이 무효 상태이고, 과거 맥락 손실을 감수할 가치가 있을 때. 회장 승인 권장.

---

## 8. 참조

- TD-001 (런타임 실체)
- TD-002 (기술 스택)
- TD-003 (저장소 구조)
- 구현 설계서 §1~§7
- 매뉴얼 03 (Discord Protocol)
- spec-03 (External Boundaries)

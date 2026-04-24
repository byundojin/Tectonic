# 구현 설계서 §6 · 외부 통합 구체

**전제**: §1~§5 선행. 본 섹션은 spec-03이 규정하는 Claude·Discord·GitHub 연결의 실제 설정값·절차.

---

## 6.1 Claude

### 6.1.1 인증

- 방식: Claude Code CLI의 구독 credential 경로 (spec-03 §2.2 MUST)
- 설치·로그인 (로컬 머신 1회):
  ```bash
  # Claude Code CLI 설치 (공식 배포 경로 따름)
  # 설치 후
  claude login
  ```
- credential 저장 위치: `~/.claude/` (Claude Code 관리, 봇-런너는 touch 하지 않음)
- 3 Organt가 **동일 머신의 동일 OS 계정** 아래에서 동작 → 구독 credential 공유. 세션 독립성은 `--resume <session_id>`로 분리 (spec-03 §2.3)

### 6.1.2 호출 포맷

봇-런너의 `claude_exec.py`에서:

```python
cmd = [
    "claude",
    "-p", prompt,
    "--output-format", "json",
    "--permission-mode", config.claude_permission_mode,   # organts/{name}/config.toml [claude]
]
if config.claude_model:
    cmd += ["--model", config.claude_model]                # 예: "sonnet", "opus"
if config.claude_max_turns is not None:
    cmd += ["--max-turns", str(config.claude_max_turns)]
if session_id:
    cmd += ["--resume", session_id]

result = subprocess.run(
    cmd,
    cwd="workspace/tectonic-editorial/",   # 공통 작업공간. clone 장착 전엔 workspace/
    env={
        **os.environ,
        "GITHUB_TOKEN": config.github_token,                       # organts/{name}/.env에서
        "GIT_AUTHOR_NAME":    author_name,                          # Organt별 subprocess env로 덮어씀
        "GIT_AUTHOR_EMAIL":   author_email,
        "GIT_COMMITTER_NAME": author_name,
        "GIT_COMMITTER_EMAIL": author_email,
    },
    capture_output=True,
    text=True,
    timeout=600,
)
```

여기서 `author_name = f"Tectonic {display_name} ({organt_name}) Organt"`, `author_email = f"{organt_name}-organt@tectonic.local"`. display_name·organt_name은 `organts/{name}/config.toml`에서 온다.

**주요 인자 의도**:
- `-p` (non-interactive): 단일 prompt → 단일 응답 → 종료. TTY 불필요
- `--output-format json`: stdout이 machine-parseable. session_id·사용량·결과를 구조화해 받음
- `--permission-mode <mode>`: 자동 운영에 필수. 기본 `acceptEdits` (TD-001 R2). `organts/{name}/config.toml [claude] permission_mode` 로 override 가능
- `--model <model>`: Organt별 모델 선택 (선택). `organts/{name}/config.toml [claude] model` 에서 옴. 미지정 시 플래그 생략 → CLI 기본
- `--max-turns <n>`: 한 호출 내부 turn 상한 (선택). `config.toml [claude] max_turns`
- `--resume <session_id>`: Path A 재개
- `cwd`: **공통 작업공간**. 세 Organt가 같은 디렉토리에서 작업 (§5.3.1). 커밋 주체 구분은 `GIT_AUTHOR_*`·`GIT_COMMITTER_*` env로.
- `timeout=600`: 10분 상한 (§4.2 참조)

### 6.1.3 Sub-agent 기능 비활성 (spec-03 §2.5 MUST NOT)

Claude Code의 `Task` 도구·sub-agent 관련 옵션 사용 금지. 페르소나에 명시:

```markdown
## 도구 사용 규약
- Task 도구·sub-agent 호출 금지
- 다른 Organt에 작업을 위임하려면 Discord 멘션만 사용
```

또한 봇-런너의 prompt 템플릿에 해당 도구 허용 목록에서 제외. Claude Code의 `--allowed-tools` / `settings.json`에서 sub-agent 관련 도구 차단.

### 6.1.4 MCP 구성

MVP 기본값: **MCP 서버 없음**. Claude의 내장 도구(Bash, Read, Write, Edit 등)만 사용.

- 이유: TD-002 (b)·(c) 기각 근거 — Discord·GitHub은 MCP 아닌 경로로 처리
- 필요 시 `.claude/settings.json`에 빈 `mcp_servers` 명시

---

## 6.2 Discord

### 6.2.1 서버 사전 구조 (회장 수동 세팅, spec-03 §3.6)

자동화 범위 밖. 운영 체크리스트에 절차 명시. 요약:

1. Discord 서버 생성 + Community 기능 활성화
2. 매뉴얼 03 §1 채널 지도 대로 카테고리·채널 구성
3. `#pitches`·`#articles`는 **Forum 채널**로 설정
4. Organt별 봇 앱 3개 Discord Developer Portal에서 생성 → 토큰 발급
5. 각 봇 초대 (bot invite URL)
   - 편집장 봇: Administrator 권한
   - 나머지 2봇: 제한 권한 (§6.2.2)
6. 회장-편집장 전용 채널: 편집장 봇 + 회장 계정만 접근 가능하도록 channel permission 조정

### 6.2.2 봇 권한 비트 (spec-03 §3.3)

**편집장 봇**: `Administrator` (권한 비트 `0x8`)

**리서처-라이터 봇 / 인터랙티브 엔지니어 봇**: 다음 권한만
- `Send Messages` (`0x800`)
- `Send Messages in Threads` (`0x4000000000`)
- `Create Public Threads` (`0x800000000`)
- `Send Messages in Public Threads` (위와 중복 — discord.py 2.x에서 통합 처리)
- `Add Reactions` (`0x40`)
- `Read Message History` (`0x10000`)
- `Embed Links` (`0x4000`)
- `Attach Files` (`0x8000`)
- `Use Slash Commands` (`0x80000000`) — 선택
- `View Channels` (`0x400`)

**금지 권한** (MUST NOT 가져야 함):
- `Manage Channels` (`0x10`)
- `Manage Roles` (`0x10000000`)
- `Manage Messages` (`0x2000`) — 타인 메시지 관리 금지
- `Kick Members` (`0x2`)
- `Ban Members` (`0x4`)
- `Moderate Members` (`0x10000000000`) — timeout
- `Manage Webhooks` (`0x20000000`)

### 6.2.3 봇 intents

discord.py 봇 생성 시:

```python
intents = discord.Intents.default()
intents.message_content = True   # 메시지 본문 읽기 (멘션 필터링에 필수)
intents.guild_messages = True
intents.guild_reactions = True
intents.guilds = True

bot = commands.Bot(command_prefix=None, intents=intents)
```

`message_content` intent는 Discord Developer Portal에서 봇마다 개별 활성화 필요 (2022년 이후 정책).

### 6.2.4 비밀·팀 설정 배치

**각 Organt 비밀**은 `organts/{name}/.env` 에 있음:

```dotenv
# organts/Lior/.env
DISCORD_TOKEN=MTE...
GITHUB_TOKEN=ghp_...
```

**팀 공용 설정**은 루트 `tectonic.toml` 에 있음:

```toml
# tectonic.toml
[team]
discord_guild_id   = "123456789012345678"
github_repo_owner  = "..."
github_repo_name   = "tectonic-editorial"

[runtime]
log_level     = "INFO"
workspace_dir = "workspace"
```

`botrunner/config.py`는 이 두 파일을 머지해 `OrgantConfig`를 구성. Organt 추가·제거 시 루트 파일을 건드릴 필요 없음 — 비밀은 각 Organt 디렉토리 안에 속함.

### 6.2.5 Gateway 재연결 (spec-03 §3.7 / TD-001 R2)

discord.py는 내부적으로 재연결 로직 보유. 기본 동작:

- Gateway disconnect → 자동 재연결 시도 (exponential backoff)
- 5회 연속 실패 → `on_disconnect` 이벤트 + `Client.is_closed()` True
- 봇-런너는 `on_disconnect` 핸들러에서 로그 기록, 재연결 시도 상태 확인
- 최종 실패 (예: 인증 오류) → `bot.close()` → 봇-런너 프로세스 `exit(1)` (§7.2)

재시작 시점의 "이벤트 놓침" 가능성:
- Discord Gateway는 disconnect 후 **복귀 시 최근 이벤트 일부 redeliver**
- 놓친 이벤트는 Discord 메시지 이력(`message.history`)으로 재조회 가능 — Claude가 필요 시 `gh` 아닌 discord.py API로 과거 메시지 읽을 수 있도록 봇-런너가 제공 (§6.2.6)

### 6.2.6 Claude ↔ 봇-런너 간 Discord 도구 노출

Claude 세션이 Discord에서 데이터를 읽거나 쓰려면 봇-런너를 거쳐야 함 (TD-002 (e)). 구현 방식:

- 봇-런너가 로컬 파일에 **inbox** (수신 이벤트) 쌓음
- Claude가 특정 경로로 읽기
- Claude가 응답할 때 정해진 경로에 JSON 파일 작성
- 봇-런너가 그 경로를 읽어 Discord에 송신

대안: Claude stdout에 구조화된 응답을 출력, 봇-런너가 파싱 (§4.2에서 채택). 본 방식이 더 단순. inbox/outbox 구조는 복잡도 대비 이득 없어 **불채택**.

최종:
- Claude 입력: prompt 문자열 (이벤트 정보 + persona + 재개 지시)
- Claude 출력: JSON (Claude Code `--output-format json`이 제공하는 구조)
- 봇-런너 파싱: `result["result"]` → 응답 텍스트, `result["session_id"]` → 새 session_id

---

## 6.3 GitHub

### 6.3.1 인증

- 방식: `gh` CLI + Organt별 Personal Access Token (PAT)
- PAT 스코프: `repo` (전체 저장소 접근). 회장이 Organt별로 발급
- PAT는 `tectonic-editorial` 저장소 1개에만 권한 부여 → 인프라 저장소 접근 불가
- 저장 위치: 각 `organts/{name}/.env` 의 `GITHUB_TOKEN`

### 6.3.2 공통 작업 트리 — 커밋 주체는 env로 구분

팀 저장소 clone은 **`workspace/tectonic-editorial/`에 단 하나** (§5.3.1 공유 작업 트리). Organt별 별도 clone 없음.

봇-런너가 Claude subprocess spawn 시 매 호출마다 다음 env를 덮어씀:

```
GIT_AUTHOR_NAME    = "Tectonic {display_name} ({organt_name}) Organt"
GIT_AUTHOR_EMAIL   = "{organt_name}-organt@tectonic.local"
GIT_COMMITTER_NAME = (동일)
GIT_COMMITTER_EMAIL= (동일)
GITHUB_TOKEN       = (해당 Organt의 .env의 GITHUB_TOKEN)
```

결과 git 이력에 세 Organt의 커밋이 혼재되어도 author/committer 필드로 구분 가능 → spec-03 §4.5 MUST 충족.

### 6.3.3 초기 clone (후속 GitHub 통합 단계)

```bash
mkdir -p workspace
cd workspace
GITHUB_TOKEN=<적절한 PAT> gh repo clone <owner>/tectonic-editorial
cd tectonic-editorial
gh auth setup-git
# local git config는 비워두거나 공통값. 실제 커밋 주체는 subprocess env로 덮어써짐
```

본 TD-001 검증 스코프에선 clone 미장착. cwd는 빈 `workspace/`.

### 6.3.5 Claude의 GitHub 도구 호출 (spec-03 §4.4)

Claude가 Bash tool로 호출하는 명령 예:

```bash
# 읽기
cat articles/A-001/pitch.md
ls articles/

# 쓰기
echo "..." > articles/A-001/outline.md

# 커밋
git add articles/A-001/outline.md
git commit -m "A-001: outline v1"
git pull --rebase origin main
git push origin main

# 원격 상태 확인
gh pr list
gh api repos/<owner>/tectonic-editorial/commits
```

spec-03 §4.4 MUST 능력 체크:
- 파일 읽기·쓰기·삭제 → `cat`·`echo`·`rm` / 복잡 편집은 Claude의 Edit tool
- 커밋 생성 → `git commit`
- push → `git push`
- pull → `git pull`
- 여러 파일 한 커밋 → `git add <파일들>` 후 `git commit`

### 6.3.6 GitHub 실패 감지 (spec-03 §4.7)

`gh`·`git` 명령 실패는 Bash tool의 non-zero exit로 Claude에게 전파. Claude가 에러 메시지를 해석해 Discord에 표면화 (§7).

봇-런너 레벨에서는 추가 감지 로직 없음 — Claude 세션이 스스로 판단.

---

## 6.4 자격증명·설정 파일 배치 요약

| 파일 | 위치 | 내용 | 커밋? |
|------|------|------|------|
| `tectonic.toml` | 루트 | 팀 공용 설정 (guild_id·repo 정보·log_level·workspace_dir) | ✓ |
| `organts/{name}/config.toml` | 각 Organt | Organt 개별 non-secret (organt_name·display_name·role_mentions·timeout 등) | ✓ |
| `organts/{name}/.env` | 각 Organt | Organt 비밀 (DISCORD_TOKEN·GITHUB_TOKEN) | ✗ |
| `organts/{name}/.env.example` | 각 Organt | 비밀 템플릿 | ✓ |

루트 `.env`는 **없음**. 모든 비밀은 해당 Organt 디렉토리에 속함 — Organt 추가·제거 시 루트 파일 건드림 없음.

### 6.4.1 초기 `.env` 작성

각 Organt 디렉토리에서:

```bash
cd organts/Lior
cp .env.example .env
chmod 600 .env
# 편집기로 .env 열어 실제 DISCORD_TOKEN·GITHUB_TOKEN 채움
```

`chmod 600`: owner read/write만. spec-03 §5 "안전한 위치" 최소 요건.

### 6.4.2 누출 대응

- 토큰 노출 의심 시: Discord Developer Portal / GitHub Settings에서 즉시 revoke
- 재발급 후 해당 `organts/{name}/.env` 갱신 → 봇-런너 재시작
- 근본 절차는 운영 체크리스트

# 구현 설계서 §5 · 파일·상태 배치

**전제**: §1~§4 선행. 본 섹션은 spec-04 상태 3층을 구체 디렉토리·파일·스키마로 실현.

---

## 5.0 Organt 개체성의 파일 표현

각 Organt는 "Tectonic 편집실에서 한 역할을 수행하는 독립 개체"(매뉴얼 00 §용어). Organt는 **통합체**이며, 그 self는 파편화되지 않는다 — 페르소나·설정·세션 포인터·작업 공간·노트가 **하나의 디렉토리 `organts/{name}/`에** 모인다. 팔·다리를 따로 보관하지 않는 것과 같은 원리.

이것은 spec-02 §5의 페르소나 self-containment을 디렉토리 레벨로 확장한 것이다. spec-02 §5.1이 페르소나 한 파일에 정체성 5요소를 담으라고 규정하듯, 본 설계는 한 Organt의 모든 개인 자원을 한 디렉토리에 담는다.

spec-02 §8(구조적 동일성 — 역할별 특수 코드 경로 최소화)은 **시스템 코드 레벨**의 원칙이며, 본 섹션의 Organt 개체성(개별 self의 통합)과 **다른 층위**다. 둘은 대립이 아니라 역할이 다름 — §8은 구현자가 코드를 쓸 때의 대칭성, §5와 본 섹션은 Organt 본인이 경험하는 자기 자신의 통합성.

---

## 5.1 3층 물리 매핑

| 층위 | 위치 | 저장 수단 | 수명 |
|------|------|----------|------|
| A · Organt 개인 | `tectonic-infra/organts/{name}/` | 로컬 파일시스템 | 영구 (봇-런너 종료 후에도 남음) |
| B · 팀 공유 | `tectonic-infra/workspace/tectonic-editorial/` (공통 작업 트리, 팀 1개 clone) | git clone of GitHub repo | 영구 (git 이력 포함) |
| C · 휘발 조율 | Discord 서버 | 외부 서비스 | 메시지 단위 |

**A와 B는 물리적으로 분리된 저장 수단**: A는 각 Organt 고유, B는 공유 작업 공간. spec-04 §1 "서로 다른 저장 수단" MUST 충족. B가 **공통 단일 clone**인 이유: spec-03 §4.3은 자격증명·커밋 주체 분리를 요구할 뿐 작업 트리 격리는 요구하지 않음. 커밋 주체는 Claude subprocess 실행 시 `GIT_AUTHOR_*`·`GIT_COMMITTER_*` env로 Organt별 덮어써 spec-03 §4.5 "커밋 주체 식별" 충족 (§6.3.3 참조).

---

## 5.2 층위 A 스키마 — `organts/{name}/`

**원칙**: `organts/{name}/` 하위 구조는 **편집장 소관**. 구현자 코드가 접근하는 파일은 네 개뿐 — `persona.md`·`config.toml`·`.env`·`session_id.txt` (및 후속 `recent_context*.jsonl`). 그 외 slot (`archive/`·`memory/`·`notes/`·향후 추가되는 것들)은 **opaque** — 기본 커밋, 내용·스키마·존재 여부 모두 편집장이 결정.

### 5.2.1 `persona.md` (구현자 접근)

Organt의 **self-contained 정체성**. 편집장 산출물. 구현자는 startup 시 `persona.load()`로 읽어 Claude prompt의 system context에 주입할 뿐 — **구조·섹션·내용에 관여하지 않음**.

spec-02 §5.1이 담아야 할 내용 5가지(정체성 선언·north-star 요약·역할·참여 지점·주도 절차)를 규정하나, 이를 어떤 형식·구조·문체로 담을지는 편집장 자유. §5.4에 따라 매뉴얼 전문이 아닌 **참조 포인터**로 연결.

**정적성** (spec-02 §5.3): 운영 중 수정되지 않음. 개정은 재시작을 통해서만 반영. Claude가 자기 persona.md를 수정하는 코드 경로 없음.

**파일 권한**: `600` 권장. OS 권한만으론 완전 격리 불가 — 다른 Organt 프로세스의 코드 경로에 해당 파일 접근이 **없음**(구조적 격리)으로 보완.

### 5.2.2 `config.toml` (구현자 접근)

Organt 개별 비-비밀 설정. 구현자가 파싱해 `OrgantConfig`로 로드.

**필수 필드**:
- `organt_name` (string): 디렉토리 이름과 일치. env var 매핑 키로도 사용
- `display_name` (string): 역할명 (예: "편집장"). 로그·커밋 author name에 사용
- `role_mentions` (array of string): Discord 메시지 본문에서 자기 대상 판정에 쓰는 역할 태그
- `claude_timeout_sec` (int): Claude CLI subprocess 상한. 기본 600
- `event_queue_maxsize` (int): 이벤트 큐 크기. 기본 10
- `workspace_path` (string, 선택): Claude CLI cwd override. 미지정 시 `tectonic.toml`의 `workspace_dir` 사용

**`[claude]` 섹션 (선택)** — Claude CLI 호출 옵션. 편집장이 Organt별로 모델·성능 조절:
- `model` (string): "opus"·"sonnet"·"haiku" 또는 정식 모델 id. 미지정 시 Claude Code CLI 기본 모델
- `max_turns` (int): 한 Claude 호출 내부 turn 상한. 미지정 시 CLI 기본
- `permission_mode` (string): "acceptEdits" (기본) / "default" / "bypassPermissions"

### 5.2.3 `.env` (구현자 접근)

Organt 비밀. **.gitignore 대상**. `.env.example`은 해당 Organt 디렉토리에 템플릿으로 커밋.

**필수 필드**:
- `DISCORD_TOKEN`: Discord 봇 토큰 (없으면 startup 실패 → exit 2)
- `GITHUB_TOKEN` (선택): Claude가 `gh` CLI 호출 시 주입

### 5.2.4 `session_id.txt` (구현자 접근)

형식: 단일 줄 평문. Claude Code CLI가 발급한 session_id. 봇-런너는 포인터만 보유.

- 없음 → 첫 이벤트에서 새 세션 시작
- 있음 → `claude --resume <id>` 시도 (Path A)
- Claude 내부 대화 히스토리는 `~/.claude/projects/`에서 관리 (Claude 관할, 봇-런너는 touch 안 함)

### 5.2.5 `recent_context.jsonl` (구현자 접근, 후속)

형식: JSON Lines. 한 줄 = 한 이벤트. append-only.

목적: Path B fallback 시 최근 맥락 재주입 재료. 회전: 10MB 초과 시 `recent_context.{date}.jsonl`로.

본 TD-001 런타임 검증 스코프에는 **미구현** — 후속.

### 5.2.6 편집장 영역 slots (opaque)

`organts/{name}/` 하위에 편집장이 자유롭게 추가하는 디렉토리·파일. 예시(규정 아님):

- `archive/` — 인계·역사 기록
- `memory/` — Organt가 누적 학습하는 메모
- `notes/` — 작업 노트
- `...` — 편집장 판단으로 생기는 것들

**기본 정책**: git 기본 커밋 대상. 구현자 코드는 이 slot들을 읽지도 쓰지도 않음. 구현 설계서는 이 slots의 존재만 인지하고 내용·스키마에 관여하지 않음.

편집장이 runtime-only slot을 추가하려면 `.gitignore`에 직접 추가. 하지만 이건 예외적 — 대부분의 slot은 커밋하여 Organt의 "지속적 정체성" 일부로 보존.

예 (편집장이 결정한 것):
```
organts/Lior/
├── archive/
│   └── inheritance-from-1st-editor.md    # 인계 문서
├── sources-to-check.md
└── drafts-in-progress.md
```

---

## 5.3 층위 B 스키마 — `tectonic-editorial/` (팀 저장소)

TD-003 §팀 저장소 구조 참조. 여기서는 각 Organt clone 위치와 동기화 방식만 명시.

### 5.3.1 clone 위치

```
tectonic-infra/workspace/tectonic-editorial/   # 공통 작업 트리 (모든 Organt 공유)
```

**공유 작업 트리**: 세 Organt가 같은 clone을 씀. 팀 저장소는 spec-03 §4.2에 따라 하나이며, 로컬 작업 트리를 Organt별로 별도 clone할 의무 없음. 공유가 디스크·동기화·MVP 최소 원칙(spec-00 §3.5)에 유리.

### 5.3.2 커밋 주체 구분 — subprocess env로 덮어쓰기

Organt별 독립 자격증명·커밋 주체 식별(spec-03 §4.3·§4.5)은 **git config 파일이 아니라 subprocess 환경변수**로 집행. 봇-런너가 Claude CLI spawn 시 매번 다음을 주입:

```
GIT_AUTHOR_NAME    = "Tectonic {display_name} ({organt_name}) Organt"
GIT_AUTHOR_EMAIL   = "{organt_name}-organt@tectonic.local"
GIT_COMMITTER_NAME = (동일)
GIT_COMMITTER_EMAIL= (동일)
GITHUB_TOKEN       = (해당 Organt의 .env의 GITHUB_TOKEN)
```

`workspace/tectonic-editorial/`의 local git config는 **비워두거나 공통값**. subprocess env가 매 호출마다 덮어쓰므로 커밋 객체의 author/committer는 **그 시점에 호출한 Organt**로 기록됨. 결과적으로 한 작업 트리·한 git 이력 안에 세 Organt의 커밋이 혼재되어도 author·committer·이메일로 구분 가능 → spec-03 §4.5 MUST 충족.

### 5.3.3 동기화

- Claude 세션이 자기 작업 시점에 `git pull` 수행
- 작업 완료 후 `git add ... && git commit -m "..." && git push`
- 자동 pull/push 스케줄러 **없음** (spec-04 §3.6 자동 변경 금지)
- 모든 git 동작은 Claude의 의식적 Bash tool 호출

### 5.3.4 의미 단위 디렉토리 접근 패턴

| 디렉토리 | 편집장 | 리서처-라이터 | 인터랙티브 엔지니어 |
|----------|--------|--------------|--------------------|
| `manual/` | 읽기·쓰기 (개정) | 읽기 | 읽기 |
| `decisions/` | 쓰기 (편집장 ADR) | 쓰기 (공동 결정 시) | 쓰기 (공동 결정 시) |
| `articles/A-XXX/pitch.md` | 쓰기 (검토·주석) | 쓰기 (작성 주) | 읽기 |
| `articles/A-XXX/outline.md` | 쓰기 (검토) | 쓰기 (작성 주) | 읽기 |
| `articles/A-XXX/manuscript-locked.md` | 읽기 (락 후 불변) | 읽기 | 읽기 |
| `articles/A-XXX/src/` | 읽기 | 읽기 | 쓰기 |
| `articles/A-XXX/sources/` | 읽기 | 쓰기 | 읽기 |
| `team-context/` | 쓰기 (주) | 쓰기 | 쓰기 |
| `spec/` | 쓰기 (편집장 권한) | 읽기 | 읽기 |

**접근 제어의 강도**: 이 표는 **약속**. git 레벨 강제가 아님 (단일 저장소, 파일 레벨 권한 없음). Organt 페르소나가 자기 범위를 지키는 **행동 규약 수준**으로 집행. spec-04 §2.4 각주와 정합.

---

## 5.4 층위 C 스키마 — Discord

코드 상 저장소 아님. 저장 수단은 Discord 서비스. 시스템은 이 층위를 **휘발 전제로 설계** (spec-04 §4.3 MUST).

### 5.4.1 봇-런너가 Discord에서 읽는 것

- on_message 이벤트 (실시간)
- `message.history()` — 스레드의 과거 메시지 (Claude가 Discord 컨텍스트 요청 시)

### 5.4.2 봇-런너가 Discord에 쓰는 것

- 일반 메시지 송신
- 스레드 답글
- 포럼 스레드 생성 (역할 권한 범위 내, spec-03 §3.3)
- 리액션 추가 (정보 전달 수위 응답, 매뉴얼 03 §3)
- Living First Post 편집 (매뉴얼 03 §2)

### 5.4.3 Discord에만 남고 박제 안 된 정보는 "없는 것으로 취급" (매뉴얼 04 §4)

봇-런너는 Discord 메시지를 영속 상태로 신뢰하지 않음. 중요 정보는 **반드시 B로 박제**.

---

## 5.5 .gitignore 정의 (tectonic-infra)

```gitignore
# Organt 비밀 (각 Organt별 .env)
organts/*/.env

# Organt 런타임 산출물
organts/*/session_id.txt
organts/*/recent_context*.jsonl

# 공통 작업공간 (팀 저장소 clone·임시 파일)
workspace/
organts/*/repo/

# 로그
logs/
*.log

# Python
__pycache__/
*.pyc
.venv/
venv/
*.egg-info/
dist/
build/

# IDE
.vscode/settings.json
.idea/

# OS
.DS_Store
Thumbs.db
```

**핵심 보호 대상**:
- `organts/*/.env` — 각 Organt 비밀 (spec-03 §5 MUST NOT 커밋)
- `organts/*/session_id.txt`·`recent_context*.jsonl` — runtime 생성물
- `workspace/` — 공통 작업 공간(tectonic-editorial clone). 별도 git 저장소라 중복 추적 회피

**기본 커밋 대상** (명시적 제외되지 않는 모든 것):
- `organts/*/persona.md`·`config.toml`·`.env.example` — 정체성·설정·비밀 템플릿
- `organts/*/archive/`·`memory/`·기타 편집장이 추가한 slots — Organt의 "지속적 정체성" 일부
- `tectonic.toml` — 팀 공용 설정

---

## 5.6 상태 이동 실제 경로 (spec-04 §6.1)

| spec 이동 | 구현 경로 |
|----------|---------|
| C → B | Claude CLI가 `gh`/`git`으로 팀 저장소에 commit & push (`workspace/tectonic-editorial/` 에서) |
| B → A | Claude CLI가 `cat workspace/tectonic-editorial/articles/A-XXX/outline.md`로 읽어 자기 `organts/{self}/`의 notes·memory 등에 요약 저장 |
| A → B | Claude CLI가 `organts/{self}/notes/draft.md`를 `workspace/tectonic-editorial/articles/A-XXX/outline.md`로 복사 후 commit |
| B → B | Claude CLI가 `workspace/tectonic-editorial/` 내에서 파일 이동 (예: manuscript.md → manuscript-locked.md) |

**금지 이동의 구현 부재 확인** (spec-04 §6.2):

- A → A: 봇-런너 간 파일시스템 접근이 코드 상 없음 (§3.4)
- A → C 자동 포워딩: `recent_context.jsonl`이 자동으로 Discord에 업로드되는 경로 없음
- B → A 자동 동기화: pull은 Claude의 의식적 `git pull` 호출에서만 발생

---

## 5.7 팀 컨텍스트 공간 초기 상태 (spec-04 §5)

`workspace/tectonic-editorial/team-context/` — **초기 비움** (디렉토리만 생성, `.gitkeep` 하나).

내용 규정 없음. 편집장 Organt가 운영 중 판단에 따라 채움. spec-04 §5.2의 "예시적 내용"은 참고일 뿐.

MVP 범위: 디렉토리 존재 보장 + `.gitkeep`. 추가 없음.

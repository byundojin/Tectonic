# 구현 설계서 §3 · 컴포넌트 구조

**전제**: TD-001·002·003, §1·§2 선행

---

## 3.1 프로세스 지형

```
                     ┌─────────────────────┐
                     │  supervisor          │
                     │  (Python 프로세스)   │
                     │   PID: supervisor     │
                     └────────┬─────────────┘
                              │ fork+exec
             ┌────────────────┼────────────────┐
             │                │                │
             ▼                ▼                ▼
    ┌────────────────┐ ┌────────────────┐ ┌────────────────────┐
    │ botrunner       │ │ botrunner       │ │ botrunner           │
    │ -editor         │ │ -researcher     │ │ -engineer            │
    │ (Python)        │ │ (Python)        │ │ (Python)             │
    └───┬──────┬──────┘ └───┬──────┬──────┘ └───┬───────┬────────┘
        │      │            │      │            │       │
        │      │ subprocess  │      │ subprocess  │       │ subprocess
        │      │ .run        │      │ .run        │       │ .run
        │      ▼            │      ▼            │       ▼
        │ ┌──────────┐       │ ┌──────────┐       │ ┌──────────┐
        │ │ claude   │       │ │ claude   │       │ │ claude   │
        │ │ --resume │       │ │ --resume │       │ │ --resume │
        │ └──────────┘       │ └──────────┘       │ └──────────┘
        │ (이벤트마다 spawn)    │                    │
        ▼                    ▼                    ▼
   Discord Gateway    Discord Gateway       Discord Gateway
   (WebSocket)          (WebSocket)           (WebSocket)
```

- **supervisor** (1개): 3 봇-런너 자식 프로세스만 관리. 비즈니스 로직 0. 죽었는지 지켜봄
- **봇-런너** (3개): 각각 한 Organt에 전담. Discord WebSocket을 자기 봇 토큰으로 유지. 이벤트 올 때 Claude CLI subprocess spawn
- **Claude CLI** (0~3개, 이벤트마다): 봇-런너의 자식. 응답 후 종료

---

## 3.2 디렉토리·파일 구조 (tectonic-infra)

```
tectonic-infra/
├── botrunner/                     # Python 패키지 (Discord Gateway + Claude CLI spawn)
├── supervisor/                    # 슈퍼바이저 (spec-01 §2.1)
├── organts/                       # Organt 개체들. 한 Organt = 한 디렉토리 (spec-04 §2·§5)
│   ├── Lior/                      # 예: 1대 편집장. 이름은 편집장 재량
│   │   ├── persona.md             # 정체성 (편집장 산출물, 커밋)
│   │   ├── config.toml            # Organt 설정 (커밋)
│   │   ├── .env                   # 해당 Organt 비밀 (DISCORD_TOKEN, GITHUB_TOKEN) — .gitignore
│   │   ├── .env.example           # 템플릿 (커밋)
│   │   ├── session_id.txt         # 세션 포인터 (.gitignore)
│   │   ├── recent_context.jsonl   # Path B 재료 (.gitignore, 후속)
│   │   └── ... (편집장이 필요한 slot 자유 추가: archive/·memory/·notes/ 등. 기본 커밋)
│   └── ... (다른 Organt 디렉토리)
├── workspace/                     # 공통 작업공간 (root, .gitignore)
│   └── tectonic-editorial/        # 팀 저장소 clone — 주 작업처 (후속 GitHub 통합에서 장착)
├── logs/                          # .gitignore
├── docs/                          # 본 설계서·TD·체크리스트
├── tests/                         # 단위 테스트 (최소)
├── tectonic.toml                  # 팀 공용 설정 (guild_id·repo_owner·log_level 등, 커밋)
├── .gitignore
├── pyproject.toml
└── README.md
```

**설정·비밀의 세 층**:

| 층 | 파일 | 용도 | 커밋? |
|---|------|------|------|
| 팀 공용 non-secret | `tectonic.toml` (root) | Discord guild_id, GitHub repo 정보, log_level, workspace_dir | ✓ |
| Organt 공용 non-secret | `organts/{name}/config.toml` | organt_name, display_name, role_mentions, timeout 등 | ✓ |
| Organt 비밀 | `organts/{name}/.env` | 해당 Organt의 DISCORD_TOKEN·GITHUB_TOKEN | ✗ (.gitignore) |

루트 `.env` 는 **없음**. 모든 비밀은 해당 Organt 디렉토리 안에 속한다 — Organt 추가·제거 시 루트를 건드릴 필요 없음.

**`organts/{name}/` self-containment 원칙**: Organt는 "독립 개체 + 지속적 정체성"(매뉴얼 00 §용어)이며 파편화되지 않는다. 페르소나·설정·비밀·세션·slot들이 한 디렉토리에 모임. 팔·다리를 따로 보관하지 않는 것과 같음. 하위 구조(slot들)는 편집장 소관이며 구현자는 고정된 파일 네 개만 접근: `persona.md`·`config.toml`·`.env`·`session_id.txt`(+후속 `recent_context*.jsonl`). 그 외 slot(archive/·memory/·notes/·… 등)은 opaque.

**확장성 원칙**: Organt 추가·제거는 **`organts/` 디렉토리 변경만으로 반영**된다. supervisor는 부팅 시 `organts/*/config.toml`을 스캔해 자식 리스트를 결정. 봇-런너의 `--organt` 인자는 choices 제약 없음. 편집장·회장이 `organts/{newname}/`에 persona·config·.env를 채우고 재시작하면 자동 인식. 시스템 코드·팀 공용 설정 파일(`tectonic.toml`·루트 `.gitignore`)은 건드릴 필요 없음.

---

## 3.3 모듈별 책임 (공용 인터페이스만, 구현 세부는 코드)

### supervisor/main.py
- `organts/` 디렉토리 스캔으로 자식 리스트 결정 (`discover_organts()` — 하드코딩 리스트 없음)
- Organt별 봇-런너를 `subprocess.Popen`으로 spawn (`python -m botrunner.app --organt {name}`)
- 각 자식 stdout/stderr를 `logs/botrunner-*.log`로 tee
- `waitpid`로 자식 종료 감지 → 로그에 기록, **auto-restart 안 함** (spec-01 §2.1 MAY, MVP는 수동)
- SIGTERM/SIGINT 수신 시 자식에 전파 → 30초 grace → SIGKILL
- 비즈니스 로직 금지 (spec-01 §2.1)

### botrunner/app.py
- CLI 인자 `--organt {name}` 파싱 — **choices 제약 없음**, 유효성은 `config.load()`에 위임
- 해당 Organt 설정(`organts/{name}/config.toml`)·비밀(`organts/{name}/.env`)·페르소나·세션 로드
- 팀 공용 설정(`tectonic.toml`) 머지
- discord.py 봇 생성·이벤트 핸들러 등록
- `bot.run(token)` — Gateway WebSocket 유지

### botrunner/discord_client.py
- discord.py의 `commands.Bot` 서브클래스
- `on_message` 핸들러: `event_filter`로 자기 대상만 통과 → `claude_exec.run`
- `on_ready` 핸들러: 시작 완료 로그
- `on_disconnect` / `on_resumed`: spec-03 §3.7 실패 표면화

### botrunner/claude_exec.py
- 입력: prompt 문자열
- `subprocess.run(["claude", "--resume", session_id, "-p", prompt], ...)` 실행
- stdout 수집 → Discord 응답용 문자열 반환
- 세션 재개 실패 감지 → Path B fallback (§7.3)

### botrunner/session.py
- `session_id.txt` 읽기/쓰기
- 없으면 새 세션 플래그 반환
- 쓰기는 Claude CLI가 새 session_id를 발급했을 때 (첫 실행)

### botrunner/persona.py
- `organts/{name}/persona.md` 로드
- Claude 프롬프트의 system context 구성에 사용

### botrunner/state.py
- Organt 디렉토리 보장 (`organts/{name}/` · `organts/{name}/workspace/`)
- 후속: `recent_context.jsonl` append·`notes/` 조회

### botrunner/event_filter.py
- 자기 대상 이벤트만 통과:
  - 자기 봇에 대한 mention
  - 자기가 속한 채널·스레드의 메시지 중 자기 역할 태그 포함
  - 핸드오프 알림 중 next_owner가 자기
- 제외:
  - 자기가 보낸 메시지
  - 타 Organt 간 대화 (자기 언급 없음)
  - DM (spec-02 §3.1 간접, 매뉴얼 03 §5 절대 금지 정합)

### botrunner/logging_config.py
- 로그 레벨·포맷·파일 핸들러 설정
- 모든 로그 포맷에 `organt={name}` 태그 포함 (grep 용이)

---

## 3.4 통신 경로 (금지와 허용)

| 경로 | 허용/금지 | 근거 |
|------|---------|------|
| 봇-런너 ↔ Discord WebSocket | 허용 | spec-03 §3 |
| 봇-런너 → Claude CLI (stdin/args) | 허용 | TD-001 |
| Claude CLI → 봇-런너 (stdout) | 허용 | TD-001 |
| 봇-런너 ↔ 로컬 파일시스템 (자기 것만) | 허용 | spec-04 §2 |
| 봇-런너 ↔ 다른 Organt 파일시스템 | **금지** | spec-04 §2.4 |
| 봇-런너 ↔ 다른 봇-런너 (IPC/소켓/파이프) | **금지** | spec-00 원칙 2 |
| 봇-런너 → GitHub | **금지** | Discord I/O만 봇-런너 소유. GitHub은 Claude 세션만 |
| Claude CLI → Discord API 직접 | **금지** | TD-002 (e) |
| Claude CLI → GitHub (`gh` CLI via Bash tool) | 허용 | TD-002 (c) |
| Claude CLI → 자기 Organt의 `organts/{self}/` | 허용 | spec-02·spec-04 §2 |
| Claude CLI → `workspace/tectonic-editorial/` (공통 작업공간) | 허용 | spec-04 §3 — 커밋 주체는 env로 구분 |
| Claude CLI → `organts/{다른 Organt}/` | **금지** | spec-04 §2.4 타 Organt 상태 접근 금지 |
| supervisor → 봇-런너 (signal) | 허용 | spec-01 §2.1 |
| supervisor → 봇-런너 (메시지 라우팅) | **금지** | spec-01 §2.1 "통신 중계 금지" |

**금지 경로는 구조적으로 없어야 한다** — 코드 상 호출 지점이 존재하지 않음. 권한으로 막는 게 아니라 설계로 막음.

---

## 3.5 실행 단위 요약

| 단위 | 수 | 수명 | 상태 보유 |
|------|---|------|----------|
| supervisor | 1 | 시스템 가동 내내 | 최소 (자식 PID 목록) |
| 봇-런너 | 3 | 시스템 가동 내내 (각자) | Discord 연결·이벤트 큐·세션 메타 |
| Claude CLI | 0~3 | 이벤트당 수 초~수 분 | stateless (--resume으로 복원) |

동시에 활성인 프로세스 최대치 = 1 + 3 + 3 = **7개**. MVP 규모에서 시스템 자원 부담 없음 (단, Claude Max 5x 동시성 한도가 3 Claude CLI에 맞닿을 수 있음 — TD-001 R1).

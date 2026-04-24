# TD-001 · 핵심 런타임 검증 기록

**날짜**: 2026-04-23
**상태**: V1·V2·V3·V4·V6 실증 통과. TD-001 세 주장 모두 실증 완료
**작성자**: 구현자
**전제 문서**: [TD-001](../td/TD-001.md) · [TD-002](../td/TD-002.md) · [TD-003](../td/TD-003.md) · [설계서](../design/)

---

## 0. 이 문서가 무엇인가

**구현 기록 (impl-log)** — TD·설계서가 "무엇을·어떻게 할지"를 박제한다면, 이건 "실제로 어떻게 구현됐고 무엇이 돌아갔는지"의 날짜별 기록. 설계서처럼 living 아니고, ADR처럼 immutable 아님. **시점 기록** — 그 날 돌린 결과·발견·교정을 남김.

이후 entry는 별도 날짜·주제 파일로 추가.

---

## 1. Summary

TD-001이 확정한 세 주장:
1. 지속 봇-런너 프로세스가 Discord Gateway WebSocket을 유지하며 이벤트 수신
2. 이벤트마다 Claude Code CLI subprocess spawn 및 응답 수신
3. `claude --resume <session_id>`로 이벤트 간 맥락 보존 (Path A)

오늘 세 개 모두 **실제 Discord 왕복으로 실증**. 1·2는 본 세션에서 직접 확인, 3은 이전 기동(14:52~14:56)에서 연속 5회 resume_path=A로 정상 작동 관찰.

Discord에서 편집장이 `@노예1 ㅖ?` 같은 멘션 → 👀 reaction → typing 인디케이터 → Claude 응답 송신 전 과정 관찰됨.

---

## 2. 초기 TD 이후 실제 구현까지의 진화

본격 구현 전 TD-001·002·003이 Conditional Accept 상태였고, 그 위에서 편집장 피드백·실측 교정을 반영하며 설계가 수정·확장됐다. 주요 변경:

### 2.1 확장성 교정 — `discover_organts`

- 초기 코드: `supervisor/main.py`·`botrunner/app.py`에 Organt 이름 하드코딩 (`ORGANTS = ("editor", "researcher", "engineer")`)
- 편집장 원칙: **"편집장이 `organts/`만 건드는 것으로 시스템 동작이 보장되어야 한다"**
- 해결: `discover_organts(root)` — `organts/*/config.toml` 스캔으로 자식 리스트 자동 결정. argparse choices 제약 제거. Organt 추가·제거 시 코드·루트 파일 건드림 없음
- 참조: [설계서 §3.2 확장성 원칙](../design/02-components.md)

### 2.2 Organt 개체성 문서화

- 편집장 교정: **"Organt는 사람이야. 팔·다리 따로 보관하는 게 아니야"**
- 초기 내가 §5.1 페르소나 5 섹션 뼈대를 prescriptive 하게 박았음 → 편집장 영역 침범
- 해결: 설계서 §5.0 "Organt 개체성의 파일 표현" 신설. persona 구조·내용은 편집장 소관, 구현자 접근은 네 파일(`persona.md`·`config.toml`·`.env`·`session_id.txt`)에 한정. `archive/`·`memory/`·…은 opaque
- 참조: [설계서 §5.0·§5.2](../design/04-state.md) · [feedback_tectonic_organt_personhood](../../.claude/projects/-home-ssafy-workspace-Tectonic/memory/feedback_tectonic_organt_personhood.md) (나의 메모리)

### 2.3 구조 통합 — `organts/{name}/` 일원화

- 초기: `config/organt-*.toml` + `state/organt-*/` + `repos/{name}/tectonic-editorial/` 세 위치 분산
- 교정: `organts/{name}/` 하나에 persona·config·.env·session·archive 통합
- spec-03 §4.3 재해석: 자격증명·커밋 주체 분리 MUST, 작업 트리 격리 MUST 아님 → `repos/{name}/` 중복 삭제
- 참조: [TD-003 개정판](../td/TD-003.md), [설계서 §3.2](../design/02-components.md)

### 2.4 3층 설정 분리

- 초기: 루트 `.env`에 `DISCORD_TOKEN_EDITOR`·`GITHUB_TOKEN_EDITOR`·`DISCORD_GUILD_ID`·`GITHUB_REPO_OWNER` 등 혼재
- 편집장 지적: env에 팀 공용과 Organt별이 섞여 있으면 Organt 추가 시 루트 건드려야 함
- 교정:
  - **팀 공용 non-secret** → 루트 `tectonic.toml` (커밋)
  - **Organt 개별 non-secret** → `organts/{name}/config.toml` (커밋)
  - **Organt 비밀** → `organts/{name}/.env` (gitignore)
- 루트 `.env` 제거
- 참조: [설계서 §6.4](../design/05-external.md)

### 2.5 공통 작업공간 `workspace/`

- 초기: `organts/{name}/repo/tectonic-editorial/` 삼중 clone (각 Organt별 작업 트리)
- 편집장 지시: **"공통 작업공간은 root에 있고 여기서 주 작업이 이뤄질거임"**
- 교정: `workspace/tectonic-editorial/` 단일 clone (공유 작업 트리). 커밋 주체 구분은 subprocess env (`GIT_AUTHOR_*`·`GIT_COMMITTER_*`)로
- 참조: [설계서 §5.3](../design/04-state.md)

### 2.6 Lior Organt 정의 (편집장 산출물)

- 편집장이 `organts/Lior/` 내 persona·config·archive 직접 작성
- 이름 있는 인격체 접근 — "Lior" = 히브리어 "나의 빛"
- `display_name="편집장"`(역할) + `organt_name="Lior"`(인격) 분리 구조가 이 사용 사례와 맞아떨어짐
- 2대·3대 편집장이 다른 이름을 가져도 코드 수정 0 (확장성 원칙 §2.1 증명)
- archive/에 1대 편집장이 Lior에게 남긴 인계 문서 — 운영 산출물로 커밋

### 2.7 모델·성능 config + Discord 가시성 (실기동 직후 피드백)

편집장이 첫 Discord 기동 후 제기:

1. **Claude 모델·성능이 하드코딩** → Organt별 조절 불가
2. **봇 상태 불투명** → Discord UI에 수신·처리 중 표시 없음

교정:

1. `organts/{name}/config.toml`에 `[claude]` 섹션 — `model`·`max_turns`·`permission_mode` (모두 선택)
2. Discord 가시성:
   - 수신 즉시 `message.add_reaction("👀")` — 봇이 읽었다는 신호
   - Claude 처리 동안 `async with message.channel.typing():` — "Lior is typing..." 지속 표시

참조: [설계서 §4.2 가시성](../design/03-runtime.md), [§6.1.2 호출 포맷](../design/05-external.md), [§5.2.2 config schema](../design/04-state.md)

---

## 3. 검증 시나리오 결과

### V1 · supervisor spawn
**통과**. 증거 ([logs/botrunner-Lior.log](../../logs/botrunner-Lior.log)):
```
2026-04-23T15:09:50Z [INFO] [supervisor] starting
2026-04-23T15:09:50Z [INFO] [supervisor] discovered organts=['Lior']
2026-04-23T15:09:50Z [INFO] [supervisor] spawned organt=Lior pid=14041
2026-04-23T15:09:54Z [INFO] [botrunner organt=Lior] ready user=노예1#0332 id=... guilds=1
```

### V2 · Discord 온라인
**통과**. `ready` 로그에 Gateway 연결 + guilds=1 확인. Discord UI에서도 봇 온라인.

### V3 · 왕복 응답
**통과** (여러 차례). 예 (15:10:05~15:10:09):
```
event_queued channel=일반 author=dodojini qsize=1
claude_spawn cwd=.../workspace session_id=- resume_path=new model=default max_turns=- permission_mode=acceptEdits
session_saved session_id=73cb7f7c-d0bb-4837-be85-b22869afe9e4
discord_send channel=일반 bytes=9
```
편집장의 Discord 멘션 → 👀 reaction → typing 인디케이터 → 9바이트 응답 송신. 전 과정 4초.

### V4 · `--resume` 맥락 보존
**통과**. 두 층위에서 확인:

**구조 레벨**: 초기 기동(14:52~14:56)에서 `resume_path=A`로 연속 5회 정상 spawn:
```
14:53:30 claude_spawn ... session_id=44312b17-... resume_path=A
14:53:46 claude_spawn ... session_id=44312b17-... resume_path=A
14:56:01 claude_spawn ... session_id=44312b17-... resume_path=A
14:56:42 claude_spawn ... session_id=44312b17-... resume_path=A
```

**맥락 레벨**: 편집장이 Discord에서 연속 대화로 **맥락 이어짐을 직접 확인**. Lior가 이전 메시지를 참조하는 응답을 정상 생성.

중간에 cwd 변경(organts/editor/workspace → workspace/)으로 stale session이 exit 1 유발하는 현상 발견 — Claude Code CLI가 `~/.claude/projects/<cwd-hash>/` 구조로 세션 저장하기 때문. 해결: `organts/Lior/session_id.txt` 삭제 후 새 세션 시작. cwd가 고정된 이후로는 재현 없음.

### V5 · 자식 kill 시 supervisor 감지
Organt 하나뿐이라 의미 축소. 다른 Organt 추가 후 재검증.

### V6 · grace shutdown
**통과**. 15:10:21:
```
shutdown_signal signum=2
child_graceful organt=Lior pid=14041
shutdown_complete
```
Ctrl-C → SIGINT → 30초 내 자식 정상 종료 → supervisor 종료.

---

## 4. 현재 파일 지도

```
tectonic-infra/
├── botrunner/              Organt 봇-런너 (11 모듈)
├── supervisor/             얇은 supervisor (discover_organts 기반)
├── organts/
│   └── Lior/               편집장 산출물
│       ├── persona.md
│       ├── config.toml
│       ├── archive/        인계 문서
│       ├── .env.example
│       ├── .env            (gitignore, 실제 토큰)
│       └── session_id.txt  (gitignore, 73cb7f7c-...)
├── workspace/              공통 작업공간 (빈 상태, 향후 tectonic-editorial clone 장착)
├── tectonic.toml           팀 공용 설정
├── logs/
│   ├── supervisor.log
│   ├── botrunner-Lior.log
│   └── botrunner-Lior.stdout.log
└── docs/                   TD·설계서·ops·impl-log
```

---

## 5. 미해결·후속 후보

우선순위는 편집장 판단 영역. 후보:

- **Path B fallback 구현** — 이번 V4 디버깅이 보여준 현실적 필요. `--resume` 실패(cwd 변경·세션 만료) 시 `recent_context.jsonl`에서 최근 맥락을 새 세션에 재주입. 설계서 §4.4 / §7.3.2에 명세 있음
- **GitHub 통합** — `workspace/tectonic-editorial/` 실제 clone + Claude의 `gh` CLI 호출 검증. 이거까지 되면 Stage 2~5 파이프라인 실기동 가능
- **recent_context.jsonl 기록** — Path B 재료 + 관찰 가능성 강화 (spec-00 원칙 3)
- **ClaudeExecError의 stderr 로깅 개선** — 오늘 V4 디버깅 시 exit_code만 보고 원인 추측해야 했음. [discord_client.py:102-108](../../botrunner/discord_client.py#L102-L108) 의 error 로그에 `e.stderr[:500]` 추가
- **추가 Organt** — 편집장 산출물(리서처-라이터·인터랙티브 엔지니어 페르소나) 도착 시 즉시 `organts/{name}/`으로 추가. 코드 변경 0
- **매뉴얼·spec → tectonic-editorial 이관** — 현재 `docs/menual`·`docs/spec`이 인프라 레포에 있음. TD-003에 따라 운영 레포로 이관 필요

---

## 6. TD-001 판정

"핵심 런타임 검증" 스코프의 세 주장:
- **주장 1 (지속 Gateway 수신)** — 실증 ✓ (V1·V2)
- **주장 2 (이벤트별 CLI spawn)** — 실증 ✓ (V3)
- **주장 3 (`--resume` 맥락 보존)** — 구조·맥락 양 레벨 실증 ✓ (V4 편집장 Discord 직접 확인)

**TD-001 완전 통과**. 다음 구현 사이클로 진입 가능.

---

*2026-04-23 구현자 기록. 다음 entry는 별도 날짜·주제 파일로 추가.*

# 구현 설계서 §2 · 기술 스택과 근거

**전제**: TD-001·002·003 Accepted

---

## 2.1 확정 스택 요약

| 항목 | 선택 | 버전 | 근거 TD |
|------|------|------|--------|
| OS | Linux (WSL2 또는 native) | kernel 5.15+ | spec-00 §4.3 로컬 실행 |
| 파이썬 | CPython | 3.11+ | TD-002 |
| Discord 라이브러리 | discord.py | 2.3+ | TD-002 |
| Discord 전송/수신 주체 | 봇-런너 (I/O 단독 소유) | — | TD-002 (e) |
| Claude | Claude Code CLI | 최신 (claude login 구독) | TD-001 + spec-03 §2.2 |
| Claude 세션 재개 | `claude --resume <session_id>` | — | TD-001 |
| GitHub 접근 | `gh` CLI (Claude 세션 내 Bash tool에서 호출) | 2.40+ | TD-002 (c) |
| git | git CLI | 2.40+ | 표준 |
| 로컬 상태 저장 | 파일시스템 + Markdown + JSON + JSONL | — | TD-002 (d) |
| 설정 파일 | TOML | — | Python 3.11 stdlib `tomllib` |
| 프로세스 슈퍼바이저 | 자체 구현 (Python) | — | spec-01 §2.1 얇은 슈퍼바이저 |
| 로깅 | Python `logging` + 파일 + stdout | — | 12-Factor §XI |
| 의존성 관리 | `pyproject.toml` + `pip install -e .` | — | PEP 517·518 |

---

## 2.2 Python 의존 라이브러리 (`requirements.txt` / `pyproject.toml`)

```
discord.py==2.3.2
python-dotenv==1.0.1
tomli==2.0.1  ; python_version < "3.11"
```

Python 3.11+에서는 `tomllib`가 표준 라이브러리. 이하에서만 `tomli` 폴백. 실제 타겟은 3.11+이므로 `tomli`는 방어용.

**의도적으로 넣지 않은 것**:
- `PyGithub` — TD-002 (c) 기각 이유 참조. Claude 세션이 `gh` CLI 호출
- `sqlalchemy`·DB 드라이버 — TD-002 (d) 기각 이유 참조
- MCP 관련 라이브러리 — TD-002 (b) MCP Discord 기각, GitHub는 `gh` CLI
- `aiohttp`·`httpx` — Discord/Claude 호출 외 별도 HTTP 클라이언트 필요 없음

---

## 2.3 외부 도구 (PATH에 설치되어야 함)

```
claude         # Claude Code CLI. `claude login` 완료 필수
gh             # GitHub CLI. `gh auth login` 완료 필수 (Organt별 토큰은 env로 오버라이드)
git            # GitHub 동작의 저수준 경로
python3.11     # 또는 3.12·3.13. python --version으로 확인
```

설치 확인 명령 (운영 체크리스트에 포함):

```bash
claude --version
gh --version
git --version
python3 --version
```

---

## 2.4 스택 선택 근거 요약 (TD 참조)

본 섹션은 TD의 근거를 재진술하지 않고 포인터만 남긴다. 편집장 가이드 "spec 베끼기" 금지의 TD 버전 — 각 선택의 "왜"는 TD를 읽는다.

- **Python 3.11+**: TD-002 §고려했던 대안 (a). Node/Go/Bash 기각 근거 포함
- **discord.py**: TD-002 §고려했던 대안 (b). discord.js/nextcord/MCP Discord 기각 근거
- **`gh` CLI**: TD-002 §고려했던 대안 (c). PyGithub/MCP GitHub 기각 근거
- **파일시스템 상태**: TD-002 §고려했던 대안 (d). SQLite/YAML 기각 근거
- **봇-런너 I/O 단독 소유**: TD-002 §고려했던 대안 (e). Claude MCP 경로 기각 근거

---

## 2.5 왜 이 조합이 spec의 원칙을 동시에 만족하는가

각 스택 선택이 spec 원칙 체크를 통과하는 지점:

- **spec-00 원칙 2 (컨텍스트 격리)**
  - Python 별도 프로세스 3개 → 메모리 격리
  - Organt별 `.env` 변수 → 자격증명 격리
  - `organts/{name}/` 분리 → 파일 시스템 격리 (한 Organt = 한 디렉토리)
- **spec-00 원칙 3 (관찰 가능성)**
  - stdout 로깅 → `journalctl` 또는 `tail -f`로 실시간 관찰
  - `gh` CLI → shell 레벨 호출 기록
  - git 커밋 → 모든 상태 변화 git log
- **spec-00 원칙 4 (재시작 가능성)**
  - session_id 파일 저장 → Path A 보장
  - recent_context.jsonl → Path B fallback
- **spec-03 §2.2 (API 키 MUST NOT)**
  - Claude Code CLI만 사용 → `claude login`의 구독 credential 경로
  - Anthropic SDK 계열 라이브러리 도입 안 함

---

## 2.6 미래 재평가 항목 (v0.2 ADR 대상)

본 설계서 영역이 아니지만 명시적으로 남겨둠. 편집장 가이드 "미래 계획 섞지 말 것"에 따라 본문엔 구현 방침만 쓰고 재평가 조건은 여기 한 곳에 모음.

- Claude Max 5x 동시성 한도 도달 → 20x 업그레이드 ADR (TD-001 R1 참조)
- Organt 수 증가 (팩트체커 등) → 봇-런너 템플릿 재검토
- 메트릭/대시보드 필요 → 로그 파이프라인 설계
- 컨테이너화 → Dockerfile + compose

위 조건이 실제 관찰되기 전까지는 본 스택 유지.

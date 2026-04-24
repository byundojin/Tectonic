# 구현 설계서 §1 · 개요

**문서 상태**: v0.1 Living. 실제 운영 중 발견되는 것 지속 반영. 중대 변경은 TD로 박제 후 반영.
**작성자**: 구현자
**전제 TD**: TD-001, TD-002, TD-003 (모두 Accepted 전제)

---

## 1.1 무엇을 만드는가

Tectonic 시스템은 세 Organt(편집장·리서처-라이터·인터랙티브 엔지니어)가 Discord와 GitHub만으로 협업하여 웹 아티클을 제작할 수 있도록 하는 인프라다. 본 설계서는 spec-00~04가 규정하는 것을 **구체 코드·파일·명령어**로 실현한 방식을 기술한다.

**구성**:
- 1 슈퍼바이저 프로세스 (`supervisor/main.py`)
- 3 봇-런너 프로세스 (`botrunner/app.py` × 3, 각각 다른 Organt 설정)
- 각 봇-런너는 이벤트마다 Claude Code CLI(`claude --resume ...`)를 자식 프로세스로 spawn
- 운영 저장소 `tectonic-editorial` (팀 공유 상태)를 각 봇-런너가 자기 작업 디렉토리에 clone
- 모든 프로세스가 WSL2 Linux 단일 머신에서 실행

**실행 흐름 한 줄 요약**:
> supervisor가 3 봇-런너를 spawn → 봇-런너가 Discord Gateway에 연결 → 자기 대상 이벤트 수신 시 Claude CLI에 prompt 전달 → stdout으로 받은 응답을 Discord에 송신

---

## 1.2 읽는 순서

```
TD-001·002·003   →   본 설계서 §1~§7   →   운영 체크리스트
(근본 결정)         (구체 실현)          (러너블 절차)
```

spec은 규정이고 설계서는 실현이다. 상충하면 **spec이 우선**. 설계서 작성 중 spec 위반 의심이 있으면 편집장에 에스컬레이션한다 (편집장 지시 "spec 위반이면 멈춰").

---

## 1.3 spec ↔ 설계서 매핑 표

spec의 MUST 조항 각각이 본 설계서 어느 지점에서 만족되는지 매핑. 매핑 없는 MUST 조항이 있으면 설계서가 불완전하다는 증명용.

### spec-00 Overview

| spec 조항 | MUST 내용 | 설계서 섹션 |
|-----------|----------|------------|
| §3 원칙 1 | 유기성 > 자동화. 다음 Organt 자동 호출 금지 | §4 런타임 흐름 — Discord 멘션이 유일한 wake-up 경로 |
| §3 원칙 2 | 컨텍스트 공유 금지. Discord·GitHub·팀 컨텍스트 3경로만 | §3 별도 프로세스 · §5 층위 A 격리 |
| §3 원칙 3 | 상태·실패 표면화 | §7 예외·실패 Discord 알림 · §3 로그 수집 |
| §3 원칙 4 | 재시작 가능성 (Path A·B) | §7.3 재시작 흐름 · §5 session_id 보존 |
| §3 원칙 5 | MVP 최소, 확장은 요청 | 본 설계서 전반 — §2 선택이 좁고 확정됨 |
| §4.1 | Max 5x 구독 | §2 Claude CLI가 `claude login` credential 사용 |
| §4.2 | Discord가 유일 동시적 채널 | §3 봇-런너 간 IPC 없음 |
| §4.3 | 로컬 머신 실행 | §2 Python + systemd/supervisor 로컬 |
| §4.4 | 세션은 호출 시에만 활성 | §4 이벤트마다 CLI spawn·종료 |
| §5 | 제공 5기능 (Runtime·Discord·GitHub·State·Observability) | §2~§7 각각 대응 |

### spec-01 Architecture

| spec 조항 | MUST 내용 | 설계서 섹션 |
|-----------|----------|------------|
| §2.1 | Supervisor = 생명주기 관리자, 통신 중계 없음 | §3 `supervisor/main.py` — spawn·waitpid만 |
| §2.1 | 자동 재시작은 MAY. MVP 수동 판단 | §7 crash 시 로그 + 수동 결정, auto-restart 없음 |
| §2.2 | Organt 책임: 페르소나 유지·이벤트 반응·자격증명 독립 | §2 `botrunner.persona` · §4 이벤트 루프 |
| §2.3 | Organt별 Discord·GitHub 독립 자격증명 | §6 `.env`의 Organt별 토큰 변수 |
| §2.4 | 각 Organt 로컬 상태, 타 Organt 접근 금지 | §5 `organts/{name}/` 디렉토리 분리 + 파일 권한 + 코드상 타 Organt 경로 접근 부재 |
| §3.1 | 중앙 오케 금지 | §4 슈퍼바이저는 메시지 라우팅 하지 않음 |
| §3.2 | 공유 상태 3경로 | §5 (A) `organts/{name}/` (B) `organts/{name}/repo/tectonic-editorial/` (C) Discord |
| §3.3 | 실패 Discord 표면화 | §7 try/except·Discord 알림 |

### spec-02 Organt Behavior

| spec 조항 | MUST 내용 | 설계서 섹션 |
|-----------|----------|------------|
| §2.1 | 자기 대상 Discord 이벤트 반응 | §4 봇이 `on_message`에서 자기 멘션 필터 |
| §2.1 | 타 Organt 대화·자기 메시지 무시 | §4 필터 조건 코드 |
| §2.3 | 자율 스케줄링 금지 | §4 타이머·cron 도입하지 않음 |
| §3.1 | 타 Organt 직접 호출 금지 | §3 봇-런너 간 IPC 없음 (구조적 금지) |
| §3.3 | 자율 스케줄링 금지 (재진술) | §4 이벤트 루프 외 wake-up 없음 |
| §4.1 | 시작 시 페르소나 로드·외부 준비·복원 | §4.1 startup 시퀀스 |
| §4.2 | 순차 처리 SHOULD | §4 단일 이벤트 큐 + mutex |
| §4.3 | Path A 재개 / Path B fallback | §7.3 session_id 파일 + 실패 시 recent_context.jsonl 재주입 |
| §4.3 | 어느 경로 택했는지 로그로 드러남 | §7 로그 포맷에 "resume_path: A\|B" 포함 |
| §4.4 | 종료 시 세션 연속성 저장 | §7.4 SIGTERM 핸들러 |
| §5.1 | 페르소나 내용 5항목 | §5 페르소나 파일 템플릿 |
| §5.3 | 페르소나 정적. 운영 중 수정 금지 | §4 startup에서만 읽기 |
| §6.1 | 컨텍스트 한계 표면화 | §7 Claude 응답 에러 감지 → Discord 알림 |
| §7.1 | Discord 실패 시 안전한 종료 | §7.2 Discord 연결 실패 시 exit(1) |
| §7.2 | 이벤트 처리 예외 Discord 알림 + 생존 | §7.1 try/except → Discord + continue |

### spec-03 External Boundaries

| spec 조항 | MUST 내용 | 설계서 섹션 |
|-----------|----------|------------|
| §2.2 | Claude API 키 경로 MUST NOT | §2·§6 `claude` CLI만 사용 |
| §2.3 | 세션 독립·동시 운영·각자 resume | §5 session_id 분리 저장 · §4 CLI spawn 격리 |
| §2.5 | Sub-agent 기능 금지 | §6 `claude` CLI 호출 시 sub-agent 옵션 미사용 |
| §3.2 | Organt별 독립 Discord 봇 | §6 `.env` DISCORD_TOKEN_{EDITOR,RESEARCHER,ENGINEER} |
| §3.3 | 편집장만 Administrator 권한 | §6 Discord 서버 세팅 절차(운영 체크리스트) |
| §3.5 | Discord 쓰기·조회 능력 | §6 discord.py API 매핑 |
| §3.7 | Discord 실패 시 안전 종료 | §7.2 |
| §4.3 | Organt별 독립 GitHub 자격증명 | §6 `.env` GITHUB_TOKEN_{EDITOR,RESEARCHER,ENGINEER} |
| §4.4 | GitHub 파일·커밋·push·pull 능력 | §6 `gh` CLI 호출 경로 |
| §4.5 | 커밋 주체 Organt 식별 | §6 Organt별 `git config user.name/email` |
| §4.7 | GitHub 실패 Discord 알림 | §7.1 |
| §5 | 자격증명 저장소 커밋 금지 | §5 `.gitignore`에 `.env` |

### spec-04 State Model

| spec 조항 | MUST 내용 | 설계서 섹션 |
|-----------|----------|------------|
| §1 | 상태 3층 분리 | §5 A/B/C 디렉토리 매핑 |
| §1 | 각 층위 서로 다른 저장 수단 | §5 (A) FS (B) git repo (C) Discord |
| §2.2 | 층위 A 담는 것: 페르소나·세션 연속성·히스토리 | §5 `organts/{name}/` 스키마 |
| §2.4 | 층위 A 타 Organt 접근 금지 | §5 파일 시스템 권한 + 별도 프로세스 |
| §2.5 | A→A 직접 공유 금지 | §3 봇-런너 간 파일 경로 참조 안 함 |
| §3.2 | 층위 B 담는 것 | §5 `tectonic-editorial/` 디렉토리 |
| §3.3 | 의미 단위 디렉토리 | TD-003 §팀 저장소 구조 |
| §3.5 | 불변 산출물 (ADR·Lock·발행본) | 운영 영역 — 설계서에서 파일 규약만 보장 |
| §3.6 | 자동 커밋 금지 | §4 봇-런너가 자동 commit 안 함. Claude CLI 내 도구 호출이 커밋 |
| §4.3 | 층위 C 휘발성 전제 | §5 Discord 메시지에 의존하지 않음 (중요 정보는 B로 박제) |
| §6.1 | 이동 경로 4종 | §4 흐름에서 C→B·B→A·A→B 모두 Organt 의식적 행위 |
| §6.2 | 금지 이동 (A→A, A→C 자동, B→A 자동) | §3 구조적으로 해당 경로 없음 |
| §6.3 | 이동 관찰 가능 | §6 `gh`·git 커밋 로그, §7 로그 표면화 |

---

## 1.4 매핑 표의 의미

위 표에서 **설계서 섹션이 비어 있는 spec MUST 조항이 있으면 설계서가 불완전하다**. 편집장 검토 시 이 표를 역방향으로 사용 — spec 조항 하나씩 읽으며 "이게 어디서 실현되지?"를 체크.

본 시점(v0.1 초안)에서 매핑되지 않는 MUST 조항은 발견되지 않았다. 향후 spec이 개정되면 본 표도 동기화한다.

---

## 1.5 이 문서가 다루지 않는 것

- **편집 결정·콘텐츠** — Organt 소관 (spec-00 §6)
- **아티클 배포 파이프라인** — GitHub push 이후 정적 사이트 빌드·CDN은 시스템 경계 밖 (spec-00 §1.2)
- **v0.2 이후 확장** — 컨테이너화·관찰 대시보드 등은 추후 ADR 대상 (spec-01 §6)
- **Organt 페르소나 내용** — 편집장 산출물 (spec-02 §5 규정, 작성 주체 편집장)

---

## 1.6 문서 내 참조 규약

- spec 참조: `spec-NN §X.Y`
- 매뉴얼 참조: `매뉴얼 NN §X`
- TD 참조: `TD-NNN §X`
- 본 설계서 내부 참조: `§N.M` (예: "§4.1 startup")
- 외부 공식 문서: 인라인 링크

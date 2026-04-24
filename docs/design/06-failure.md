# 구현 설계서 §7 · 실패·재시작 처리

**전제**: §1~§6 선행. 본 섹션은 spec-00 원칙 3·4의 구체 실현과 spec-02 §7 페일 모드의 코드 단위 번역.

---

## 7.1 예외 처리 일반 원칙

**원칙** (spec-02 §7.2 / spec-00 원칙 3):

1. 예외를 삼키지 않는다 (MUST NOT)
2. 가능하면 Discord에 표면화 (MUST)
3. 프로세스는 가능한 한 살아 있는다 (SHOULD) — 다음 이벤트 처리를 위해

### 7.1.1 이벤트 처리 중 예외 — 구체 코드 패턴

```python
async def handle_message(message):
    try:
        await _handle_message_inner(message)
    except asyncio.TimeoutError:
        logger.error(f"event timeout organt={organt} event_id={mid}")
        await safe_notify_discord(
            message.channel,
            f"처리 중 timeout 발생 (10분 초과). 이벤트 건너뜀."
        )
    except ClaudeExecError as e:
        logger.error(f"claude exec failed: {e}", exc_info=True)
        await safe_notify_discord(
            message.channel,
            f"Claude 실행 실패: {type(e).__name__}. 다시 시도하려면 같은 요청을 재전송."
        )
    except discord.HTTPException as e:
        logger.error(f"discord send failed: {e}", exc_info=True)
        # Discord 알림 자체가 실패 — 로그만 남김
    except Exception as e:
        logger.error(f"unhandled exception: {e}", exc_info=True)
        await safe_notify_discord(
            message.channel,
            f"처리 중 예상치 못한 오류: {type(e).__name__}. 편집장 확인 요청."
        )
```

`safe_notify_discord`는 Discord 송신 자체가 실패해도 예외 재발생 없이 로그만 남김 — 핸들러 안에서 2차 예외 방지.

### 7.1.2 로그 포맷

```
{timestamp} [level] [botrunner organt={name}] {event_type} {key}={value} ...
```

예:
```
2026-04-22T14:32:01.123Z [ERROR] [botrunner organt=editor] event_timeout event_id=abc123 duration=600.1s
2026-04-22T14:32:05.456Z [INFO]  [botrunner organt=editor] claude_spawn session_id=xyz789... cwd=organts/editor/workspace
2026-04-22T14:33:45.789Z [INFO]  [botrunner organt=editor] discord_send channel=pitches/A-001 bytes=1532
```

grep 용이성을 위해 `key=value` 포맷. 파싱 필요 시 `awk -F'=' '{print $2}'` 등으로 추출.

### 7.1.3 로그 파일

| 파일 | 내용 | 회전 |
|------|-----|------|
| `logs/supervisor.log` | supervisor 이벤트 | 10MB rotate, 5 backup |
| `logs/botrunner-{name}.log` | 해당 봇-런너 모든 로그 | 10MB rotate, 5 backup |

Python `logging.handlers.RotatingFileHandler`로 구현. 동시에 stdout으로도 출력 (12-Factor §XI).

---

## 7.2 외부 접근 실패 대응 (spec-02 §7.1)

### 7.2.1 Discord 연결 실패

**자가 알림 불가능** — Discord로 실패를 알릴 수 없음.

대응:
1. 로그에 상세 기록 (stack trace, 재시도 이력)
2. discord.py 내부 재연결 5회 실패 → `on_disconnect` 후 `bot.close()`
3. 봇-런너 프로세스 `exit(1)` — **좀비 상태로 남지 않는다 (spec-02 §7.1)**
4. supervisor가 자식 종료 감지 → 로그
5. 타 Organt가 해당 Organt의 Discord 부재로 상황 인지 (spec-01 §3.3 대체 경로)
6. 편집장 Organt가 살아 있으면 회장에게 Discord로 보고

**재기동 결정**: spec-01 §2.1 자동 재시작 MAY, MVP는 수동. 회장 또는 구현자가 supervisor에 재시작 신호 전달(수동).

### 7.2.2 Claude CLI 실패

**자가 알림 가능** — Discord 연결이 살아 있는 한 봇-런너가 알림.

실패 종류:
- `subprocess` 실행 자체 실패 (binary 없음, PATH 오류) → exit(2) 수준
- Claude 응답에 에러 반환 (쿼터 한도, 컨텍스트 초과) → stdout JSON의 error 필드
- 타임아웃 (10분 초과)

대응:
1. 에러 메시지를 Discord 해당 스레드에 송신 (§7.1.1)
2. 로그에 stdout·stderr 보존
3. 봇-런너는 계속 운영 — 다음 이벤트 기다림
4. 반복 실패(연속 3회) 시 해당 Organt의 페르소나·세션 점검을 편집장에 알림

### 7.2.3 GitHub 실패

- `gh`/`git` 명령 실패는 Claude의 Bash tool이 non-zero exit 감지
- Claude가 에러를 읽고 Discord로 상황 보고하도록 페르소나가 유도:
  ```
  GitHub 작업 실패 시:
  1. 에러 메시지 그대로 Discord에 공유
  2. 재시도 여부 판단
  3. 반복 실패 시 편집장에 에스컬레이션 (매뉴얼 05)
  ```

### 7.2.4 Claude Max 동시성 한도 도달 (TD-001 R1)

- 증상: `claude` CLI 응답이 "rate limit" 에러
- 감지: stdout JSON의 에러 필드 파싱
- 대응:
  1. 해당 이벤트 처리 지연 — 60초 후 재시도 (1회만)
  2. 재시도 실패 시 Discord에 보고: "Max 구독 한도 도달. 업그레이드 요청 필요"
  3. 편집장 Organt가 회장에게 20x 업그레이드를 ADR로 제안 (spec-00 §4.1)

---

## 7.3 재시작 흐름 구현 (spec-02 §4.3)

§4.4에서 이미 Path A/B 규정. 여기서는 **실패 시 경로 전환** 로직 상세.

### 7.3.1 Path A 실행·실패 판정

```python
def try_resume(session_id, prompt):
    result = subprocess.run(
        ["claude", "--resume", session_id, "-p", prompt, "--output-format", "json"],
        ...
    )
    if result.returncode == 0:
        data = json.loads(result.stdout)
        if "error" not in data:
            logger.info(f"resume_path=A session_id={session_id}")
            return data["result"], data["session_id"]
    
    # 실패: stderr 분석
    if "session not found" in result.stderr.lower():
        logger.warning(f"session {session_id} not found, falling back to Path B")
        return None  # → Path B
    
    # 다른 에러 (권한·네트워크) → Path B 시도 안 하고 에러 처리
    raise ClaudeExecError(result.stderr)
```

### 7.3.2 Path B 실행

```python
def fallback_path_b(prompt):
    recent = state.load_recent_context(n=50)
    fallback_prompt = (
        f"[과거 맥락 재주입 시작]\n"
        f"{format_events(recent)}\n"
        f"[과거 맥락 재주입 끝]\n\n"
        f"위는 이전 세션의 최근 이벤트 요약입니다. 참고하되 중복 응답하지 마세요.\n"
        f"현재 응답해야 할 입력은 아래 하나뿐입니다.\n\n"
        f"[현재 입력]\n{prompt}\n"
    )
    
    result = subprocess.run(
        ["claude", "-p", fallback_prompt, "--output-format", "json", ...],
        ...
    )
    data = json.loads(result.stdout)
    new_session_id = data["session_id"]
    state.save_session_id(new_session_id)
    logger.info(f"resume_path=B fallback_context_n=50 new_session_id={new_session_id}")
    return data["result"], new_session_id
```

**중복 응답 방지** (spec-02 §4.3 MUST NOT): 재주입 prompt에 "과거 맥락은 참고, 중복 응답 금지" 명시.

### 7.3.3 session_id 쓰레기 정리 (v0.2 대상)

MVP에선 session_id가 무효가 돼도 자동 삭제하지 않음. 수동 처리:
- 무효 session_id가 계속 Path B 트리거 → 로그에서 발견
- 운영자가 `organts/{name}/session_id.txt` 수동 삭제

자동 정리는 v0.2 ADR 대상.

---

## 7.4 종료 신호 처리

### 7.4.1 봇-런너

```python
import signal

def setup_signal_handlers(bot):
    loop = asyncio.get_event_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, lambda: asyncio.create_task(graceful_shutdown(bot)))

async def graceful_shutdown(bot):
    logger.info("shutdown signal received")
    # 현재 이벤트 처리 완료 대기 (최대 10초)
    try:
        await asyncio.wait_for(event_queue.join(), timeout=10)
    except asyncio.TimeoutError:
        logger.warning("queue drain timeout, forcing shutdown")
    
    # session_id·recent_context flush
    state.flush()
    
    # Discord 연결 해제
    await bot.close()
    logger.info("shutdown complete")
```

### 7.4.2 supervisor

```python
import signal, os, time

children = {}  # {name: Popen}

def shutdown_all():
    for name, proc in children.items():
        logger.info(f"sending SIGTERM to {name}")
        proc.terminate()
    
    deadline = time.time() + 30
    for name, proc in children.items():
        remaining = max(0, deadline - time.time())
        try:
            proc.wait(timeout=remaining)
        except subprocess.TimeoutExpired:
            logger.warning(f"{name} did not exit gracefully, sending SIGKILL")
            proc.kill()
            proc.wait()

signal.signal(signal.SIGTERM, lambda *_: shutdown_all() or sys.exit(0))
signal.signal(signal.SIGINT, lambda *_: shutdown_all() or sys.exit(130))
```

---

## 7.5 관찰 가능성 체크리스트 (spec-00 원칙 3)

시스템이 **조용히** 실패할 수 있는 경로를 먼저 나열하고 각 방어를 명시.

| 잠재 조용한 실패 | 방어 |
|----------------|-----|
| 이벤트 큐 오버플로 | maxsize 초과 시 Discord 알림 + 로그 |
| Claude stdout 파싱 오류 | try/except + stdout raw 덤프 로그 |
| discord.py 내부 재연결 실패 후 좀비 | `on_disconnect` → `bot.close()` → exit(1) |
| session_id 파일 쓰기 실패 (디스크 꽉참) | logging.error + Discord 알림 |
| 페르소나 파일 누락 | startup에서 즉시 exit(2) + 로그 |
| 봇 토큰 잘못됨 | discord.py `LoginFailure` → exit(1) + 로그 |
| 동시성 한도 도달 (Claude Max) | stdout JSON 에러 파싱 → Discord 알림 |
| Organt가 타 Organt 파일 실수로 접근 | 코드 레벨에 그런 경로 존재하지 않음 (§3.4) |
| 핸드오프 이벤트 놓침 (Discord 재연결 중) | discord.py가 일부 redeliver, 놓친 것은 `message.history`로 재조회 가능 |

---

## 7.6 MVP에서 하지 않는 것 (spec-01 §6 / 편집장 가이드 "미래 계획 섞지 말 것")

명시적으로 범위 밖:

- **자동 재시작**: supervisor는 자식 crash 시 로그만 남김. 수동 재시작
- **메트릭 수집**: Prometheus·StatsD 등 도입 안 함
- **알림 채널 다양화**: 실패 알림은 Discord만. Slack·PagerDuty 등 없음
- **백업**: `state/`·로그의 백업 정책 없음. 필요 시 운영자 수동 복사
- **로그 중앙화**: 로컬 파일만. 원격 로그 수집기 없음
- **분산 트레이싱**: 단일 머신이라 불필요

위 각 항목은 spec-00 원칙 5(MVP 최소)에 따른 의식적 배제. 필요가 드러나면 ADR.

---

## 7.7 운영자의 개입 지점

운영 중 사람이 판단해야 할 지점 — 시스템이 자동으로 결정하지 않음:

1. 봇-런너 crash 시 재시작 여부
2. Claude Max 한도 반복 도달 시 업그레이드
3. session_id 쓰레기 정리
4. 토큰 누출 의심 시 revoke·재발급
5. 페르소나 개정 (편집장 Organt 소관, 구현자 영역 밖)
6. Organt 추가·제거 (ADR 선행 필수, spec-01 §2.2)

→ 운영 체크리스트 문서에서 각 개입 절차 구체화.

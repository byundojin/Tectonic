# 구현 설계서 §4 · 런타임 흐름

**전제**: §1~§3 선행. 본 섹션은 spec-02 §4 라이프사이클의 구체 구현.

---

## 4.1 시작 (Startup) 시퀀스

### supervisor 시작

```
$ python -m supervisor.main
```

1. `.env` 로드 (`python-dotenv`)
2. `discover_organts(root)` 호출 — `organts/` 하위에서 `config.toml`이 있는 서브디렉토리 이름을 수집. 하드코딩 리스트 없음.
3. 시작 로그: `[supervisor] discovered organts=['editor', 'researcher', 'engineer']`
4. 발견된 각 Organt별 봇-런너를 `subprocess.Popen`으로 spawn
   - `python -m botrunner.app --organt {name}`
   - stdout/stderr → `logs/botrunner-{organt}.log` (line-buffered)
5. spawn 로그: `[supervisor] spawned organt=editor pid=XXXX` (각 Organt마다)
6. 이후 `waitpid` 루프 (§7)

발견 Organt 0개인 경우: `[supervisor] no_organts_found dir=...` + `exit 2`.

### 봇-런너 시작 (각 Organt)

```
1. 자기 --organt 인자 파싱 (choices 제약 없음, config 유효성으로 검증)
2. organts/{name}/config.toml 로드
3. .env에서 자기 몫의 자격증명 로드
   - DISCORD_TOKEN_{NAME_UPPER}
   - GITHUB_TOKEN_{NAME_UPPER}
4. organts/{name}/ 디렉토리 존재 확인, workspace/ 없으면 생성
5. persona.py: persona.md 읽기 (없으면 startup 실패 → exit(2))
6. session.py: session_id.txt 읽기
   - 있음 → session_id 보유 상태로 진입 (Path A 후보)
   - 없음 → 새 세션 플래그 (첫 이벤트에서 Claude CLI가 session_id 발급)
7. logging_config: 파일 + stdout 핸들러 세팅
8. discord_client.py: discord.py Bot 인스턴스 생성, 핸들러 등록
9. bot.run(DISCORD_TOKEN) — Gateway WebSocket 연결
10. on_ready 발동 → 시작 완료 로그: `[botrunner name=editor] ready`
```

시작 실패 시 `logging`으로 에러 기록 후 `exit(N)` (spec-02 §4.1 시작 실패 표면화).

**exit code 규약**:
- `0`: 정상 종료
- `1`: Discord 연결 실패 (자가 알림 불가) — spec-03 §3.7
- `2`: 설정/페르소나 누락
- `3`: 기타 치명적 예외
- `130`: SIGINT로 종료

---

## 4.2 운영 (Running) — 이벤트 루프

### 자기 대상 이벤트 감지 (spec-02 §2.1)

`event_filter.is_for_self(message)` 판정 기준 (OR):

1. **멘션**: `bot.user in message.mentions`
2. **역할 태그**: 메시지 본문에 `@역할` 키워드 포함, 역할 이름이 자기 Organt 이름과 매칭 (예: 편집장 봇이면 "@편집장")
3. **핸드오프**: `#handoffs` 채널에서 `다음 Owner: @역할` 라인이 자기 역할
4. **스레드 컨텍스트**: 자기가 이미 참여 중인 스레드에서의 멘션 확장 (매뉴얼 03 §2 Living First Post)

필터 통과 조건 **모두** NOT:

- `message.author == bot.user` (자기 메시지)
- `message.author.bot and message.author != target_chairman_user_id` (다른 봇이되 회장 계정은 예외)

### Discord 가시성 (수신·처리 인디케이터)

자기 대상 이벤트 수신 시:

1. **👀 reaction 즉시 추가** — `message.add_reaction("👀")`. 봇이 글을 읽었다는 신호. 큐 처리 전·실패 여부와 무관하게 표시.
2. **처리 중 typing 인디케이터** — `_handle_message`의 Claude 호출을 `async with message.channel.typing():` 블록으로 감쌈. discord.py가 10초 간격 자동 갱신하여 spawn이 수 분 걸려도 "Lior is typing..." 지속.
3. **완료 표시** — 응답 메시지 송신이 완료 신호. 별도 ✅ reaction은 노이즈라 생략.

Reaction·typing 실패는 본 처리에 영향 없음 (HTTPException 삼킴).

### 순차 처리 (spec-02 §4.2 SHOULD)

봇-런너는 `asyncio.Queue(maxsize=10)`에 이벤트를 쌓고 **단일 워커**가 순차 처리.

```python
async def event_worker():
    while True:
        message = await event_queue.get()
        try:
            await handle_message(message)
        except Exception as e:
            await notify_discord_failure(e)
        finally:
            event_queue.task_done()
```

- 동시 처리하지 않음 (자원 경합·상태 충돌 회피)
- 큐 오버플로 시 → Discord에 "부하 초과, 이벤트 드롭" 알림 + 로그 (spec-00 원칙 3)

### 이벤트 → Claude CLI 호출

`handle_message(message)` 흐름:

```
1. prompt 구성
   - 시스템 컨텍스트: persona.md 내용
   - 팀 저장소 경로: repos/{organt}/tectonic-editorial/ (Claude가 cwd로 사용)
   - 이벤트 요약: 채널·발신자·본문
   - 이전 세션 힌트: session_id 있으면 "이어서 작업" 신호

2. recent_context.jsonl에 이벤트 append (Path B 재료)

3. claude_exec.run(prompt, session_id, cwd) 호출
   내부: subprocess.run([
       "claude",
       "--resume", session_id,       # 없으면 --resume 인자 생략
       "-p", prompt,
       "--output-format", "json",    # 구조화된 출력
       "--permission-mode", "acceptEdits"  # §7 권한 재승인 이슈 대응
     ],
     cwd="repos/{organt}/tectonic-editorial/",
     env={...GITHUB_TOKEN 등},
     timeout=600,  # 10분
     capture_output=True
   )

4. stdout JSON 파싱 → response_text, new_session_id
   - session_id 새로 발급됐으면 session.py에 저장 (첫 이벤트 후)

5. Discord 송신
   - 2000자 미만: 단일 메시지
   - 초과: 메시지 분할 또는 파일 업로드 (discord.py File)

6. 로그: [event_id=... organt=... duration=... resume_path=A|B]
```

**수치 근거**:
- `timeout=600`: 10분. 편집·리서치 작업은 수 분 단위 가능. 10분 초과는 hang 간주 (spec-02 §6.1 컨텍스트 한계 근접 신호 가능성)
- `maxsize=10`: 이벤트 큐. 아티클 주기 3주·WIP 2개 기준 동시 10개 이벤트면 이미 이상 상황
- 메시지 2000자: Discord API 하드 리밋

---

## 4.3 종료 (Shutdown) 시퀀스

### supervisor 종료

1. SIGTERM/SIGINT 수신
2. 자식 3개에 SIGTERM 전파
3. 30초 대기 (grace period)
4. 살아 있는 자식엔 SIGKILL
5. 최종 로그: `[supervisor] shutdown complete`
6. exit(0)

### 봇-런너 종료

1. SIGTERM 수신 → `bot.close()` 호출 (discord.py 공식 종료 경로)
2. 현재 이벤트 큐의 처리 중 항목 완료 대기 (최대 10초, timeout 시 강제)
3. session_id 최종 저장 (변경된 경우)
4. recent_context.jsonl flush
5. Discord 연결 정상 해제 확인
6. exit(0)

Claude CLI는 봇-런너의 자식. 봇-런너 종료 시 `subprocess.run`이 블록 중이면 해당 subprocess도 정리 (timeout 또는 명시적 kill).

---

## 4.4 spec-02 §4.3 재시작 흐름 구현

### Path A — 세션 재개

```
1. supervisor가 botrunner를 spawn
2. botrunner §4.1 startup
3. session.load() → session_id 있음
4. 첫 이벤트 도착
5. claude --resume <session_id> 실행
6. 성공 판정: stdout에 유효한 JSON 응답, exit 0
7. 로그: resume_path=A
```

### Path B — 맥락 재주입 (fallback)

```
1. Path A 실행 → --resume 실패 (exit != 0 또는 "session not found" 에러)
2. claude_exec.py가 Path B 분기
3. state.load_recent_context(N=50) → recent_context.jsonl의 최근 50개 이벤트 읽기
4. fallback prompt 구성:
   - persona
   - "[과거 맥락 재주입]\n" + 최근 50개 이벤트 요약
   - "[현재 입력]\n" + 현 이벤트
   - 명시: "과거 맥락은 참고용이며, 현재 입력에만 응답하라" (spec-02 §4.3 중복 응답 금지 MUST NOT)
5. claude -p <fallback_prompt> (session 없이 새로 시작)
6. 새 session_id 발급 → session.save()
7. 로그: resume_path=B fallback_context_n=50
```

**수치 근거**:
- `N=50`: 최근 맥락 깊이. 하나의 아티클 Stage 내 상호작용이 통상 10~30회 수준이라 여유 포함. 컨텍스트 토큰 예산을 넘지 않는 선 (평균 이벤트 500자 × 50 = 25KB, Claude 컨텍스트 부담 낮음)

### 재시작 로그 요구사항 (spec-02 §4.3)

"어느 경로를 택했는지 관찰 가능해야 한다":

```
[2026-04-22 14:32:01] [botrunner name=editor] resume_path=A session_id=abc123...
```

→ `grep resume_path=` 한 번으로 모든 재개 이력 확인 가능.

---

## 4.5 이벤트 생명주기 예시 — 실제 한 사이클

시나리오: 회장이 편집장에게 "A-001 피치 검토해줘" 메시지.

```
T+0.0s  회장이 #pitches 스레드에서 편집장에게 메시지
T+0.1s  Discord Gateway → botrunner-editor의 on_message 수신
T+0.2s  event_filter.is_for_self → True (편집장 멘션 포함)
T+0.2s  event_queue.put(message)
T+0.3s  event_worker가 큐에서 꺼냄
T+0.4s  prompt 구성, recent_context.jsonl에 append
T+0.5s  claude --resume abc123... -p "..." --output-format json 실행
T+0.5s~90s  Claude가 팀 저장소 탐색·판단·응답 생성
          (gh CLI로 파일 읽기 등)
T+90.2s subprocess.run 반환, stdout JSON 파싱
T+90.3s Discord 송신 (또는 스레드 답글)
T+90.4s 로그: event_id=xyz organt=editor duration=90.2s resume_path=A
T+90.5s event_queue.task_done
```

Claude 작업 중 봇-런너의 Gateway WebSocket은 별도 asyncio 태스크에서 heartbeat 유지 (discord.py 내부 처리).

---

## 4.6 금지된 런타임 행위 확인

spec-02 §3 금지 행동이 코드 상 발생할 수 있는 지점과 방어:

| 금지 | 발생 가능 지점 | 방어 |
|-----|--------------|------|
| 타 Organt 직접 호출 | 봇-런너 간 IPC | §3.4 구조적 제거 (IPC 경로 없음) |
| 타 Organt 내부 상태 접근 | Claude CLI의 cwd/env | cwd를 `repos/{self}` 으로 고정, state 경로를 persona에 하드코딩 |
| 자율 스케줄링 | asyncio 타이머 사용 | discord.py 이벤트 핸들러 외 `asyncio.create_task`로 타이머 등록 금지 (코드 리뷰 규칙) |
| 자기 역할 밖 | Claude가 페르소나 벗어남 | persona.md가 "범위 밖" 명시 (spec-02 §5.1) |
| 중앙 조정자 역할 | 편집장이 타 Organt 직접 지시 | 편집장 Claude도 Discord 멘션 경로만 사용 (persona로 규정) |

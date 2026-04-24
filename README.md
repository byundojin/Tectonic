# tectonic-infra

Tectonic 편집실의 Organt 런타임 인프라. 세 Organt(편집장·리서처-라이터·인터랙티브 엔지니어)가 Discord와 GitHub만으로 유기적으로 협업하는 편집실을 돌리는 봇-런너·슈퍼바이저.

## 상태

v0.1 MVP — TD-001 **핵심 런타임 검증** 단계. 설계서 §1~§7 전체 MVP·파일럿 운영 준비는 후속.

## 구조

```
tectonic-infra/
├── botrunner/          Organt 봇-런너 (Discord Gateway + Claude CLI spawn)
├── supervisor/         봇-런너 생명주기 관리자 (organts/ 자동 discover)
├── organts/            Organt 개체들. 한 Organt = 한 디렉토리
│   ├── Lior/           예: 편집장. persona·config·archive 커밋, .env·session은 .gitignore
│   └── ...             다른 Organt들
├── workspace/          공통 작업공간 (.gitignore, 팀 저장소 clone 장착처)
├── tectonic.toml       팀 공용 설정 (guild_id·repo 정보·log_level)
├── logs/               런타임 로그 (.gitignore)
└── docs/               TD·구현 설계서·운영 체크리스트
```

## 기동

전제 준비·Discord 서버 세팅은 [docs/ops/checklist.md](docs/ops/checklist.md) 참조.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e .

# 팀 공용 설정
vim tectonic.toml       # discord_guild_id·github_repo_owner 채움

# 각 Organt 비밀
cd organts/Lior
cp .env.example .env
chmod 600 .env
# DISCORD_TOKEN·GITHUB_TOKEN 채움
cd ../..

python -m supervisor.main
```

기동하면 `organts/` 하위에서 발견된 Organt마다 봇이 Discord 서버에 온라인. 테스트 채널에서 `@편집장 안녕` 형태로 멘션하면 Claude가 응답.

## 문서

- 근본 결정: [docs/td/](docs/td/) (TD-001·002·003)
- 구현 설계서: [docs/design/](docs/design/) (§1~§7)
- 운영 체크리스트: [docs/ops/checklist.md](docs/ops/checklist.md)
- 구현 기록: [docs/impl-log/](docs/impl-log/) — 날짜별 구현·검증 entry

## 검증 범위 밖 (후속)

- Path B fallback (`--resume` 실패 시 최근 맥락 재주입)
- GitHub `gh` CLI 통합 (Claude가 팀 저장소 작업)
- recent_context.jsonl 기록
- `.claude/settings.json` 권한 선처리
- 로그 회전·rate limit 정책·페르소나 정식 내용

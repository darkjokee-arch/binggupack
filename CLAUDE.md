# BingguPack — consent-first 개인 AI 기억 팩

> "AI가 기억해도, 결정권은 나에게." local-first·evidence-backed·stdlib-only(의존성 0) 기억/컨텍스트 팩 + Claude Code MCP 서버(stdio).
> 전역 규칙(`~/.claude/CLAUDE.md`) §8-1(자기진화 거버넌스)·§12(supersede) 우선 적용.

## 경계 — 지킬 수 없으면 멈추고 사장님께 묻는다
1. **운영홈은 repo 밖:** `~/.binggupack/` (`BINGGU_HOME` env 우선), 본체 = `~/.binggupack/ledger.sqlite`. 테스트·preflight는 모두 임시 BINGGU_HOME 으로 격리한다 — 격리가 새면 실제 기억이 바뀐다. repo 안 `_binggu_*_home/`·`_fc_home/`은 샌드박스(운영 아님).
2. 저장은 사장님 SAVE n 발화가 있어야 한다: preview 제시 → 사장님 "SAVE n" 발화(앵커) → 그 앵커로 `binggu save-batch --confirm "SAVE n"` 집행. 앵커 없이 AI가 confirm을 채우는 것은 승인 위조다. owner 발화는 원문 그대로 `pair`로(평면 save는 BLOCK). 정본: 전역 §C-11 · [[feedback_binggupack_save_master]] §4 · §8-1 ⑥.
3. PyPI 승인은 owner 가 직접: publish.yml `environment: pypi` 승인을 AI 가 대신 하지 않는다 — 공개 출하라 같은 판을 되돌릴 수 없다.
4. 거버넌스 자산 write 0: 빙구팩이 박제/CLAUDE.md/정책파일을 직접 고치지 않는다 — 규칙 변경은 사람 손이다(전역 §8-1). `policies/binggu_policy.json`은 sha256 무결성 쌍으로 관리.

## 스택·정체성
- Python ≥3.10, **런타임 의존성 0(stdlib-only)** — 의존성 추가 = 설계 위반, 착수 전 사장님 상의
- **버전 SSOT = `binggupack/__about__.py`** (pyproject와 triple-match를 CI·publish가 강제)
- Cloudflare Workers(TS+Python)는 `hosted/` 전용 — 로컬 코어와 분리 (`docs/BINGGUPACK_HOSTED_BOUNDARY.md`)

## 레이아웃
```
binggu.py            # 메인 CLI (binggu/binggupack 콘솔 진입점) — save·recall·pair·studio·preflight·index 등
binggupack/          # pip 패키지: pack(빌드·검증) safety(경로·시크릿 게이트) mcp studio(read-only 웹UI)
                     #   app(v1.21 read core) review capture classifier policy schema storage workspace cli
scripts/             # *_selftest.py 게이트·publish 파이프라인·doctor·autopush·경로 SSOT(binggu_paths.py)
hosted/workers/      # Cloudflare Workers (wrangler.*.toml 다수) + anywhere/core = 벤더 사본(아래 함정 ①)
hooks/               # Claude Code 훅 (capture·preflight·save_gate·session_close·enforce-recall)
tests/               # pytest + 하니스(개수 가변 · 정본 = ls tests/) | docs/ 설계 정본(START_HERE·ARCHITECTURE·CONSTITUTION 2026-06-17)
```

## 검증 게이트 (작은 변경은 바꾼 것에 걸리는 게이트만 · PR·릴리스 직전은 preflight 1회 — 전역 §7-0, 스킬 binggupack-verify-battery Step 0)

> Windows 이 박스에서 pytest/preflight를 백그라운드로 띄우지 않는다 — python 서브프로세스 트리가 세션 kill로 exit 255 즉사(출력 0·2026-07-13 실측, 순수 sleep은 생존). 동기 실행 + 테스트 파일 2~3청크 분할(청크당 ≤5분). 정본: 전역 박제 `feedback_windows_background_kill_safety`.
```bash
python scripts/ci_local_preflight.py        # PR·릴리스 직전 1회 — 아래 다섯 게이트를 모두 포함(임시 홈 격리·운영홈 미터치) — 정본
# 아래는 작은 변경 때 걸리는 것만 단독 실행
python -m pytest                            # tests/ (scripts·hosted 제외 설정됨)
python binggu.py --selftest                 # 코어 selftest GATE=GO
python scripts/openbinggu_public_tree_scan.py --tree . --public   # verdict=CLEAN
ruff check binggupack/ scripts/ --select F  # CI와 동일 범위
python scripts/sync_anywhere_vendor.py --check   # 공유 모듈 수정 시(함정 ①)
```

## 반복 확인된 함정 (박제 승격 — 놓치면 CI red/루프)
1. **벤더 drift:** `binggupack/` 공유 모듈(daily·read core 등) 수정 시 `hosted/workers/anywhere/core/`에 byte-identical 벤더 사본 존재 — 머지 전 `sync_anywhere_vendor.py --check` 안 하면 merged-main CI red (PR CI는 green이어도).
2. **시크릿 리터럴 자가오탐:** 소스/테스트에 `token|secret|key|password = "리터럴"` 금지 — tree scan이 BLOCK. 토큰은 `token_urlsafe()` 등 함수 생성, PII 테스트 값은 조각 조립(`"900101"+"-"+...`). 정본: `feedback_no_verify_fix_reverify_loop`.
3. **로컬 반복 통과 ≠ CI 결정성:** wall-clock 의존은 코드 읽기로 규명 (로컬 20회 GO여도 CI 전 OS fail 사례).
4. **WIP 혼입:** 병렬 세션·이전 브랜치 잔여물이 워킹트리에 섞임 — 의심되면 **git worktree 격리** 후 대상 파일만 재적용 (`BingguPack_wt_*` 형제 폴더가 그 용도).

## 회상 도장(ai_stamp) 구현 세부
회상 효용 도장은 AI 가 사용 시점에 자동 기입한다(`actor=ai_stamp`). ① `ai_stamp` 는 `human` 과 분리 집계(`aggregate.by_actor`) ② owner 가 다르게 찍으면 사람 판정이 덮어씀(역방향 불가) ③ AI 도장분도 마무리 preview 에 표시. `ai_stamp` 의 `used` 는 `use_count`(랭킹)에도 반영하되, owner 가 `used` 아닌 것으로 판정하면 AI 몫만 회수(`p1_ranking.revoke_use` · use_key 를 actor 별로 분리). AI 몫 use_key 는 고정 키(day-bucket 금지 — 회수 가능·노드당 1회). 저장(SAVE)·승격·PyPI·PR 머지·파괴 작업은 사람 전용.

## Git·릴리스 컨베이어
- 브랜치 → PR → CI 전 매트릭스 green(ubuntu 3.10/3.12/3.13/3.14·macos·windows + typecheck + MCP install) → `gh pr merge N --merge`
- merge commit 으로만 합친다 — squash/rebase/force-push/history rewrite/기존 tag 이동 0(태그가 출하 판을 가리켜, 이력을 고치면 출하 기록이 깨진다). 충돌 시 origin/main 보존 머지
- 릴리스: release 브랜치(version-only) → PR → merge → annotated tag(tag==HEAD 확인) → `gh workflow run publish.yml --ref v<X>`(workflow_dispatch·OIDC Trusted Publishing·토큰 0) → owner pypi env 승인 → 공식 PyPI 설치본 smoke(저장소 밖 cwd·temp home) → GitHub release `--verify-tag`. 절차 상세: `docs/PYPI_RELEASE_VERIFICATION.md`
- Worker 배포(`deploy-worker.yml`·wrangler)는 사장님 지시 시에만

## 완료의 정의 (이 프로젝트)
1. 변경에 걸리는 게이트 GO — PR·릴리스 직전이면 preflight 1회 GO
2. 테스트를 돌렸으면 운영홈 `~/.binggupack/ledger.sqlite` 본체 mtime 이 그대로인지 한 번 본다
3. 공유 모듈 수정 시 벤더 `--check` 통과
4. PR CI 전 매트릭스 green (flaky는 무관 3중 확증 후 해당 job만 재실행 — 억지 green 위장 0)
5. 전역 §10 DoD (자가평가·traj·memory sync 는 세션 마무리에 한 번 — 전역 §7-0)

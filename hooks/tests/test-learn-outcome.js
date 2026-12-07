#!/usr/bin/env node
/**
 * test-learn-outcome.js — user-prompt-learn-outcome.js 블랙박스 시험 (꺼진 동작 확인)
 *
 * 이 hook 은 2026-07-18 owner 결정으로 꺼졌다(982ff1b — verdict-instant-record 가 승계).
 * 첫 실행문이 process.exit(0) 이라 입력을 읽기 전에 끝난다. 이 시험은 그 꺼진 동작을 고정한다:
 * 예전에 큐에 들어가던 발화(반문질책·완곡지적·긍정)를 넣어도 exit 0 · stdout 침묵 · 큐/로그 무기록 ·
 * 기존 큐 byte 불변.
 *
 * B-19(2026-12-07): 끈 뒤 시험을 안 고쳐 7건 중 3건(T1·T5·T6 — 캡처를 기대) 이 실패했고, 나머지
 * 4건은 아무것도 안 잡혀서 통과했을 뿐이었다. CI 밖이라 초록불에 안 잡혔다.
 * 훅을 되살리면(owner 결정 필요) 이 시험은 실패한다 — 그때 기대값은
 * `git show f5b1658:hooks/tests/test-learn-outcome.js` 의 원래 시험으로 되돌린다.
 *
 * 실제 hook 을 child_process 로 spawn, BINGGU_HOME 을 temp 로 격리(운영 홈 미접촉).
 */
const { spawnSync } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');

const HOOK = path.join(__dirname, '..', 'user-prompt-learn-outcome.js');
let pass = 0, fail = 0;

function mktemp() {
  const d = fs.mkdtempSync(path.join(os.tmpdir(), 'lo-test-'));
  fs.mkdirSync(path.join(d, 'state'), { recursive: true });
  return d;
}
function writeTranscript(dir, lines) {
  const tp = path.join(dir, 'transcript.jsonl');
  fs.writeFileSync(tp, lines.map((o) => JSON.stringify(o)).join('\n') + '\n', 'utf-8');
  return tp;
}
function runHook(home, prompt, transcriptPath) {
  const input = JSON.stringify({ hook_event_name: 'UserPromptSubmit', prompt, transcript_path: transcriptPath });
  return spawnSync('node', [HOOK], { input, env: { ...process.env, BINGGU_HOME: home }, encoding: 'utf-8' });
}
const queuePath = (home) => path.join(home, 'state', 'learn_outcome_queue.jsonl');
const logPath = (home) => path.join(home, 'state', 'learn_outcome.log');
function check(name, cond) {
  if (cond) { pass++; console.log('  PASS ' + name); }
  else { fail++; console.log('  FAIL ' + name); }
}
function silentNoWrite(r, home) {
  return r.status === 0 && r.stdout === '' && !fs.existsSync(queuePath(home)) && !fs.existsSync(logPath(home));
}

// 직전 user 발화 + assistant text turn(=예전 aiAnswer 게이트 통과 조건)
const convo = [
  { type: 'user', message: { content: '이전 질문이야' } },
  { type: 'assistant', message: { content: [{ type: 'text', text: '제가 드린 답변입니다' }] } },
];

// T1~T3 예전엔 큐에 들어가던 발화 → 꺼진 지금은 무기록
const formerlyCaptured = [
  ['T1 반문질책("너 안 읽었지?")', '너 안 읽었지?'],
  ['T2 완곡지적("제대로 안 읽었네")', '제대로 안 읽었네'],
  ['T3 긍정("맞네 정확해")', '맞네 정확해'],
];
for (const [name, prompt] of formerlyCaptured) {
  const home = mktemp();
  const r = runHook(home, prompt, writeTranscript(home, convo));
  check(name + ' — 꺼짐: exit0·stdout 침묵·큐/로그 무기록', silentNoWrite(r, home));
}
// T4~T6 예전에도 안 잡히던 발화 → 그대로 무기록
const neverCaptured = [
  ['T4 순수질문("이거 어디 있어?")', '이거 어디 있어?', convo],
  ['T5 직전 AI답변 없음', '너 안 읽었지?', [{ type: 'user', message: { content: '첫 발화' } }]],
  ['T6 긴 서술문', '오늘 안에 반드시 처리해야 하는 그 일정을 다시 확인해서 오후까지 완료해줘', convo],
];
for (const [name, prompt, lines] of neverCaptured) {
  const home = mktemp();
  const r = runHook(home, prompt, writeTranscript(home, lines));
  check(name + ' — 무기록', silentNoWrite(r, home));
}
// T7 기존 큐(미소비 1 + 소비 500)가 있어도 손대지 않는다(byte 불변 — 폐지된 큐에 append 0)
{
  const home = mktemp();
  const filler = [JSON.stringify({ ts: 'x', outcome: 'miss', consumed: false })]
    .concat(Array.from({ length: 500 }, () => JSON.stringify({ ts: 'x', outcome: 'miss', consumed: true })))
    .join('\n') + '\n';
  fs.writeFileSync(queuePath(home), filler, 'utf-8');
  const r = runHook(home, '제대로 안 읽었네', writeTranscript(home, convo));
  check('T7 기존 큐 byte 불변 · 로그 무기록', r.status === 0 && r.stdout === ''
    && fs.readFileSync(queuePath(home), 'utf-8') === filler && !fs.existsSync(logPath(home)));
}

console.log('\n결과: ' + pass + ' PASS / ' + fail + ' FAIL');
process.exit(fail === 0 ? 0 : 1);

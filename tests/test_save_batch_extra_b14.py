"""B-14 회귀 — capture 밖 owner 발화를 마무리 목록에 합쳐 한 앵커로 저장 + pair 막힘 사유 표면화.

결함(2026-08-30 · 장부 B-14): 사장님이 고른 두 발화가 capture 선별에서 빠져 save-batch 목록에
없었다. pair 로 저장하려 했지만 앵커는 한 칸(last_preview_candidates.json)이라 마무리 preview 가
pair 미리보기를 덮었고, '세이브 n' 은 마무리 목록 번호로 기록돼 pair 는 세 번 다 BLOCK: G4_no_auto
(사유 표시 없음). 08-16 에도 같은 자리에서 막혀 save-batch 로 우회했다.

수리: save-batch --extra 로 놓친 발화를 같은 목록 뒤에 붙여 한 목록·한 앵커·한 번호축으로 저장.
승인 경계 불변 — 저장은 사장님 SAVE 앵커(gate_human_for_ref)로만. pair 막힘엔 원인 한 줄.
"""
import os
import sqlite3
import subprocess
import sys
from types import SimpleNamespace

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (REPO, os.path.join(REPO, "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from binggu_save_batch import (  # noqa: E402
    _anchor_candidates,
    append_extra_items,
    extras_without_candidates,
    render_batch_preview,
)

from binggupack.safety import gate_log  # noqa: E402

O1 = "d1 쓰기비용 안쓰고 못해? 왜 써야하지?"
O2 = "계단층수는 내가 몇 개 봤을 때 맞게 본거 같은데."
AI = "D1 은 읽기 0원이고 요금은 쓰기에서만 난다. 그래서 지문 대신 백필로 바꾼다."


def test_append_extra_items_numbering_and_marker():
    base = [{"idx": 1, "text": "A안으로 결정한다", "buffer_id": 5},
            {"idx": 2, "text": "그 방식은 틀렸다", "buffer_id": 6}]
    out = append_extra_items(base, [O1, O2])
    assert len(base) == 2                                    # 입력 목록 불변
    assert [it["idx"] for it in out] == [1, 2, 3, 4]         # 번호 연속
    assert out[2] == {"idx": 3, "text": O1, "extra": True}   # 원문 그대로 · buffer_id 없음
    pv = render_batch_preview(out)
    assert "| 3 | %s [추가 · capture 밖] |" % O1 in pv
    assert _anchor_candidates(out)[2]["sentence"] == O1     # 앵커 hash 는 원문만(꼬리표 제외)
    assert append_extra_items([], [O1])[0]["idx"] == 1
    assert append_extra_items(base, None) == base


def test_extras_without_candidates_flags_blank():
    assert extras_without_candidates([O1, "   "]) == [2]
    assert extras_without_candidates([]) == []


def _start(home, monkeypatch):
    monkeypatch.setenv("BINGGU_HOME", home)
    monkeypatch.setenv("CLAUDECODE", "1")      # 에이전트 세션 — 사람 증명은 훅 앵커뿐
    subprocess.run([sys.executable, os.path.join(REPO, "binggu.py"), "init"],
                   env=dict(os.environ), capture_output=True, check=True)
    import binggu
    return binggu, os.path.join(home, "ledger.sqlite")


def _sb(ledger, extras, confirm=None):
    return SimpleNamespace(ledger=ledger, extra=list(extras), confirm=confirm)


def _owner_nodes(ledger):
    con = sqlite3.connect(ledger)
    try:
        return con.execute("SELECT COUNT(*) FROM nodes WHERE speaker='owner'").fetchone()[0]
    finally:
        con.close()


def test_save_batch_extra_saves_only_with_owner_anchor(tmp_path, monkeypatch, capsys):
    """preview(앵커) → 도장 없이 confirm 차단 → 사장님 '세이브' → 바꿔치기 목록 차단 → 같은 목록 저장."""
    from openbinggu_conversation_capture_preview import capture_preview
    binggu, ledger = _start(str(tmp_path), monkeypatch)

    assert binggu.cmd_save_batch(_sb(ledger, [O1, O2])) == 0
    out = capsys.readouterr().out
    assert "| 2 | %s [추가 · capture 밖] |" % O2 in out

    assert binggu.cmd_save_batch(_sb(ledger, [O1, O2], "SAVE 1,2")) == 1   # AI 단독 confirm
    assert "no_save_gate_ref" in capsys.readouterr().out
    assert _owner_nodes(ledger) == 0

    assert gate_log.gate_record_from_prompt("세이브 1,2") >= 1               # owner 발화(hook)
    assert binggu.cmd_save_batch(_sb(ledger, [O1, "정본 옆에서 다시 판정하지 마라."],
                                     "SAVE 1,2")) == 1
    assert "no_save_gate_ref" in capsys.readouterr().out
    assert _owner_nodes(ledger) == 0

    assert binggu.cmd_save_batch(_sb(ledger, [O1, O2], "SAVE 1,2")) == 0
    expected = sum(len(capture_preview(t, explicit=True)["candidates"]) for t in (O1, O2))
    assert expected >= 2 and _owner_nodes(ledger) == expected


def test_save_batch_extra_blank_blocks_before_anchor(tmp_path, monkeypatch, capsys):
    binggu, ledger = _start(str(tmp_path), monkeypatch)
    assert binggu.cmd_save_batch(_sb(ledger, [O1, "  "])) == 1
    assert "extra_no_candidates" in capsys.readouterr().out
    assert not os.path.exists(os.path.join(str(tmp_path), "last_preview_candidates.json"))


def test_pair_block_names_overwritten_anchor(tmp_path, monkeypatch, capsys):
    """pair 미리보기 뒤 마무리 목록이 앵커를 덮으면 BLOCK 에 그 원인과 갈 길이 찍힌다."""
    binggu, ledger = _start(str(tmp_path), monkeypatch)
    a = SimpleNamespace(ledger=ledger, owner_text=O1, ai_text=AI, relation="accepts", by="ai",
                        owner_pick=1, ai_pick=1, confirm=None, due=None, tentative=False)
    assert binggu.cmd_pair(a) == 0                            # pair 미리보기 → 앵커
    assert binggu.cmd_save_batch(_sb(ledger, [O2])) == 0      # 마무리 목록이 앵커를 덮음
    gate_log.gate_record_from_prompt("세이브 1,3")             # pair 안내 번호대로 친 도장
    capsys.readouterr()
    a.confirm = "PAIR ai_accepts owner:1 ai:1"
    assert binggu.cmd_pair(a) == 1
    out = capsys.readouterr().out
    assert "BLOCK: G4_no_auto" in out
    assert "앵커가 이 pair 미리보기가 아닙니다" in out and "save-batch --extra" in out
    assert _owner_nodes(ledger) == 0

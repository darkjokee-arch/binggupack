# -*- coding: utf-8 -*-
"""start_binggu_web — 터널 자식(cloudflared)의 출력이 «안 읽는 PIPE» 로 남지 않는지 잠근다.

2026-12-16 실측: named 모드가 stdout=PIPE 로 띄우고 읽지 않아 관이 찼고, cloudflared 는 로그 쓰기에
멈춘 채 프로세스만 살아 있었다(연결 0 · 바깥 530/1033 · 이틀 넘게 그대로). 수리 = named 는 출력을 버리고,
quick 은 주소를 찾은 뒤에도 계속 비운다.
"""
import importlib.util
import os
import subprocess
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(monkeypatch, tmp_path):
    """임시 BINGGU_HOME 으로 격리해 스크립트를 모듈로 올린다(운영홈 미터치)."""
    monkeypatch.setenv("BINGGU_HOME", str(tmp_path))
    spec = importlib.util.spec_from_file_location(
        "start_binggu_web_under_test", os.path.join(ROOT, "scripts", "start_binggu_web.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.HOME_DIR == str(tmp_path)
    return mod


class _Stream:
    """자식 stdout 흉내 — 줄을 다 내주면 done 을 켠다."""

    def __init__(self, lines):
        self._lines = list(lines)
        self.done = threading.Event()

    def readline(self):
        if self._lines:
            return self._lines.pop(0)
        self.done.set()
        return ""

    def __iter__(self):
        return self

    def __next__(self):
        line = self.readline()
        if not line:
            raise StopIteration
        return line


class _Proc:
    pid = 4242

    def __init__(self, stdout=None):
        self.stdout = stdout

    def wait(self):
        return 0


def _patch(monkeypatch, mod, named, stream=None):
    calls = []

    def fake_popen(argv, **kw):
        calls.append((list(argv), kw))
        return _Proc(stream if "tunnel" in argv else None)

    monkeypatch.setattr(mod.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(mod, "find_cloudflared", lambda: "cloudflared")
    monkeypatch.setattr(mod, "named_config", lambda: named)
    monkeypatch.setattr(mod.time, "sleep", lambda _s: None)
    return calls


def test_named_tunnel_output_is_discarded_not_piped(monkeypatch, tmp_path):
    mod = _load(monkeypatch, tmp_path)
    calls = _patch(monkeypatch, mod, ("t", "mcp.example.test"))

    mod.main()

    tunnel = [kw for argv, kw in calls if "tunnel" in argv]
    assert len(tunnel) == 1
    assert tunnel[0].get("stdout") == subprocess.DEVNULL
    assert tunnel[0].get("stderr") == subprocess.DEVNULL
    # 주소 파일은 임시 홈에만 쓰인다
    assert (tmp_path / "mcp_web_url.txt").read_text(encoding="ascii").startswith("https://mcp.example.test/mcp/")


def test_quick_tunnel_keeps_draining_after_url(monkeypatch, tmp_path):
    mod = _load(monkeypatch, tmp_path)
    host = "https://" + "abc-def" + ".trycloudflare.com"
    stream = _Stream(["INF starting\n", "INF |  " + host + "  |\n"] + ["INF later line %d\n" % i for i in range(50)])
    _patch(monkeypatch, mod, None, stream)

    mod.main()

    # 주소 줄 뒤의 50줄도 누군가 끝까지 읽어야 한다(안 읽으면 실제 자식은 관이 차서 멈춘다)
    assert stream.done.wait(10), "주소를 찾은 뒤 출력을 비우지 않는다"
    assert (tmp_path / "mcp_web_url.txt").read_text(encoding="ascii").startswith(host + "/mcp/")

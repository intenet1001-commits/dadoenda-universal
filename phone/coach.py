"""사람 차례를 맥 화면 위 안내 카드·주황 화살표로 알린다(phone-ax coach, phone/axcoach.swift).

카드는 기기마다 하나(맥 화면·브라우저·안드로이드 폰·아이폰)씩 뜨고, 누를 곳을 알면 그곳에 주황 테두리와 화살표를 댄다.
카드의 '다 했어요'·'나중에 하기'·'사진으로 보기'는 페이지의 같은 버튼과 같다. 이 파이썬 프로세스가 끝나면 카드도 사라진다.
PHONE_COACH=0(또는 PHONE_AX=0)이면 띄우지 않는다(시험).
"""
import json, os, subprocess, sys, threading

from . import axauto

_LOCK = threading.RLock()
_P = {"proc": None}
_CARDS = {}        # id → 마지막으로 보낸 카드
_HANDLERS = {}     # id → fn(버튼)


def enabled():
    return sys.platform == "darwin" and os.environ.get("PHONE_COACH", "1") != "0" and axauto.enabled()


def _send(p, msg):
    try:
        p.stdin.write(json.dumps(msg, ensure_ascii=False) + "\n")
        p.stdin.flush()
        return True
    except (OSError, ValueError):
        return False


def _read(p):
    for line in p.stdout:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        fn = _HANDLERS.get(ev.get("id"))
        if fn and ev.get("event") == "click":
            threading.Thread(target=_call, args=(fn, ev.get("button")), daemon=True).start()


def _call(fn, button):
    try:
        fn(button)
    except Exception as e:  # noqa: BLE001
        from . import runlog
        runlog.note("안내 카드 버튼 처리 실패", e)


def _proc():
    p = _P["proc"]
    if p and p.poll() is None:
        return p
    if not enabled():
        return None
    try:
        b = axauto._binary()
        p = subprocess.Popen([b, "coach"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             text=True, bufsize=1)
    except (OSError, subprocess.SubprocessError):
        return None
    _P["proc"] = p
    threading.Thread(target=_read, args=(p,), daemon=True).start()
    for cid, card in _CARDS.items():            # 도우미가 다시 뜨면 떠 있던 카드를 다시 보낸다
        _send(p, {"op": "show", "id": cid, **card})
    return p


def show(cid, on_click=None, **card):
    """카드를 띄우거나 바꾼다(같은 내용이면 아무것도 하지 않는다)."""
    with _LOCK:
        if on_click:
            _HANDLERS[cid] = on_click
        if _CARDS.get(cid) == card:
            return
        p = _proc()
        _CARDS[cid] = card
        if p:
            _send(p, {"op": "show", "id": cid, **card})


def hide(cid):
    with _LOCK:
        _HANDLERS.pop(cid, None)
        if _CARDS.pop(cid, None) is None:
            return
        p = _P["proc"]
        if p and p.poll() is None:
            _send(p, {"op": "hide", "id": cid})
        if not _CARDS:
            close()


def shown():
    with _LOCK:
        return dict(_CARDS)


def close():
    with _LOCK:
        p, _P["proc"] = _P["proc"], None
        _CARDS.clear()
        _HANDLERS.clear()
    if not p:
        return
    try:
        _send(p, {"op": "quit"})
        p.stdin.close()
        p.wait(2)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        p.kill()

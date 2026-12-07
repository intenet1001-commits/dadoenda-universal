"""macOS Vision OCR로 화면 글자와 위치를 읽는다(ocr.swift, 처음 실행 때 swiftc로 컴파일).

나무·엔투 앱은 uiautomator 덤프가 안 되므로(WebView가 idle 상태가 되지 않음) 화면을 글자로 읽어
라벨을 찾아 누른다. 출처: nhdesign6-overseas-order 스킬의 nhorder/ocr.py(2026-10-08).

한 프로세스 안에서는 OCR 프로그램을 하나 띄워 두고(--serve) 그림 경로만 보낸다(호출마다 약 0.14초 절약).
그 프로그램이 죽거나 30초 안에 답이 없으면 예전처럼 그림마다 따로 돌린다.
"""
import atexit, json, os, re, select, subprocess, tempfile, threading, time
from . import adb as dev

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "ocr.swift")
BIN = os.path.expanduser("~/.cache/phone-test/bin/phone-ocr")
# 자동 조작이 절대 들어가면 안 되는 화면. 보이면 다음 탭 전에 멈춘다.
# 주문·이체 확인 창('매수 주문하시겠습니까?', '매도주문 확인' 등)도 화면째 멈춘다(전체메뉴·홈·로그인 화면에는 없는 말).
DANGER = re.compile(r"정보\s*변경|계좌\s*해지|해지\s*신청|비밀번호\s*(변경|재설정)|회원\s*탈퇴"
                    r"|(매수|매도|주문|이체|송금|출금)\s*하시겠습니까|(매수|매도)\s*주문\s*확인")
# 누르지 않는 글자(매매·이체 버튼). 화면 전체가 아니라 누를 상자(와 그 둘레)에만 본다(전체메뉴·홈에는 늘 보이는 말이라).
# OCR 잡티('J 매수', '매수 >')를 뺀 글자 안에 이 말이 들어 있으면 막는다: 매수주문·현금매수·매도하기·이체 실행·계좌이체 등.
# '주문'·'취소'·'정정'만 있는 버튼(아래 막대 '주문' 탭 등)은 막지 않는다.
NO_TAP_WORDS = ("매수", "매도", "주문하기", "주문확인", "정정주문", "취소주문", "이체", "송금", "출금")
NO_TAP = re.compile(r"(" + "|".join(NO_TAP_WORDS) + r")")
# 기록을 보여 주기만 하는 메뉴(매수가능조회·이체내역·이체결과조회 등)는 눌러도 된다. 이 말을 지운 뒤에도 위 말이 남으면 막는다.
LOOKUP = re.compile(r"(매수|매도|주문|이체|송금|출금)(가능|결과)?(내역|조회|현황)")
END, ERR = "##END##", "##ERR##"


class Unexpected(RuntimeError):
    pass


class NeedConsent(Unexpected):
    """운영(또는 서버를 모르는) 환경에서 매매·이체·주문 확인을 누르려 할 때. 사람의 동의 코드가 있어야 한다."""


# 안전장치 범위(2026-11-26 요청): 테스트 서버는 제한 없이 누른다. 운영 서버(또는 '그대로'라 서버를 모를 때)는
# 매매·이체·주문 확인·해지 같은 동작을 누르기 전에 멈추고 1회용 동의 코드를 낸다 → AI가 사람에게 무엇을 누를지 보이고
# 동의를 받은 뒤에만 `--confirm 코드`(또는 PHONE_CONFIRM)로 다시 한다(도구 한 번 + 사람 한 번 = 두 번 확인).
SAFETY = {"mode": None, "consent": None}    # mode: "test"면 막지 않음 · 그 밖(None 포함)은 막음. consent: 허락받은 말
CONSENT_FILE = os.path.expanduser("~/.cache/phone-test/consent.json")
CONSENT_TTL = 300


def set_mode(mode):
    SAFETY["mode"] = mode


def strict():
    return SAFETY["mode"] != "test"


def use_consent(code):
    """사람이 동의한 코드 → 그 코드가 허락한 말(한 번 쓰면 지운다). 틀리거나 지났으면 SystemExit."""
    import json, time as _t
    try:
        with open(CONSENT_FILE, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    if not code or d.get("code") != code.strip():
        raise SystemExit("동의 코드가 맞지 않습니다. 같은 명령을 --confirm 없이 다시 해서 새 코드를 받으세요")
    if _t.time() > d.get("until", 0):
        raise SystemExit("동의 코드가 지났습니다(5분). 같은 명령을 --confirm 없이 다시 해서 새 코드를 받으세요")
    try:
        os.remove(CONSENT_FILE)
    except OSError:
        pass
    SAFETY["consent"] = d.get("word")
    return d.get("word")


def _ask_consent(word, where, why):
    """운영에서 막을 때: 1회용 코드를 남기고 멈춘다. why: 왜 멈추는지(예전 문구 그대로)."""
    import json, secrets as _s, time as _t
    c = SAFETY["consent"]
    if c and (c in word or word in c):       # 이 명령 동안 동의받은 말(누르라고 한 말·버튼 글자)만. 코드 파일은 이미 지웠다
        return
    code = _s.token_hex(3)
    try:
        os.makedirs(os.path.dirname(CONSENT_FILE), exist_ok=True)
        with open(CONSENT_FILE, "w", encoding="utf-8") as f:
            json.dump({"code": code, "word": word, "where": where, "until": _t.time() + CONSENT_TTL}, f, ensure_ascii=False)
        os.chmod(CONSENT_FILE, 0o600)
    except OSError:
        pass
    env = "운영 서버" if SAFETY["mode"] == "prod" else "서버를 모르는 환경('그대로' 또는 `phone go` 전)"
    raise NeedConsent(f"{where}: {why}({env}). 테스트 서버에서는 막지 않습니다. 운영에서 꼭 해야 하면 → AI는 무엇을 누를지 "
                      f"사람에게 보여 주고 '진행' 동의를 받은 뒤에만 같은 명령에 `--confirm {code}`를 붙여 다시 하세요"
                      f"(5분 · 한 번만). 동의가 없으면 하지 마세요")


def _binary():
    if not os.path.exists(BIN) or os.path.getmtime(BIN) < os.path.getmtime(SRC):
        os.makedirs(os.path.dirname(BIN), exist_ok=True)
        tmp = f"{BIN}.{os.getpid()}.tmp"
        subprocess.run(["swiftc", "-O", SRC, "-o", tmp], check=True, capture_output=True)
        os.replace(tmp, BIN)
    return BIN


# ---------------- 띄워 둔 OCR(--serve) ----------------

_srv = {"p": None, "buf": b"", "off": False}
_lock = threading.Lock()       # 페이지 서버는 여러 스레드에서 읽을 수 있다 → 한 번에 하나만 보낸다


def _stop():
    p = _srv["p"]
    _srv.update(p=None, buf=b"")
    if p and p.poll() is None:
        try:
            p.kill()
            p.wait(timeout=2)
        except (OSError, subprocess.SubprocessError):
            pass


atexit.register(_stop)


def _serve(path, timeout=30.0):
    """띄워 둔 OCR에 경로 하나를 보내고 JSON 줄들을 받는다. 실패하면 예외(호출자가 따로 돌린다)."""
    p = _srv["p"]
    if p is None or p.poll() is not None:
        p = subprocess.Popen([_binary(), "--serve"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL)
        _srv.update(p=p, buf=b"")
    p.stdin.write(path.encode() + b"\n")
    p.stdin.flush()
    end = time.time() + timeout
    lines = []
    while True:
        while b"\n" in _srv["buf"]:
            line, _srv["buf"] = _srv["buf"].split(b"\n", 1)
            s = line.decode("utf-8", "replace")
            if s == END:
                if lines[-1:] == [ERR]:
                    raise ValueError("그림을 읽지 못했습니다")
                return lines
            lines.append(s)
        left = end - time.time()
        if left <= 0 or not select.select([p.stdout], [], [], left)[0]:
            raise TimeoutError("OCR 응답 없음")
        chunk = os.read(p.stdout.fileno(), 65536)
        if not chunk:
            raise EOFError("OCR 프로그램이 끝났습니다")
        _srv["buf"] += chunk


def _once(path):
    return subprocess.run([_binary(), path], capture_output=True, text=True, timeout=30).stdout.splitlines()


def _lines(path):
    if not _srv["off"]:
        with _lock:
            try:
                return _serve(path)
            except (OSError, ValueError, TimeoutError, EOFError, subprocess.SubprocessError):
                _stop()            # 다음 호출에서 새로 띄운다. 이번 한 장은 따로 돌린다
    return _once(path)


def read(img=None):
    """글자 상자 목록: t(글자), n(공백 제거), x, y, w, h, cx, cy (화면 픽셀)."""
    img = img or dev.stable(tries=2)
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
        img.save(f.name)
        path = f.name
    try:
        out = _lines(path)
    finally:
        os.unlink(path)
    boxes = []
    for line in out:
        b = json.loads(line)
        b["cx"], b["cy"] = b["x"] + b["w"] // 2, b["y"] + b["h"] // 2
        b["n"] = re.sub(r"\s+", "", b["t"])
        boxes.append(b)
    return boxes


def _box(t, x, y, w, h):
    return {"t": t, "n": re.sub(r"\s+", "", t), "x": x, "y": y, "w": w, "h": h, "cx": x + w // 2, "cy": y + h // 2}


def words(b):
    """한 줄 상자 → 낱말 상자들(OCR이 낱말 위치를 준 줄만, 아니면 그 줄 하나)."""
    return [_box(*w) for w in b.get("ws") or []] or [b]


def find(boxes, pattern, y_min=0, y_max=99999, x_min=0, x_max=99999):
    """정규식에 맞는 첫 상자(공백 제거한 글자 기준), 지정한 영역 안에서."""
    rx = re.compile(pattern)
    for b in boxes:
        if y_min <= b["cy"] <= y_max and x_min <= b["cx"] <= x_max and rx.search(b["n"]):
            return b
    return None


def find_all(boxes, pattern, y_min=0, y_max=99999):
    rx = re.compile(pattern)
    return [b for b in boxes if y_min <= b["cy"] <= y_max and rx.search(b["n"])]


def text(boxes):
    return " | ".join(b["t"] for b in boxes)


def screen(boxes, top=100, lines=3):
    """실패 문구에 붙일 '지금 화면: …'. 맨 위 상태 막대(시각·배터리, top 픽셀 위)·글자 아닌 조각·'○○○님' 이름은 뺀다."""
    words = [b["t"].strip() for b in sorted(boxes, key=lambda b: (b["y"], b["x"]))
             if b["y"] >= top and len(re.sub(r"[^0-9A-Za-z가-힣]", "", b["n"])) >= 2 and not re.search(r"님$", b["n"])]
    if not words:
        return "지금 화면: 읽을 글자 없음"
    return "지금 화면: " + " · ".join(w[:30] for w in words[:lines])


def guard(boxes, where):
    if not strict():                         # 테스트 서버: 제한 없음
        return
    joined = " ".join(b["n"] for b in boxes)
    m = DANGER.search(joined)
    if m:
        _ask_consent(m.group(0), where, f"자동으로 다루지 않는 화면('{m.group(0)}')이라 멈춥니다")


def clean(t):
    """OCR 잡티(기호·공백·'ㅎ' 같은 낱자모)를 뺀 글자."""
    return re.sub(r"[^0-9A-Za-z가-힣]", "", t or "")


def trade_word(t):
    """t(상자 글자나 누르라고 한 말)에 든 매매·이체 버튼 말. 없거나 조회·내역 메뉴면 None."""
    n = LOOKUP.sub("", clean(t))
    m = NO_TAP.search(n)
    return m.group(0) if m else None


def no_tap(box, where, want=None):
    """매매·이체 버튼이면 운영(또는 서버 모름)에서는 동의 코드 없이 누르지 않고 멈춘다(코드 3). 테스트 서버는 막지 않는다.
    want: 사람이 누르라고 한 글자(공백·기호 무시)."""
    if not strict():
        return
    for t in (box and box.get("n"), want):
        if t and trade_word(t):
            t = re.sub(r"\s+", "", t)
            last = clean(t)[-1:]
            eun = "은" if "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28 else "는"   # '매수주문'은 · '매수'는
            _ask_consent(t, where, f"'{t}'{eun} 매매·이체 버튼이라 누르지 않습니다")


def no_tap_near(boxes, x, y, dx, dy, where):
    """(x, y) 둘레(가로 dx, 세로 dy만큼 넓힌 상자)에 매매·이체 버튼 글자가 있으면 멈춘다.
    넓은 버튼(아래쪽 '매수' 등)의 글자에서 떨어진 곳을 눌러도 막으려고, 누를 점의 가로 띠를 넉넉히 본다."""
    for b in boxes:
        x0, y0 = b.get("x", b["cx"]), b.get("y", b["cy"])
        x1, y1 = x0 + b.get("w", 2 * (b["cx"] - x0)), y0 + b.get("h", 2 * (b["cy"] - y0))
        if x0 - dx <= x <= x1 + dx and y0 - dy <= y <= y1 + dy:
            no_tap(b, where)


def box_at(boxes, x, y, pad=0):
    """(x, y)를 품은 글자 상자(pad만큼 넓혀 본다). 여럿이면 가장 작은 것."""
    hits = [b for b in boxes if b["x"] - pad <= x <= b["x"] + b["w"] + pad and b["y"] - pad <= y <= b["y"] + b["h"] + pad]
    return min(hits, key=lambda b: b["w"] * b["h"]) if hits else None

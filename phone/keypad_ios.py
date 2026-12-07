"""아이폰 나무·엔투 보안 키패드(mTranskey) 입력.

키패드는 그림 한 장이라 WDA로 키가 보이지 않는다(배경 그림 요소와 '입력완료·입력취소·재배열' 버튼만 보임).
대신 배열은 늘 같은 순서이고 사이사이에 빈칸이 무작위로 끼어든다(2026-11-16 iPhone 13 · 나무 99.93.01 확인).
  1행 1234567890 (11칸 중 1칸 빈칸)   2행 qwertyuiop (11칸 중 1칸)
  3행 asdfghjkl  (11칸 중 2칸)        4행 [⇧] zxcvbnm (8칸 중 1칸) [⌫⌫]
그래서 각 칸에 흰 글자가 있는지만 보고, 글자가 있는 칸에 순서대로 문자를 붙인다. 글자 모양은 읽지 않는다.
빈칸 자리는 키패드를 열 때마다 바뀐다 → 좌표를 기억해 두지 않고, 누르기 직전에 매번 화면을 찍어 읽는다.
화면 크기는 기종마다 다르다(iPhone 13 390pt · iPhone 17 402pt) → 픽셀↔포인트 배율은 ios._scale(WDA 화면 크기)로 맞춘다.
숫자·영어 소문자만 넣는다(대문자·기호는 실패 시 계정 잠김 위험이 있어 사람에게 넘긴다).
"""
import io, time

ROWS = ["1234567890", "qwertyuiop", "asdfghjkl", "zxcvbnm"]
COLS = 11


def _shot():
    from PIL import Image
    from . import ios
    import base64
    b = base64.b64decode(ios._http("GET", "/screenshot", timeout=30)["value"])
    return Image.open(io.BytesIO(b)).convert("L")


def _layout():
    """(키패드 배경 그림 요소, '입력완료' 요소) — 요소 목록 한 번으로 둘 다."""
    from . import ios
    bg = bottom = None
    for e in ios.elements():
        if bg is None and "transkey_keypad_bg" in e["label"]:
            bg = e
        elif bottom is None and e["label"] == "입력완료":
            bottom = e
    return bg, bottom


def _bg_rect():
    return _layout()[0]


def is_open():
    return _bg_rect() is not None


def _same(a, b, tol=1.0):
    return all(abs(a[k] - b[k]) <= tol for k in ("x", "y", "w", "h"))


def wait_layout(timeout=4.0, gap=0.3):
    """키패드가 다 올라올 때까지 기다린다: 배경 자리가 두 번 잇달아 같으면 멈춘 것(올라오는 중에 찍으면
    줄 위치가 어긋나 키를 못 읽는다). (배경, 입력완료). 끝까지 안 열리면 (None, None)."""
    end = time.time() + timeout
    prev = None
    while True:
        bg, bottom = _layout()
        if bg and prev and _same(bg, prev):
            return bg, bottom
        prev = bg
        if time.time() >= end:
            return (bg, bottom) if bg else (None, None)
        time.sleep(gap)


def _bright(img, x0, y0, x1, y1, thr=200):
    """칸 가운데 영역에 흰 글자 픽셀이 몇 개인지."""
    box = img.crop((int(x0), int(y0), int(x1), int(y1)))
    return sum(1 for p in box.getdata() if p >= thr)


def read(img=None, rect=None, bottom=None):
    """{'a': (x_pt, y_pt), ...} 와 확인 버튼 좌표. 칸 수가 예상과 다르면 ValueError.
    rect: 키패드 배경 그림 요소, bottom: '입력완료' 요소(둘 다 WDA 포인트). 안 주면 폰에서 읽는다."""
    rect = rect or _bg_rect()
    if not rect:
        raise ValueError("보안 키패드가 열려 있지 않습니다")
    img = img or _shot()
    from . import ios
    scale = ios._scale(img)
    if bottom is None:
        bottom = next((e for e in ios.elements() if e["label"] == "입력완료"), None)
    top = rect["y"]
    # 키 4줄은 키패드 위쪽부터 아래 버튼 줄(입력완료) 위까지를 4등분한다
    last = (bottom["y"] if bottom else rect["y"] + rect["h"] * 0.8)
    pitch = (last - top) / 4.0
    cw = rect["w"] / COLS
    keys = {}
    for r, chars in enumerate(ROWS):
        y0, y1 = top + r * pitch, top + (r + 1) * pitch
        # 큰 글자는 칸 위쪽 60%에 있다(아래는 작은 한글 자모)
        cells = range(1, 9) if r == 3 else range(COLS)
        filled = []
        for c in cells:
            x0, x1 = rect["x"] + c * cw, rect["x"] + (c + 1) * cw
            n = _bright(img, (x0 + cw * 0.2) * scale, (y0 + pitch * 0.1) * scale,
                        (x1 - cw * 0.2) * scale, (y0 + pitch * 0.6) * scale)
            if n > 25:
                filled.append(((x0 + x1) / 2, (y0 + y1) / 2))
        if len(filled) != len(chars):
            raise ValueError(f"{r + 1}행 키 {len(filled)}개(예상 {len(chars)}개) — 키패드 배치가 예상과 다릅니다")
        keys.update(dict(zip(chars, filled)))
    return keys, ((bottom["cx"], bottom["cy"]) if bottom else None)


def _reshuffle():
    """키패드 '재배열'을 누른다(키를 하나도 누르기 전에만 쓴다). 눌렀으면 True."""
    from . import ios
    btn = next((e for e in ios.elements() if e["label"].replace(" ", "") == "재배열"), None)
    if not btn:
        return False
    ios.tap(btn["cx"], btn["cy"])
    time.sleep(0.5)
    return True


def type_secure(secret, confirm=True):
    """비밀번호를 누른다. 출력·로그에 글자를 남기지 않는다. (성공, 오류문)"""
    from . import ios
    bad = sorted({ch for ch in secret if ch not in "".join(ROWS)})
    if bad:
        return False, "숫자·영어 소문자가 아닌 글자가 있어 자동 입력하지 않습니다(사람이 폰에서 입력)"
    bg, bottom = wait_layout()
    if not bg:
        return False, "보안 키패드가 열리지 않았습니다"
    # 줄 수가 안 맞으면 (1) 아직 움직이는 중일 수 있어 한 번 다시 읽고, (2) 그래도 안 맞으면 '재배열'을 한 번 눌러
    # 새 배열을 읽는다. 여기까지는 아직 아무 키도 안 눌렀다(틀린 비밀번호가 들어갈 일이 없다).
    for attempt in range(3):
        try:
            keys, ok_btn = read(rect=bg, bottom=bottom)
            break
        except ValueError as e:
            if attempt == 2:
                return False, f"{e}(재배열 뒤에도 같음)"
            if attempt == 1 and not _reshuffle():
                return False, str(e)
            time.sleep(0.4)
            bg, bottom = wait_layout(timeout=2.0)
            if not bg:
                return False, str(e)
    for ch in secret:      # 한 글자씩 누른다(한 번에 몰아 보내면 빠지는 키가 생길 수 있다 — 틀린 비밀번호는 계정 잠김 위험)
        x, y = keys[ch]
        ios.tap(x, y)
        time.sleep(0.12)
    if confirm and ok_btn:
        ios.tap(*ok_btn)
        time.sleep(0.6)
    return True, None

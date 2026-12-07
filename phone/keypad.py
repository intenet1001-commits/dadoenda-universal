"""보안 키패드 판독. 출처: nhdesign6-overseas-order 스킬 nhorder/keypad.py(2026-10-08).
엔투 앱은 '확인' 버튼이 주황이라 초록 또는 주황 띠를 모두 확인 버튼으로 본다.

호출마다 배열이 바뀌지만 **입력 중에는 바뀌지 않는다**. 격자가 균일(x = 49 + 98k)하므로
고정 열에서 글자를 잘라 템플릿과 대조하면 전 키를 읽을 수 있다.
'확인' 초록 버튼은 **화면 최하단의 넓은 초록 띠**만 봐야 한다(저장하기 체크 같은
다른 초록 요소와 합쳐지면 좌표가 틀어진다).
"""
import os, time
import numpy as np
from PIL import Image
from . import adb as dev

GRID_X = [49 + 98 * k for k in range(11)]
# 보이는 키의 '순서'는 항상 같고 빈칸 위치만 바뀐다 → 순서대로 대응시킨다.
# 백스페이스가 두 칸으로 잡히는 경우가 있어 뒤쪽 여분은 무시한다.
LAYOUT = [list("1234567890"), list("qwertyuiop"), list("asdfghjkl"),
          [None] + list("zxcvbnm") + [None, None]]


def green_confirm(img):
    a = np.asarray(img.convert("RGB")).astype("int16")
    r_, g_, b_ = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    g = ((g_ > r_ + 25) & (g_ > b_ + 40) & (g_ > 120)) | ((r_ > 200) & (r_ > g_ + 40) & (g_ > b_ + 60))
    g[:1200] = False
    cnt = g.sum(axis=1); runs, r = [], None
    for y in range(1200, g.shape[0]):
        if cnt[y] > 150:
            r = [y, y] if r is None else [r[0], y]
        else:
            if r and r[1] - r[0] >= 55:
                runs.append(tuple(r))
            r = None
    if r and r[1] - r[0] >= 55:
        runs.append(tuple(r))
    if not runs:
        return None
    y0, y1 = runs[-1]
    xs = np.where(g[y0:y1 + 1].sum(axis=0) > 10)[0]
    return (int((xs.min() + xs.max()) // 2), (y0 + y1) // 2) if len(xs) else None


def is_open(img):
    """The secure keypad is on screen: at least three rows of keys above its green 확인 band.
    A white notice popup with a green 닫기 button reads as one bright "row" (measured
    2026-09-30), so a single row is not a keypad."""
    rc, _ = _rows(img)
    return bool(rc) and len(rc) >= 3


def _rows(img):
    gb = green_confirm(img)
    if not gb:
        return None, None
    yF = gb[1]
    a = np.asarray(img.convert("L")).astype("float32")
    top = max(0, yF - 780)
    bright = (a[top:yF - 70, 20:1060] > 190).sum(axis=1)
    rows, run = [], None
    for i, v in enumerate(bright):
        if v > 25:
            run = [i, i] if run is None else [run[0], i]
        else:
            if run and run[1] - run[0] >= 12:
                rows.append((top + run[0], top + run[1]))
            run = None
    if run and run[1] - run[0] >= 12:
        rows.append((top + run[0], top + run[1]))
    out = []
    for y0, y1 in rows[-4:]:
        cells = []
        for cx in GRID_X:
            sub = (a[y0:y1 + 1, cx - 44:cx + 44] > 190)
            if sub.sum() < 25:
                continue
            xs = np.where(sub.any(axis=0))[0]
            cells.append((cx, cx - 44 + int(xs.min()), cx - 44 + int(xs.max())))
        out.append(((y0 + y1) // 2, y0, y1, cells))
    return out, gb


def _norm(m, size=(46, 40)):
    return np.asarray(Image.fromarray((m * 255).astype("uint8")).resize(size, Image.BILINEAR)).astype("float32") / 255.0


def _glyph(img, y0, y1, x0, x1, pad=4):
    a = np.asarray(img.convert("L")).astype("float32")
    return (a[max(0, y0 - pad):y1 + pad, max(0, x0 - pad):x1 + pad] > 190).astype("float32")


def build_templates(img, tpl_dir):
    """키패드 스크린샷 1장에서 글자 템플릿 생성(앱마다 1회)."""
    os.makedirs(tpl_dir, exist_ok=True)
    rc, _ = _rows(img)
    if not rc:
        raise RuntimeError("키패드를 찾지 못했습니다(확인 버튼 미검출)")
    made = []
    for (y, y0, y1, cells), chars in zip(rc, LAYOUT):
        need = sum(1 for ch in chars if ch)
        if len(cells) < need:
            print(f"  행 건너뜀: 셀 {len(cells)} < 필요 {need}")
            continue
        for (cx, x0, x1), ch in zip(cells, chars):
            if ch:
                np.save(os.path.join(tpl_dir, f"{ch}.npy"), _norm(_glyph(img, y0, y1, x0, x1)))
                made.append(ch)
    return sorted(made)


def read(img, tpl_dir):
    """현재 키패드 → ({문자: (x,y)}, 확인버튼좌표)"""
    rc, gb = _rows(img)
    if not rc:
        return None, None
    tpls = {f[:-4]: np.load(os.path.join(tpl_dir, f))
            for f in os.listdir(tpl_dir) if f.endswith(".npy")}
    m = {}
    for y, y0, y1, cells in rc:
        for cx, x0, x1 in cells:
            gm = _norm(_glyph(img, y0, y1, x0, x1))
            best, bch = None, None
            for ch, t in tpls.items():
                d = float(np.abs(gm - t).mean())
                if best is None or d < best:
                    best, bch = d, ch
            if best is not None and best < 0.12 and bch not in m:
                m[bch] = (cx, y)
    return m, gb


def type_secure(secret, tpl_dir, confirm=True, tries=3):
    """보안 키패드로 문자열 입력. 성공 시 (True, None)."""
    for _ in range(tries):
        m, ok = read(dev.stable(tries=2), tpl_dir)
        if not m:
            time.sleep(1.5); continue
        miss = [c for c in secret if c not in m]
        if miss:
            return False, f"키패드에서 못 찾은 글자 {len(miss)}개(인식 {len(m)}개 · 아무 키도 누르지 않음)"
        for c in secret:
            dev.tap(*m[c]); time.sleep(0.3)
        if confirm:
            time.sleep(0.3); dev.tap(*ok); time.sleep(0.8)
        return True, None
    return False, "보안 키패드를 읽지 못했습니다(키패드가 안 떴거나 가려짐 · 아무 키도 누르지 않음)"

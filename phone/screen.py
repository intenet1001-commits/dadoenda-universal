"""화면 상태 판정 · 예기치 않은 팝업 처리.

이 앱은 uiautomator가 동작하지 않아(`could not get idle state`) 글자를 읽을 수 없다.
그래서 판정은 **화면 영역 템플릿 비교**로 한다. 앵커는 앱 버전마다 다시 떠야 한다.
"""
import os, time
import numpy as np
from PIL import Image
from . import adb as dev


class Screen:
    def __init__(self, tpl_dir):
        self.tpl = tpl_dir

    def save_anchor(self, name, img, box):
        os.makedirs(self.tpl, exist_ok=True)
        img.crop(tuple(box)).save(os.path.join(self.tpl, f"{name}.png"))

    def match(self, name, img, box, tol=6.0):
        f = os.path.join(self.tpl, f"{name}.png")
        if not os.path.exists(f):
            return False, 999.0
        t = np.asarray(Image.open(f).convert("RGB")).astype("int16")
        c = np.asarray(img.crop(tuple(box)).convert("RGB")).astype("int16")
        if t.shape != c.shape:
            return False, 999.0
        d = float(np.abs(t - c).mean())
        return d < tol, d


def has_overlay(img=None, thr=170, min_run=110):
    """딤 오버레이(전면 모달·바텀시트) 판정."""
    img = img or dev.stable(tries=2)
    a = np.asarray(img.convert("RGB"))[200:1950]
    dark = (a[:, :36].mean(axis=(1, 2)) < thr) & (a[:, -36:].mean(axis=(1, 2)) < thr)
    run = best = 0
    for d in dark:
        run = run + 1 if d else 0
        best = max(best, run)
    return best >= min_run


def find_green_button(img, y_lo=1200, y_hi=2250, min_w=150):
    """화면 하단의 넓은 초록 버튼(확인·다음·진행하기) 중심 좌표."""
    a = np.asarray(img.convert("RGB")).astype("int16")
    g = (a[:, :, 1] > a[:, :, 0] + 25) & (a[:, :, 1] > a[:, :, 2] + 40) & (a[:, :, 1] > 120)
    cnt = g.sum(axis=1); runs, r = [], None
    for y in range(y_lo, min(y_hi, g.shape[0])):
        if cnt[y] > min_w:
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


def find_coachmark(img=None):
    """검은 말풍선 코치마크 중심. 말풍선 자체를 눌러야 사라진다."""
    img = img or dev.stable(tries=2)
    a = np.asarray(img.convert("L")).astype("float32")
    cnt = (a < 70)[:, 40:1040].sum(axis=1)
    best = run = None
    for y in range(260, min(1960, a.shape[0])):
        if cnt[y] > 260:
            run = [y, y] if run is None else [run[0], y]
        else:
            if run and run[1] - run[0] >= 70 and (best is None or run[1] - run[0] > best[1] - best[0]):
                best = run
            run = None
    if run and run[1] - run[0] >= 70 and (best is None or run[1] - run[0] > best[1] - best[0]):
        best = run
    if not best:
        return None
    ys = (best[0] + best[1]) // 2
    xs = np.where(a[ys] < 70)[0]
    return (int((xs.min() + xs.max()) // 2), ys) if len(xs) >= 40 else None


def clear_coachmark(tries=3):
    for _ in range(tries):
        c = find_coachmark()
        if not c:
            return True
        dev.tap(*c); time.sleep(1.5)
    return find_coachmark() is None


def advance_popups(max_steps=6, log=None):
    """주문 경로에서 나타나는 안내·동의 팝업을 초록 버튼으로 차례로 넘긴다.
    넘긴 횟수를 돌려준다. 거래비밀번호 요구 화면은 넘기지 않고 멈춘다."""
    n = 0
    for _ in range(max_steps):
        img = dev.stable(tries=2)
        if not has_overlay(img):
            break
        from . import keypad
        if keypad.is_open(img):
            break                       # 보안 키패드가 뜬 상태 → 호출자가 처리
        btn = find_green_button(img)
        if not btn:
            break
        if log:
            log(f"팝업 넘김 → {btn}")
        dev.tap(*btn); time.sleep(3.0)
        n += 1
    return n

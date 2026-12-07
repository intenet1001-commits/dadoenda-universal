"""adb 기기 제어. 화면 캡처, 탭, 입력, 앱 정보.

adb 경로: PHONE_ADB 환경변수 > ~/Library/Android/sdk/platform-tools/adb > PATH의 adb.
폰이 여러 대면 ANDROID_SERIAL 로 고른다.
"""
import html, io, os, re, shutil, subprocess, time

_SDK = os.path.expanduser("~/Library/Android/sdk/platform-tools/adb")
ADB = os.environ.get("PHONE_ADB") or (_SDK if os.path.exists(_SDK) else shutil.which("adb") or "adb")


def path():
    """지금의 adb 경로. 페이지 서버처럼 오래 도는 프로세스가 켜진 뒤에 '연결 준비'가 SDK adb를 깔면
    처음 정한 ADB('adb', PATH)는 없는 명령이라, 부를 때마다 다시 본다(로그 요약에서 안드로이드가 안 보이던 원인)."""
    if os.environ.get("PHONE_ADB"):
        return os.environ["PHONE_ADB"]
    if ADB != "adb" and ADB != _SDK:        # 시험 등에서 바꿔 둔 값은 그대로
        return ADB
    return _SDK if os.path.exists(_SDK) else shutil.which("adb") or ADB


def run(*args, timeout=120, binary=False):
    p = subprocess.run([path(), *args], capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)
    return p.stdout if binary else p.stdout.decode("utf-8", "replace") + p.stderr.decode("utf-8", "replace")


def sh(cmd, timeout=120):
    p = subprocess.run([path(), "shell", cmd], capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)
    return p.stdout.decode("utf-8", "replace")


def running(pkg):
    """앱 프로세스가 살아 있나. 꺼진 앱을 띄우면 처음부터 켜져 로그인이 풀린다."""
    return bool(sh(f"pidof {pkg}").strip())


def devices():
    out = run("devices")
    return [l.split()[0] for l in out.splitlines()[1:] if l.strip().endswith("device")]


def model(serial):
    try:
        return run("-s", serial, "shell", "getprop", "ro.product.model", timeout=10).strip() or serial[-4:]
    except Exception:  # noqa: BLE001
        return serial[-4:]


def choose(pinned=None):
    """안드로이드가 여러 대일 때 쓸 폰(serial, 안내 한 줄). 정해 둔 폰이 꽂혀 있으면 그 폰, 아니면 첫 번째.
    adb는 여러 대면 -s 없이는 'more than one device'로 실패한다 → ANDROID_SERIAL로 정해 준다(2026-11-26)."""
    ds = devices()
    if not ds:
        return None, ""
    if pinned in ds:
        return pinned, ""
    d = ds[0]
    note = f"정해 둔 안드로이드가 꽂혀 있지 않아 연결된 {model(d)}로 합니다" if pinned else ""
    if len(ds) > 1:
        rows = " · ".join(f"{i} {model(x)}" for i, x in enumerate(ds, 1))
        note = (note + " · " if note else "") + \
            f"안드로이드 {len(ds)}대({rows}) 중 1번 {model(d)}로 합니다(바꾸기: `phone use android <번호>`)"
    return d, note


def cap():
    # PNG(-p)로 받는다. 압축 없는 원본이 더 느렸다(2026-11-17 SM-S947N: -p 0.22초, 원본 0.42초, 5번씩 잼)
    from PIL import Image
    out = run("exec-out", "screencap", "-p", timeout=90, binary=True)
    return Image.open(io.BytesIO(out)).convert("RGB")


def tap(x, y):
    sh(f"input tap {int(x)} {int(y)}")


def swipe(x1, y1, x2, y2, ms=500):
    sh(f"input swipe {int(x1)} {int(y1)} {int(x2)} {int(y2)} {int(ms)}")


def text(s):
    # 일반 키보드 칸에만 쓴다(아이디·검색어). 보안 키패드는 keypad.type_secure.
    sh("input text " + re.sub(r"([^A-Za-z0-9_.@-])", r"\\\1", s))


def key(name):
    sh(f"input keyevent {name}")


def back():
    key("KEYCODE_BACK")


def size():
    m = re.search(r"(\d+)x(\d+)", sh("wm size"))
    return (int(m.group(1)), int(m.group(2))) if m else (1080, 2340)


def focus():
    m = re.search(r"mCurrentFocus=Window\{\S+ \S+ ([^}\s]+)\}", sh("dumpsys window | grep mCurrentFocus"))
    return m.group(1) if m else ""


def resumed():
    """앞에 떠 있는(재개된) 화면 'pkg/.Activity' 또는 ''. 앱 전환이 끝났는지 볼 때 쓴다."""
    out = sh("dumpsys activity activities | grep -E 'topResumedActivity|mResumedActivity'", timeout=15)
    m = re.search(r"(?:topResumedActivity|mResumedActivity)[=:]\s*ActivityRecord\{\S+ \S+ ([^}\s]+)", out)
    return m.group(1) if m else ""


def diff(a, b):
    import numpy as np
    return float(np.mean(np.abs(a.astype("int16") - b.astype("int16"))))


def stable(tries=4, gap=0.7, tol=0.35):
    """토스트·애니메이션이 지나갈 때까지 기다린 화면."""
    import numpy as np
    prev = cap(); pa = np.asarray(prev)
    for _ in range(tries):
        time.sleep(gap)
        cur = cap(); ca = np.asarray(cur)
        if ca.shape == pa.shape and diff(ca, pa) < tol:
            return cur
        prev, pa = cur, ca
    return prev


def dump():
    """uiautomator 노드 목록 [(text, resource-id, (x1,y1,x2,y2), checked)].
    나무·엔투 앱 본 화면은 WebView가 멈추지 않아 덤프가 실패한다(빈 목록). 시스템 창·설정 앱·권한 창에만 쓴다."""
    sh("rm -f /sdcard/mts_ui.xml")
    sh("uiautomator dump /sdcard/mts_ui.xml", timeout=40)
    x = sh("cat /sdcard/mts_ui.xml")
    out = []
    for m in re.finditer(r"<node [^>]*>", x):
        t = m.group(0)
        tx = re.search(r' text="([^"]*)"', t)
        rid = re.search(r'resource-id="([^"]*)"', t)
        b = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', t)
        ck = re.search(r'checked="(\w+)"', t)
        if b:
            out.append((html.unescape(tx.group(1)) if tx else "", rid.group(1).split("/")[-1] if rid else "",
                        tuple(map(int, b.groups())), bool(ck and ck.group(1) == "true")))
    return out


def tap_node(node):
    x1, y1, x2, y2 = node[2]
    tap((x1 + x2) // 2, (y1 + y2) // 2)


def pkg_info(pkg):
    """설치 정보 dict(없으면 None): version, code, updated, installer."""
    d = sh(f"dumpsys package {pkg}")
    v = re.search(r"versionName=(\S+)", d)
    if not v:
        return None
    g = lambda rx: (re.search(rx, d).group(1) if re.search(rx, d) else "")
    return {"version": v.group(1), "code": g(r"versionCode=(\d+)"), "updated": g(r"lastUpdateTime=([\d-]+ [\d:]+)"),
            "installer": g(r"installerPackageName=(\S+)")}


def force_stop(pkg):
    sh(f"am force-stop {pkg}")


def launch(pkg):
    sh(f"monkey -p {pkg} -c android.intent.category.LAUNCHER 1")

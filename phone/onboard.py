"""연결 준비(온보딩) 점검표. 표준 라이브러리만 쓴다(처음 맥에서도 돈다).

점검마다 who 가 정해져 있다.
  ai      AI가 직접 고친다(fix). sudo가 필요하면 macOS 관리자 암호 창을 띄운다(사람은 맥 암호만 입력).
  phone   폰에서 사람이 누른다(안내 문구와 사진을 페이지에 보여 준다).
  input   사람이 뜨는 창에 아이디·비밀번호를 넣는다(로컬 프로필 페이지, Apple 로그인 창).
  approve 사람이 버튼 하나를 누른다(설치 동의, 권한 허용).

결과는 ~/.cache/phone-test/onboard.json 에 남고, 로컬 페이지(`phone page`)가 그대로 보여 준다.
"""
import glob, json, os, platform, re, shlex, shutil, subprocess, threading, time
from hashlib import sha256

HOME = os.path.expanduser("~")
CACHE = os.path.join(HOME, ".cache/phone-test")
VENV = os.path.join(CACHE, "venv")
UNIVERSAL = os.environ.get("PHONE_UNIVERSAL_SETUP") == "1"
SETUP_CACHE = os.path.join(CACHE, "universal") if UNIVERSAL else CACHE
STATUS = os.path.join(SETUP_CACHE, "onboard.json")
PREFS = os.path.join(SETUP_CACHE, "prefs.json")   # 페이지에서 고른 '쓸 폰'·'함께할 AI'
PHONES = ("안드로이드", "아이폰")
OPTIONAL = {"claude-app", "codex-app"}  # 없어도 테스트폰이 돈다(있으면 편함)
# 필수 프로그램: 페이지가 열리면 누르지 않아도 먼저 설치한다(사람 할 일 없음). 그다음 Claude·Codex 로그인(OAuth)만 하면
# AI가 터미널에서 나머지 연결 준비를 '확인 없이' 진행한다(2026-11-25 사용자 결정: ego lite·두 CLI도 강제 설치).
# 계정이 없다고 한 AI의 CLI도 깐다(로그인만 건너뜀). 순서가 곧 설치 순서(Node.js → agent-desktop).
BASE = ("venv", "ocr", "node", "agent-desktop", "claude-cli", "codex-cli", "ego")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SDK_ADB = os.path.join(HOME, "Library/Android/sdk/platform-tools/adb")
PLATFORM_TOOLS_URL = "https://dl.google.com/android/repository/platform-tools-latest-darwin.zip"
AGENT_DESKTOP_SKILL = "https://github.com/vercel-labs/agent-desktop"


def sh(cmd, timeout=60, shell=False):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, shell=shell,
                           stdin=subprocess.DEVNULL)
        return p.returncode, (p.stdout + p.stderr).strip()
    except FileNotFoundError:
        return 127, "없음"
    except subprocess.TimeoutExpired:
        return 124, "시간 초과"


def which(name):
    p = shutil.which(name)
    if p:
        return p
    for d in (os.path.join(HOME, ".local/bin"), os.path.join(HOME, ".npm-global/bin"), "/opt/homebrew/bin", "/usr/local/bin"):
        if os.path.exists(os.path.join(d, name)):
            return os.path.join(d, name)
    return None


CANCEL_MSG = "맥 암호 창에서 취소했습니다. 다시 누르면 다시 묻습니다"
NET_MSG = "인터넷에 연결돼 있지 않아 받지 못했습니다. 와이파이(인터넷 연결)를 확인하고 다시 눌러 주세요"
NO_XCODE_MSG = "Xcode를 먼저 설치해야 합니다"


def _fail(what, out):
    """받기·설치 실패를 사람 말로 돌려준다. 원시 오류는 화면에 쏟지 않고 기록(로그)에만 남겨
    '로그 내려받기'로 담당자에게 보낼 수 있게 한다."""
    from . import runlog
    try:
        runlog.note(f"{what} 실패: " + (out or "")[-600:])
    except Exception:
        pass
    return (f"{what}에 실패했습니다. 인터넷 연결을 확인하고 '다시 확인'을 눌러 주세요. "
            "그래도 안 되면 '로그 내려받기'로 받은 파일을 담당자에게 보내 주세요")
_NET_ERR = re.compile(r"Could not resolve host|nodename nor servname|URLError|urlopen error|Network is unreachable|"
                      r"Temporary failure in name resolution|Failed to establish a new connection|"
                      r"No route to host|Name or service not known", re.I)


# 맥 화면 차례: 사람이 맥에서 하는 일(손쉬운 사용·브라우저 로그인·Xcode 계정)과 맥 암호 창이 겹치지 않게 한다
_MAC = threading.Condition()
_MAC_ST = {"who": None, "owner": None, "admin": 0}


def _osa_quote(s):
    return s.replace("\\", "\\\\").replace('"', '\\"')


def admin(script, why="프로그램을 설치합니다."):
    """관리자 권한 명령: macOS 암호 창이 뜨고 사람은 맥 암호만 넣는다. (코드, 출력)
    맥이 잠겨 있으면 창을 띄우지 않고 LOCKED_MSG, 사람이 취소하면 CANCEL_MSG를 돌려준다."""
    if mac_locked():
        return 1, LOCKED_MSG
    me = threading.get_ident()
    with _MAC:          # 사람이 맥 화면에서 로그인·설정을 하는 중이면 그 일이 끝난 뒤 암호 창을 띄운다(맥 화면엔 한 번에 하나)
        while _MAC_ST["who"] and _MAC_ST["owner"] != me:
            _MAC.wait(2)
        _MAC_ST["admin"] += 1
    try:
        prompt = _osa_quote(f"테스트폰: {why} 맥 로그인 암호를 넣어 주세요.")
        rc, out = sh(["osascript", "-e", f'do shell script "{_osa_quote(script)}" with prompt "{prompt}" '
                      f"with administrator privileges"], timeout=1800)
    finally:
        with _MAC:
            _MAC_ST["admin"] -= 1
            _MAC.notify_all()
    if rc and "-128" in out:
        return rc, CANCEL_MSG
    return rc, out


def _admin_fail(out, head="설치 실패: "):
    """admin() 실패 문구: 잠김·취소는 그 문장 그대로, 그 밖에는 앞말 + 끝부분."""
    return out if out in (LOCKED_MSG, CANCEL_MSG) else head + out[-200:]


def net_error(text):
    return bool(text) and bool(_NET_ERR.search(str(text)))


def _no_xcode():
    return not os.path.exists("/Applications/Xcode.app")


# ---------------- 맥 ----------------

def c_clt():
    rc, out = sh(["xcode-select", "-p"])
    return rc == 0, "설치됨" if rc == 0 else "맥 기본 개발 도구가 없습니다(AI가 설치 · 맥 암호 한 번)"


# 이 표시 파일이 있으면 softwareupdate 목록에 '명령어 라인 도구'가 나온다(Homebrew 설치 스크립트와 같은 방법, 경로는 macOS가 정함)
CLT_FLAG = "/tmp/.com.apple.dt.CommandLineTools.installondemand.in-progress"


def _ver(s):
    return tuple(int(x) for x in re.findall(r"\d+", str(s or ""))[:3]) or (0,)


def f_clt():
    """설치 창 클릭 없이 softwareupdate로 받는다(맥 암호 창 한 번). 목록에 없으면 예전처럼 설치 창을 띄운다."""
    if mac_locked():
        return LOCKED_MSG
    try:
        open(CLT_FLAG, "a").close()
        rc, out = sh(["softwareupdate", "-l"], timeout=600)
        labels = re.findall(r"^\s*\*\s*Label:\s*(Command Line Tools[^\n]*?)\s*$", out, re.M) or \
            re.findall(r"^\s*\*\s*(Command Line Tools[^\n]*?)\s*$", out, re.M)
        labels = [x for x in labels if "beta" not in x.lower()] or labels
        if labels:
            label = max(labels, key=lambda x: _ver(x.rsplit("-", 1)[-1]))
            script, why = f"softwareupdate -i {shlex.quote(label)}", "맥 기본 개발 도구(명령어 라인 도구)를 설치합니다."
            pkg = None if c_node()[0] else _node_pkg()[0]
            if pkg:      # Node.js도 같은 맥 암호 창으로 함께 깐다(암호 창 한 번 줄임). 결과는 개발자 도구 쪽으로 판단한다
                script = f"{script}; r=$?; installer -pkg {shlex.quote(pkg)} -target / >/dev/null 2>&1; exit $r"
                why = "맥 기본 개발 도구와 Node.js(AI 도구에 필요)를 함께 설치합니다."
            rc, out = admin(script, why)
            if out in (LOCKED_MSG, CANCEL_MSG):
                return out
            if rc == 0 and sh(["xcode-select", "-p"])[0] == 0:
                return "설치함(" + label.replace("Command Line Tools for Xcode-", "Xcode ") + ")" + (
                    " · Node.js도 함께 설치" if pkg and c_node()[0] else "")
    finally:
        try:
            os.remove(CLT_FLAG)
        except OSError:
            pass
    sh(["xcode-select", "--install"])
    if _clt_assist() == "installed":
        return "설치함(설치 창)"
    return "사람이 할 일: 맥에 뜬 설치 창에서 '설치' → '동의'를 누르고, 끝나면 '다시 확인'을 눌러 주세요"


def _clt_assist():
    """설치 창의 '설치'·'동의'를 AI가 누르고(접근성 허용이 있으면) 설치가 끝나길 기다린다. 못 누르면 맥 화면 카드로 알린다."""
    from . import axauto, coach
    card = {"badge": "맥 화면", "dark": False, "title": "개발자 도구 설치 창", "buttons": []}

    def show(text, rect):
        target = {"kind": "element", "rect": rect} if rect else {"kind": "window", "bundle": axauto.CLT_APP}
        coach.show("clt", **card, headline=text, target=target)

    try:
        return axauto.clt_dialog(lambda: sh(["xcode-select", "-p"])[0] == 0, show=show,
                                 running=lambda: sh(["pgrep", "-f", "Install Command Line Developer Tools"])[0] == 0)
    finally:
        coach.hide("clt")


def c_venv():
    py = os.path.join(VENV, "bin/python")
    if not os.path.exists(py):
        return False, "테스트에 필요한 기본 프로그램이 아직 안 깔렸습니다('한 번에 설치'로 깔립니다)"
    rc, out = sh([py, "-c", "import numpy, PIL, pymobiledevice3, openpyxl; print('ok')"])   # openpyxl: 캡처를 엑셀로 저장
    return rc == 0, "numpy·Pillow·pymobiledevice3·openpyxl 준비됨" if rc == 0 else "필요한 프로그램 일부가 빠졌습니다('한 번에 설치'로 채웁니다)"


VENV_OK = os.path.join(VENV, ".phone-ok")   # pip까지 끝났다는 표시(bin/phone이 본다). 반쯤 만든 venv는 이 표시가 없다


def f_venv():
    os.makedirs(CACHE, exist_ok=True)
    try:
        os.remove(VENV_OK)
    except OSError:
        pass
    if not os.path.exists(os.path.join(VENV, "bin/python")):
        rc, out = sh(["/usr/bin/python3", "-m", "venv", VENV], timeout=300)
        if rc:
            return _fail("작업 환경 만들기", out)
    rc, out = sh([os.path.join(VENV, "bin/pip"), "-q", "install", "--upgrade", "numpy", "pillow", "pymobiledevice3", "openpyxl"],
                 timeout=1200)
    if rc:
        return NET_MSG if net_error(out) else _fail("필요한 프로그램 설치", out)
    with open(VENV_OK, "w") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S\n"))
    return "설치함"


def c_ocr():
    from . import ocr
    if os.path.exists(ocr.BIN) and os.path.getmtime(ocr.BIN) >= os.path.getmtime(ocr.SRC):
        return True, "글자 인식(macOS Vision) 준비됨"
    return False, "글자 인식 도구를 아직 만들지 않았습니다"


def f_ocr():
    from . import ocr
    ocr._binary()
    return "만듦"


def c_node():
    node = which("node")
    if not node:
        return False, "테스트에 필요한 기본 프로그램(Node.js)이 아직 없습니다('한 번에 설치'로 깔립니다)"
    return True, sh([node, "-v"])[1]


NODE_FAIL = "Node.js 설치 파일을 받지 못했습니다. 인터넷 연결을 확인하고 다시 눌러 주세요"


def _node_pkg():
    """Node.js LTS 설치 파일을 받아 둔다(맥 암호는 묻지 않음) → (파일, 버전). 못 받으면 (None, None)."""
    import urllib.request
    try:
        rel = json.load(urllib.request.urlopen("https://nodejs.org/dist/index.json", timeout=30))
        lts = next(r for r in rel if r.get("lts"))
    except (OSError, ValueError, StopIteration):     # URLError도 OSError
        return None, None
    url = f"https://nodejs.org/dist/{lts['version']}/node-{lts['version']}.pkg"
    pkg = os.path.join(CACHE, os.path.basename(url))
    os.makedirs(CACHE, exist_ok=True)
    rc, out = sh(["curl", "-fsSL", "-o", pkg, url], timeout=900)
    if rc or not os.path.isfile(pkg) or os.path.getsize(pkg) == 0:   # 받지 못했으면 맥 암호를 묻지 않는다
        try:
            os.remove(pkg)
        except OSError:
            pass
        return None, None
    return pkg, lts["version"]


def f_node():
    if c_node()[0]:                   # 개발자 도구와 함께 이미 깔렸다(맥 암호 창을 다시 띄우지 않는다)
        return "이미 설치됨"
    pkg, ver = _node_pkg()
    if not pkg:
        return NODE_FAIL
    rc, out = admin(f"installer -pkg '{pkg}' -target /", "Node.js(AI 도구에 필요)를 설치합니다.")
    return f"Node {ver} 설치" if rc == 0 else _admin_fail(out)


def c_agent_desktop():
    ad = which("agent-desktop")
    if not ad:
        return False, "agent-desktop이 없습니다"
    skill = os.path.exists(os.path.join(ROOT, ".claude/skills/agent-desktop/SKILL.md"))
    v = sh([ad, "version"])[1]
    m = re.search(r'"version":"([\d.]+)"\}', v)
    return skill, f"agent-desktop {m.group(1) if m else '?'}" + ("" if skill else " (프로젝트 스킬 없음)")


def f_agent_desktop():
    npm = which("npm")
    if not npm:
        return "npm이 없어 먼저 Node.js가 필요합니다"
    msg = []
    if not which("agent-desktop"):
        rc, out = sh([npm, "install", "-g", "agent-desktop"], timeout=600)
        msg.append("CLI 설치" if rc == 0 else _fail("AI 도구 설치", out))
    npx = which("npx") or "npx"
    rc, out = sh([npx, "-y", "skills", "add", AGENT_DESKTOP_SKILL, "--skill", "agent-desktop", "-a", "claude-code",
                  "-a", "codex", "-y", "--copy"], timeout=600)
    msg.append("스킬 설치" if rc == 0 else _fail("스킬 설치", out))
    return ", ".join(msg)


def _cwd_root(fn):
    def w():
        old = os.getcwd()
        os.chdir(ROOT)
        try:
            return fn()
        finally:
            os.chdir(old)
    return w


def mac_locked():
    """맥 화면이 잠겨 있으면 True(모르면 None). 잠긴 동안에는 agent-desktop이 창을 못 보고, 맥에 뜨는 창도 사람이 못 본다."""
    import ctypes
    try:
        cg = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
        cf = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        cg.CGSessionCopyCurrentDictionary.restype = ctypes.c_void_p
        cf.CFStringCreateWithCString.restype = ctypes.c_void_p
        cf.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
        cf.CFDictionaryGetValue.restype = ctypes.c_void_p
        cf.CFDictionaryGetValue.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        cf.CFBooleanGetValue.argtypes = [ctypes.c_void_p]
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        d = cg.CGSessionCopyCurrentDictionary()
        if not d:
            return None
        k = cf.CFStringCreateWithCString(None, b"CGSSessionScreenIsLocked", 0x08000100)
        v = cf.CFDictionaryGetValue(d, k)
        locked = bool(v and cf.CFBooleanGetValue(v))
        cf.CFRelease(k)
        cf.CFRelease(d)
        return locked
    except (OSError, AttributeError):
        return None


LOCKED_MSG = "맥 화면이 잠겨 있습니다. 맥 잠금을 풀고(암호·Touch ID) 다시 눌러 주세요"


def c_ad_permission():
    ad = which("agent-desktop")
    if not ad:
        return False, "agent-desktop이 먼저 필요합니다"
    rc, out = sh([ad, "status"])
    try:
        st = json.loads(out.splitlines()[-1])["data"]["permissions"]["accessibility"]["state"]
    except Exception:  # noqa: BLE001
        st = "unknown"
    return st == "granted", {"granted": "켜짐", "denied": "꺼짐 · 목록에서 켜 주세요"}.get(st, f"확인 못 함({st})")


def f_ad_permission():
    """agent-desktop의 안내 창(어느 앱을 목록에 넣을지 보여 줌)으로 시스템 설정을 연다. 앱에서 연 페이지면 보통 '테스트폰'이다."""
    if mac_locked():
        return LOCKED_MSG
    ad = which("agent-desktop")
    if ad:
        rc, out = sh([ad, "permissions", "--guide"], timeout=30)
        try:
            state = json.loads(out.splitlines()[-1])["data"].get("guide")
        except Exception:  # noqa: BLE001
            state = None
        if state in ("started", "already_running"):
            return "시스템 설정과 안내 창을 띄웠습니다. 안내 창이 보여 주는 앱을 목록에 끌어 놓고 켜 주세요"
        if state == "not_needed":
            return "이미 켜져 있습니다"
    sh(["open", "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"])
    return "시스템 설정 › 개인정보 보호 및 보안 › 손쉬운 사용을 열었습니다. 목록에서 '테스트폰'(터미널에서 쓰면 그 터미널)을 켜 주세요"


# ---------------- AI 도구 ----------------
# 맥 앱은 nhcs(nhdesign-usher desktop_apps.rs)와 같은 출처에서 받고, 번들 ID·서명 팀·Gatekeeper를 확인한 뒤 복사한다.
DMG_APPS = {
    "codex": {"name": "Codex.app", "label": "Codex 앱", "url": "https://persistent.oaistatic.com/codex-app-prod/Codex.dmg",
              "bundle": "com.openai.codex", "team": "2DC432GLL2"},
    "ego": {"name": "ego lite.app", "label": "ego lite", "url": "https://cdn.ego.app/setup/macos/arm64/egolite.dmg",
            "bundle": "com.citrolabs.ego.lite", "team": "JGQLC6YQYJ", "arm64": True, "open": True},
    # claude.ai는 curl 다운로드를 막는다(403, 2026-11-16). 사람이 다운로드 페이지에서 받으면 그 파일을 확인해 설치한다.
    "claude": {"name": "Claude.app", "label": "Claude 앱", "url": None, "page": "https://claude.ai/download",
               "bundle": "com.anthropic.claudefordesktop", "team": "Q6L2SF6YDW", "dmg_glob": "Claude*.dmg"},
}
CLI_INSTALL = {   # 공식 설치 스크립트(nhcs 첫 실행 안내와 같은 명령)
    "claude": "curl -fsSL https://claude.ai/install.sh | bash",
    "codex": "curl -fsSL https://chatgpt.com/codex/install.sh | sh",
}


def _find_app(name, home=None):
    for d in ("/Applications", os.path.join(home or HOME, "Applications")):
        if os.path.isdir(os.path.join(d, name)):
            return os.path.join(d, name)
    return None


def _plist(app, key):
    rc, out = sh(["plutil", "-extract", key, "raw", "-o", "-", os.path.join(app, "Contents/Info.plist")])
    return out.strip() if rc == 0 else None


def _team(app):
    rc, out = sh(["codesign", "-dv", app])
    m = re.search(r"^TeamIdentifier=(\S+)", out, re.M)
    return m.group(1) if m else None


def _verify_source(app, spec):
    """설치 파일 안의 앱: 번들 ID·서명 팀·Gatekeeper(공증)가 맞아야 한다. 틀리면 이유(맞으면 None)."""
    if _plist(app, "CFBundleIdentifier") != spec["bundle"]:
        return "번들 ID가 다릅니다"
    if _team(app) != spec["team"]:
        return "서명한 회사가 다릅니다"
    if sh(["spctl", "-a", "-t", "exec", app], timeout=120)[0] != 0:
        return "Gatekeeper 확인 실패"
    return None


def _verify_copy(app):
    """복사본 전체 서명. ego lite DMG는 안쪽 파일에 Finder 정보(com.apple.FinderInfo)가 붙어 있어
    --strict가 거절한다(2026-11-16). 서명과 무관한 그 표시만 지우고 확인한다."""
    sh(["xattr", "-dr", "com.apple.FinderInfo", app], timeout=120)
    rc, out = sh(["codesign", "--verify", "--deep", "--strict", app], timeout=300)
    if rc == 0:
        return None
    return "서명 확인 실패" + (": " + out.splitlines()[-1][:120] if out else "")


def install_dmg(spec, dmg=None, dry=False, apps_dir=None):
    """dmg(없으면 spec['url']에서 받음)의 앱을 확인하고 /Applications(쓸 수 없으면 ~/Applications)에 넣는다.
    같은 이름의 다른 앱은 덮어쓰지 않는다. dry=True면 받기·확인까지만 한다."""
    import tempfile, platform as _pf
    if spec.get("arm64") and _pf.machine() != "arm64":
        return False, f"{spec['label']}는 Apple 실리콘 맥용 설치 파일만 있습니다"
    work = tempfile.mkdtemp(prefix="phone-app-")
    mnt = os.path.join(work, "mnt")
    try:
        if not dmg:
            dmg = os.path.join(work, "app.dmg")
            rc, out = sh(["curl", "-fsSL", "--max-time", "2400", "-o", dmg, spec["url"]], timeout=2500)
            if rc != 0:
                return False, "받기 실패: " + out[-160:]
        rc, out = sh(["hdiutil", "attach", "-nobrowse", "-readonly", "-noautoopen", "-mountpoint", mnt, dmg], timeout=300)
        if rc != 0:
            return False, "설치 파일 열기 실패: " + out[-160:]
        app = next((os.path.join(mnt, f) for f in sorted(os.listdir(mnt)) if f.endswith(".app")
                    and _plist(os.path.join(mnt, f), "CFBundleIdentifier") == spec["bundle"]), None)
        if not app:
            return False, "설치 파일 안에 맞는 앱이 없습니다"
        bad = _verify_source(app, spec)
        if bad:
            return False, bad + " — 설치하지 않았습니다"
        ver = _plist(app, "CFBundleShortVersionString") or "?"
        apps = apps_dir or ("/Applications" if os.access("/Applications", os.W_OK) else os.path.join(HOME, "Applications"))
        dest = os.path.join(apps, os.path.basename(app))
        if not dry and os.path.exists(dest) and _plist(dest, "CFBundleIdentifier") != spec["bundle"]:
            return False, f"{dest}에 다른 앱이 있어 덮어쓰지 않았습니다"
        if not dry:
            os.makedirs(apps, exist_ok=True)
        staging = os.path.join(work if dry else apps, f".{os.path.basename(app)}.phone-install")
        shutil.rmtree(staging, ignore_errors=True)
        if sh(["ditto", app, staging], timeout=900)[0] != 0:
            shutil.rmtree(staging, ignore_errors=True)
            return False, "복사 실패"
        bad = _verify_copy(staging)
        if bad:
            shutil.rmtree(staging, ignore_errors=True)
            return False, bad + " — 설치하지 않았습니다"
        if dry:
            return True, f"{spec['label']} {ver} 확인됨(설치 안 함)"
        if os.path.exists(dest):
            shutil.rmtree(dest)
        os.rename(staging, dest)
        if spec.get("open"):
            sh(["open", dest])          # ego lite는 처음 실행할 때 ego-browser 명령을 등록한다
        return True, f"{spec['label']} {ver} 설치({apps})"
    finally:
        if os.path.ismount(mnt):
            sh(["hdiutil", "detach", "-quiet", "-force", mnt])
        shutil.rmtree(work, ignore_errors=True)


def _c_mac_app(key):
    def check():
        spec = DMG_APPS[key]
        app = _find_app(spec["name"])
        if not app:
            return False, f"{spec['label']} 설치 안 됨"
        return True, f"{spec['label']} {_plist(app, 'CFBundleShortVersionString') or ''}".strip()
    return check


def _f_mac_app(key):
    def fix():
        spec = DMG_APPS[key]
        if spec.get("url"):
            return install_dmg(spec)[1]
        found = _done_dmgs(spec["dmg_glob"])
        if found:
            return install_dmg(spec, dmg=found[-1])[1]
        sh(["open", spec["page"]])
        if key == "claude" and not _DL_ASSIST.get(key):
            _DL_ASSIST[key] = True
            threading.Thread(target=_download_assist, args=(key,), daemon=True).start()
            return (f"{spec['label']} 다운로드 페이지를 열었습니다. 'Download for macOS'는 AI가 누르고, "
                    "다 받아지면 AI가 확인해서 설치합니다(안 눌리면 주황 테두리 버튼을 직접 누르세요)")
        return f"{spec['label']} 다운로드 페이지를 열었습니다. '다운로드'를 누르고 다 받아지면 다시 '한 번에 설치'를 누르세요(설치는 AI가 합니다)"
    return fix


_DL_ASSIST = {}
DL_MIN_BYTES = 30_000_000        # 이보다 작으면 아직 받는 중(파이어폭스는 빈 파일을 먼저 만든다)


def _done_dmgs(pattern, dl=None):
    """받기가 끝난 DMG(받는 중 표시 파일이 곁에 없고 크기가 충분한 것), 오래된 것부터."""
    out = []
    for f in glob.glob(os.path.join(dl or os.path.join(HOME, "Downloads"), pattern)):
        if any(os.path.exists(f + ext) for ext in PARTIAL_EXT) or _size(f) < DL_MIN_BYTES:
            continue
        out.append(f)
    return sorted(out, key=os.path.getmtime)


def _download_assist(key, wait=1800):
    """다운로드 페이지에서 '받기'를 AI가 누르고(못 누르면 맥 화면 카드·화살표), 다 받으면 확인해서 설치한다."""
    from . import axauto, coach
    spec, start = DMG_APPS[key], time.time()
    session = axauto.Session("claude-app")
    card = {"badge": "맥 · 브라우저", "dark": False, "title": spec["label"] + " 받기", "buttons": ["ok"]}
    try:
        while time.time() - start < wait:
            found = _done_dmgs(spec["dmg_glob"])
            if found:
                coach.show(key + "-app", **card, headline="다 받았습니다. AI가 확인하고 설치하는 중입니다", target=None)
                ok, msg = install_dmg(spec, dmg=found[-1])
                row = next((r for r in CHECKS if r[0] == key + "-app"), None)
                if row:
                    put({**_one(row), "fixmsg": msg, "fixed_at": time.time()})
                return
            if session.count == 0 and time.time() - start < 180:
                st, text = session.tick()
                if st == "off":
                    return
                if st not in ("pressed", "unknown") and text:
                    coach.show(key + "-app", **card, headline=text,
                               target={"kind": "element", "rect": session.target} if session.target else
                               ({"kind": "window", "bundle": session.bundle} if session.bundle else None))
                else:
                    coach.hide(key + "-app")
            time.sleep(2)
    finally:
        session.close()
        coach.hide(key + "-app")
        _DL_ASSIST.pop(key, None)


def _c_cli(name, label):
    def check():
        exe = which(name)
        if not exe:
            return False, f"{label} 설치 안 됨"
        rc, out = sh([exe, "--version"], timeout=30)
        if rc != 0:                       # 설치돼 있지만 실행이 막힘(예: 계정 실행기가 계정 폴더를 못 찾음)
            return False, f"{label}가 실행되지 않습니다: {_first_line(out)}"
        return True, f"{label} {_first_line(out)}".strip()
    return check


def _first_line(out):
    return (out or "").strip().splitlines()[0][:200] if (out or "").strip() else ""


def _f_cli(name):
    def fix():
        exe = which(name)
        if exe:                           # 이미 깔려 있는데 실행만 막혔으면 다시 깔아도 같다 → 이유를 알린다
            rc, out = sh([exe, "--version"], timeout=30)
            if rc != 0:
                return (f"설치돼 있지만 실행되지 않습니다: {_first_line(out)} · 이 안내대로 정리한 뒤 '다시 확인'을 눌러 주세요"
                        f"(경로 {exe})")
        rc, out = sh(["/bin/bash", "-c", CLI_INSTALL[name]], timeout=900)
        return ("설치함. 처음 쓸 때 터미널에서 로그인합니다" if rc == 0 else _fail("설치", out))
    return fix


# ---------------- AI 로그인(OAuth) ----------------
# CLI를 깐 뒤 로그인이 안 돼 있으면 AI가 브라우저 로그인 창을 띄우고, 사람은 계정으로 로그인 → 허용만 한다.
# 확인은 AI 호출 없이 각 CLI의 상태 명령으로만 한다(이메일 등 계정 정보는 화면·로그에 남기지 않는다).
AI_LOGIN = {"claude": (["auth", "status"], ["auth", "login"]), "codex": (["login", "status"], ["login"])}
_LOGIN_PROC = {}      # 서비스 → 지금 띄워 둔 로그인 명령(이 명령이 살아 있는 동안만 AI가 브라우저의 '허용'을 대신 누른다)


_LOGIN_STARTED = {}   # 서비스 → 이 프로세스가 로그인 명령을 띄운 시각
# Claude CLI의 MCP 로그인(`claude mcp login`)은 브라우저 콜백을 5분만 기다리고 끝난다(2.1.329 실측: 'Authentication timeout').
# 이메일 인증 코드를 받는 사이에 넘기기 쉬워서, 끝나면 '한 번에 설치'가 새 창을 다시 띄운다(아래 LOGIN_RESTARTS번까지).
LOGIN_TIMEOUT = 300
LOGIN_FRESH = LOGIN_TIMEOUT - 75      # 이보다 오래된 로그인 창은 다시 앞으로 가져오지 않고 새로 띄운다(곧 끝나므로)
LOGIN_RESTARTS = 3


def _own_login(service):
    p = _LOGIN_PROC.get(service)
    try:
        return p if p is not None and p.poll() is None else None
    except (OSError, AttributeError):
        return None


def _login_cmd_match(service, cmd):
    """ps의 명령 줄이 그 서비스의 로그인 명령인가(Figma는 Claude·Codex의 `mcp login <figma 이름>`)."""
    c = " " + cmd.strip() + " "
    if service == "figma":
        return bool(re.search(r"\smcp\s+login\s+\S*figma", c))
    if service == "claude":
        return "claude" in c and bool(re.search(r"\sauth\s+login(\s|$)", c))
    if service == "codex":
        return bool(re.search(r"codex\S*\s+login(\s|$)", c))
    return False


def _etime(t):
    """ps의 경과 시간 '[[일-]시:]분:초' → 초."""
    try:
        days, _, rest = t.rpartition("-")
        parts = [int(x) for x in rest.split(":")]
        while len(parts) < 3:
            parts.insert(0, 0)
        return int(days or 0) * 86400 + parts[0] * 3600 + parts[1] * 60 + parts[2]
    except ValueError:
        return 0


def _ps():
    """`ps`의 pid·경과 시간·명령 줄. PHONE_PS=0이면 보지 않는다(시험: 이 맥에서 도는 진짜 로그인을 건드리지 않게)."""
    if os.environ.get("PHONE_PS", "1") == "0":
        return ""
    try:
        return subprocess.run(["ps", "-axo", "pid=,etime=,command="], capture_output=True, text=True, timeout=10,
                              stdin=subprocess.DEVNULL).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def _login_others(service):
    """다른 프로세스(AI 터미널이 부른 phone 명령 등)가 띄운 그 서비스의 로그인 명령 [(pid, 경과 초)].
    같은 로그인을 두 번 띄우면 Claude가 콜백 포트를 다시 쓰다 'port already in use'로 실패한다(실기 2026-11-20)."""
    own = _own_login(service)
    skip = {os.getpid()} | ({own.pid} if own else set())
    res = []
    for line in _ps().splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) < 3 or not parts[0].isdigit() or int(parts[0]) in skip:
            continue
        if _login_cmd_match(service, parts[2]):
            res.append((int(parts[0]), _etime(parts[1])))
    return res


def login_alive(service):
    """그 서비스의 로그인 명령이 (이 프로세스든 다른 프로세스든) 떠 있나. 떠 있는 동안만 AI가 '허용'을 대신 누른다."""
    return bool(_own_login(service) or _login_others(service))


def login_age(service):
    """떠 있는 로그인 명령 중 가장 오래된 것의 경과 초(없으면 None)."""
    ages = [a for _, a in _login_others(service)]
    if _own_login(service):
        ages.append(time.time() - _LOGIN_STARTED.get(service, time.time()))
    return max(ages) if ages else None


def stop_login(service):
    """떠 있는 그 서비스 로그인 명령을 끝낸다(새로 띄우기 전, 곧 끝날 창·겹친 창 정리)."""
    import signal
    own = _own_login(service)
    if own:
        try:
            os.killpg(own.pid, signal.SIGTERM)
        except OSError:
            try:
                own.terminate()
            except OSError:
                pass
    for pid, _ in _login_others(service):
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
    _LOGIN_PROC.pop(service, None)


def reuse_login(service):
    """이미 떠 있는 로그인 창을 다시 쓸 수 있으면 그 주소를 앞으로 열고 True.
    곧 끝날(LOGIN_FRESH초가 넘은) 창은 끝내고 False(새로 띄우게)."""
    age = login_age(service)
    if age is None:
        return False
    if age < LOGIN_FRESH:
        url = login_url(service)
        if url:
            sh(["open", url])
        return True
    stop_login(service)
    return False


def _start_login(service, argv, tty=False):
    """tty: 터미널이 있어야만 도는 로그인(`claude mcp login`은 터미널이 아니면 "isn't an interactive terminal"로 바로 끝나
    브라우저 창이 열리지 않는다, 2026-11-25). 맥 기본 `script`로 가상 터미널을 붙이고, 입력은 열어 둔 채(닫으면 끝남) 둔다."""
    logf = os.path.join(CACHE, f"{service}-login.log")
    os.makedirs(CACHE, exist_ok=True)
    if tty:
        argv = ["/usr/bin/script", "-q", "/dev/null"] + list(argv)
    with open(logf, "w") as lf:          # 로그인을 마칠 때까지 기다려야 해서 뒤에서 돌린다(점검은 막지 않는다)
        _LOGIN_PROC[service] = subprocess.Popen(argv, stdin=subprocess.PIPE if tty else subprocess.DEVNULL, stdout=lf,
                                                stderr=subprocess.STDOUT, start_new_session=True)
    _LOGIN_STARTED[service] = time.time()


def login_end(service):
    """로그인 명령이 왜 끝났는지(기록 끝부분으로) → (사람에게 보일 문장, 새 창을 다시 띄워도 되나)."""
    try:
        with open(os.path.join(CACHE, f"{service}-login.log"), encoding="utf-8", errors="replace") as f:
            tail = f.read()[-3000:].lower()
    except OSError:
        tail = ""
    if "timeout" in tail or "timed out" in tail:
        return "로그인 창이 5분 안에 끝나지 않아 닫혔습니다.", True
    if "already in use" in tail or "eaddrinuse" in tail:
        return "앞서 연 로그인 창과 겹쳐 닫혔습니다.", True
    if "interactive terminal" in tail:
        return "로그인 창을 열지 못했습니다(터미널 없이 실행됨). '다시 시도'를 눌러 주세요.", True
    if "access_denied" in tail or "denied" in tail:
        return "'허용' 대신 거절로 끝났습니다.", False
    return "로그인 창이 닫혔습니다.", False


def login_url(service):
    """로그인 명령이 찍어 둔 마지막 https 주소(브라우저 창을 닫았을 때 다시 열기). 기록·화면에는 남기지 않는다."""
    try:
        with open(os.path.join(CACHE, f"{service}-login.log"), encoding="utf-8", errors="replace") as f:
            urls = re.findall(r"https://[^\s\"'<>]+", f.read())
    except OSError:
        return None
    return urls[-1] if urls else None


def ai_login_state(name):
    """(True|False|None, 설명). None = CLI가 없거나 실행이 막혀 로그인 여부를 알 수 없음."""
    exe = which(name)
    label = "Claude Code" if name == "claude" else "Codex CLI"
    if not exe:
        return None, f"{label} 설치 뒤 확인"
    rc, out = sh([exe] + AI_LOGIN[name][0], timeout=30)
    if name == "claude":
        try:
            j = json.loads(out[out.index("{"):out.rindex("}") + 1])
        except ValueError:
            j = None
        if isinstance(j, dict) and "loggedIn" in j:
            if j["loggedIn"]:
                how = " · ".join(str(x) for x in (j.get("authMethod"), j.get("subscriptionType")) if x)
                return True, f"Claude 로그인됨" + (f"({how})" if how else "")
            return False, "Claude에 로그인돼 있지 않습니다"
    else:
        low = (out or "").lower()
        if re.search(r"not\s+logged\s+in", low):
            return False, "Codex(ChatGPT)에 로그인돼 있지 않습니다"
        if rc == 0 and "logged in" in low:
            return True, "Codex 로그인됨" + ("(ChatGPT)" if "chatgpt" in low else "(API 키)" if "api key" in low else "")
    return None, f"{label}가 실행된 뒤 확인({_first_line(out)})"


def _c_ai_login(name):
    return lambda: ai_login_state(name)


def _f_ai_login(name):
    def fix():
        ok, _ = ai_login_state(name)
        if ok:
            return "이미 로그인돼 있습니다"
        if ok is None:
            return "AI 프로그램(Claude·Codex)이 아직 실행되지 않아 로그인 창을 열 수 없습니다. 바로 위 'Claude Code'·'Codex' 줄의 '한 번에 설치'를 먼저 눌러 설치를 끝내 주세요"
        who = "Claude(claude.ai)" if name == "claude" else "ChatGPT"
        if reuse_login(name):
            return f"{who} 로그인 창이 이미 열려 있어 다시 앞으로 가져왔습니다. 그 창에서 회사 계정으로 로그인만 하세요('허용'은 AI가 누릅니다)"
        _start_login(name, [which(name)] + AI_LOGIN[name][1])
        return f"브라우저에 {who} 로그인 창을 엽니다. 회사 계정으로 로그인만 하세요('허용'은 AI가 누릅니다)"
    return fix


# ---------------- Figma 공식 MCP ----------------
# 캡처 저장 장소 '피그마'는 AI가 Figma 공식 MCP(https://mcp.figma.com/mcp)로 드래프트 파일을 만든다.
# 설치(서버 등록)는 AI가, 로그인(OAuth: 브라우저에서 Figma 계정 이메일로 로그인 → 허용)은 사람이 한다.
FIGMA_URL = "https://mcp.figma.com/mcp"
FIGMA_NAME = "figma"
_FIGMA = {"at": 0, "v": None}


def _mcp_connected(text):
    """`claude mcp list`의 한 줄·`claude mcp get`의 Status 줄 → 연결됐나(로그인 필요·실패면 False)."""
    return "Connected" in text and "Needs" not in text and "Failed" not in text


def _claude_figma(claude):
    """Claude에 등록된 Figma MCP (이름, 로그인됐나) 또는 None. 이름을 알면 `claude mcp get <이름>`으로 그 서버만 본다
    (`list`는 모든 서버를 검사해 수십 초 걸릴 수 있다). 이름이 사라졌으면 list로 다시 찾는다."""
    for name in _FIGMA.get("claude_names") or []:
        rc, out = sh([claude, "mcp", "get", name], timeout=45)
        st = next((l for l in out.splitlines() if l.strip().startswith("Status:")), None)
        if rc == 0 and st and "mcp.figma.com" in out:
            return name, _mcp_connected(st)
    rc, out = sh([claude, "mcp", "list"], timeout=90)
    hit, names = None, []
    for line in out.splitlines():           # 'figma: https://mcp.figma.com/mcp (HTTP) - ✔ Connected'
        if "mcp.figma.com" in line and ":" in line:
            name = line.split(": http", 1)[0].strip()
            names.append(name)
            if not hit or not hit[1]:
                hit = (name, _mcp_connected(line))
    if hit:                                  # 로그인 안 된 것부터 확인하게(되면 다른 것도 본다)
        _FIGMA["claude_names"] = [hit[0]] + [n for n in names if n != hit[0]]
    return hit


def _figma_state(fresh=False, max_age=30):
    """{'claude': None|(이름, 로그인됐나), 'codex': None|(이름, 로그인됐나)|{'err':…}} — CLI가 없으면 그 키는 빠진다.
    max_age초 동안은 다시 묻지 않는다."""
    if not fresh and _FIGMA["v"] is not None and time.time() - _FIGMA["at"] < max_age:
        return _FIGMA["v"]
    st = {}
    na = noacct()
    claude = which("claude") if "claude" not in na else None
    if claude:
        st["claude"] = _claude_figma(claude)
    codex = which("codex") if "codex" not in na else None
    if codex:
        rc, out = sh([codex, "mcp", "list", "--json"], timeout=30)
        hit = None
        try:
            items = json.loads(out[out.index("["):]) if "[" in out else None
        except ValueError:
            items = None
        if items is None:                 # 목록을 못 받음 = '없다'가 아니라 확인 못 함(실행이 막혔거나 출력이 이상함)
            hit = {"err": _first_line(out) or f"코드 {rc}"}
        else:
            for x in items:
                if "mcp.figma.com" in str((x.get("transport") or {}).get("url") or "") and x.get("enabled", True):
                    hit = (x["name"], x.get("auth_status") in ("o_auth", "bearer_token"))
                    if hit[1]:
                        break
        st["codex"] = hit
    _FIGMA.update(at=time.time(), v=st)
    return st


def _figma_label(k):
    return {"claude": "Claude", "codex": "Codex"}[k]


def c_figma_mcp():
    st = _figma_state(fresh=True)
    if not st:
        return None, "Claude Code·Codex CLI를 먼저 설치"
    errs = {k: v["err"] for k, v in st.items() if isinstance(v, dict)}
    have = {k: v for k, v in st.items() if isinstance(v, tuple)}
    miss = [_figma_label(k) for k, v in st.items() if not v]
    # 실행조차 안 되는 AI(예: Finder에서 연 앱에선 AgentsToZ 계정 실행기가 Codex를 막음)는 그 AI 문제다.
    # 다른 AI에 Figma MCP가 있으면 필수 항목은 통과로 보고, 막힌 AI는 참고로만 적는다(실기 2026-11-18).
    note = " · ".join(f"{_figma_label(k)}는 여기서 실행되지 않아 확인 못 함({m})" for k, m in errs.items())
    if miss:
        return False, f"{'·'.join(miss)}에 Figma MCP가 없습니다" + (f" · {note}" if note else "")
    if not have:
        return False, " · ".join(f"{_figma_label(k)}를 실행하지 못해 확인할 수 없습니다: {m}" for k, m in errs.items())
    return True, " · ".join(f"{_figma_label(k)} {v[0]}" for k, v in have.items()) + (f" · {note}" if note else "")


def f_figma_mcp():
    st = _figma_state(fresh=True)
    done = []
    if "claude" in st and not st["claude"]:
        rc, out = sh([which("claude"), "mcp", "add", "--transport", "http", "--scope", "user", FIGMA_NAME, FIGMA_URL], timeout=60)
        done.append("Claude: 추가함" if rc == 0 else "Claude: 추가 실패 " + out[-150:])
    if isinstance(st.get("codex"), dict):
        done.append("Codex: 실행되지 않아 추가하지 못함(" + st["codex"]["err"] + ")")
    elif "codex" in st and not st["codex"]:
        rc, out = sh([which("codex"), "mcp", "add", FIGMA_NAME, "--url", FIGMA_URL], timeout=60)
        done.append("Codex: 추가함" if rc == 0 else "Codex: 추가 실패 " + out[-150:])
    _FIGMA["v"] = None
    return " · ".join(done) or "이미 있습니다"


def c_figma_login():
    st = _figma_state(max_age=6)            # 로그인 차례는 몇 초마다 본다(로그인하면 곧바로 알아채게)
    have = {k: v for k, v in st.items() if isinstance(v, tuple)}
    if not have:
        return None, "Figma MCP 설치 뒤 확인"
    need = [_figma_label(k) for k, v in have.items() if not v[1]]
    if need:
        return False, f"{'·'.join(need)}에서 Figma 로그인이 필요합니다"
    return True, "Figma 로그인됨(" + " · ".join(_figma_label(k) for k in have) + ")"


def f_figma_login():
    """브라우저에 Figma 로그인 창을 띄운다. 로그인을 마칠 때까지 기다려야 해서 뒤에서 돌린다(Claude 다음 Codex 차례로).
    사람은 회사 Figma 계정 이메일로 로그인만 하고 '허용'(Allow access)은 AI가 누른다. 이미 떠 있으면 새로 띄우지 않는다."""
    st = _figma_state(fresh=True)
    todo = [(k, st[k][0]) for k in ("claude", "codex") if isinstance(st.get(k), tuple) and not st[k][1]]
    if not todo:
        return "이미 로그인돼 있습니다"
    who = " → ".join(f"{_figma_label(k)}용" for k, _ in todo)
    if reuse_login("figma"):
        return (f"Figma 로그인 창이 이미 열려 있어 다시 앞으로 가져왔습니다({who}). "
                "그 창에서 Figma 계정 이메일로 로그인만 하세요('허용'(Allow access)은 AI가 누릅니다)")
    cmds = [f"{shlex.quote(which(k))} mcp login {shlex.quote(name)}" for k, name in todo]
    _start_login("figma", ["/bin/bash", "-c", "; ".join(cmds)], tty=True)
    _FIGMA["v"] = None
    return (f"브라우저에 Figma 로그인 창을 엽니다({who}" + (", 창이 차례로 두 번 뜹니다" if len(todo) > 1 else "") +
            "). Figma 계정 이메일로 로그인만 하세요('허용'(Allow access)은 AI가 누릅니다)")


def c_setup():
    if UNIVERSAL:
        from . import universal_skill
        return universal_skill.status()
    from . import setup
    return setup.status()


def f_setup():
    if UNIVERSAL:
        from . import universal_skill
        return universal_skill.install()
    from . import setup
    return " · ".join(setup.install(force=False))   # 앱이 깐 전역 스킬은 `phone setup`을 직접 부를 때만 바꾼다


def c_profiles():
    from . import profiles
    rows = profiles.rows()
    accs = [a for r in rows for a in r["accounts"] if a["id"] and a["has_pw"]]
    return bool(accs), (f"번호 {len(rows)}개 · 로그인할 수 있는 계정 {len(accs)}개" if accs
                        else "아직 아이디·비밀번호를 넣은 계정이 없습니다")


# ---------------- 안드로이드 ----------------

def _adb():
    return os.environ.get("PHONE_ADB") or (SDK_ADB if os.path.exists(SDK_ADB) else which("adb"))


def c_adb():
    a = _adb()
    return bool(a), a or "adb(Android platform-tools)가 없습니다"


def f_adb():
    d = os.path.join(HOME, "Library/Android/sdk")
    os.makedirs(d, exist_ok=True)
    z = os.path.join(CACHE, "platform-tools.zip")
    os.makedirs(CACHE, exist_ok=True)
    rc, out = sh(["curl", "-fsSL", "-o", z, PLATFORM_TOOLS_URL], timeout=600)
    if rc:
        return _fail("내려받기", out)
    rc, out = sh(["unzip", "-oq", z, "-d", d], timeout=300)
    return "설치함" if rc == 0 else _fail("압축 풀기", out)


PINNED_ENV = "PHONE_ANDROID_PINNED"   # 이 값과 ANDROID_SERIAL이 같으면 설정에서 옮겨 적은 값(사람이 직접 정한 값과 구분)


def _chosen_serial():
    """테스트 안드로이드. 사람이 직접 정한 ANDROID_SERIAL > `phone use android`로 저장한 설정. 없으면 None.
    설정에서 옮겨 적은 값(_pin_serial·cli._setup_env)은 직접 정한 값이 아니라서, 오래 도는 페이지 서버도
    `phone use android`로 바꾼 설정을 바로 따른다."""
    from . import config
    env = os.environ.get("ANDROID_SERIAL")
    if env and env != os.environ.get(PINNED_ENV):
        return env
    return config.load().get("android") or None


def _pin_serial():
    """정해 둔 안드로이드를 이 프로세스의 adb 기본값으로(adb.py·apps.py도 ANDROID_SERIAL을 따른다).
    설정이 바뀌었으면 예전에 옮겨 적은 값을 바꾼다(사람이 직접 정한 값은 그대로)."""
    s = _chosen_serial()
    env = os.environ.get("ANDROID_SERIAL")
    if not env or env == os.environ.get(PINNED_ENV):
        if s:
            os.environ["ANDROID_SERIAL"] = os.environ[PINNED_ENV] = s
        else:
            os.environ.pop("ANDROID_SERIAL", None)
            os.environ.pop(PINNED_ENV, None)
    return s


def adopt_serial_from_config():
    """시작할 때 설정에서 옮겨 적은 ANDROID_SERIAL(cli._setup_env)이면 '옮겨 적은 값'으로 표시한다.
    오래 도는 페이지 서버가 부른다. 설정과 다른 값(사람이 직접 정함)은 그대로 둔다."""
    from . import config
    env = os.environ.get("ANDROID_SERIAL")
    if env and env == (config.load().get("android") or None):
        os.environ[PINNED_ENV] = env


def mask(serial):
    """시리얼은 앞 2자·뒤 2자만 보인다."""
    s = str(serial or "")
    return s if len(s) <= 4 else f"{s[:2]}…{s[-2:]}"


def _adb_state():
    """`adb devices`의 상태. 'device'(준비됨) 외에 'unauthorized'·'offline'·'authorizing'·'noperm'(no permissions)·
    'connecting'(그 밖에 꽂혀는 있는 상태)을 구분한다. 꽂혀 있는데 아직 준비 안 된 폰을 '보이지 않습니다'로 잘못 안내하지 않으려고."""
    a = _adb()
    if not a:
        return "noadb", []
    rc, out = sh([a, "devices"])
    rows = []
    for l in out.splitlines()[1:]:
        if "\t" not in l:                      # '* daemon started' 같은 안내 줄은 거른다
            continue
        p = l.split()
        if len(p) >= 2:
            rows.append([p[0], " ".join(p[1:])])   # 'no permissions'는 두 단어라 이어 붙인다
    want = _chosen_serial()
    if want:                                   # 정해 둔 폰만 본다(다른 폰이 꽂혀 있어도)
        rows = [r for r in rows if r[0] == want]
    has = lambda s: any(r[1] == s for r in rows)
    st = ("device" if has("device") else
          "unauthorized" if has("unauthorized") else
          "offline" if has("offline") else
          "authorizing" if has("authorizing") else
          "noperm" if any(r[1].startswith("no permissions") for r in rows) else
          "connecting" if rows else "none")
    return st, rows


def _adb_cmd():
    """onboard가 부르는 adb 명령 앞부분. 테스트폰이 정해져 있으면 늘 -s <시리얼>을 붙인다."""
    a = _adb()
    s = _pin_serial()
    if not s:
        st, rows = _adb_state()
        ready = [r[0] for r in rows if r[1] == "device"]
        s = ready[0] if len(ready) == 1 else None
    return [a] + (["-s", s] if s else [])


def android_serials(out):
    """`adb devices` 출력에서 USB 디버깅이 허용된 시리얼. `phone use android <번호>`(adb.devices())와
    같은 순서(adb가 보여 주는 순서)라 페이지의 번호와 CLI의 번호가 같은 폰을 가리킨다."""
    return [l.split()[0] for l in out.splitlines()[1:] if l.strip().endswith("device")]


def wired_iphones(ds):
    """USB로 꽂힌 아이폰. `phone use iphone <번호>`·ios.find_device와 같은 순서(devicectl이 보여 주는 순서)."""
    return [d for d in ds if d.get("transport") == "wired"]


def android_choices():
    """USB 디버깅이 허용된 안드로이드 [(번호, 보이는 이름, 시리얼)]. 번호는 `phone use android <번호>`와 같다."""
    a = _adb()
    if not a:
        return []
    rc, out = sh([a, "devices"])
    res = []
    for i, s in enumerate(android_serials(out), 1):
        model = sh([a, "-s", s, "shell", "getprop", "ro.product.model"])[1] or "안드로이드"
        res.append((i, f"{model} · {mask(s)}", s))
    return res


def iphone_choices():
    """USB로 꽂힌 아이폰 [(번호, 보이는 이름(모델·iOS), 기기 dict)]. 번호는 `phone use iphone <번호>`와 같다.
    사용자 지정 이름은 보이지 않는다."""
    from . import ios
    wired = wired_iphones(ios.devices())
    return [(i, f"{d.get('model') or '아이폰'} · iOS {d.get('os') or '?'}", d) for i, d in enumerate(wired, 1)]


def _choice_list(items):
    choices = []
    for no, label, device in items:
        choice = {"no": no, "label": label}
        if UNIVERSAL:
            device_id = device["id"] if isinstance(device, dict) else device
            choice["key"] = sha256(device_id.encode()).hexdigest()
        choices.append(choice)
    return choices


def c_android():
    st, rows = _adb_state()
    want = _chosen_serial()
    if st == "device":
        ready = [r for r in rows if r[1] == "device"]
        if not want and len(ready) > 1:        # 여러 대인데 안 정함: 어느 폰인지 고르게 한다
            ch = android_choices()
            action = "준비할" if UNIVERSAL else "테스트할"
            return False, f"안드로이드 폰이 {len(ready)}대 연결돼 있습니다. 아래에서 {action} 폰을 고르세요", \
                {"choices": _choice_list(ch), "pick": "android"}
        a = _adb_cmd()
        model = sh(a + ["shell", "getprop", "ro.product.model"])[1]
        ver = sh(a + ["shell", "getprop", "ro.build.version.release"])[1]
        return True, f"{model} · Android {ver} 연결됨"
    if st == "unauthorized":
        return False, "폰에 'USB 디버깅 허용' 창이 떠 있습니다. '이 컴퓨터에서 항상 허용'을 체크하고 '허용'"
    if st == "authorizing":
        return False, "폰에서 USB 디버깅 허용을 확인하는 중입니다. 폰에 뜬 'USB 디버깅을 허용하시겠습니까?'에서 " \
                      "'이 컴퓨터에서 항상 허용'을 체크하고 '허용'을 누른 뒤 다시 확인하세요"
    if st == "offline":
        return False, "폰은 꽂혀 있는데 아직 깨어나지 않았습니다(offline). 폰 화면 잠금을 풀고, 안 되면 케이블을 " \
                      "뽑았다 다시 꽂은 뒤 다시 확인하세요(폰은 보이니 USB 디버깅은 켜져 있습니다)"
    if st == "noperm":
        return False, "맥이 이 USB 포트의 폰을 쓸 권한을 못 받았습니다. 케이블을 뽑았다 다른 USB 포트에 다시 꽂고, " \
                      "그래도 안 되면 페이지 위 '로그 내려받기' 파일을 담당자에게 보내 주세요"
    if st == "connecting":
        return False, "폰을 연결하는 중입니다. 몇 초 뒤 다시 확인을 눌러 주세요"
    if UNIVERSAL and st == "none" and not want:
        usb = android_usb_present()
        if usb is False:
            return False, "macOS가 Android USB 기기를 감지하지 못했습니다. 폰 잠금을 풀고, 데이터 케이블로 허브 없이 다른 USB 포트에 연결하세요."
        if usb is True:
            return False, "macOS에는 Android USB 기기가 보이지만 ADB 목록에는 없습니다. 폰에서 USB 디버깅을 켜고 이 Mac의 연결을 허용하세요."
    if want:
        ch = android_choices()
        extra = {"choices": _choice_list(ch), "pick": "android"} if ch else None
        kind = "안드로이드" if UNIVERSAL else "테스트 안드로이드"
        msg = f"정해 둔 {kind}({mask(want)})가 연결돼 있지 않습니다" + \
            (". 케이블을 확인하거나 아래에서 다른 폰을 고르세요" if ch else "(USB 디버깅을 켜고 케이블 연결)")
        return (False, msg, extra) if extra else (False, msg)
    return False, "안드로이드 폰이 보이지 않습니다(USB 디버깅을 켜고 케이블 연결)"


def android_usb_present():
    """ADB가 비어 있을 때 macOS에 Android USB 장치가 열거되는지 읽기만 한다."""
    import plistlib
    try:
        p = subprocess.run(["/usr/sbin/ioreg", "-a", "-r", "-c", "IOUSBHostDevice"],
                           capture_output=True, check=True, timeout=5)
        rows = plistlib.loads(p.stdout)
    except (OSError, ValueError, plistlib.InvalidFileException, subprocess.SubprocessError):
        return None
    if not isinstance(rows, list):
        return None

    def present(rows, android_vendor=False):
        for d in rows:
            vendor = d.get("idVendor")
            if vendor == 0x05AC:        # Apple USB 단말
                continue
            product = str(d.get("USB Product Name") or "")
            phone = android_vendor or "android" in product.lower() or vendor in {
                0x04E8, 0x0BB4, 0x12D1, 0x18D1, 0x22B8, 0x2717, 0x2A70,
            }
            if "android" in product.lower() or (d.get("bInterfaceClass"), d.get("bInterfaceSubClass"),
                                                d.get("bInterfaceProtocol")) == (255, 66, 1):
                return True
            if phone and (d.get("bInterfaceClass") == 6 or
                          re.search(r"galaxy|pixel|redmi|oneplus|moto|^sm-", product, re.I)):
                return True
            if present(d.get("IORegistryEntryChildren", []), phone):
                return True
        return False

    return present(rows)


def _android_ok():
    st, rows = _adb_state()
    return st == "device" and (bool(_chosen_serial()) or sum(r[1] == "device" for r in rows) == 1)


# ----- 폰을 쓰는 명령(go·login·launch·server)이 도는 동안: 점검이 폰 화면을 건드리지 않게 -----
BUSY_FILE = os.path.join(CACHE, "phone-busy.lock")


class phone_busy:
    """`with onboard.phone_busy():` 동안 다른 프로세스의 점검은 폰 줄을 이전 값으로 둔다(프로세스가 죽으면 저절로 풀림)."""
    def __enter__(self):
        import fcntl
        os.makedirs(CACHE, exist_ok=True)
        self.f = open(BUSY_FILE, "a")
        try:
            # 기다리는 잠금: phone_in_use의 확인(LOCK_EX)은 아주 잠깐이라 곧 풀린다. 여러 명령이 같이 들고 있어도 된다
            fcntl.flock(self.f, fcntl.LOCK_SH)
        except OSError:
            pass
        return self

    def __exit__(self, *a):
        import fcntl
        try:
            fcntl.flock(self.f, fcntl.LOCK_UN)
        finally:
            self.f.close()


def phone_in_use():
    """다른 명령이 phone_busy를 들고 있으면 True. 기다리지 않는다(잠깐 겹친 다른 확인 때문에 틀리지 않게 세 번 본다)."""
    import fcntl
    if not os.path.exists(BUSY_FILE):
        return False
    try:
        with open(BUSY_FILE, "a") as f:
            for i in range(3):
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    if i < 2:
                        time.sleep(0.005)
                    continue
                fcntl.flock(f, fcntl.LOCK_UN)
                return False
            return True
    except OSError:
        return False


def phone_is_busy():
    """폰을 쓰는 명령(phone_busy를 든 것)이 지금 도는 중이면 True. 기다리지 않는다(WDA 다시 설치 전에 본다)."""
    return phone_in_use()


AUTOBLOCK_CACHE = os.path.join(CACHE, "autoblock.json")   # {시리얼: {ok, detail, at}} — 삼성 설정 화면을 매번 열지 않게
AUTOBLOCK_TTL = 24 * 3600


def _autoblock_cache(serial, value=None):
    try:
        with open(AUTOBLOCK_CACHE, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    if value is None:
        return d.get(serial)
    d[serial] = value
    os.makedirs(CACHE, exist_ok=True)
    tmp = f"{AUTOBLOCK_CACHE}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, AUTOBLOCK_CACHE)
    return value


def c_autoblock():
    if not _android_ok():
        return None, "폰 연결 뒤 확인"
    a = _adb_cmd()
    serial = a[2] if len(a) > 2 else ""
    hit = _autoblock_cache(serial) if serial else None
    if hit and hit.get("ok") is True and time.time() - hit.get("at", 0) < AUTOBLOCK_TTL:
        return True, hit.get("detail") or "자동으로 켜기 꺼짐"   # 하루 안에 확인한 '꺼짐'은 폰 화면을 다시 열지 않는다
    if "samsung" not in sh(a + ["shell", "getprop", "ro.product.manufacturer"])[1].lower():
        return True, "삼성 폰이 아니라 해당 없음"
    from . import adb
    sh(a + ["shell", "am", "start", "-a", "com.samsung.android.rampart.action.MAIN_SETTING_ACTIVITY"])
    time.sleep(1.5)
    nodes = adb.dump()
    sw = next((n for n in nodes if n[1] == "switch_widget"), None)
    main = next((n for n in nodes if n[1] == "sesl_switchbar_text"), None)
    sh(a + ["shell", "input", "keyevent", "KEYCODE_BACK"])
    if sw is None:
        return None, "삼성 보안 설정을 아직 확인하지 못했습니다 — '다시 확인'을 눌러 주세요"
    on = sw[3]
    ok, detail = (not on), ("삼성 '보안 위험 자동 차단'이 켜져 있어 30분 뒤 연결이 끊깁니다('따라하기'로 끕니다)" if on else
                            f"보안 위험 자동 차단 {main[0] if main else ''} · 자동으로 켜기 꺼짐")
    if serial:
        _autoblock_cache(serial, {"ok": ok, "detail": detail, "at": time.time()})
    return ok, detail


def f_autoblock():
    from . import adb
    a = _adb_cmd()
    sh(a + ["shell", "am", "start", "-a", "com.samsung.android.rampart.action.MAIN_SETTING_ACTIVITY"])
    time.sleep(1.5)
    sw = next((n for n in adb.dump() if n[1] == "switch_widget"), None)
    if sw and sw[3]:
        adb.tap_node(sw); time.sleep(1.0)
    sh(a + ["shell", "input", "keyevent", "KEYCODE_BACK"])
    return "자동으로 켜기를 껐습니다"


def c_stayawake():
    if not _android_ok():
        return None, "폰 연결 뒤 확인"
    v = sh(_adb_cmd() + ["shell", "settings", "get", "global", "stay_on_while_plugged_in"])[1]
    return v not in ("0", "", "null"), "충전 중 화면 켜짐 유지" + (" 켜짐" if v not in ("0", "", "null") else " 꺼짐")


def f_stayawake():
    sh(_adb_cmd() + ["shell", "settings", "put", "global", "stay_on_while_plugged_in", "15"])
    return "켰습니다(USB에 꽂혀 있는 동안 화면이 꺼지지 않음)"


def _c_app(app):
    def c():
        if not _android_ok():
            return None, "폰 연결 뒤 확인"
        from . import apps
        info = apps.status(app)["installed"]
        line = apps.describe(app)
        if not info:
            return False, line
        if info["installer"] == "com.android.vending":
            return False, line
        return ("서버에 더 새 빌드" not in line), line
    return c


def _f_app(app):
    def f():
        from . import apps
        apps.install(app, "test", log=lambda *_: None)
        return apps.describe(app)
    return f


# ---------------- 아이폰 ----------------

# ----- Xcode: 브라우저에서 Apple 로그인 한 번 → 이 맥에 맞는 버전이 바로 받아지고, 다 받아지면 AI가 설치 -----
# 받는 주소: services-account/download?path=… 는 로그인 창을 거쳐 그 파일을 바로 받는다(2026-11-20 확인, 직접 주소는 로그인 없이 거절).
# 버전 목록은 xcodereleases.com(공개 JSON: 번호·최소 macOS·받는 경로). 못 받으면 아래 표를 쓴다.
XCODE_APP = "/Applications/Xcode.app"
XCODE_RELEASES_URL = "https://xcodereleases.com/data.json"
XCODE_SIGNIN = "https://developer.apple.com/services-account/download?path="
XCODE_KNOWN = [   # (번호, 최소 macOS, 받는 경로, 칩) — 2026-11-20 목록에서 최소 macOS마다 최신 정식판
    ("27.2", "26.6", "/Developer_Tools/Xcode_27.2/Xcode_27.2.xip", ["arm64"]),
    ("26.6", "26.2", "/Developer_Tools/Xcode_26.6/Xcode_26.6_Universal.xip", ["arm64", "x86_64"]),
    ("26.3", "15.6", "/Developer_Tools/Xcode_26.3/Xcode_26.3_Universal.xip", ["arm64", "x86_64"]),
    ("16.4", "15.3", "/Developer_Tools/Xcode_16.4/Xcode_16.4.xip", []),
    ("16.2", "14.5", "/Developer_Tools/Xcode_16.2/Xcode_16.2.xip", []),
    ("15.4", "14.0", "/Developer_Tools/Xcode_15.4/Xcode_15.4.xip", []),
]
XCODE_NEED_GB = 30          # .xip(수 GB) + 푼 Xcode(10 GB 넘음) + iOS 구성요소(약 8 GB)
PARTIAL_EXT = (".download", ".crdownload", ".part", ".partial")   # 사파리·크롬 계열·파이어폭스가 받는 중에 붙이는 이름


def mac_version():
    rc, out = sh(["sw_vers", "-productVersion"])
    return out.strip() if rc == 0 and out.strip() else platform.mac_ver()[0]


def _xcode_releases():
    path = os.path.join(CACHE, "xcode-releases.json")
    try:
        if time.time() - os.path.getmtime(path) < 86400:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
    except (OSError, ValueError):
        pass
    import urllib.request
    from urllib.parse import urlparse
    rows = []
    try:
        with urllib.request.urlopen(XCODE_RELEASES_URL, timeout=15) as r:
            data = json.load(r)
    except (OSError, ValueError):
        data = None
    for x in data if isinstance(data, list) else []:
        try:
            if x.get("name") != "Xcode" or not (x["version"].get("release") or {}).get("release"):
                continue
            dl = x["links"]["download"]
            p = urlparse(dl["url"]).path
            if p.startswith("/Developer_Tools/") and p.endswith(".xip"):
                rows.append([x["version"]["number"], x.get("requires") or "0", p, list(dl.get("architectures") or [])])
        except (KeyError, TypeError, AttributeError):
            continue
    if rows:
        try:
            os.makedirs(CACHE, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(rows, f)
        except OSError:
            pass
        return rows
    return [list(r) for r in XCODE_KNOWN]


def xcode_pick():
    """이 맥(macOS·칩)에 맞는 최신 정식 Xcode {'version','path','file','url'}(없으면 None)."""
    mac, arch = _ver(mac_version()), platform.machine()
    ok = [r for r in _xcode_releases() if _ver(r[1]) <= mac and (not r[3] or arch in r[3])]
    if not ok:
        return None
    n, req, path, _ = max(ok, key=lambda r: _ver(r[0]))
    return {"version": n, "requires": req, "path": path, "file": os.path.basename(path), "url": XCODE_SIGNIN + path}


def _size(p):
    try:
        if os.path.isdir(p):                       # 사파리 .download는 폴더 묶음
            return sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(p) for f in fs)
        return os.path.getsize(p)
    except OSError:
        return 0


def xcode_files(dl=None):
    """받기 폴더의 Xcode: {'done': 다 받은 .xip|None, 'partial': (받는 중인 파일, 바이트)|None}."""
    dl = dl or os.path.join(HOME, "Downloads")
    parts = [p for p in glob.glob(os.path.join(dl, "Xcode*.xip*")) if p.endswith(PARTIAL_EXT)]
    parts += [p for p in glob.glob(os.path.join(dl, "Unconfirmed *.crdownload"))      # 크롬이 이름을 정하기 전
              if time.time() - os.path.getmtime(p) < 900 and _size(p) > 50_000_000]
    busy = {re.sub(r"\.(download|crdownload|part|partial)$", "", p) for p in parts}   # 파이어폭스는 빈 .xip를 먼저 만든다
    done = sorted((p for p in glob.glob(os.path.join(dl, "Xcode*.xip")) if os.path.isfile(p) and p not in busy
                   and _size(p) > 0), key=os.path.getmtime)
    part = max(parts, key=os.path.getmtime) if parts else None
    return {"done": done[-1] if done else None, "partial": (part, _size(part)) if part else None}


def _gb(n):
    return f"{n / 1e9:.1f} GB"


def c_xcode():
    if os.path.exists(XCODE_APP):
        rc, out = sh(["xcodebuild", "-version"])
        return rc == 0, out.replace("\n", " ") if rc == 0 else "Xcode 첫 설정(라이선스)이 필요합니다"
    f = xcode_files()
    if f["done"]:
        return False, "받아 둔 Xcode가 있습니다. AI가 풀어 설치합니다(20~30분)"
    if f["partial"]:
        return False, f"브라우저에서 Xcode를 받는 중입니다({_gb(f['partial'][1])} 받음)"
    return False, "Xcode가 없습니다. 브라우저에서 Apple ID로 로그인하면 맞는 버전이 받아집니다"


def open_xcode_download():
    """브라우저에 이 맥에 맞는 Xcode 받기 주소(Apple 로그인 창)를 연다."""
    if mac_locked():
        return LOCKED_MSG
    free = shutil.disk_usage(HOME).free / 1e9
    if free < XCODE_NEED_GB:
        return (f"맥 저장 공간이 부족합니다(남은 {free:.0f} GB · Xcode에 약 {XCODE_NEED_GB} GB 필요). "
                "필요 없는 파일을 지운 뒤 다시 눌러 주세요")
    x = xcode_pick()
    if not x:
        sh(["open", "https://developer.apple.com/download/all/?q=Xcode"])
        return (f"이 맥(macOS {mac_version()})에 맞는 Xcode를 목록에서 찾지 못해 Apple 다운로드 페이지를 열었습니다. "
                "로그인한 뒤 맞는 Xcode .xip를 받으면 AI가 설치합니다")
    sh(["open", x["url"]])
    return (f"브라우저에 Apple 로그인 창을 열었습니다. Apple ID로 로그인하면 이 맥(macOS {mac_version()})에 맞는 "
            f"Xcode {x['version']}가 바로 받아집니다. 다 받아지면 AI가 풀어 설치합니다")


def install_xip(xip):
    """받은 .xip가 Apple 서명인지 보고 풀어서 /Applications에 넣고 첫 설정까지(맥 암호 창 한 번)."""
    if mac_locked():
        return LOCKED_MSG
    rc, out = sh(["pkgutil", "--check-signature", xip], timeout=900)
    st = re.search(r"Status:\s*(.+)", out or "")
    if st and "apple" not in st.group(1).lower():
        return f"받은 파일({os.path.basename(xip)})의 서명이 Apple 것이 아니어서 설치하지 않았습니다. 지우고 다시 받아 주세요"
    if os.path.exists(XCODE_APP):
        return f_xcode_setup()
    d = os.path.join(CACHE, "xcode")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)
    rc, out = sh(f"cd {shlex.quote(d)} && xip --expand {shlex.quote(xip)}", timeout=5400, shell=True)
    app = glob.glob(os.path.join(d, "Xcode*.app"))
    if not app:
        shutil.rmtree(d, ignore_errors=True)
        if "space" in (out or "").lower():
            return "저장 공간이 모자라 Xcode를 풀지 못했습니다. 필요 없는 파일을 지우고 다시 눌러 주세요"
        return "압축 풀기 실패: " + (out or "")[-200:]
    rc, out = admin(f"mv {shlex.quote(app[0])} {shlex.quote(XCODE_APP)} && "
                    "xcode-select -s /Applications/Xcode.app/Contents/Developer && "
                    "xcodebuild -license accept && xcodebuild -runFirstLaunch",
                    "Xcode를 응용 프로그램 폴더에 넣고 사용권 동의·첫 설정을 합니다.")
    shutil.rmtree(d, ignore_errors=True)
    if rc:
        return _admin_fail(out, "설치 실패: ")
    return f"Xcode 설치·첫 설정 완료. 받아 둔 {os.path.basename(xip)}({_gb(_size(xip))})는 지워도 됩니다"


def f_xcode():
    if os.path.exists(XCODE_APP):
        return f_xcode_setup()
    f = xcode_files()
    if f["done"]:
        return install_xip(f["done"])
    if f["partial"]:
        return f"브라우저에서 Xcode를 받는 중입니다({_gb(f['partial'][1])}). 다 받아지면 AI가 설치합니다"
    return open_xcode_download()


def c_xcode_setup():
    rc, out = sh(["xcode-select", "-p"])
    if "/Applications/Xcode" not in out:
        return False, f"xcode-select가 {out}를 가리킵니다"
    rc, out = sh(["xcodebuild", "-checkFirstLaunchStatus"])
    return rc == 0, "라이선스·첫 실행 완료" if rc == 0 else "Xcode 라이선스 동의·첫 실행 설정이 필요합니다"


def f_xcode_setup():
    if _no_xcode():                      # Xcode 없이 암호를 묻지 않는다
        return NO_XCODE_MSG
    rc, out = admin("xcode-select -s /Applications/Xcode.app/Contents/Developer && "
                    "xcodebuild -license accept && xcodebuild -runFirstLaunch",
                    "Xcode 사용권 동의와 첫 설정을 합니다.")
    return "Xcode 첫 설정 완료" if rc == 0 else _admin_fail(out, "실패: ")


def c_ios_platform():
    rc, out = sh(["xcrun", "simctl", "runtime", "list", "-j"], timeout=60)
    try:
        ok = [v for v in json.loads(out).values() if "iphone" in v.get("platformIdentifier", "") and v.get("state") == "Ready"]
    except ValueError:
        ok = []
    return bool(ok), (f"iOS 구성요소 {ok[0]['version']} 준비됨" if ok else "Xcode의 iOS 구성요소가 없습니다(WDA 빌드에 필요)")


def f_ios_platform():
    if _no_xcode():
        return NO_XCODE_MSG
    rc, out = sh(["xcodebuild", "-downloadPlatform", "iOS"], timeout=7200)
    if rc == 0:
        return "설치함"
    from . import runlog
    runlog.note("iOS 구성요소 받기 실패: " + out[-600:])
    if net_error(out):
        return NET_MSG
    return ("iOS 구성요소를 받지 못했습니다. Xcode를 열면 뜨는 창에서 iOS 옆 '받기'(Get)를 누르거나, "
            "페이지 위 '로그 내려받기'로 파일을 받아 담당자에게 보내 주세요")


def c_appium():
    ap = which("appium")
    if not ap:
        return False, "Appium이 없습니다"
    rc, out = sh([ap, "driver", "list", "--installed"], timeout=60)
    m = re.search(r"xcuitest@([\d.]+)", out)
    return bool(m), f"Appium {sh([ap, '-v'])[1]} · XCUITest {m.group(1) if m else '없음'}"


def f_appium():
    npm = which("npm")
    if not npm:
        return "npm이 없어 먼저 Node.js가 필요합니다"
    if not which("appium"):
        rc, out = sh([npm, "install", "-g", "appium"], timeout=900)
        if rc:
            return "Appium 설치 실패: " + out[-200:]
    rc, out = sh([which("appium"), "driver", "install", "xcuitest"], timeout=900)
    return "XCUITest 드라이버 설치" if rc == 0 or "already installed" in out else "드라이버 설치 실패: " + out[-200:]


def _iphone():
    try:
        from . import ios
        return ios.pick()
    except BaseException:  # noqa: BLE001  (pick raises SystemExit when none)
        return None


def _ios_err(e):
    """devicectl 날 오류 → 쉬운 말(날 글자는 기록에만)."""
    t = str(e)
    from . import runlog
    runlog.note("아이폰 확인 오류: " + t[-600:])
    if "agreed to the Xcode license" in t or "license" in t.lower():
        return "Xcode 첫 설정이 필요합니다(AI가 함)"
    if "unable to find utility" in t or "devicectl" in t and "not found" in t:
        return "Xcode 첫 설정이 필요합니다(AI가 함)"
    if "timed out" in t.lower() or "시간 초과" in t:
        return "아이폰 확인이 오래 걸려 멈췄습니다. 케이블을 다시 꽂고 다시 확인을 눌러 주세요"
    return "아이폰 상태를 읽지 못했습니다. 케이블을 다시 꽂고 다시 확인을 눌러 주세요"


def c_iphone():
    if _no_xcode():
        return None, "Xcode 설치 뒤 확인"
    from . import config, ios
    try:
        if not (os.environ.get("PHONE_IOS_DEVICE") or config.load().get("iphone")):
            ch = iphone_choices()
            if len(ch) > 1:                 # 여러 대인데 안 정함: 어느 아이폰인지 고르게 한다
                action = "준비할" if UNIVERSAL else "테스트할"
                return False, f"USB 아이폰이 {len(ch)}대 연결돼 있습니다. 아래에서 {action} 아이폰을 고르세요", \
                    {"choices": _choice_list(ch), "pick": "iphone"}
        d = ios.pick()
    except SystemExit as e:
        msg = str(e)
        if "찾지 못했습니다" in msg or "연결돼 있지 않습니다" in msg:
            ch = iphone_choices()
            kind = "아이폰" if UNIVERSAL else "테스트 아이폰"
            if ch:
                return False, f"정해 둔 {kind}이 연결돼 있지 않습니다. 케이블을 확인하거나 아래에서 고르세요", \
                    {"choices": _choice_list(ch), "pick": "iphone"}
            return False, f"정해 둔 {kind}이 연결돼 있지 않습니다. 케이블로 맥에 꽂아 주세요"
        return False, msg
    except RuntimeError as e:
        return None, _ios_err(e)
    if not d:
        return False, "USB로 연결된 아이폰이 없습니다. 연결하고 폰에서 '이 컴퓨터를 신뢰' → 기기 암호"
    if not d["paired"]:
        return False, f"{d.get('model') or '아이폰'}: 폰에서 '이 컴퓨터를 신뢰'를 눌러 주세요"
    return True, f"{d['model']} · iOS {d['os']} 연결됨"


def _iphone_locked():
    """아이폰이 잠겨 있으면 True(모르면 False). WDA를 띄우기 바로 전에 본다(잠긴 채면 2분을 헛기다린다)."""
    try:
        from . import ios
        return bool(ios.details().get("locked"))
    except BaseException:  # noqa: BLE001  (확인 실패는 막지 않는다)
        return False


IPHONE_LOCKED_MSG = "사람이 할 일: 아이폰 잠금을 풀고 화면을 켜 둔 채 다시 눌러 주세요"


DEVMODE_OFF_MSG = "아이폰 개발자 모드가 꺼져 있습니다(설정 › 개인정보 보호 및 보안 › 맨 아래 개발자 모드)"
DEVMODE_WAIT = "아이폰 개발자 모드를 켠 뒤 확인"


def c_devmode():
    if not _iphone():
        return None, "아이폰 연결 뒤 확인"
    from . import ios
    try:
        d = ios.details()
    except Exception as e:  # noqa: BLE001
        if ios.devmode_off_error(e):
            return False, DEVMODE_OFF_MSG
        return None, f"확인 실패: {e}"
    on = ios.devmode_on(d.get("developer_mode"))
    if on is None:                      # iOS 15 이하는 개발자 모드가 없다(그대로 써도 된다)
        major = str(d.get("os") or "0").split(".")[0]
        if major.isdigit() and int(major) < 16:
            return True, f"iOS {d.get('os')}는 개발자 모드가 필요 없습니다"
        return None, "개발자 모드 상태를 읽지 못했습니다. 아이폰 잠금을 풀고 다시 확인을 눌러 주세요"
    return on, "개발자 모드 켜짐" if on else DEVMODE_OFF_MSG


XCODE_TEAM_STEPS = [
    "AI가 연 Xcode 창 왼쪽 맨 위 파란 'WebDriverAgent'를 누르세요",
    "가운데 TARGETS 목록에서 'WebDriverAgentRunner'를 누르세요",
    "위 탭에서 'Signing & Capabilities'를 누르세요",
    "'Automatically manage signing'을 켜고, 'Team'에서 내 이름(Personal Team 또는 회사 팀)을 고르세요",
    "빨간 오류 글이 보여도 괜찮습니다. 팀만 고르면 AI가 알아서 확인합니다",
]
XCODE_TEAM_MSG = ("Apple 계정은 들어갔습니다. Xcode 26은 프로젝트에서 팀을 한 번 골라야 팀 정보를 저장해서, "
                  "AI가 조종 앱 프로젝트를 열었습니다. 'Team'만 골라 주세요")
XCODE_TEAM_WHY = ("Xcode 26은 계정을 넣은 뒤 프로젝트에서 팀을 한 번 골라야 그 팀을 서명에 쓸 수 있게 저장합니다. "
                  "AI는 그 팀으로 아이폰 조종 앱(WebDriverAgent)에 서명합니다.")


def c_xcode_account():
    from . import wda
    if wda.teams():
        return True, "Xcode에 Apple 계정 로그인됨"
    if wda.accounts():
        return False, "Xcode에 Apple ID는 넣었지만 팀('Team')을 아직 안 골랐습니다 — '따라하기'로 본인 이름을 한 번만 고르면 됩니다"
    return False, "Xcode에 Apple 계정이 없습니다 — 아이폰 조종 앱을 만들려면 Apple ID가 필요합니다(무료도 됩니다). '따라하기' 안내대로 넣어 주세요"


def f_xcode_account(wait=45):
    """Xcode를 열고 설정 › Apple Accounts › 'Add Apple Account…'까지 AI가 누른다(axauto.XcodeAccount, 키 입력 없음).
    사람은 뜬 Apple 로그인 창에 아이디·비밀번호(인증 코드)만 넣는다. 누르지 못하면 할 일을 알려 준다."""
    if mac_locked():
        return LOCKED_MSG
    if _no_xcode():
        return NO_XCODE_MSG
    if sh(["open", "-a", "Xcode"])[0] != 0:
        return "Xcode를 열지 못했습니다. 응용 프로그램 폴더에서 Xcode를 직접 열어 주세요"
    from . import axauto
    flow, end, st, text = axauto.XcodeAccount(), time.time() + wait, None, None
    while time.time() < end:
        st, text = flow.tick()
        if st in ("login", "manual", "off"):
            break
        time.sleep(1.2)
    if st == "login":
        return "Xcode에 Apple 로그인 창을 띄웠습니다. Apple ID(이메일)를 넣고 'Next' → 비밀번호(인증 코드)만 넣어 주세요"
    if st == "off" or not text:
        return "Xcode를 열었습니다. " + axauto.XcodeAccount.MANUAL + ". 뜬 창에 Apple ID·비밀번호만 넣어 주세요"
    return "Xcode를 열었습니다. " + text


def c_devtools():
    """개발자 도구 접근(DevToolsSecurity)이 켜져 있는가. 켜 두면 WDA(xcodebuild test)를 띄울 때마다
    뜨던 '개발자 도구 접근' 암호 창이 안 뜬다. 맥 전체 설정이라 아이폰 연결과 무관하게 본다."""
    dts = "/usr/sbin/DevToolsSecurity"
    if not os.path.exists(dts):
        return None, "맥 기본 개발 도구를 설치하면 확인합니다"
    rc, out = sh([dts, "-status"])
    if rc != 0:
        return None, "개발자 도구 접근 상태를 아직 확인하지 못했습니다 — '다시 확인'을 눌러 주세요"
    on = "currently enabled" in out.lower()
    return on, ("개발자 도구 접근 켜짐 — WDA 띄울 때 암호를 묻지 않습니다" if on else
                "WDA(아이폰 자동화)를 띄울 때마다 암호를 묻습니다 — 한 번만 켜 두면 안 묻습니다"
                "('한 번에 설치'로 켜짐 · 맥 암호 한 번)")


def f_devtools():
    """개발자 도구 접근을 켠다(DevToolsSecurity -enable · 맥 암호 한 번). 켜 두면 다음부터
    WDA(아이폰 자동화)를 띄울 때 '개발자 도구 접근' 암호 창이 안 뜬다."""
    dts = "/usr/sbin/DevToolsSecurity"
    if not os.path.exists(dts):
        return "맥 기본 개발 도구를 먼저 설치해 주세요('맥 기본 개발 도구' 줄의 '한 번에 설치')"
    rc, out = sh([dts, "-status"])
    if rc == 0 and "currently enabled" in out.lower():
        return "이미 켜져 있습니다 — WDA를 띄울 때 암호를 묻지 않습니다"
    code, out = admin(f"{dts} -enable",
                      "WDA(아이폰 자동화)를 띄울 때마다 암호를 묻지 않도록 개발자 도구 접근을 켭니다.")
    if out in (LOCKED_MSG, CANCEL_MSG):
        return out
    if code == 0:
        return "개발자 도구 접근을 켰습니다 — 이제 WDA를 띄울 때 암호를 묻지 않습니다"
    return _admin_fail(out, "개발자 도구 접근 켜기 실패: ")


def c_wda_installed():
    if not _iphone():
        return None, "아이폰 연결 뒤 확인"
    from . import ios
    try:
        a = {x["app"]: x for x in ios.apps()}
    except Exception as e:  # noqa: BLE001
        if ios.devmode_off_error(e):
            return None, DEVMODE_WAIT
        return None, f"앱 목록 실패: {e}"
    w = a.get("WDA") or {}
    other = f" · 다른 맥의 WDA {w['others']}개는 그대로 둠" if w.get("others") else ""
    if w.get("installed"):
        from . import wda
        info = wda.profile_info()
        d = _iphone()
        pe = wda.phone_expiry(d["udid"]) if info and d else None
        if pe:                                           # 이 폰에 실제로 깔린 서명 기준
            info = wda.with_expiry({**info, "source": "phone"}, pe)
        if info and info["days"] <= 0:
            return False, wda.expiry_text(info) + other
        return True, "이 맥의 WebDriverAgent 설치됨" + (f" · {wda.expiry_text(info)}" if info else "") + other
    return False, "이 맥의 WDA가 폰에 없습니다(AI가 만들어 설치)" + other


def c_wda_running():
    if not _iphone():
        return None, "아이폰 연결 뒤 확인"
    from . import ios
    url = ios.wda(launch=False)
    return bool(url), "아이폰 조종 앱이 응답합니다" if url else "아이폰 조종 앱(WDA)이 꺼져 있습니다(AI가 띄움 · 안 되면 폰에서 신뢰·UI 자동화 확인)"


def soon_days():
    """WDA 서명 '곧 끝남' 기준(일). wda.SOON_DAYS 하나를 CLI·점검·페이지가 같이 쓴다."""
    from . import wda
    return getattr(wda, "SOON_DAYS", 2)


def _wda_soon(info):
    """점검('한 번에 설치')이 저절로 다시 설치할 때. 권장 재설치일(due)은 사람에게 알리기만 하고,
    저절로는 예전처럼 SOON_DAYS일 이하일 때만 한다(유료 팀 와일드카드 프로필은 다시 설치해도 기한이 그대로라 반복될 수 있다)."""
    if not info:
        return False
    if "due" in info:
        return info["days"] <= soon_days()
    if "soon" in info:
        return bool(info["soon"])
    return info["days"] <= soon_days()


def f_wda():
    """이 맥 팀으로 WDA를 만들고 폰에 설치·실행한다(다른 맥이 깐 WDA는 그대로 둔다). 처음 2~5분.
    만들기·띄우기는 wda.lock() 안에서 한다(다른 명령이 같은 빌드 폴더에 동시에 빌드하지 않게)."""
    from . import ios, wda
    d = ios.pick()
    ready = lambda: ios._forward() and ios._ready()  # noqa: E731
    try:
        with wda.lock():
            info = wda.profile_info()
            if _wda_soon(info):                     # 서명이 끝났거나 곧 끝나면 새로 받아 다시 설치
                if _iphone_locked():
                    return IPHONE_LOCKED_MSG
                info = wda.renew(d["udid"], d.get("os") or "", ready=ready, log=lambda *a: None)
                return "WDA 서명을 새로 받아 다시 설치했습니다 · " + wda.expiry_text(info)
            wda.build(d["udid"], d.get("os") or "", log=lambda *a: None)
            if _iphone_locked():                    # 빌드와 띄우기 사이: 잠겨 있으면 2분 기다리지 않는다
                return IPHONE_LOCKED_MSG
            wda.start(d["udid"], d.get("os") or "", ready=ready, log=lambda *a: None)
    except wda.Busy:
        return wda.BUSY_MSG
    except wda.NeedPerson as e:
        return f"사람이 할 일: {e}"
    except RuntimeError as e:
        return str(e)
    return "이 맥의 WDA를 만들어 폰에 설치하고 띄웠습니다"


def f_wda_run():
    """이 맥의 WDA를 띄운다(없으면 만든다). 폰에서 '신뢰'·'UI 자동화'가 꺼져 있으면 그 할 일을 쉬운 말로 돌려준다."""
    from . import ios, wda
    if ios.wda(launch=False):
        return "WDA가 이미 응답합니다"
    if _iphone_locked():
        return IPHONE_LOCKED_MSG
    d = ios.pick()
    try:
        wda.start(d["udid"], d.get("os") or "", ready=lambda: ios._forward() and ios._ready(), log=lambda *a: None)
    except wda.NeedPerson as e:
        return f"사람이 할 일: {e}"
    except RuntimeError as e:
        return str(e)
    return "WDA를 띄웠습니다"


def _c_ios_app(app):
    def c():
        if not _iphone():
            return None, "아이폰 연결 뒤 확인"
        from . import ios
        a = {x["app"]: x for x in ios.apps()}.get(app)
        if not a or not a.get("installed"):
            return False, f"{app} 앱이 아직 없습니다 — TestFlight(애플 테스트 앱)에서 설치해 주세요('따라하기' 안내 참고)"
        return True, f"{app} {a.get('version')} 설치됨"
    return c


# ---------------- 표 ----------------

IMG_AND = ["and-1-settings.jpg", "and-2-phoneinfo.jpg", "and-3-swinfo.jpg", "and-4-usbdebug.jpg"]
# 사람이 할 일을 한 장씩 따라 하는 안내(페이지 팝업). (이미지 또는 None, 이렇게 하세요). 이미지의 주황 테두리가 누를 곳.
GUIDE = {
    "clt": [
        (None, "AI가 맥 기본 개발 도구(명령어 라인 도구)를 받아 설치합니다. 맥 암호 창이 뜨면 맥 로그인 암호를 넣고 '확인'을 누르세요."),
        (None, "AI가 받을 수 없을 때만 설치 창이 뜹니다. 그 창의 '설치' → '동의'도 AI가 누릅니다. 안 눌리면 맥 화면 카드가 가리키는 대로 직접 누르세요."),
    ],
    "ad-permission": [
        (None, "AI가 시스템 설정 › 개인정보 보호 및 보안 › 손쉬운 사용 화면과 작은 안내 창을 띄웁니다."),
        (None, "안내 창이 보여 주는 앱(테스트폰 앱으로 열었으면 '테스트폰')을 목록으로 끌어 놓고 스위치를 켜세요. 맥 암호나 Touch ID를 물으면 넣으세요."),
        (None, "'화면 기록' 권한도 물으면 같은 방법으로 켜세요. 다 켰으면 '다 했어요'를 누르세요. 앱을 다시 켤 필요는 없습니다."),
    ],
    "claude-app": [
        (None, "AI가 Claude 다운로드 페이지를 열고 'Download for macOS'를 대신 누릅니다. 안 눌리면 맥 화면의 주황 테두리 버튼을 누르세요."),
        (None, "다 받아지면 AI가 받은 파일의 서명을 확인하고 설치합니다. 기다리기만 하면 됩니다."),
    ],
    "ego": [(None, "ego lite가 처음 열리면 안내 화면을 끝까지 넘기세요. 그래야 AI가 브라우저를 쓸 수 있습니다.")],
    "xcode": [
        (None, "AI가 브라우저에 Apple 로그인 창을 엽니다. Apple ID로 로그인하세요(회사에서 정한 계정이 있으면 그 계정). "
               "처음이면 개발자 약관 '동의'를 물을 수 있습니다."),
        (None, "로그인하면 이 맥에 맞는 Xcode가 바로 받아지기 시작합니다(수 GB · 20~40분). 브라우저가 다운로드를 허용할지 물으면 '허용'을 누르세요. "
               "버전은 AI가 골랐으니 목록에서 고를 필요가 없습니다."),
        (None, "그다음은 기다리기만 하면 됩니다. 다 받아지면 AI가 풀어서 설치합니다(20~30분). 맥 암호 창이 한 번 뜨면 맥 로그인 암호를 넣으세요."),
    ],
    "xcode-account": [
        (None, "AI가 Xcode를 열고 설정 › 'Apple Accounts' › 'Add Apple Account…'까지 대신 누릅니다. 안 눌리면 맥 화면 카드가 누를 곳을 주황 테두리로 보여 줍니다."),
        (None, "뜬 Apple 로그인 창의 주황 테두리 칸에 Apple ID(이메일)를 넣고 'Next'를 누르세요."),
        (None, "비밀번호(인증 코드)를 넣으세요. 무료 개인 계정이면 7일마다 AI가 다시 설치해야 하고 폰 한 대에 앱 3개까지입니다."),
        (None, "Xcode 26은 계정을 넣은 뒤 팀을 한 번 골라야 합니다. AI가 조종 앱 프로젝트(WebDriverAgent)를 열면 "
               "TARGETS 'WebDriverAgentRunner' › 'Signing & Capabilities' › 'Team'에서 내 이름(Personal Team)을 고르세요. "
               "빨간 오류 글은 신경 쓰지 않아도 됩니다."),
    ],
    "claude-login": [
        (None, "AI가 브라우저에 Claude 로그인 창을 엽니다. 회사에서 쓰는 Claude 계정(이메일)으로 로그인하세요. 이메일로 온 인증 링크·코드를 물으면 그대로 따라 하세요."),
        (None, "로그인하면 'Authorize'(허용)는 AI가 대신 누릅니다(안 눌리면 직접 누르세요). 'Login successful'(로그인 완료)이 나오면 끝입니다. "
               "Claude 계정이 없으면 아래 '계정이 없어요'를 누르세요."),
    ],
    "codex-login": [
        (None, "AI가 브라우저에 ChatGPT 로그인 창을 엽니다. 회사에서 쓰는 ChatGPT 계정으로 로그인하세요."),
        (None, "로그인하면 'Continue'(계속)·'허용'은 AI가 대신 누릅니다(워크스페이스를 고르는 화면은 직접 고르세요). 'Signed in to Codex'가 나오면 끝입니다. "
               "ChatGPT 계정이 없으면 아래 '계정이 없어요'를 누르세요."),
    ],
    "figma-login": [
        (None, "AI가 브라우저에 Figma 로그인 창을 엽니다. 회사에서 쓰는 Figma 계정 이메일로 로그인하세요(이메일로 온 인증 코드를 물으면 넣으세요)."),
        (None, "로그인하면 'Allow access'(허용)는 AI가 대신 누릅니다(안 눌리면 직접 누르세요). Claude용과 Codex용으로 창이 차례로 두 번 뜰 수 있습니다."),
        (None, "완료 화면이 나오면 끝입니다. Figma 계정이 없으면 아래 '계정이 없어요'를 누르세요. 캡처를 피그마로 저장하는 기능만 빠집니다."),
    ],
    "profiles": [(None, "'에이전트 번호' 탭에서 앱(나무·엔투)과 아이디·비밀번호를 넣으세요. AI에게 대화창으로 알려 줘도 됩니다.")],
    "android": [
        ("and-1-settings.jpg", "폰의 설정 앱을 열고 맨 아래 '휴대전화 정보'(폰 정보)를 누르세요. 사진에는 '개발자 옵션'이 보이지만, 처음 하는 폰에는 아직 없습니다."),
        ("and-2-phoneinfo.jpg", "'소프트웨어 정보'를 누르세요."),
        ("and-3-swinfo.jpg", "'빌드번호'를 7번 연달아 누르세요. 폰 잠금 암호를 물으면 넣으세요. '개발자 모드가 켜졌습니다'가 뜨면 됩니다."),
        ("and-4-usbdebug.jpg", "뒤로 나와 설정 맨 아래 '개발자 옵션'에서 'USB 디버깅'을 켜세요."),
        (None, "케이블로 맥에 꽂고, 폰에 'USB 디버깅을 허용하시겠습니까?'가 뜨면 '이 컴퓨터에서 항상 허용'을 체크하고 '허용'을 누르세요. "
               "창이 안 뜨면 충전만 되는 케이블일 수 있습니다. 폰과 함께 온 케이블을 쓰세요."),
    ],
    "iphone": [
        (None, "케이블로 맥에 꽂고 아이폰 잠금을 푸세요."),
        (None, "'이 컴퓨터를 신뢰하겠습니까?'가 뜨면 '신뢰'를 누르고 폰 잠금 암호를 넣으세요."),
        ("ios-1-about.jpg", "설정 › 일반 › 정보의 모델명으로 테스트 아이폰이 맞는지 확인하세요."),
    ],
    "devmode": [
        ("ios-2-privacy.jpg", "설정 › 개인정보 보호 및 보안 맨 아래 '개발자 모드'를 누르세요. 메뉴가 안 보이면 폰을 맥에 꽂아 둔 채 1~2분 뒤 다시 보세요."),
        ("ios-3-devmode.jpg", "'개발자 모드'를 켜세요. 재시동하겠냐고 물으면 '재시동'을 누르세요."),
        (None, "다시 켜지면 뜨는 창에서 '켜기'를 누르고 폰 잠금 암호를 넣으세요."),
    ],
    "wda-run": [
        ("ios-4-general.jpg", "폰이 와이파이에 연결돼 있는지 먼저 보세요(신뢰할 때 인터넷이 필요합니다). 그다음 설정 › 일반 › 'VPN 및 기기 관리'를 누르세요."),
        ("ios-5-vpn.jpg", "'개발자 앱' 아래 항목을 누르세요. 이 메뉴가 비어 있으면(유료 개발자 팀으로 서명) 신뢰할 것이 없으니 다음 단계로 넘어가세요."),
        ("ios-6-trusted.jpg", "'신뢰'를 누르세요. 'WebDriverAgentRunner-Runner 확인 완료'가 보이면 됐습니다. 이 화면의 앱은 지우지 마세요."),
        (None, "설정 › 개발자 › 'UI 자동화 활성화'를 켜세요."),
    ],
    "ios-settings": [
        (None, "TestFlight 앱에서 '모바일설정' › '설치'(또는 '업데이트')를 누르세요. 처음이면 초대 메일·링크의 '수락'부터 합니다."),
        (None, "예전처럼 Safari로 설정 웹페이지(testios.html)를 열 필요는 없습니다. 서버는 이 앱에서 고르거나 AI에게 말하면 됩니다."),
    ],
    "ios-namuh": [(None, "TestFlight 앱에서 '나무증권' › '설치'(또는 '업데이트')를 누르세요.")],
    "ios-n2": [(None, "TestFlight 앱에서 'NH투자증권'(엔투) › '설치'(또는 '업데이트')를 누르세요.")],
}
CHECKS = [
    # id, 묶음, 제목, who, check, fix, 사람 안내, 사진
    ("clt", "맥", "맥 기본 개발 도구", "ai", c_clt, f_clt, "맥 암호 창이 뜨면 맥 로그인 암호를 넣고 '확인'을 누릅니다", []),
    ("venv", "맥", "파이썬 작업 환경", "ai", c_venv, f_venv, "", []),
    ("ocr", "맥", "화면 글자 인식", "ai", c_ocr, f_ocr, "", []),
    ("node", "맥", "Node.js", "ai", c_node, f_node, "맥 암호 창이 뜨면 맥 로그인 암호를 넣고 '확인'을 누릅니다", []),
    ("agent-desktop", "맥", "agent-desktop (맥 화면 조작)", "ai", c_agent_desktop, _cwd_root(f_agent_desktop), "", []),
    ("ad-permission", "맥", "AI의 맥 화면 조작 허용(손쉬운 사용)", "approve", c_ad_permission, f_ad_permission,
     "시스템 설정 › 개인정보 보호 및 보안 › 손쉬운 사용에서 이 터미널(또는 AI 앱)을 켭니다", []),
    ("setup", "맥", "Claude Code·Codex 스킬" if UNIVERSAL else "이 맥에 설치(전역 스킬·앱 아이콘)",
     "ai", c_setup, f_setup, "", []),
    ("claude-cli", "AI 도구", "Claude Code(CLI)", "ai", _c_cli("claude", "Claude Code"), _f_cli("claude"), "", []),
    ("codex-cli", "AI 도구", "Codex CLI", "ai", _c_cli("codex", "Codex CLI"), _f_cli("codex"), "", []),
    ("claude-login", "AI 도구", "Claude 로그인(브라우저 인증)", "input", _c_ai_login("claude"), _f_ai_login("claude"),
     "AI가 띄운 브라우저 창에서 Claude 계정으로 로그인만 합니다('허용'은 AI가 누름) · 계정이 없으면 건너뛰기", []),
    ("codex-login", "AI 도구", "Codex 로그인(브라우저 인증)", "input", _c_ai_login("codex"), _f_ai_login("codex"),
     "AI가 띄운 브라우저 창에서 ChatGPT 계정으로 로그인만 합니다('계속'은 AI가 누름) · 계정이 없으면 건너뛰기", []),
    ("claude-app", "AI 도구", "Claude 앱", "approve", _c_mac_app("claude"), _f_mac_app("claude"),
     "AI가 연 다운로드 페이지에서 '다운로드'만 누릅니다. 확인·설치는 AI가 합니다", []),
    ("codex-app", "AI 도구", "Codex 앱", "ai", _c_mac_app("codex"), _f_mac_app("codex"), "", []),
    ("ego", "AI 도구", "ego lite 브라우저", "ai", _c_mac_app("ego"), _f_mac_app("ego"),
     "처음 열리면 ego lite 안내를 끝까지 넘깁니다", []),
    ("figma-mcp", "AI 도구", "Figma 공식 MCP(캡처를 피그마로 저장)", "ai", c_figma_mcp, f_figma_mcp, "", []),
    ("figma-login", "AI 도구", "Figma 로그인(이메일 인증)", "input", c_figma_login, f_figma_login,
     "AI가 띄운 브라우저 창에서 Figma 계정 이메일로 로그인만 합니다('허용'은 AI가 누름) · 계정이 없으면 건너뛰기", []),
    ("profiles", "맥", "테스트 계정(에이전트 번호)", "input", c_profiles, None,
     "이 페이지의 '에이전트 번호'에서 아이디·비밀번호를 넣습니다", []),
    ("adb", "안드로이드", "adb", "ai", c_adb, f_adb, "", []),
    ("android", "안드로이드", "안드로이드 연결 허용(USB 디버깅)", "phone", c_android, None,
     "설정 › 휴대전화(폰) 정보 › 소프트웨어 정보 › 빌드번호를 7번 누르고, 설정 › 개발자 옵션 › USB 디버깅을 켭니다. "
     "케이블을 꽂으면 폰에 뜨는 'USB 디버깅 허용' 창에서 '항상 허용'을 체크하고 '허용'", IMG_AND),
    ("autoblock", "안드로이드", "보안 위험 자동 차단(삼성)", "ai", c_autoblock, f_autoblock, "", []),
    ("stayawake", "안드로이드", "충전 중 화면 켜짐 유지", "ai", c_stayawake, f_stayawake, "", []),
    ("and-settings", "안드로이드", "모바일환경설정 앱", "ai", _c_app("설정"), _f_app("설정"), "", []),
    ("and-namuh", "안드로이드", "나무 TEST 빌드", "ai", _c_app("나무"), _f_app("나무"), "", []),
    ("and-n2", "안드로이드", "엔투 TEST 빌드", "ai", _c_app("엔투"), _f_app("엔투"), "", []),
    ("xcode", "아이폰", "Xcode", "input", c_xcode, f_xcode,
     "AI가 연 브라우저 창에서 Apple ID로 로그인만 합니다. 맞는 버전 받기·설치는 AI가 합니다", []),
    ("xcode-setup", "아이폰", "Xcode 첫 설정", "ai", c_xcode_setup, f_xcode_setup, "맥 암호 창이 뜨면 맥 로그인 암호를 넣고 '확인'을 누릅니다", []),
    ("ios-platform", "아이폰", "iOS 구성요소", "ai", c_ios_platform, f_ios_platform, "", []),
    ("appium", "아이폰", "Appium·XCUITest", "ai", c_appium, f_appium, "", []),
    ("iphone", "아이폰", "아이폰 연결·신뢰", "phone", c_iphone, None,
     "케이블을 꽂고 폰에 뜬 '이 컴퓨터를 신뢰하겠습니까?'에서 '신뢰' → 기기 암호", ["ios-1-about.jpg"]),
    ("devmode", "아이폰", "개발자 모드", "phone", c_devmode, None,
     "설정 › 개인정보 보호 및 보안 › 맨 아래 개발자 모드 켜기 → 재부팅 → 뜨는 창에서 '켜기'",
     ["ios-2-privacy.jpg", "ios-3-devmode.jpg"]),
    ("xcode-account", "아이폰", "Xcode에 Apple ID 넣기", "input", c_xcode_account, f_xcode_account,
     "Xcode가 띄운 Apple 로그인 창에 아이디·비밀번호(인증 코드)만 넣습니다", []),
    ("devtools", "아이폰", "개발자 도구 접근(WDA 암호 반복 방지)", "ai", c_devtools, f_devtools,
     "맥 암호 창이 뜨면 맥 로그인 암호를 넣고 '확인'을 누릅니다", []),
    ("wda", "아이폰", "WebDriverAgent 설치", "ai", c_wda_installed, f_wda,
     "AI가 이 맥 전용 WDA를 만들어 폰에 설치합니다(처음 2~5분). 다른 맥이 깐 WDA는 그대로 둡니다", []),
    ("wda-run", "아이폰", "아이폰에서 조종 앱 허용(WDA 신뢰·UI 자동화)", "phone", c_wda_running, f_wda_run,
     "설정 › 일반 › VPN 및 기기 관리 › 개발자 앱 › 신뢰(무료 Apple 계정일 때만 보임 · 유료 팀은 메뉴가 비어 있어도 정상), "
     "그리고 설정 › 개발자 › UI 자동화 켜기",
     ["ios-4-general.jpg", "ios-5-vpn.jpg", "ios-6-trusted.jpg"]),
    ("ios-settings", "아이폰", "모바일설정 앱(TestFlight)", "phone", _c_ios_app("모바일설정"), None,
     "TestFlight 앱 › 모바일설정 › 설치(또는 업데이트)", []),
    ("ios-namuh", "아이폰", "나무 앱(TestFlight)", "phone", _c_ios_app("나무"), None,
     "TestFlight 앱 › 나무증권 › 설치(또는 업데이트)", []),
    ("ios-n2", "아이폰", "엔투 앱(TestFlight)", "phone", _c_ios_app("엔투"), None,
     "TestFlight 앱 › NH투자증권 › 설치(또는 업데이트)", []),
]
if UNIVERSAL:
    CHECKS = [r for r in CHECKS if r[0] not in {
        "ocr", "profiles", "ego", "figma-mcp", "figma-login",
        "agent-desktop", "ad-permission", "devtools",
        "autoblock", "stayawake", "and-settings", "and-namuh", "and-n2",
        "ios-settings", "ios-namuh", "ios-n2",
    }]
    BASE = ()
TITLES = {r[0]: r[2] for r in CHECKS}   # 예전 저장값도 지금 제목으로 보이게
WHO_OF = {r[0]: r[3] for r in CHECKS}


def _one(row):
    cid, grp, title, who, check, fix_fn, human, imgs = row
    t = time.time()
    extra = {}
    try:
        res = check()
        ok, detail = res[0], res[1]
        if len(res) > 2 and res[2]:          # 고를 기기 목록 등(choices·pick)
            extra = dict(res[2])
    except BaseException as e:  # noqa: BLE001  (SystemExit 포함: 확인 실패는 '모름'으로)
        from . import ios, runlog
        runlog.note(f"확인 중 오류 · {grp} · {title}", e)
        ok, detail = None, (DEVMODE_WAIT if ios.devmode_off_error(e) else
                            "확인하지 못했습니다(인터넷 연결 확인)" if net_error(e) else
                            "확인하지 못했습니다. '다시 확인'을 눌러 보고, 계속되면 로그를 담당자에게 보내 주세요")
    return {"id": cid, "group": grp, "title": title, "who": who, "ok": ok, "detail": detail,
            "human": human, "imgs": imgs, "fixable": bool(fix_fn), "sec": round(time.time() - t, 1),
            "steps": [{"img": i, "text": x} for i, x in GUIDE.get(cid, [])], **extra}


class _Lock:
    """점검·고치기는 한 번에 하나만(페이지 서버와 CLI가 함께 돌 수 있다).
    shared: '한 번에 설치'의 기기별 AI 설치끼리는 같이 돈다(전체 점검·차례 고치기와는 겹치지 않는다)."""
    def __init__(self, shared=False):
        self.shared = shared

    def __enter__(self):
        import fcntl
        os.makedirs(CACHE, exist_ok=True)
        self.f = open(os.path.join(CACHE, "onboard.lock"), "w")
        fcntl.flock(self.f, fcntl.LOCK_SH if self.shared else fcntl.LOCK_EX)
        return self

    def __exit__(self, *a):
        import fcntl
        fcntl.flock(self.f, fcntl.LOCK_UN)
        self.f.close()


def run_checks(groups=None, log=None):
    with _Lock():
        return _run_checks(groups, log)


def _keep(row, prev, detail):
    """확인하지 않고 둔 줄: 이전 값(없으면 '모름')."""
    if row[0] in prev:
        return prev[row[0]]
    return {"id": row[0], "group": row[1], "title": row[2], "who": row[3], "ok": None, "detail": detail,
            "human": row[6], "imgs": row[7], "fixable": bool(row[5]),
            "steps": [{"img": i, "text": x} for i, x in GUIDE.get(row[0], [])]}


def _run_checks(groups=None, log=None):
    """점검표 전체를 돌린다. 한 줄 끝날 때마다 저장해서 페이지가 바로 보여 준다.
    groups 없이 부르면 고르지 않은 폰 묶음('안 씀')은 확인하지 않는다. 다른 명령이 폰을 쓰는 중이면 폰 줄은 이전 값으로 둔다."""
    prev = {r["id"]: r for r in load().get("rows", [])}
    p = _prefs_all()
    busy = phone_in_use()
    _pin_serial()
    out = []
    for row in CHECKS:
        if groups and row[1] not in groups:
            if row[0] in prev:
                out.append(prev[row[0]])
            continue
        if not groups and row[1] in PHONES and skip_reason(row[0], row[1], p) == "안 씀":
            out.append(_keep(row, prev, "안 씀"))
            continue
        if busy and row[1] in PHONES:
            out.append(_keep(row, prev, "폰을 쓰는 명령이 끝난 뒤 확인"))
            continue
        save(out + [{**prev.get(row[0], {"id": row[0], "group": row[1], "title": row[2], "who": row[3],
                                           "ok": None, "detail": "", "human": row[6], "imgs": row[7],
                                           "fixable": bool(row[5])}), "state": "checking"}]
             + [prev[r[0]] for r in CHECKS[CHECKS.index(row) + 1:] if r[0] in prev])
        r = _one(row)
        out.append(r)
        if log:
            log(r)
    save(out)
    return out


def fix_all(groups=None, log=print, quiet=False, only_id=None, need_pick=False, wait_human=False, touch=None):
    """wait_human(페이지 '한 번에 설치'·`phone onboard --fix --wait`): AI 설치는 맥·안드로이드·아이폰을 동시에 하고,
    사람 차례는 한 번에 하나씩 띄워 끝날 때까지 지켜본다(_fix_lanes). only_id와 함께면 그 사람 차례 하나만
    (안내 창의 '화면 열어 주기'). 아니면 예전처럼 차례로 한 번 고치고 사람 차례는 안내만 남긴다."""
    from . import osguide
    with osguide.watching(doing_now):       # 설치 중에 맥이 암호·허락을 물으면 무엇을 왜 하는지 맥 화면 카드로 알린다
        if wait_human and only_id:
            row = next((r for r in CHECKS if r[0] == only_id), None)
            if row and row[3] != "ai" and only_id not in NO_WAIT:   # 사람 차례 하나: 화면을 열고 끝날 때까지 지켜본다
                return _fix_lanes(log, quiet, False, touch, only=only_id)
        elif wait_human:
            return _fix_lanes(log, quiet, need_pick, touch, groups=groups)
        with _Lock():
            return _fix_all(groups, log, quiet, only_id, need_pick)


_DOING = {}      # 스레드 → 지금 AI가 설치하는 줄 제목(맥 암호 창이 뜨면 '무엇을 설치하려고' 묻는지 알리는 데만 쓴다)


def doing_now():
    for t in list(_DOING.values())[::-1]:
        if t:
            return t
    return ""


class _doing:
    def __init__(self, title):
        self.title = title

    def __enter__(self):
        _DOING[threading.get_ident()] = self.title

    def __exit__(self, *a):
        _DOING.pop(threading.get_ident(), None)


# 고치기 전에 먼저 끝나야 하는 줄(CHECKS가 이미 이 순서라 앞줄을 고친 뒤 뒷줄을 본다)
REQUIRES = {"xcode-setup": ["xcode"], "ios-platform": ["xcode-setup"], "xcode-account": ["xcode"],
            "appium": ["node"], "agent-desktop": ["node"], "devtools": ["clt"],
            "wda": ["xcode-setup", "ios-platform", "appium", "xcode-account", "iphone", "devmode"], "wda-run": ["wda"],
            "claude-login": ["claude-cli"], "codex-login": ["codex-cli"],
            "figma-mcp": ["claude-cli", "codex-cli"], "figma-login": ["figma-mcp"]}
# 인터넷에서 받는 줄: 맥이 오프라인이면 하나씩 실패시키지 않고 한 번에 건너뛴다
NET_IDS = {"venv", "node", "agent-desktop", "claude-cli", "codex-cli", "codex-app", "ego", "adb",
           "and-settings", "and-namuh", "and-n2", "ios-platform", "appium", "wda", "figma-mcp", "figma-login",
           "claude-login", "codex-login"}


def online():
    """pypi.org와 www.apple.com이 둘 다 안 될 때만 오프라인(False)으로 본다.
    HTTP 오류(403·407 등)나 인증서(TLS) 오류는 연결은 된 것이라 온라인으로 본다(회사 프록시)."""
    import socket, ssl, urllib.error, urllib.request
    for url in ("https://pypi.org", "https://www.apple.com"):
        try:
            urllib.request.urlopen(url, timeout=5)
            return True
        except urllib.error.HTTPError:
            return True
        except urllib.error.URLError as e:
            if isinstance(e.reason, ssl.SSLError):
                return True
            continue
        except ssl.SSLError:
            return True
        except (socket.timeout, OSError):
            continue
        except Exception:  # noqa: BLE001  (그 밖의 응답 오류여도 연결은 된 것)
            return True
    return False


BUSY_PHONE_MSG = "폰을 쓰는 명령이 끝난 뒤 고칩니다. 그 일이 끝나면 다시 눌러 주세요"


def _unused_cli(cid, p):
    """고르지 않았거나 계정이 없는 AI의 CLI. 필수 프로그램이라 설치는 하지만, 다른 줄이 이것을 기다리지는 않는다
    (예: Claude로 정했으면 Codex CLI 설치가 늦거나 실패해도 Figma 설정을 막지 않는다)."""
    if cid not in ("claude-cli", "codex-cli"):
        return False
    k = cid.split("-")[0]
    na = p.get("noacct") if "noacct" in p else noacct()
    return k in (na or []) or bool(p.get("agent") and p["agent"] != k)


def _waiting_for(cid, rows):
    """먼저 끝나야 하는데 아직 안 된 줄의 제목(없으면 None)."""
    p = _prefs_all()
    for dep in REQUIRES.get(cid, []):
        drow = next((r for r in CHECKS if r[0] == dep), None)
        if drow and (skip_reason(dep, drow[1], p) or _unused_cli(dep, p)):   # 없어도 되는 앞 단계는 기다리지 않는다
            continue
        if (rows.get(dep) or {}).get("ok") is not True:
            return TITLES.get(dep, dep)
    return None


def _fix_all(groups=None, log=print, quiet=False, only_id=None, need_pick=False):
    """AI가 고칠 수 있는 항목(고치기 함수가 있는 것)을 차례로 고치고 다시 확인한다.
    사람 차례(폰에서 누르기·입력)는 페이지 안내로 남긴다. need_pick: 쓸 폰을 안 골랐으면 폰 묶음은 손대지 않는다(페이지)."""
    rows = {r["id"]: r for r in load().get("rows", [])}
    p = _prefs_all()
    busy = phone_in_use()                        # 다른 명령이 폰을 쓰는 중이면 폰 줄은 고치지도 확인하지도 않는다
    _pin_serial()
    net = None                                   # 처음 인터넷 줄을 고칠 때 한 번만 확인
    fixed = set()                                # 이번에 고쳐서 된 줄
    for row in CHECKS:
        cid, grp, title, who, check, fix_fn, human, imgs = row
        if (groups and grp not in groups) or (only_id and cid != only_id):
            continue
        why = None if only_id else skip_reason(cid, grp, p)
        if why in ("선택", NOACCT) or (why and not groups):   # 고르지 않은 폰은 --only로 그 묶음을 부를 때만
            continue
        if need_pick and not only_id and not groups and grp in PHONES and not p["phones"]:
            continue
        if busy and grp in PHONES:
            prev = rows.get(cid)
            if prev and prev.get("ok") is False and fix_fn:
                rows[cid] = {**prev, "fixmsg": BUSY_PHONE_MSG, "waiting": True, "fixed_at": time.time()}
                rows[cid].pop("state", None)
                save([rows[r[0]] for r in CHECKS if r[0] in rows])
                if not quiet:
                    log(f"– {grp} · {title}: {BUSY_PHONE_MSG}")
            continue
        cur = rows.get(cid)
        if not cur or (cur.get("ok") is None and any(d in fixed for d in REQUIRES.get(cid, []))):
            cur = _one(row)                      # 방금 앞 단계를 깔았으면(예: CLI 설치 → 로그인 확인) 새로 본다
        if cur["ok"] is not False or not fix_fn:
            continue
        if cur.get("tried") and quiet:
            continue
        dep = _waiting_for(cid, rows)
        if dep:                                  # 앞 단계 없이 암호 창·헛된 설치를 하지 않는다
            rows[cid] = {**cur, "fixmsg": f"'{dep}'이(가) 먼저 끝나야 합니다", "waiting": True, "fixed_at": time.time()}
            rows[cid].pop("state", None)
            save([rows[r[0]] for r in CHECKS if r[0] in rows])
            if not quiet:
                log(f"– {grp} · {title}: '{dep}'이(가) 먼저 끝나야 합니다")
            continue
        if cid in NET_IDS:
            if net is None:
                net = online()
            if not net:
                rows[cid] = {**cur, "fixmsg": NET_MSG, "waiting": True, "fixed_at": time.time()}
                rows[cid].pop("state", None)
                save([rows[r[0]] for r in CHECKS if r[0] in rows])
                if not quiet:
                    log(f"– {grp} · {title}: {NET_MSG}")
                continue
        rows[cid] = {**cur, "state": "fixing"}
        save([rows[r[0]] for r in CHECKS if r[0] in rows])
        if not quiet:
            log(f"… {grp} · {title}: 고치는 중")
        try:
            with _doing(title):
                msg = fix_fn()
        except BaseException as e:  # noqa: BLE001
            from . import runlog
            runlog.note(f"고치기 실패 · {grp} · {title}", e)
            msg = NET_MSG if net_error(e) else "고치지 못했습니다. 다시 눌러 보고, 계속되면 로그를 담당자에게 보내 주세요"
        if isinstance(msg, str) and net_error(msg):
            msg = NET_MSG
        new = _one(row)
        if not new["ok"]:
            from . import runlog
            runlog.note(f"고친 뒤에도 안 됨 · {grp} · {title}: {msg} / 확인 결과: {new.get('detail')}")
        new["fixmsg"], new["tried"], new["fixed_at"] = msg, True, time.time()
        rows[cid] = new
        if new["ok"]:
            fixed.add(cid)
        save([rows[r[0]] for r in CHECKS if r[0] in rows])
        if not quiet or new["ok"]:
            log(f"{'✓' if new['ok'] else '✗'} {grp} · {title}: {msg}")
    return [rows[r[0]] for r in CHECKS if r[0] in rows and (not groups or r[1] in groups)]


# ---------------- '한 번에 설치'(페이지): AI 설치를 먼저 하고, 사람 차례는 기기마다 하나씩 띄워 끝날 때까지 지켜본다 ----------------
# 맥(AI 도구 포함)·안드로이드·아이폰을 동시에 진행한다. 맥 화면에 뜨는 일(손쉬운 사용·Apple·Claude·ChatGPT·Figma 로그인·
# Xcode 계정·맥 암호 창)은 하나가 끝나야 다음 것을 띄운다. 폰에서 할 일은 그 폰 안에서 차례로 띄운다.
# 맥 묶음은 AI 설치(버튼만 누르면 되는 것)를 다 한 뒤에 로그인 차례로 넘어간다.
ONE_TURN = lambda: os.environ.get("PHONE_ONE_TURN", "1") != "0"      # noqa: E731
NO_WAIT = {"profiles"}                 # 이 페이지 '에이전트 번호'에서 넣는 것: 기다리지 않는다
HUMAN_WAIT = 20 * 60                   # 사람 차례 하나를 기다리는 최대 시간(넘으면 '나중에'로 두고 다음 차례로)
XCODE_WAIT = 4 * 3600                  # 브라우저가 Xcode(수 GB)를 받는 동안
POLL = {"claude-login": 3, "codex-login": 3, "figma-login": 8, "ad-permission": 3, "xcode-account": 5, "xcode": 3}
POLL_PHONE = 4
RETRY_FIX = {"wda-run": 60}            # 폰에서 '신뢰'를 누른 뒤 AI가 다시 띄워야 하는 줄(초마다 다시 띄워 본다)
# 동시 진행에서는 폰이 연결된 뒤에야 할 수 있는 줄을 그 연결 뒤로 미룬다
EXTRA_REQUIRES = {"autoblock": ["android"], "stayawake": ["android"], "and-settings": ["android"],
                  "and-namuh": ["android"], "and-n2": ["android"], "iphone": ["xcode-setup"], "devmode": ["iphone"],
                  "ios-settings": ["wda-run"], "ios-namuh": ["wda-run"], "ios-n2": ["wda-run"]}
LATER_MSG = "나중에 하기로 했습니다. 목록의 '따라하기'로 언제든 다시 할 수 있습니다"
TIMEOUT_MSG = "오래 기다려 다음 차례로 넘어갔습니다. 목록의 '따라하기'로 다시 할 수 있습니다"
TERMINAL = ("done", "failed", "later", "skip")
ACTIVE = ("human", "bg", "queued", "fixing")
_JOB = {"ctx": None}                   # 지금 도는 '한 번에 설치'(페이지의 다 했어요·나중에·다시 열기가 찾아온다)
_PUT = threading.RLock()


def _load_raw():
    try:
        with open(STATUS, encoding="utf-8") as f:
            return [r for r in json.load(f).get("rows", []) if isinstance(r, dict) and r.get("id")]
    except (OSError, ValueError, AttributeError):
        return []


def put(*new):
    """몇 줄만 바꿔 저장한다(나머지 줄은 파일에 있는 그대로). 동시에 도는 일이 서로의 줄을 덮지 않게."""
    with _PUT:
        cur = {r["id"]: r for r in _load_raw()}
        for r in new:
            cur[r["id"]] = r
        save([cur[c[0]] for c in CHECKS if c[0] in cur])


def _deps(cid):
    return REQUIRES.get(cid, []) + EXTRA_REQUIRES.get(cid, [])


def _device(row):
    """사람이 그 일을 하는 곳: 'mac'(맥 화면·브라우저) · 'android' · 'iphone'. 한 곳에 한 번에 하나만 띄운다."""
    if row[3] == "phone":
        return "android" if row[1] == "안드로이드" else "iphone"
    return "mac"


def _needs_person(row):
    """xcode: 이미 받았거나 받는 중이면 사람(Apple 로그인)은 필요 없다 — AI가 기다렸다 설치한다."""
    if row[0] == "xcode":
        f = xcode_files()
        return not (os.path.exists(XCODE_APP) or f["done"] or f["partial"])
    return True


class _Job:
    """'한 번에 설치' 한 번의 상태. 기기별 진행 스레드와 사람 차례 지켜보기 스레드가 함께 쓴다."""

    def __init__(self, log, touch, quiet):
        self.cond = threading.Condition(threading.RLock())
        self.rows = {r["id"]: r for r in _load_raw()}
        self.state, self.dev, self.watch, self.lane_of, self.lanes = {}, {}, {}, {}, {}
        self.dirty, self.checked = set(), set()
        self.log, self.touch_cb, self.quiet = log, touch, quiet
        self.p = _prefs_all()
        self.net = None

    def reload(self):
        with self.cond:
            self.p = _prefs_all()
            self.cond.notify_all()

    def say(self, text):
        if not self.quiet:
            try:
                self.log(text)
            except Exception:  # noqa: BLE001
                pass

    def touch(self, cid):
        if self.touch_cb:
            try:
                self.touch_cb(cid)
            except Exception:  # noqa: BLE001
                pass

    def put(self, row):
        with self.cond:
            self.rows[row["id"]] = row
        put(row)
        return row

    def update(self, cid, **kw):
        with self.cond:
            row = {**self.rows.get(cid, {"id": cid}), **kw}
            for k, v in kw.items():
                if v is None:
                    row.pop(k, None)
            self.rows[cid] = row
        put(row)
        return row

    def set(self, cid, st):
        with self.cond:
            self.state[cid] = st
            if st == "done":
                for r in CHECKS:
                    if cid in _deps(r[0]):
                        self.dirty.add(r[0])
            self.cond.notify_all()

    def online(self):
        with self.cond:
            if self.net is None:
                self.net = online()
            return self.net

    def fresh(self, row):
        """이번 실행에서 처음 보거나 앞 단계가 막 끝난 줄은 새로 확인한다."""
        cid = row[0]
        with self.cond:
            cur = self.rows.get(cid)
            need = cur is None or cid in self.dirty or cid not in self.checked
            self.dirty.discard(cid)
            self.checked.add(cid)
        if need:
            cur = self.put(_one(row))
        return cur

    def acquire(self, dev, cid):
        with self.cond:
            if self.dev.get(dev) not in (None, cid):
                return False
            # 사람 차례는 기기와 상관없이 한 번에 하나만(맥·안드로이드·아이폰을 동시에 띄우면 처음 하는 사람이 헷갈린다,
            # 임상 2026-11-20). AI 설치는 그대로 동시에 한다. PHONE_ONE_TURN=0이면 예전처럼 기기마다 하나.
            if ONE_TURN() and any(h != cid for h in self.dev.values()):
                return False
            if dev == "mac":
                with _MAC:
                    if _MAC_ST["admin"] or _MAC_ST["who"] not in (None, cid):
                        return False
                    _MAC_ST.update(who=cid, owner=None)
            self.dev[dev] = cid
            return True

    def release(self, dev, cid):
        with self.cond:
            if dev and self.dev.get(dev) == cid:
                self.dev.pop(dev)
                if dev == "mac":
                    with _MAC:
                        if _MAC_ST["who"] == cid:
                            _MAC_ST.update(who=None, owner=None)
                        _MAC.notify_all()
            self.cond.notify_all()

    def pending(self, dep):
        """앞 단계가 아직 이번 실행에서 끝날 수 있나(다른 기기 묶음이 아직 도는 중이고 끝난 상태가 아님)."""
        return self.state.get(dep) not in TERMINAL and bool(self.lanes.get(self.lane_of.get(dep)))


def _title(cid):
    return TITLES.get(cid) or next((r[2] for r in CHECKS if r[0] == cid), cid)


def _dep_wait(ctx, cid):
    for dep in _deps(cid):
        drow = next((r for r in CHECKS if r[0] == dep), None)
        if not drow or skip_reason(dep, drow[1], ctx.p):
            continue
        if (ctx.rows.get(dep) or {}).get("ok") is not True:
            return dep
    return None


def _hold(ctx, row):
    """지금 이 줄을 못 하는 이유(앞 단계·인터넷)를 줄에 남기고 True. 할 수 있으면 False."""
    cid = row[0]
    dep = _dep_wait(ctx, cid)
    if dep:
        if ctx.state.get(cid) != "waitdep":
            ctx.set(cid, "waitdep")
            ctx.update(cid, fixmsg=f"'{_title(dep)}'이(가) 먼저 끝나야 합니다", waiting=True, fixed_at=time.time(), state=None)
        return True
    if cid in NET_IDS and not ctx.online():
        ctx.set(cid, "failed")
        ctx.update(cid, fixmsg=NET_MSG, waiting=True, fixed_at=time.time(), state=None)
        ctx.say(f"– {row[1]} · {row[2]}: {NET_MSG}")
        return True
    return False


def _next_ai(ctx, rows):
    for row in rows:
        cid = row[0]
        if row[3] != "ai" or ctx.state.get(cid) in TERMINAL + ("fixing",):
            continue
        if skip_reason(cid, row[1], ctx.p):
            ctx.set(cid, "skip")
            continue
        cur = ctx.fresh(row)
        if cur.get("ok") is True:
            ctx.set(cid, "done")
            continue
        if cur.get("ok") is None or not row[5]:      # 모름(앞 단계·연결 뒤 확인): 앞 단계가 끝나면 다시 본다
            continue
        if _hold(ctx, row):
            continue
        ctx.set(cid, "fixing")
        return row
    return None


def _run_ai(ctx, row):
    cid, grp, title, who, check, fix_fn = row[:6]
    ctx.update(cid, state="fixing", waiting=None)
    ctx.touch(cid)
    ctx.say(f"… {grp} · {title}: 고치는 중")
    try:
        with _Lock(shared=True), _doing(title):
            msg = fix_fn()
    except BaseException as e:  # noqa: BLE001
        from . import runlog
        runlog.note(f"고치기 실패 · {grp} · {title}", e)
        msg = NET_MSG if net_error(e) else "고치지 못했습니다. 다시 눌러 보고, 계속되면 로그를 담당자에게 보내 주세요"
    if isinstance(msg, str) and net_error(msg):
        msg = NET_MSG
    new = _one(row)
    if not new["ok"]:
        from . import runlog
        runlog.note(f"고친 뒤에도 안 됨 · {grp} · {title}: {msg} / 확인 결과: {new.get('detail')}")
    new.update(fixmsg=msg, tried=True, fixed_at=time.time())
    ctx.put(new)
    ctx.set(cid, "done" if new["ok"] else "failed")
    ctx.say(f"{'✓' if new['ok'] else '✗'} {grp} · {title}: {msg}")


def _start_humans(ctx, rows):
    started = False
    for row in rows:
        cid = row[0]
        st = ctx.state.get(cid)
        if row[3] == "ai" or st in TERMINAL or st in ("human", "bg", "fixing"):
            continue
        if skip_reason(cid, row[1], ctx.p):
            ctx.set(cid, "skip")
            continue
        cur = ctx.fresh(row)
        if cur.get("ok") is True:
            ctx.set(cid, "done")
            continue
        if cur.get("ok") is None or _hold(ctx, row):
            continue
        dev = _device(row) if _needs_person(row) else None
        if dev and not ctx.acquire(dev, cid):
            if st != "queued":
                busy_with = ctx.dev.get(dev) or (_MAC_ST["who"] if dev == "mac" else None) or \
                    next(iter(ctx.dev.values()), None)
                ctx.set(cid, "queued")
                ctx.update(cid, state="queued", waiting=None, fixed_at=time.time(),
                           fixmsg=f"'{_title(busy_with)}'이(가) 끝나면 띄웁니다" if busy_with else "맥 암호 창이 끝나면 띄웁니다")
                ctx.touch(cid)
            continue
        ctx.set(cid, "human")
        w = {"poke": threading.Event(), "later": threading.Event()}
        with ctx.cond:
            ctx.watch[cid] = w
        w["thread"] = threading.Thread(target=_watch, args=(ctx, row, dev, w), daemon=True, name=f"onboard-wait-{cid}")
        w["thread"].start()
        started = True
    return started


def _lane_busy(ctx, rows):
    with ctx.cond:
        for r in rows:
            st = ctx.state.get(r[0])
            if st in ACTIVE:
                return True
            if st == "waitdep" and any(ctx.pending(d) for d in _deps(r[0])):
                return True
            if st is None and any(ctx.pending(d) and ctx.state.get(d) in ACTIVE for d in _deps(r[0])):
                return True
    return False


def _lane(ctx, name, rows, humans_after_ai):
    """한 기기 묶음: AI 설치는 하나씩 뒤에서(worker), 사람 차례는 생기는 대로 띄운다.
    humans_after_ai(맥): AI 설치가 다 끝난 뒤에 사람 차례(로그인)를 띄운다."""
    worker = None
    try:
        while True:
            did = False
            if worker and not worker.is_alive():
                worker, did = None, True
            if worker is None:
                row = _next_ai(ctx, rows)
                if row:
                    worker = threading.Thread(target=_run_ai, args=(ctx, row), daemon=True, name=f"onboard-fix-{row[0]}")
                    worker.start()
                    did = True
            if not (humans_after_ai and worker):
                did = _start_humans(ctx, rows) or did
            if did:
                continue
            if worker is None and not _lane_busy(ctx, rows):
                break
            with ctx.cond:
                ctx.cond.wait(1.0)
    finally:
        with ctx.cond:
            ctx.lanes[name] = False
            ctx.cond.notify_all()


def _end(ctx, row, msg, st="later"):
    cid = row[0]
    cur = {**ctx.rows.get(cid, {"id": cid}), "fixmsg": msg, "fixed_at": time.time(), "later": st == "later"}
    for k in ("state", "progress", "human_at", "waiting", "pid", "coach_steps", "why"):
        cur.pop(k, None)
    ctx.put(cur)
    ctx.set(cid, st)
    ctx.say(f"– {row[1]} · {row[2]}: {msg}")


def _done(ctx, row, r, msg):
    new = {**r, "fixmsg": msg or "확인됐습니다", "tried": True, "fixed_at": time.time()}
    for k in ("coach_steps", "why", "pid"):
        new.pop(k, None)
    ctx.put(new)
    ctx.set(row[0], "done")
    ctx.say(f"✓ {row[1]} · {row[2]}: 확인됐습니다")


def _open(row):
    try:
        return row[5]() if row[5] else None
    except BaseException as e:  # noqa: BLE001
        from . import runlog
        runlog.note(f"화면 열기 실패 · {row[1]} · {row[2]}", e)
        return "화면을 열지 못했습니다. '다시 열기'를 눌러 주세요"


def _xcode_step(ctx, row, w, s):
    """Xcode: 로그인 차례 → 브라우저가 받는 중(사람 차례 아님) → 다 받으면 AI가 설치. 끝났으면 True."""
    cid, now = row[0], time.time()
    f = xcode_files()
    if os.path.exists(XCODE_APP) or f["done"]:
        ctx.release(s["dev"], cid)
        s["dev"] = None
        ctx.update(cid, state="fixing", progress="받은 Xcode를 푸는 중입니다(20~30분). 다 풀면 맥 암호 창이 한 번 뜹니다")
        ctx.set(cid, "fixing")
        try:
            with _Lock(shared=True), _doing("Xcode"):
                msg = row[5]()
        except BaseException as e:  # noqa: BLE001
            from . import runlog
            runlog.note("Xcode 설치 실패", e)
            msg = "Xcode를 설치하지 못했습니다. 다시 눌러 보고, 계속되면 로그를 담당자에게 보내 주세요"
        r = _one(row)
        if r["ok"]:
            _done(ctx, row, r, msg)
        else:
            ctx.put({**r, "fixmsg": msg, "tried": True, "fixed_at": time.time()})
            ctx.set(cid, "failed")
            ctx.say(f"✗ {row[1]} · {row[2]}: {msg}")
        return True
    if f["partial"]:
        size = f["partial"][1]
        if s["dev"]:                               # 로그인은 끝났다: 맥 화면을 다음 차례에 넘긴다
            ctx.release(s["dev"], cid)
            s["dev"] = None
            s["deadline"] = s["start"] + XCODE_WAIT
        if size != s.get("size"):
            s["size"], s["grow"] = size, now
        text = f"브라우저에서 Xcode를 받는 중입니다 · {_gb(size)} 받음. 다 받으면 AI가 설치합니다" + (
            " · 10분째 그대로입니다. 브라우저 다운로드 목록을 확인해 주세요" if now - s["grow"] > 600 else "")
        if ctx.state.get(cid) != "bg" or (ctx.rows.get(cid) or {}).get("progress") != text:
            ctx.set(cid, "bg")
            ctx.update(cid, state="bg", progress=text)
    elif not s["dev"] and ctx.state.get(cid) == "bg":
        text = "받기가 멈췄습니다. 브라우저 다운로드 목록을 확인하거나 '다시 열기'를 눌러 주세요"
        if (ctx.rows.get(cid) or {}).get("progress") != text:
            ctx.update(cid, progress=text)
    return False


# ---------------- 맥 화면 위 안내 카드·화살표(phone/coach.py) ----------------
# 페이지 창을 안 보고 있어도 알 수 있게, 사람 차례마다 맥 화면에 작은 카드를 띄운다. 누를 곳을 알면 주황 테두리·화살표.
WEB_ROWS = {"claude-login", "codex-login", "figma-login", "xcode"}          # 맥 브라우저에서 하는 일
COACH_WINDOW = {"ad-permission": "com.apple.systempreferences", "xcode-account": "com.apple.dt.Xcode"}
COACH_STEPS = {
    "ad-permission": ["시스템 설정 창 목록에서 '테스트폰'을 찾으세요(터미널에서 열었으면 그 터미널 앱)",
                      "그 줄 오른쪽 스위치를 켜세요(목록에 없으면 안내 창의 앱 그림을 목록으로 끌어 놓으세요)",
                      "맥 암호나 Touch ID를 물으면 넣으세요"],
    "claude-login": ["브라우저 창에서 회사 Claude 계정(이메일)으로 로그인하세요",
                     "메일로 온 인증 코드·링크를 물으면 그대로 따라 하세요",
                     "'Authorize'(허용)는 AI가 누릅니다"],
    "codex-login": ["브라우저 창에서 회사 ChatGPT 계정으로 로그인하세요",
                    "워크스페이스를 고르는 화면이 나오면 회사 것을 고르세요",
                    "'Continue'(계속)는 AI가 누릅니다"],
    "figma-login": ["브라우저 창에서 Figma 계정 이메일로 로그인하세요",
                    "메일로 온 인증 코드를 넣으세요",
                    "'Allow access'(허용)는 AI가 누릅니다 · Claude용·Codex용으로 두 번 뜰 수 있습니다"],
    "xcode": ["브라우저 창에서 Apple ID로 로그인하세요",
              "개발자 약관 '동의'를 물으면 동의하세요",
              "로그인하면 Xcode가 저절로 받아집니다. 그다음은 기다리기만 하면 됩니다"],
    "xcode-account": ["Xcode 설정은 AI가 열고 'Add Apple Account…'까지 누릅니다",
                      "뜬 창의 주황 테두리 칸에 Apple ID(이메일)를 넣고 'Next'를 누르세요",
                      "비밀번호(인증 코드)를 넣으세요. 다 되면 AI가 알아서 확인합니다"],
}
COACH_LOOK = {"android": "안드로이드 폰 화면을 보세요", "iphone": "아이폰 화면을 보세요"}
# 사람 차례마다 '왜 하는지' 한 문장(맥 화면 카드·페이지 안내 창에 같이 보인다). 처음 하는 사람이 뜬 창·브라우저를 보고
# 무엇을 왜 하는지 알 수 있게(임상 2026-11-20 요청). 암호를 묻는 곳은 '암호는 AI가 보지 않는다'를 함께 적는다.
WHY = {
    "clt": "AI 도구와 아이폰 연결에 꼭 필요한 맥 기본 개발 도구를 설치합니다. 맥에 프로그램을 설치하려면 맥이 관리자 암호를 직접 묻습니다"
           "(암호는 맥만 확인하고 AI·이 도구는 보지 않습니다).",
    "node": "AI 도구(Claude Code·Appium)를 돌리는 데 필요한 Node.js를 설치합니다. 맥에 설치하려면 맥이 관리자 암호를 직접 묻습니다.",
    "ad-permission": "AI가 로그인 창의 '허용'·설치 창의 버튼을 대신 누르고 누를 곳을 화살표로 가리키려면 맥의 '손쉬운 사용' 허락이 "
                     "필요합니다. 맥 보안상 이 스위치는 사람만 켤 수 있습니다.",
    "claude-login": "이 맥의 AI(Claude Code)가 회사 계정으로 일하려면 한 번 로그인해야 합니다. 로그인은 Claude 사이트에서만 할 수 있어 "
                    "브라우저를 엽니다. 비밀번호는 브라우저에만 넣고 AI는 보지 않습니다.",
    "codex-login": "Codex(ChatGPT)로도 AI 터미널을 쓰려면 한 번 로그인해야 합니다. 로그인은 ChatGPT 사이트에서만 할 수 있어 브라우저를 엽니다.",
    "claude-app": "Claude 앱에서도 같은 스킬을 쓰려고 설치합니다. 앱은 Claude 사이트에서만 받을 수 있어 브라우저를 엽니다.",
    "ego": "AI가 웹을 볼 때 쓰는 브라우저입니다. 처음 한 번은 안내 화면을 사람이 넘겨야 합니다.",
    "figma-login": "AI가 캡처한 화면을 피그마 파일로 저장하려면, Figma가 이 맥의 AI에게 허락(Allow access)해 줘야 합니다. "
                   "로그인은 Figma 사이트에서만 할 수 있어 브라우저를 엽니다.",
    "profiles": "AI가 앱에 로그인해 테스트하려면 테스트 계정이 필요합니다. 비밀번호는 맥 키체인에만 저장합니다.",
    "android": "맥이 안드로이드 화면을 읽고 누르려면 폰에서 'USB 디버깅'을 켜고 이 맥을 허용해야 합니다. 폰 보안상 사람만 켤 수 있습니다.",
    "xcode": "아이폰을 조종하려면 Apple이 만든 Xcode가 필요합니다. Xcode는 Apple 개발자 사이트에 Apple ID로 로그인해야 받을 수 있어 "
             "브라우저를 엽니다.",
    "xcode-setup": "Xcode를 처음 쓰려면 라이선스 동의와 구성요소 설치가 필요합니다. 맥이 관리자 암호를 직접 묻습니다.",
    "xcode-account": "아이폰에 조종 앱(WebDriverAgent)을 넣으려면 Apple ID로 서명해야 합니다. 그래서 Xcode에 Apple ID를 한 번 넣습니다"
                     "(무료 계정도 됩니다).",
    "iphone": "맥이 아이폰에 앱을 넣고 화면을 읽으려면 아이폰이 이 맥을 '신뢰'해야 합니다. 아이폰 보안상 사람만 누를 수 있습니다.",
    "devmode": "App Store 밖의 조종 앱(WebDriverAgent)을 실행하려면 아이폰 '개발자 모드'가 켜져 있어야 합니다. 아이폰 보안상 사람만 "
               "켤 수 있고, 켜면 한 번 재시동합니다.",
    "wda-run": "AI가 아이폰을 누르게 해 주는 조종 앱을 아이폰이 믿고 실행하게 하는 단계입니다. 아이폰 보안상 '신뢰'는 사람만 누를 수 있습니다.",
    "ios-settings": "아이폰의 모바일설정(접속 서버 고르기)은 이제 웹페이지가 아니라 TestFlight 앱이라 아이폰에서 직접 설치합니다.",
    "ios-namuh": "테스트할 나무 앱은 TestFlight로만 받을 수 있어 아이폰에서 직접 설치합니다.",
    "ios-n2": "테스트할 엔투 앱은 TestFlight로만 받을 수 있어 아이폰에서 직접 설치합니다.",
}
_BROWSER = {}


def _default_browser():
    if "b" not in _BROWSER:
        from . import axauto
        _BROWSER["b"] = axauto.run("default-browser").get("bundle")
    return _BROWSER["b"]


def coach_card(ctx, row, dev, helper=None):
    """지금 줄 상태로 맥 화면 카드 내용을 만든다(사람 차례·AI가 기다리는 중일 때만)."""
    cid = row[0]
    cur = ctx.rows.get(cid) or {}
    st = ctx.state.get(cid)
    if st not in ("human", "bg"):
        return None
    web = cid in WEB_ROWS
    badge, dark = {"android": ("안드로이드 폰", True), "iphone": ("아이폰", True)}.get(dev) or (
        ("맥 · 브라우저" if web else "맥 화면"), False)
    if st == "bg":
        return {"badge": badge, "dark": dark, "title": row[2], "headline": "AI가 기다리는 중입니다 · 할 일은 없습니다",
                "progress": cur.get("progress") or "", "buttons": ["ok"], "target": None}
    headline = (cur.get("progress") or cur.get("fixmsg") or "").replace("사람이 할 일: ", "").strip() \
        or COACH_LOOK.get(dev) or (row[6] or "안내대로 해 주세요")
    steps = COACH_STEPS.get(cid) or [t for _, t in GUIDE.get(cid, [])][:4]
    target = None
    rect = getattr(helper, "target", None)
    if rect:
        target = {"kind": "element", "rect": rect}
    elif cid in COACH_WINDOW:
        target = {"kind": "window", "bundle": COACH_WINDOW[cid]}
    elif web:
        b = getattr(helper, "bundle", None) or _default_browser()
        target = {"kind": "window", "bundle": b} if b else None
    steps = cur.get("coach_steps") or steps           # 차례 중간에 할 일이 바뀐 경우(예: Xcode 26 팀 고르기)
    photo = any(img for img, _ in GUIDE.get(cid, []))
    return {"badge": badge, "dark": dark, "title": row[2], "headline": headline, "why": cur.get("why") or WHY.get(cid, ""),
            "steps": steps, "buttons": ["done", "later", "photo" if photo else "guide"], "target": target}


def coach_click(cid, button):
    """맥 화면 카드의 버튼: 페이지의 같은 버튼과 같다."""
    if button == "done":
        check_one(cid)
    elif button == "later":
        later(cid)
    elif button in ("photo", "guide"):
        from . import term, web
        try:
            term.request_guide(cid)                 # 열려 있는 페이지가 그 안내를 크게 띄운다
        except ValueError:
            pass
        try:
            with open(web.URL_FILE, encoding="utf-8") as f:
                url = f.read().strip()
        except OSError:
            url = ""
        if url.startswith("http://127.0.0.1"):
            sh(["open", url.split("#")[0] + "#setup"])


def _coach(ctx, row, dev, helper=None):
    from . import coach
    card = coach_card(ctx, row, dev, helper)
    if card is None:
        coach.hide(row[0])
    else:
        coach.show(row[0], on_click=lambda b, cid=row[0]: coach_click(cid, b), **card)


def _watch(ctx, row, dev, w):
    """사람 차례 하나: 화면을 열고(AI가 할 수 있으면), 끝날 때까지 몇 초마다 확인한다. 로그인 창의 '허용'은 AI가 대신 누른다."""
    cid, grp, title, who, check, fix_fn = row[:6]
    service = ACCOUNT_OF.get(cid)
    if dev == "mac":
        with _MAC:
            if _MAC_ST["who"] == cid:
                _MAC_ST["owner"] = threading.get_ident()
    s = {"dev": dev, "start": time.time(), "deadline": time.time() + HUMAN_WAIT, "grow": time.time()}
    session = None
    try:
        msg = _open(row) if dev or cid != "xcode" else None
        now = time.time()
        ctx.update(cid, state="human" if dev else "bg", fixmsg=msg, human_at=now, fixed_at=now, progress=None,
                   waiting=None, later=None, where=dev, pid=os.getpid())
        if not dev:
            ctx.set(cid, "bg")
        ctx.touch(cid)
        ctx.say(f"… {grp} · {title}: " + ("사람 차례 — " + (msg or row[6] or "안내대로 해 주세요") if dev else "AI가 기다리는 중"))
        flow = None
        if service:
            from . import axauto
            session = axauto.Session(service)
        elif cid == "xcode-account":
            from . import axauto
            flow = axauto.XcodeAccount()           # 설정 › Apple Accounts › 'Add Apple Account…'까지 AI가 누른다
        _coach(ctx, row, dev, session or flow)
        poll = POLL.get(cid, POLL_PHONE)
        next_poll = now + min(poll, 2)
        retry = RETRY_FIX.get(cid)
        next_retry = now + retry if retry and fix_fn else None
        while True:
            if w["later"].is_set():
                return _end(ctx, row, LATER_MSG)
            if skip_reason(cid, grp) == NOACCT:
                return _end(ctx, row, f"{SERVICE_LABEL.get(service, '')} 계정이 없다고 해서 건너뛰었습니다", "skip")
            now = time.time()
            if now > s["deadline"]:
                return _end(ctx, row, TIMEOUT_MSG)
            if cid == "xcode":
                if _xcode_step(ctx, row, w, s):
                    return
                _coach(ctx, row, s["dev"] or dev, session)
                w["poke"].wait(POLL["xcode"])
                w["poke"].clear()
                continue
            if msg == LOCKED_MSG and not mac_locked():    # 잠긴 채 열지 못했으면 풀린 뒤 연다
                msg = _open(row)
                ctx.update(cid, fixmsg=msg)
            if session:
                if login_alive(service):
                    s["dead"] = None
                    st, text = session.tick()
                    if text and text != (ctx.rows.get(cid) or {}).get("progress"):
                        ctx.update(cid, progress=text)
                elif s.get("dead") is None:             # 로그인 명령이 끝났다: 됐는지 바로 보고, 아니면 이유를 알린다
                    s["dead"] = now
                    _FIGMA["v"] = None                  # 방금 끝난 로그인을 바로 반영(조금 전 확인 결과를 쓰지 않게)
                    r = _one(row)
                    if r["ok"] is True:
                        return _done(ctx, row, r, msg)
                    why, again = login_end(service)
                    if again and s.get("restarts", 0) < LOGIN_RESTARTS and not mac_locked():
                        s["restarts"] = s.get("restarts", 0) + 1
                        msg = _open(row)
                        s["dead"] = None
                        ctx.update(cid, fixmsg=msg, progress=f"{why} AI가 새 로그인 창을 열었습니다. 브라우저 맨 앞 새 탭에서 "
                                   "이어서 하세요(이미 로그인했으면 '허용'까지 AI가 누릅니다)")
                        ctx.say(f"… {grp} · {title}: {why} 새 로그인 창을 열었습니다({s['restarts']}번째)")
                    else:
                        ctx.update(cid, progress=f"{why} 다시 하려면 '다시 열기'를 누르세요")
            if flow and cid == "xcode-account" and not s.get("team_step"):
                from . import wda
                # Xcode 26: 계정은 들어갔는데 팀 정보가 없다 → 팀 고르기로 넘어간다. 계정 목록 설정은 비어 있을 때도 있어
                # (실기 2026-11-20) Xcode 설정 화면에 계정 줄이 보이는 것(flow.has_account)도 함께 본다.
                if (wda.accounts() or getattr(flow, "has_account", False)) and not wda.teams():
                    s["team_step"] = True
                    flow = None
                    opened = wda.open_project()
                    ctx.update(cid, progress=XCODE_TEAM_MSG if opened else
                               "Apple 계정은 들어갔습니다. Xcode에서 아무 프로젝트나 열고 Signing & Capabilities의 'Team'을 골라 주세요",
                               coach_steps=XCODE_TEAM_STEPS, why=XCODE_TEAM_WHY)
                    ctx.say(f"… {grp} · {title}: 계정은 들어갔고, 팀을 고르게 조종 앱 프로젝트를 열었습니다")
            if flow:
                st, text = flow.tick()
                if text and text != (ctx.rows.get(cid) or {}).get("progress"):
                    ctx.update(cid, progress=text)
            _coach(ctx, row, dev, session or flow)
            if w["poke"].is_set() or now >= next_poll:
                w["poke"].clear()
                r = _one(row)
                if r["ok"] is True:
                    return _done(ctx, row, r, msg)
                cur = ctx.rows.get(cid) or {}
                keep = {k: r[k] for k in ("ok", "detail", "choices", "pick") if k in r and r[k] != cur.get(k)}
                if keep:
                    ctx.update(cid, **keep)
                next_poll = time.time() + poll
            if next_retry and now >= next_retry:
                msg = _open(row)
                ctx.update(cid, fixmsg=msg)
                next_retry = time.time() + retry
            w["poke"].wait(min(1.0, poll))
    finally:
        if session:
            session.close()
        from . import coach
        coach.hide(cid)
        ctx.release(s["dev"], cid)
        with ctx.cond:
            if ctx.watch.get(cid) is w:
                ctx.watch.pop(cid)
            crashed = ctx.state.get(cid) in ("human", "bg")
            if crashed:                                     # 예외로 끝남: 다음 차례가 막히지 않게
                ctx.state[cid] = "failed"
            ctx.cond.notify_all()
        if crashed:
            ctx.update(cid, state=None, pid=None, progress=None)


def _fix_lanes(log=print, quiet=False, need_pick=False, touch=None, only=None, groups=None):
    ctx = _Job(log, touch, quiet)
    p = ctx.p
    _pin_serial()
    busy = phone_in_use()
    picked = p["phones"] or ([] if need_pick else list(PHONES))
    if only:                                    # 사람 차례 하나(그 줄만, 고른 폰이 아니어도 사람이 눌렀으니 한다)
        want = lambda r: r[0] == only           # noqa: E731
        picked = list(PHONES)
    else:
        want = lambda r: (r[0] not in NO_WAIT and not skip_reason(r[0], r[1], p)     # noqa: E731
                          and (not groups or r[1] in groups))
    lanes = [("맥", [r for r in CHECKS if r[1] not in PHONES and want(r)], True)]
    for g in PHONES:
        rs = [r for r in CHECKS if r[1] == g and want(r)]
        if g not in picked or not rs:
            continue
        if busy:                                    # 다른 명령이 폰을 쓰는 중: 그 폰 묶음은 손대지 않는다
            for r in rs:
                prev = ctx.rows.get(r[0])
                if prev and prev.get("ok") is False and r[5]:
                    ctx.update(r[0], fixmsg=BUSY_PHONE_MSG, waiting=True, fixed_at=time.time(), state=None)
            ctx.say(f"– {g}: {BUSY_PHONE_MSG}")
            continue
        lanes.append((g, rs, False))
    with ctx.cond:
        for name, rs, _ in lanes:
            ctx.lanes[name] = True
            for r in rs:
                ctx.lane_of[r[0]] = name
    if any(r[0] in ACCOUNT_OF for _, rs, _ in lanes for r in rs):   # '허용'을 대신 누를 도우미를 로그인 차례 전에 만들어 둔다
        from . import axauto
        threading.Thread(target=axauto.prepare, daemon=True).start()
    _JOB["ctx"] = ctx
    try:
        ts = [threading.Thread(target=_lane, args=(ctx, n, rs, after), daemon=True, name=f"onboard-{n}") for n, rs, after in lanes]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
    finally:
        with ctx.cond:
            left = list(ctx.watch.values())
        for w in left:                              # 혹시 남은 지켜보기는 끝낸다
            w["later"].set()
            w["poke"].set()
        for w in left:
            w["thread"].join(5)
        if _JOB.get("ctx") is ctx:
            _JOB["ctx"] = None
    return [ctx.rows[r[0]] for r in CHECKS if r[0] in ctx.rows]


def job_running():
    return _JOB.get("ctx") is not None


def watchable(cid):
    """안내 창의 '화면 열어 주기'를 지켜보기(_fix_lanes only)로 할 줄인가: 사람 차례이고 AI가 열 화면이 있다."""
    row = next((r for r in CHECKS if r[0] == cid), None)
    return bool(row and row[3] != "ai" and row[5] and cid not in NO_WAIT)


def _pid_alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError, TypeError):
        return False


def watched_elsewhere(cid):
    """다른 프로세스(AI 터미널이 부른 `phone onboard --fix --wait` 등)가 지금 이 사람 차례를 지켜보는 중인가."""
    r = next((x for x in _load_raw() if x.get("id") == cid), None) or {}
    pid = r.get("pid")
    return (r.get("state") in ("human", "bg") and pid not in (None, os.getpid()) and _pid_alive(pid)
            and time.time() - (r.get("human_at") or 0) < HUMAN_WAIT + 60)


def check_one(cid):
    """'다 했어요': 지금 지켜보는 줄이면 바로 다시 확인하게 하고, 아니면 그 줄만 확인해 저장한다."""
    row = next((r for r in CHECKS if r[0] == cid), None)
    if not row:
        raise SystemExit(f"점검 항목 '{cid}'가 없습니다")
    ctx = _JOB.get("ctx")
    w = ctx and ctx.watch.get(cid)
    if w:
        w["poke"].set()
        return None
    r = _one(row)
    if ctx:
        ctx.put(r)
        if r["ok"]:
            ctx.set(cid, "done")
    else:
        put(r)
    return r


def later(cid):
    """'나중에 하기': 지켜보던 줄을 놓고 그 기기의 다음 차례로 넘어간다."""
    ctx = _JOB.get("ctx")
    if not ctx:
        return False
    w = ctx.watch.get(cid)
    if w:
        w["later"].set()
        w["poke"].set()
        return True
    if ctx.state.get(cid) in ("queued", "waitdep"):
        row = next(r for r in CHECKS if r[0] == cid)
        _end(ctx, row, LATER_MSG)
        return True
    return False


def reopen(cid):
    """'다시 열기': 닫힌 로그인·다운로드 창을 다시 띄운다. 로그인 명령이 살아 있으면 그 주소를 다시 연다."""
    row = next((r for r in CHECKS if r[0] == cid), None)
    if not row:
        raise SystemExit(f"점검 항목 '{cid}'가 없습니다")
    if mac_locked():
        return LOCKED_MSG
    service = ACCOUNT_OF.get(cid)
    if service and reuse_login(service):         # 떠 있는 로그인 창을 다시 앞으로(곧 끝날 창이면 끝내고 새로 띄운다)
        return "브라우저에 로그인 창을 다시 열었습니다"
    if cid == "xcode":
        f = xcode_files()
        if not (f["done"] or os.path.exists(XCODE_APP)):
            return open_xcode_download()
    if not row[5]:
        return "폰에서 하는 일이라 AI가 열 화면이 없습니다. 안내대로 해 주세요"
    return _open(row)


def _raw_prefs():
    try:
        with open(PREFS, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_prefs(d):
    os.makedirs(os.path.dirname(PREFS), exist_ok=True)
    tmp = f"{PREFS}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, PREFS)


def prefs():
    """{'phones': [쓸 폰…](비면 아직 안 고름), 'agent': 'claude'|'codex'|None}"""
    d = _raw_prefs()
    phones = [x for x in d.get("phones") or [] if x in PHONES]
    agent = d.get("agent") if d.get("agent") in ("claude", "codex") else None
    # 아이폰 조종 앱(WDA) 기한이 얼마 안 남은 폰을 꽂으면 페이지 서버가 저절로 다시 설치(무료 계정 7일). 기본 켬
    return {"phones": phones, "agent": agent, "wdaAuto": d.get("wdaAuto") is not False}


def set_prefs(phones=None, agent=None, wda_auto=None):
    d, cur = _raw_prefs(), prefs()          # 다른 값(계정 없음 등)은 그대로 둔다
    if phones is not None:
        cur["phones"] = [x for x in PHONES if x in phones]
    if agent in ("claude", "codex"):
        cur["agent"] = agent
    if isinstance(wda_auto, bool):
        cur["wdaAuto"] = wda_auto
    d.update(cur)
    _write_prefs(d)
    return cur


# ---------------- 계정 없음: 그 서비스 로그인은 건너뛴다(사람이 '계정이 없어요'를 누르면) ----------------
ACCOUNT_OF = {"claude-login": "claude", "codex-login": "codex", "figma-login": "figma"}
SERVICES = ("claude", "codex", "figma")
SERVICE_LABEL = {"claude": "Claude", "codex": "ChatGPT(Codex)", "figma": "Figma"}
NOACCT = "계정 없음"


def noacct(d=None):
    """계정이 없다고 한 서비스(claude·codex·figma)."""
    got = (_raw_prefs() if d is None else d).get("noacct") or []
    return [x for x in SERVICES if x in got]


def set_noacct(service, on=True):
    """service 계정이 없다(on) · 있다(off). 함께할 AI가 계정이 없으면 계정 있는 다른 AI로 바꾼다(둘 다 없으면 비움)."""
    if service not in SERVICES:
        raise ValueError(f"모르는 서비스: {service}")
    d = _raw_prefs()
    cur = set(noacct(d))
    (cur.add if on else cur.discard)(service)
    d["noacct"] = [x for x in SERVICES if x in cur]
    if on and service in ("claude", "codex") and d.get("agent") in (service, None):
        other = "codex" if service == "claude" else "claude"
        d["agent"] = None if other in cur else other
    _write_prefs(d)
    _FIGMA["v"] = None
    ctx = _JOB.get("ctx")
    if ctx:
        ctx.reload()
    return d["noacct"]


def _prefs_all():
    return {**prefs(), "noacct": noacct()}


PRELOGIN = {      # '한 번에 설치'를 기다리는 동안 브라우저에서 미리 로그인해 둘 곳(로그인돼 있으면 AI가 '허용'까지 누른다)
    "claude": ("claude-login", "Claude", "https://claude.ai/login"),
    "codex": ("codex-login", "ChatGPT", "https://chatgpt.com/auth/login"),
    "figma": ("figma-login", "Figma", "https://www.figma.com/login"),
}


def open_site(key):
    """미리 로그인할 사이트를 기본 브라우저로 연다(정해 둔 세 주소만)."""
    if key not in PRELOGIN:
        return False
    return sh(["open", PRELOGIN[key][2]])[0] == 0


def skip_reason(cid, group, p=None):
    """'안 씀'(고르지 않은 폰 묶음) · '선택'(없어도 됨) · '계정 없음'(그 서비스 계정이 없다고 함) · None(필요).
    페이지 개수·'한 번에 설치'에서 뺀다."""
    p = p or prefs()
    if cid in BASE:                     # 필수 프로그램은 어떤 선택으로도 빼지 않는다
        return None
    if group in PHONES and p["phones"] and group not in p["phones"]:
        return "안 씀"
    if cid in OPTIONAL:
        return "선택"
    na = p["noacct"] if "noacct" in p else noacct()
    if ACCOUNT_OF.get(cid) in na:
        return NOACCT
    if cid in ("claude-cli", "codex-cli") and cid.split("-")[0] in na:      # 계정이 없으면 그 AI 도구도 없어도 된다
        return "선택"
    if cid == "figma-mcp" and ("figma" in na or {"claude", "codex"} <= set(na)):
        return "선택"
    if p["agent"] and cid in ("claude-cli", "codex-cli", "claude-login", "codex-login") \
            and cid.split("-")[0] != p["agent"]:
        return "선택"
    return None


def base_todo():
    """아직 안 된 필수 프로그램(마지막 점검 기준). 확인 전인 줄은 '안 됨'으로 보지 않는다."""
    rows = {r["id"]: r for r in load().get("rows", [])}
    return [cid for cid in BASE if (rows.get(cid) or {}).get("ok") is False]


def install_base(log=print):
    """필수 프로그램을 차례로 설치한다(앞 단계가 안 되면 그 뒤는 기다림 안내만 남긴다)."""
    for cid in BASE:
        fix_all(log=log, only_id=cid)


def fix_targets(only_id=None, need_pick=False, human=False, groups=None):
    """'한 번에 설치'가 손댈 항목(지금 안 됨 + 고치기 함수 있음 + 앞 단계가 됐거나 이번에 함께 고칠 것).
    페이지가 진행 목록으로 보여 준다. human: 사람 차례(폰에서 누르기·로그인)도 넣는다(끝날 때까지 기다리는 '한 번에 설치')."""
    rows = {r["id"]: r for r in load().get("rows", [])}
    p = _prefs_all()
    out = []
    for r in CHECKS:
        cid, grp = r[0], r[1]
        if groups and grp not in groups:
            continue
        if rows.get(cid, {}).get("ok") is not False or not (r[5] or (human and r[3] != "ai" and cid not in NO_WAIT)):
            continue
        if only_id:
            if cid == only_id:
                out.append(cid)
            continue
        if skip_reason(cid, grp, p) or (need_pick and grp in PHONES and not p["phones"]):
            continue
        # 앞 단계가 됐거나, 이번에 함께 할 것이면 넣는다(사람 차례인 앞 단계는 기다리는 모드에서만 그걸 해야 풀린다)
        if all((rows.get(d) or {}).get("ok") is True or (d in out and (human or WHO_OF.get(d) == "ai"))
               for d in REQUIRES.get(cid, [])):
            out.append(cid)
    return out


# 사람이 Claude·Codex 대화창에 붙여 넣어 온보딩 에이전트와 함께 설치하는 프롬프트(페이지 '복사' 버튼)
AGENT_PROMPTS = {
    "안드로이드": """안드로이드 테스트폰 연결을 phone-onboard 스킬로 같이 준비해 줘.
도구: "{phone}"

1. `phone onboard --fix --only 맥 --only "AI 도구" --only 안드로이드`로 점검하고, AI가 할 수 있는 설치는 바로 해 줘.
2. `phone page 준비`로 연결 준비 페이지를 열어 두고, 폰에서 내가 눌러야 하는 단계(빌드번호 7번 → 개발자 옵션 → USB 디버깅 → '항상 허용')가 나오면 `phone guide`로 큰 사진 안내를 띄워 한 단계씩 알려 줘. 폰이 아직 연결 전이어도 사진부터 보여 줘. 내가 "했어"라고 하면 다시 확인해.
3. 맥 설정·웹페이지에서 할 일은 AI가 그 화면을 열어 두고 `phone guide <항목>`으로 안내를 띄운 뒤, 마지막 클릭이나 계정 입력만 나에게 맡겨 줘. 맥 암호는 대화창으로 받지 말고 암호 창으로만.
4. 다 끝나면 남은 일이 없는지 알려 주고, 에이전트 번호로 로그인까지 시험해 볼지 물어봐 줘.""",
    "아이폰": """아이폰 테스트폰 연결을 phone-onboard 스킬로 같이 준비해 줘.
도구: "{phone}"

1. `phone onboard --fix --only 맥 --only "AI 도구" --only 아이폰`으로 점검하고, AI가 할 수 있는 설치(Xcode 첫 설정·iOS 구성요소·Appium)는 바로 해 줘.
2. `phone page 준비`로 연결 준비 페이지를 열어 두고, 폰에서 내가 눌러야 하는 단계('이 컴퓨터를 신뢰' → 개발자 모드 → VPN 및 기기 관리에서 신뢰)가 나오면 `phone guide`로 큰 사진 안내를 띄워 한 단계씩 알려 줘. 폰이 아직 연결 전이어도 사진부터 보여 줘. 내가 "했어"라고 하면 다시 확인해.
3. Xcode Apple 계정은 AI가 설정 창을 열어 두면 내가 로그인할게. WebDriverAgent는 AI가 이 맥 전용으로 만들어 설치해 줘(다른 맥이 깐 WDA는 그대로 두고). 맥 암호는 대화창으로 받지 말고 암호 창으로만.
4. 다 끝나면 남은 일이 없는지 알려 주고, 에이전트 번호로 로그인까지 시험해 볼지 물어봐 줘.
5. 중간에 막히면 `phone log`로 로그 묶음을 만들어 경로를 알려 줘(담당자에게 보낼 파일).""",
}


def agent_prompts():
    if UNIVERSAL:
        return [{"device": k, "text": universal_prompt(k)} for k in PHONES + ("둘 다",)]
    phone = os.path.join(ROOT, "bin", "phone")
    return [{"device": k, "text": v.replace("{phone}", phone)} for k, v in AGENT_PROMPTS.items()]


def universal_prompt(device, agent=None):
    from . import universal_skill

    groups = PHONES if device == "둘 다" else (device,)
    assert all(g in PHONES for g in groups)
    cmd = universal_skill.command()
    skill = universal_skill.invocation(agent) + " " if agent else ""
    only = " ".join("--only " + shlex.quote(g) for g in ("맥", *groups))
    return f"""{skill}다된다 유니버셜에서 사용할 {device} 연결을 준비해 줘.

먼저 `{universal_skill.NAME}` 스킬을 사용해 줘. 목록에 안 보이면 앱에 포함된 `{universal_skill.source()}`를 읽어 줘.

1. `{cmd} onboard --fix --no-page {only}`로 준비 상태를 확인하고 필요한 설치를 진행해 줘.
2. 휴대폰에서 할 일이 남으면 `{cmd} guide <항목>`으로 유니버셜 연결 준비 화면에 사진 안내를 띄우고, 한 단계씩 안내해 줘. 안내한 뒤에는 기기를 다시 확인해 줘.
3. macOS 암호, Apple 계정, 기기 신뢰 확인은 내가 공식 화면에서 할게. 기기가 여러 대면 사용할 기기를 먼저 확인해 줘.
4. 이 작업의 범위는 Mac 도구 설치와 선택한 휴대폰 연결 준비까지야."""


def save(rows):
    import threading
    os.makedirs(os.path.dirname(STATUS), exist_ok=True)
    tmp = f"{STATUS}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        data = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "rows": rows}
        if UNIVERSAL:
            data["revision"] = str(time.time_ns())
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, STATUS)


def load():
    """저장된 점검 결과. 안내(GUIDE)는 저장값이 아니라 지금 코드의 것을 붙인다(예전 저장값에도 사진이 보이게)."""
    try:
        with open(STATUS, encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, ValueError):
        return {"at": None, "rows": []}
    p = _prefs_all()
    for r in data.get("rows", []):
        r["steps"] = [{"img": i, "text": x} for i, x in GUIDE.get(r.get("id"), [])]
        if r.get("id") in WHY and not r.get("why"):
            r["why"] = WHY[r["id"]]
        r["skip"] = skip_reason(r.get("id"), r.get("group"), p)
        r["title"] = TITLES.get(r.get("id"), r.get("title"))
        if r.get("id") in ACCOUNT_OF:
            r["account"] = ACCOUNT_OF[r["id"]]
    return data


def fix(cid):
    for row in CHECKS:
        if row[0] == cid:
            if not row[5]:
                return "AI가 고칠 수 없는 항목입니다(사람 안내를 따릅니다)"
            return row[5]()
    raise SystemExit(f"점검 항목 '{cid}'가 없습니다")

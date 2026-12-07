"""브라우저 로그인 창의 '허용' 버튼을 접근성으로 대신 누른다(axauto.swift·axcoach.swift).
배포 앱에는 미리 만들어 서명한 도우미(phone/phone-ax)가 들어 있어 개발자 도구가 없는 새 맥에서도 바로 쓴다.
없거나 소스가 바뀌었으면 처음 쓸 때 swiftc로 만든다(개발자 도구가 있을 때만).

AgentsToZ Computer Use의 방식을 옮겼다: 접근성 요소만 읽고, 이름이 정확히 같은 버튼이 하나만 보일 때
AXPress만 보낸다(마우스·키보드 없음). 접근성 허용이 없거나, 맥이 잠겼거나, 암호 칸에 입력 중(보안 입력)이거나,
암호·인증 창이 떠 있거나, 사람이 방금 마우스·키보드를 썼거나, 그 페이지에 글자·암호 칸이 있으면(로그인 화면)
누르지 않고 사람 차례로 돌려준다. 계정·암호·인증 코드는 넣지 않는다.

권한: 접근성은 이 도우미를 띄운 앱(테스트폰 앱, 터미널이면 그 터미널)에 준 것을 쓴다(연결 준비 '손쉬운 사용' 줄).
"""
import json, os, shutil, subprocess, tempfile, threading

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "axauto.swift")
SRCS = (SRC, os.path.join(HERE, "axcoach.swift"))      # 안내 카드·화살표(phone-ax coach)도 같은 도우미에 넣는다
BIN = os.path.expanduser("~/.cache/phone-test/bin/phone-ax")
PREBUILT = os.path.join(HERE, "phone-ax")              # app/build.sh가 미리 만들어 서명해 넣는다(옆의 .sum = 소스 해시)

# 서비스별 로그인 사이트(주소에 들어 있어야 하는 경로)와 대신 눌러도 되는 버튼(이름이 정확히 같을 때만,
# 글자·암호 칸이 없는 페이지에서만). 사람이 보고 있는 앞 창의 그 페이지만 본다(다른 탭의 claude.ai 대화 등은 보지 않음).
SITES = {
    "claude": (("claude.ai", "claude.com", "anthropic.com"), ("Authorize", "Allow", "허용", "승인"), ("/oauth",)),
    "codex": (("auth.openai.com", "chatgpt.com"), ("Continue", "Allow", "Authorize", "계속", "허용"), ()),
    "figma": (("figma.com",), ("Allow access", "Allow", "액세스 허용", "허용"), ("/oauth",)),
    # Claude 앱 다운로드 페이지(claude.ai/download → claude.com/download): 맥용 받기 링크 하나만 누른다
    "claude-app": (("claude.ai", "claude.com"), ("Download for macOS", "macOS용 다운로드"), ("/download",)),
}
PLAIN = {"claude-app"}     # 글자 칸·메뉴가 있는 일반 페이지: 그 이름의 버튼이 하나뿐일 때만 누른다
NAMES = {"claude": "Claude", "codex": "ChatGPT", "figma": "Figma", "claude-app": "Claude"}
MAX_PRESSES = 4            # Figma는 Claude용·Codex용으로 허용 창이 두 번 뜬다
XCODE = "com.apple.dt.Xcode"
CLT_APP = "com.apple.dt.CommandLineTools.installondemand"
_BUILD = threading.Lock()


def enabled():
    """PHONE_AX=0이면 도우미를 부르지 않는다(시험·접근성을 쓰면 안 되는 곳)."""
    return os.environ.get("PHONE_AX", "1") != "0"


def src_sum():
    import hashlib
    h = hashlib.sha256()
    for x in SRCS:
        with open(x, "rb") as f:
            h.update(f.read())
    return h.hexdigest()


def _prebuilt():
    """배포 앱이 넣어 둔 도우미가 지금 소스로 만든 것이면 그 경로."""
    try:
        with open(PREBUILT + ".sum") as f:
            ok = f.read().strip() == src_sum()
    except OSError:
        return None
    return PREBUILT if ok and os.access(PREBUILT, os.X_OK) else None


def _has_swiftc():
    """개발자 도구가 없으면 /usr/bin/swiftc는 '설치하시겠습니까' 창을 띄우는 껍데기라 부르지 않는다."""
    try:
        return subprocess.run(["xcode-select", "-p"], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _binary():
    pre = _prebuilt()
    if pre:
        return pre
    with _BUILD:
        if not os.path.exists(BIN) or os.path.getmtime(BIN) < max(os.path.getmtime(x) for x in SRCS):
            if not _has_swiftc():
                raise OSError("개발자 도구가 아직 없어 도우미를 만들 수 없습니다")
            os.makedirs(os.path.dirname(BIN), exist_ok=True)
            tmp = f"{BIN}.{os.getpid()}.{threading.get_ident()}.tmp"
            with tempfile.TemporaryDirectory() as d:        # 파일이 여럿이면 맨 위 코드가 있는 쪽은 main.swift여야 한다
                shutil.copy(SRC, os.path.join(d, "main.swift"))
                for x in SRCS[1:]:
                    shutil.copy(x, os.path.join(d, os.path.basename(x)))
                subprocess.run(["swiftc", "-O", *sorted(os.path.join(d, f) for f in os.listdir(d)), "-o", tmp],
                               check=True, capture_output=True, timeout=300)
            os.replace(tmp, BIN)
    return BIN


def prepare():
    """처음 쓸 때 swiftc로 만드는 데 10~30초 걸린다. 로그인 차례 전에 미리 만들어 둔다(실패해도 그냥 둔다)."""
    try:
        _binary()
    except (OSError, subprocess.SubprocessError):
        pass


def run(*args, timeout=20):
    """도우미 한 번 → JSON. 만들기·실행이 안 되면 {'state': 'error', 'reason': …}."""
    if not enabled():
        return {"state": "off"}
    try:
        b = _binary()
    except (OSError, subprocess.SubprocessError):
        return {"state": "error", "reason": "build"}
    try:
        p = subprocess.run([b, *args], capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return {"state": "error", "reason": "timeout"}
    except OSError:
        return {"state": "error", "reason": "run"}
    try:
        return json.loads((p.stdout or "").strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"state": "error", "reason": "output"}


def trusted():
    return bool(run("trusted").get("trusted"))


def popups():
    """화면에 떠 있는 맥 확인 창(암호·키체인·권한 묻기 등) [{'bundle','rect','texts','buttons'}]. 읽기만 한다(osguide)."""
    r = run("popup", timeout=8)
    return r.get("popups") or [] if isinstance(r, dict) else []


class Session:
    """로그인 한 번 동안: 보이는 허용 페이지 하나에 한 번만 누르고(그 페이지가 사라지면 다음 페이지는 또 누를 수 있다),
    모두 MAX_PRESSES번까지. 누른 뒤에도 같은 버튼이 그대로면 사람에게 넘긴다.
    도우미가 켠 브라우저 접근성 스위치는 누른 직후와 close()에서 되돌린다."""

    def __init__(self, service, runner=None):
        self.service = service
        self.run = runner or run
        self.pressed = set()        # 눌렀고 아직 화면에 남아 있는 (사이트, 경로, 버튼)
        self.count = 0
        self.turned = {}            # 브라우저 번들 → {"--manual", "--eui"}
        self.text = None
        self.target = None          # 사람이 볼 곳(안내 화살표): 못 누른 버튼 · 이메일 칸 [x, y, w, h]
        self.bundle = None          # 기본 브라우저(안내 카드가 그 창 옆에 붙는다)

    def _seen(self, r):
        b = r.get("bundle")
        if b and (r.get("setManual") or r.get("setEUI")):
            t = self.turned.setdefault(b, set())
            if r.get("setManual"):
                t.add("--manual")
            if r.get("setEUI"):
                t.add("--eui")

    def tick(self):
        """한 번 보고, 누를 수 있으면 누른다. (상태, 사람에게 보일 한 문장)."""
        hosts, labels, paths = SITES[self.service]
        base = ["consent", "--hosts", ",".join(hosts), "--labels", "|".join(labels)]
        if paths:
            base += ["--paths", ",".join(paths)]
        if self.service in PLAIN:
            base.append("--plain")
        r = self.run(*base)
        self._seen(r)
        self.bundle = r.get("bundle") or self.bundle
        st = r.get("state")
        key = (r.get("host"), r.get("path"), r.get("label"))
        if st != "ready" and st not in ("guard", "error"):
            self.pressed.clear()                 # 누른 페이지가 사라졌다: 다음에 뜨는 허용 페이지는 또 누를 수 있다
        if st == "ready" and key not in self.pressed and self.count < MAX_PRESSES:
            r = {**r, **self.run(*base, "--press")}   # 누르기 직전에 도우미가 다시 읽고 지킴이를 본다(버튼 위치는 남긴다)
            self._seen(r)
            st = r.get("state")
            if st in ("pressed", "unknown"):     # unknown(시간 초과)도 눌렸을 수 있다 → 같은 페이지는 다시 누르지 않는다
                self.pressed.add((r.get("host"), r.get("path"), r.get("label")))
                self.count += 1
                self.close()                     # 켠 접근성 스위치는 바로 되돌린다(브라우저가 느려지지 않게)
        elif st == "ready":
            st = "stuck"
        if not (st == "guard" and r.get("reason") == "human-active"):
            # 사람이 직접 할 곳에만 화살표: 못 누른 버튼, 로그인 화면의 이메일 칸
            self.target = r.get("frame") if st in ("stuck", "guard") else r.get("fieldFrame") if st == "login" else None
        self.text = self.say(st, r) or self.text
        return st, self.text

    def say(self, st, r):
        who, label = NAMES[self.service], r.get("label") or SITES[self.service][1][0]
        why = r.get("reason")
        if self.service == "claude-app":
            if st in ("pressed", "unknown"):
                return "AI가 'Download for macOS'를 눌렀습니다. 다 받아지면 AI가 확인하고 설치합니다"
            if st in ("waiting", "none"):
                return "브라우저에 Claude 다운로드 페이지가 뜨기를 기다리는 중입니다"
            if st in ("stuck", "guard", "error"):
                return "브라우저에서 주황 테두리의 'Download for macOS'를 눌러 주세요. 받은 뒤 설치는 AI가 합니다"
            return None
        if st in ("pressed", "unknown"):
            return f"AI가 브라우저에서 '{label}'을(를) 눌렀습니다. 로그인을 확인하는 중입니다"
        if st == "stuck":
            return f"AI가 '{label}'을(를) 눌렀는데 화면이 그대로입니다. 브라우저에서 주황 테두리의 '{label}'을(를) 직접 눌러 주세요"
        if st == "login":
            return (f"브라우저에서 {who} 계정으로 로그인해 주세요" + (" · 주황 테두리 칸에 이메일부터 넣으세요" if r.get("fieldFrame") else "")
                    + ". 비밀번호·인증 코드도 직접 넣고, 로그인하면 '허용'은 AI가 누릅니다")
        if st == "choice":
            return f"브라우저에서 고를 것이 있습니다(계정·조직·워크스페이스 등). 직접 골라서 '{label}'을(를) 눌러 주세요"
        if st == "waiting":
            return f"브라우저에 {who} 로그인 창이 뜨기를 기다리는 중입니다"
        if st == "none":                       # 앞 창이 다른 페이지이거나 브라우저가 안 열림
            return (f"브라우저에서 {who} 로그인 창을 앞에 띄워 주세요(다른 탭을 보고 있으면 그 탭으로). "
                    f"로그인하고 '{label}'이 보이면 AI가 누릅니다")
        if st == "guard":
            return {
                "not-trusted": f"AI가 '허용'을 대신 누르려면 '손쉬운 사용' 허용이 필요합니다. 브라우저에서 직접 '{label}'을(를) 눌러 주세요",
                "locked": "맥 화면이 잠겨 있습니다. 맥 잠금을 풀어 주세요",
                "secure-input": "암호를 넣는 중에는 누르지 않고 기다립니다",
                "protected-overlay": "암호·인증 창이 떠 있어 기다립니다. 그 창을 먼저 마쳐 주세요",
                "human-active": None,           # 사람이 마우스·키보드를 쓰는 중: 문장은 그대로 두고 다음에 다시 본다
                "ambiguous": f"같은 이름의 버튼이 여러 개라 누르지 않았습니다. 브라우저에서 알맞은 '{label}'을(를) 직접 눌러 주세요",
            }.get(why, f"AI가 누르지 못했습니다. 브라우저에서 직접 '{label}'을(를) 눌러 주세요")
        if st == "error":
            return f"AI가 브라우저를 읽지 못했습니다. 브라우저에서 직접 '{label}'을(를) 눌러 주세요"
        return None             # off: 도우미를 쓰지 않음(문장은 그대로)

    def close(self):
        for b, flags in self.turned.items():
            self.run("restore", "--bundle", b, *sorted(flags))
        self.turned = {}


class XcodeAccount:
    """Xcode 설정 › Apple Accounts › 'Add Apple Account…'까지 AI가 누르고, 뜬 Apple 로그인 창의 아이디·암호는 사람이 넣는다.

    Xcode 26 설정(왼쪽 목록 'Apple Accounts', 2026-11-20 Xcode 26.6 실기)을 따른다. 예전 Xcode(위쪽 탭 'Accounts')는
    탭까지 누르고 '+'부터는 사람에게 안내한다. 단계마다 이번 차례에 두 번까지만 누른다(사람이 취소해도 계속 누르지 않음).
    설정은 메뉴의 ⌘, 항목을 접근성으로 눌러 연다(키 입력을 보내지 않으니 다른 앱에 글자가 들어가지 않는다)."""
    ROWS = "Apple Accounts|Accounts"
    ADD = "Add Apple Account…|Add Apple Account...|Add Apple Account"
    LIMIT = 2
    MANUAL = ("Xcode 맨 위 메뉴 'Xcode' › 'Settings…'를 누르고, 왼쪽(또는 위쪽) 'Apple Accounts'(Accounts) › "
              "'Add Apple Account…'(또는 '+' › Apple Account › Continue)를 누르세요")

    def __init__(self, runner=None):
        self.run = runner or run
        self.count = {}
        self.text = None
        self.target = None
        self.has_account = False     # Apple Accounts에 계정 목록이 보인다('Add Apple Account…'가 사라짐)

    def _press(self, key, *args):
        if self.count.get(key, 0) >= self.LIMIT:
            return None
        r = self.run("ui", "--bundle", XCODE, *args, "--press")
        if r.get("state") in ("pressed", "unknown"):
            self.count[key] = self.count.get(key, 0) + 1
        return r

    def _manual(self, why=""):
        self.text = (why + " " if why else "") + self.MANUAL
        return "manual", self.text

    def tick(self):
        """한 번 보고 다음 단계를 누른다 → (상태, 사람에게 보일 문장). login이면 사람이 아이디·암호를 넣을 차례."""
        r = self.run("ui", "--bundle", XCODE, "--row", self.ROWS)
        st, why = r.get("state"), r.get("reason")
        if st == "off":
            return st, None
        if st == "guard" and why == "human-active":
            return st, self.text
        self.target = None
        if st == "guard" and why == "not-trusted":
            return self._manual("AI가 Xcode를 누르려면 '손쉬운 사용' 허용이 필요합니다.")
        if st == "none":
            self.text = "Xcode가 열리기를 기다리는 중입니다(처음 열 때는 1분쯤 걸릴 수 있습니다)"
            return "waiting", self.text
        if st == "login":
            self.target = r.get("fieldFrame")
            self.text = ("Apple 로그인 창이 떴습니다. 주황 테두리 칸에 Apple ID(이메일)를 넣고 'Next'를 누른 뒤, "
                         "비밀번호(인증 코드)를 넣으세요")
            return "login", self.text
        if st == "waiting":                       # 설정 창이 없다(또는 예전 Xcode): 설정을 연다
            if self.count.get("menu"):
                t = self.run("ui", "--bundle", XCODE, "--labels", "Accounts")
                if t.get("state") == "ready" and self._press("tab", "--labels", "Accounts"):
                    self.text = "Xcode 설정의 'Accounts' 탭을 열었습니다. 왼쪽 아래 '+' › Apple Account › 'Continue'를 누르세요"
                    return "manual", self.text
            p = self._press("menu", "--menu-key", ",")
            if p is None:
                return self._manual()
            self.text = "AI가 Xcode 설정을 여는 중입니다"
            return "pressed", self.text
        if st == "ready":                         # 설정은 열렸고 다른 항목을 보는 중
            if self._press("row", "--row", self.ROWS) is None:
                self.target = r.get("frame")
                return self._manual()
            self.text = "AI가 'Apple Accounts'를 여는 중입니다"
            return "pressed", self.text
        if st == "selected":
            b = self.run("ui", "--bundle", XCODE, "--labels", self.ADD)
            if b.get("state") == "ready":
                if self._press("add", "--labels", self.ADD) is None:
                    self.target = b.get("frame")
                    self.text = "주황 테두리의 'Add Apple Account…'를 누르고, 뜬 창에 Apple ID·비밀번호를 넣으세요"
                    return "manual", self.text
                self.text = "AI가 'Add Apple Account…'를 눌렀습니다. Apple 로그인 창이 곧 뜹니다"
                return "pressed", self.text
            if b.get("state") == "waiting" and self.count.get("add"):   # 로그인 창을 닫았거나 막 로그인했다
                self.has_account = True
                self.text = "Apple 로그인을 확인하는 중입니다. 로그인 창을 닫았으면 'Add Apple Account…'(또는 '+')를 다시 눌러 주세요"
                return "waiting", self.text
            if b.get("state") == "waiting":       # 계정 목록이 이미 있음: '+'로 더한다
                self.has_account = True
                self.text = "Apple Accounts 목록 아래 '+'를 눌러 Apple 계정을 더하세요(아이디·비밀번호는 직접 넣습니다)"
                return "manual", self.text
            self.target = b.get("frame")
            return self._manual()
        return self._manual()


def clt_dialog(installed, show=None, runner=None, sleep=None, clock=None, running=None, timeout=1500, appear=30):
    """'xcode-select --install'이 띄운 설치 창에서 '설치' → '동의' → (끝나면) '완료'를 누르고, 설치가 끝나길 기다린다.

    installed(): 설치됐나. show(문장, 표적): 사람에게 알릴 것(안내 카드). running(): 설치 창 앱이 떠 있나(접근성 없이 볼 때).
    돌려줌: 'installed' · 'off'(도우미를 쓰지 않음) · 'gone'(창이 안 뜨거나 닫힘) · 'timeout'."""
    import time as _t
    run_ = runner or run
    sleep = sleep or _t.sleep
    clock = clock or _t.time
    start, seen, pressed = clock(), False, {}
    steps = (("install", "Install|설치"), ("agree", "Agree|동의"), ("done", "Done|완료"))
    while clock() - start < timeout:
        if installed():
            return "installed"
        acted = False
        for key, labels in steps:
            r = run_("ui", "--bundle", CLT_APP, "--labels", labels)
            st, why = r.get("state"), r.get("reason")
            if st == "off":
                return "off"
            if st == "guard" and why == "not-trusted":
                alive = running() if running else True
                seen = seen or alive
                if not alive and (seen or clock() - start > appear):
                    return "installed" if installed() else "gone"
                if show:
                    show("맥에 뜬 설치 창에서 '설치'를 누르고, 약관이 나오면 '동의'를 누르세요. 다 되면 '완료'를 누르세요", None)
                acted = True
                break
            if st == "none":
                if seen or clock() - start > appear:
                    return "installed" if installed() else "gone"
                break
            seen = True
            if st == "ready":
                if pressed.get(key, 0) < 2:
                    p = run_("ui", "--bundle", CLT_APP, "--labels", labels, "--press")
                    if p.get("state") in ("pressed", "unknown"):
                        pressed[key] = pressed.get(key, 0) + 1
                        if show:
                            show({"install": "AI가 '설치'를 눌렀습니다", "agree": "AI가 약관 '동의'를 눌렀습니다. 받아서 설치하는 중입니다(5~20분)",
                                  "done": "설치가 끝났습니다"}[key], None)
                elif show:
                    show(f"AI가 누르지 못했습니다. 주황 테두리의 '{labels.split('|')[0]}'을(를) 눌러 주세요", r.get("frame"))
                acted = True
                break
            if st == "guard" and why != "human-active" and show:
                show(f"설치 창에서 '{labels.split('|')[0]}'을(를) 눌러 주세요", r.get("frame"))
        if not acted and seen and show:
            show("개발자 도구를 받아서 설치하는 중입니다(5~20분). 기다리기만 하면 됩니다", None)
        sleep(2)
    return "timeout"

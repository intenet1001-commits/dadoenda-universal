"""맥이 띄운 확인 창(암호·키체인·권한 묻기·인터넷에서 받은 앱 열기)을 알아보고, 무엇을 왜 하면 되는지 맥 화면 카드로 알린다.

처음 하는 사람은 설치 중에 갑자기 뜬 맥 창이 무엇인지, 왜 암호를 묻는지 몰라 멈춘다(임상 2026-11-20 요청).
도우미(phone-ax popup)는 그 창을 읽기만 한다. 아무것도 누르지 않고, 암호 칸 값은 읽지 않는다.
창의 글자는 안내 문장을 고르는 데만 쓰고 기록하지 않는다(기록에는 창 종류만 남긴다).
"""
import fcntl, os, threading, time

from . import axauto, coach

CARD_ID = "os-popup"
POLL = 1.2

SECURITY = ("com.apple.securityagent", "com.apple.authorizationhost")
NOTICE = ("com.apple.usernotificationcenter", "com.apple.coreservices.uiagent")
TOUCHID = "com.apple.localauthentication.uiagent"
PW_NOTE = "암호는 맥만 확인하고 AI·이 도구는 보지 않습니다."


def _has(t, *words):
    return any(w in t for w in words)


def kind(p, signing=False):
    """창 종류: keychain·admin·touchid·automation·files·accessibility·screen·gatekeeper·network·notify·other·None(안내 안 함).
    signing: 지금 아이폰 조종 앱을 서명하는 중(맥 암호 창의 글자를 못 읽어도 키체인 창으로 본다)."""
    b = (p.get("bundle") or "").lower()
    t = " ".join((p.get("texts") or []) + (p.get("buttons") or [])).lower()
    if b == "com.apple.dt.commandlinetools.installondemand":      # 개발자 도구 설치 창: 따로 안내한다(onboard._clt_assist)
        return None
    if b.startswith(SECURITY[0]) or b == SECURITY[1]:
        if _has(t, "keychain", "키체인", "codesign", "서명", "signing", "apple development", "항상 허용", "always allow"):
            return "keychain"
        if signing and not t.strip():
            return "keychain"
        return "admin"
    if b == TOUCHID:
        return "touchid"
    if b in NOTICE:
        if _has(t, "제어하려고", "제어하도록", "control", "자동화", "automation"):
            return "automation"
        if _has(t, "손쉬운 사용", "accessibility"):
            return "accessibility"
        if _has(t, "화면 기록", "screen recording", "화면 및 시스템 오디오", "screen & system audio", "screen and system audio"):
            return "screen"
        if _has(t, "인터넷에서 다운로드", "downloaded from the internet", "확인되지 않은", "unidentified", "열겠습니까", "open it"):
            return "gatekeeper"
        if _has(t, "로컬 네트워크", "local network"):
            return "network"
        if _has(t, "다운로드", "downloads", "데스크탑", "desktop", "문서", "documents", "폴더", "folder", "파일", "files",
                "이동식", "removable"):
            return "files"
        if _has(t, "알림", "notification"):
            return "notify"
        return "other"
    return None


def card(p, doing="", signing=False):
    """맥 화면 카드 내용(coach.show에 그대로) 또는 None. doing: 지금 AI가 하는 일(예: 'Xcode', '맥 기본 개발 도구')."""
    k = kind(p, signing)
    if not k:
        return None
    what = doing or "개발 도구"
    rect = p.get("rect")
    base = {"badge": "맥 · 시스템 창", "dark": False, "buttons": ["ok"],
            "target": {"kind": "element", "rect": rect} if rect else None}
    if k == "keychain":
        return {**base, "title": "맥 키체인 허용", "headline": "맥 로그인 암호를 넣고 '항상 허용'을 누르세요",
                "why": "아이폰 조종 앱(WebDriverAgent)에 서명하려고, 맥이 키체인에 있는 개발자 인증서를 써도 되는지 묻습니다. "
                       "'항상 허용'을 누르면 다음부터 묻지 않습니다. " + PW_NOTE,
                "steps": ["암호 칸에 이 맥에 로그인할 때 쓰는 암호를 넣으세요",
                          "'항상 허용'을 누르세요('허용'만 누르면 몇 번 더 뜹니다)",
                          "같은 창이 또 뜨면 같은 방법으로 한 번 더 하세요"]}
    if k == "admin":
        return {**base, "title": "맥 암호 창", "headline": "맥 로그인 암호를 넣고 '확인'을 누르세요",
                "why": f"{what}을(를) 이 맥에 설치하려면 관리자 암호가 필요해서 맥이 직접 묻습니다. " + PW_NOTE,
                "steps": ["'사용자 이름'은 그대로 두세요",
                          "'암호'에 이 맥에 로그인할 때 쓰는 암호를 넣으세요",
                          "'확인'(또는 '소프트웨어 설치'·'설정 변경')을 누르세요"]}
    if k == "touchid":
        return {**base, "title": "맥 Touch ID", "headline": "Touch ID에 손가락을 대거나 '암호 사용'을 눌러 맥 암호를 넣으세요",
                "why": f"{what} 설치에 맥의 확인이 필요해서 맥이 직접 묻습니다. " + PW_NOTE, "steps": []}
    if k == "automation":
        return {**base, "title": "맥 자동화 허용", "headline": "'허용'을 누르세요",
                "why": "AI가 Xcode·시스템 설정 같은 앱의 메뉴와 버튼을 대신 누르려면 맥이 한 번 허락을 받습니다. "
                       "이 맥 안에서만 쓰입니다.", "steps": []}
    if k == "accessibility":
        return {**base, "title": "맥 손쉬운 사용 허용", "headline": "'시스템 설정 열기'를 누르고, 목록에서 '테스트폰'(터미널에서 열었으면 그 터미널) 스위치를 켜세요",
                "why": "AI가 로그인 창의 '허용'·설치 창의 버튼을 대신 누르고 누를 곳을 화살표로 가리키려면 필요합니다. "
                       "맥 보안상 이 스위치는 사람만 켤 수 있습니다.", "steps": []}
    if k == "screen":
        return {**base, "title": "맥 화면 기록 허용", "headline": "'시스템 설정 열기'를 누르고 스위치를 켜세요(나중에 해도 됩니다)",
                "why": "AI가 맥 화면을 보고 누를 곳을 찾을 때 필요합니다. 화면은 이 맥 안에서만 봅니다.", "steps": []}
    if k == "gatekeeper":
        return {**base, "title": "인터넷에서 받은 앱 열기", "headline": "'열기'를 누르세요",
                "why": "인터넷에서 받은 앱을 처음 열 때 맥이 한 번 확인합니다. 회사에서 받은 테스트폰·Claude 앱·Xcode면 열어도 됩니다.",
                "steps": []}
    if k == "network":
        return {**base, "title": "로컬 네트워크 허용", "headline": "'허용'을 누르세요",
                "why": "맥과 아이폰의 조종 앱이 서로 통신하려면 필요합니다.", "steps": []}
    if k == "files":
        return {**base, "title": "폴더 접근 허용", "headline": "'허용'을 누르세요",
                "why": "브라우저로 받은 설치 파일(Xcode·Claude 앱 등)을 AI가 열어 설치하려면 그 폴더를 읽어야 합니다.", "steps": []}
    if k == "notify":
        return {**base, "title": "알림 허용", "headline": "'허용'을 누르세요(안 해도 설치에는 지장 없습니다)",
                "why": "설치가 끝나거나 직접 하실 차례가 오면 알려 드리려는 것입니다.", "steps": []}
    return {**base, "title": "맥이 확인을 묻는 창", "headline": "창의 내용을 읽고 '허용'(또는 '확인')을 누르세요",
            "why": "설치를 이어 가려면 맥의 허락이 필요할 때 뜹니다. 이 도구 설치와 상관없어 보이면 '허용 안 함'을 눌러도 됩니다.",
            "steps": []}


def _lock_path():
    from . import onboard
    return os.path.join(onboard.CACHE, "os-popup.lock")


class _Watch:
    """설치가 도는 동안 맥 확인 창을 지켜보다가, 뜨면 카드를 띄우고 닫히면 내린다(프로세스마다 하나).
    페이지 서버와 AI 터미널의 phone 명령이 함께 돌아도 카드가 두 장 뜨지 않게, 잠금 파일을 잡은 프로세스만 띄운다."""

    def __init__(self):
        self.lock = threading.Lock()
        self.users = 0
        self.doing = []
        self.thread = None
        self.shown = None
        self.fd = None

    def _owner(self):
        if self.fd is not None:
            return True
        try:
            os.makedirs(os.path.dirname(_lock_path()), exist_ok=True)
            fd = os.open(_lock_path(), os.O_RDWR | os.O_CREAT, 0o600)
        except OSError:
            return True                       # 잠금 파일을 못 만들면 그냥 띄운다
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            return False
        self.fd = fd
        return True

    def _release(self):
        if self.fd is not None:
            try:
                fcntl.flock(self.fd, fcntl.LOCK_UN)
                os.close(self.fd)
            except OSError:
                pass
            self.fd = None

    def _doing(self):
        for fn, _ in list(self.doing):
            try:
                d = fn() if callable(fn) else fn
            except Exception:  # noqa: BLE001
                d = ""
            if d:
                return d
        return ""

    def _signing(self):
        return any(sign for _, sign in list(self.doing))

    def _loop(self):
        from . import runlog
        while True:
            with self.lock:
                if self.users <= 0:
                    self.thread = None
                    break
            if not self._owner():                 # 다른 프로세스가 안내하는 중
                time.sleep(POLL * 2)
                continue
            try:
                ps = axauto.popups()
            except Exception:  # noqa: BLE001
                ps = []
            c, k = None, None
            for p in ps:
                c = card(p, self._doing(), self._signing())
                if c:
                    k = kind(p, self._signing())
                    break
            if c:
                if self.shown != k:
                    runlog.note(f"맥 확인 창: {k}")      # 종류만 남긴다(창의 글자는 남기지 않음)
                coach.show(CARD_ID, **c)
                self.shown = k
            elif self.shown:
                coach.hide(CARD_ID)
                self.shown = None
            time.sleep(POLL)
        if self.shown:
            coach.hide(CARD_ID)
            self.shown = None
        self._release()

    def enter(self, item):
        with self.lock:
            self.users += 1
            self.doing.append(item)
            if not self.thread and axauto.enabled() and coach.enabled():
                self.thread = threading.Thread(target=self._loop, daemon=True, name="os-popup-guide")
                self.thread.start()

    def leave(self, item):
        with self.lock:
            self.users = max(0, self.users - 1)
            if item in self.doing:
                self.doing.remove(item)


_W = _Watch()


class watching:
    """`with osguide.watching('Xcode'):` 동안 맥 확인 창을 안내한다(겹쳐 써도 지켜보기는 하나).
    doing: 지금 하는 일(글자 또는 글자를 돌려주는 함수). signing=True: 아이폰 조종 앱 서명 중(키체인 창이 뜬다)."""

    def __init__(self, doing=None, signing=False):
        self.item = (doing, bool(signing))

    def __enter__(self):
        _W.enter(self.item)
        return self

    def __exit__(self, *a):
        _W.leave(self.item)

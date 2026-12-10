"""아이폰(USB 연결) 쪽: 기기 확인, 나무·엔투 앱 확인, 테스트 서버 설정, 실행, 화면 캡처·읽기·탭.

파이썬 표준 라이브러리만 쓴다. 바깥 도구 세 가지를 부른다.
  - xcrun devicectl (Xcode)              기기·앱 목록, 앱 실행/종료, URL을 넘겨 실행
  - pymobiledevice3 (~/.cache/phone-test/venv)  화면 캡처(WDA 없을 때), WDA 포트 연결(usbmux forward)
  - WebDriverAgent(WDA, 폰에서 실행 중일 때)  화면 요소 읽기·탭·글자 입력. 없으면 탭은 사람이 한다.

함수 (phone CLI에서 부를 것)
  devices() -> list[dict]                    연결된 아이폰: id(devicectl), name, model, os, state
  pick(device=None) -> dict                  PHONE_IOS_DEVICE 환경변수 > 인자 > 유선 연결된 첫 아이폰
  details(device=None) -> dict               os, developer_mode, paired, transport, ddi, locked
  apps(device=None) -> list[dict]            나무·엔투·모바일설정·testset·TestFlight·WDA 설치 여부와 버전
  open_settings(device=None) -> bool        모바일설정 앱(TestFlight)을 띄운다. 없으면 TestFlight
  latest(app="나무", bundle="test") -> dict  download.nhqv.com 설치 목록(plist)의 버전·ipa 수정일(받지 않음)
  status(device=None) -> str                 위를 묶은 사람용 요약
  server_url(app, server="테스트", download=True) -> str   설정 URL(txsmart://setting/settingapp?...)
  set_server(app, server="테스트", download=True, device=None) -> str
                                             설정 URL로 앱을 띄우고 '앱을 설정하였습니다' 창을 닫은 뒤 다시 실행
  launch(app, device=None, url=None, fresh=True)   앱 실행(url을 주면 그 URL을 넘겨 실행)
  terminate(app, device=None) -> bool        앱 종료
  screenshot(path, device=None) -> str       PNG 저장(WDA가 있으면 WDA, 없으면 pymobiledevice3)
  wda() -> str|None                          WDA 주소(http://127.0.0.1:18100) 또는 None
  elements(visible_only=True) -> list[dict]  화면 요소(type, label, x, y, w, h, cx, cy — 포인트 단위)
  tap(x, y) / tap_label(pattern) -> dict     포인트 좌표 탭 / 라벨(정규식)로 찾아 탭
  type_text(text)                            포커스된 칸에 입력(일반 키보드 칸만. 보안 키패드는 안 됨)
  install_steps(app="나무", source="testflight") -> str   설치는 사람이 폰에서 누른다: 그 순서

UDID·팀 ID·Apple ID 이메일·WDA 번들 ID는 파일에 쓰지 않고 실행할 때 읽는다.
"""
import base64, json, os, re, socket, subprocess, tempfile, time, urllib.error, urllib.request

HOME = os.path.expanduser("~")
PMD = os.environ.get("PHONE_PMD") or os.path.join(HOME, ".cache/phone-test/venv/bin/pymobiledevice3")
WDA_PORT = int(os.environ.get("PHONE_WDA_PORT", "18100"))
FWD_PID = os.path.join(HOME, ".cache/phone-test/wda-forward.pid")

# 앱 이름 → 번들 ID와 설정 URL 스킴(download.nhqv.com testios.html에서 확인, 2026-11-16)
APPS = {
    "나무": {"bundle": "com.wooriwm.txsmart", "scheme": "txsmart", "page": "nm"},
    "엔투": {"bundle": "com.wooriwm.mugsmart", "scheme": "mugsmart", "page": "qv"},   # 폰에는 'NH투자증권'으로 보인다
    "WMP": {"bundle": "com.nhwm.wmpartner", "scheme": "urlscheme2", "page": "wmp"},
}
ALIAS = {"namuh": "나무", "nm": "나무", "txsmart": "나무", "n2": "엔투", "qv": "엔투", "mugsmart": "엔투",
         "nh투자증권": "엔투", "wmp": "WMP"}
TESTSET = "com.nhis.testapp.enterprise"      # download.nhqv.com testset.plist (사내 배포, 이 폰에는 없음)

# 아이폰 모바일설정 앱: 예전에는 Safari로 testios.html 웹페이지를 열었고, 이제는 TestFlight에서 받는 앱이다(2026-11-25 사용자 확인).
# 번들 ID com.nhis.testapp.mobilesetting, 폰 이름 'MobileSetting' 2.0(2026-11-25 iPhone 14 Pro Max·iOS 27.0.1에서 읽음).
# 바뀔 때를 대비해 안드로이드 ID와 이름으로도 찾는다.
SETTINGS_APP = "모바일설정"
SETTINGS_BUNDLES = ("com.nhis.testapp.mobilesetting", "com.nhwm.mobilesettings")
SETTINGS_NAMES = ("모바일설정", "모바일환경설정", "mobilesettings", "mobilesetting")
SETTINGS_ALIAS = {"설정", "모바일설정", "모바일환경설정", "settings", "mobilesettings", "testios"}


def is_settings(app):
    return str(app or "").lower().replace(" ", "") in SETTINGS_ALIAS


def settings_app(raw):
    """설치된 앱 목록(devicectl)에서 모바일설정 앱을 찾는다. 없으면 None."""
    by = {a["bundleIdentifier"]: a for a in raw}
    for b in SETTINGS_BUNDLES:
        if b in by:
            return by[b]
    for a in raw:
        bid = a["bundleIdentifier"].lower()
        name = (a.get("name") or "").lower().replace(" ", "")
        if bid.startswith("com.apple."):
            continue
        if "mobilesetting" in bid or name in SETTINGS_NAMES:
            return a
    return None

# testios.html의 짧은 링크가 가리키는 설정 URL을 풀어 정리한 값(2026-11-16 curl로 확인).
# (서버 주소, 포트) — 앱마다 포트가 다른 곳이 있다(mtsd147: 나무만 포트 없음).
SERVERS = {
    "운영":    {"나무": ("pda.wooriwm.com", ""), "엔투": ("pda.wooriwm.com", ""), "WMP": ("pda.wooriwm.com", "")},
    "테스트":  {"나무": ("211.60.232.184", ""), "엔투": ("211.60.232.184", ""), "WMP": ("211.60.232.184", "")},
    "시세TEST": {"나무": ("121.65.247.31", "8501"), "엔투": ("121.65.247.31", "8501"), "WMP": ("121.65.247.31", "8501")},
    "mtsd147": {"나무": ("211.60.232.165", ""), "엔투": ("211.60.232.165", "8600"), "WMP": ("211.60.232.165", "8600")},
    "mts211":  {"나무": ("121.131.217.211", ""), "엔투": ("121.131.217.211", "")},          # WMP 미지원
    "mtsd214": {"나무": ("211.60.232.214", ""), "엔투": ("211.60.232.214", ""), "WMP": ("211.60.232.214", "")},
}
# 모바일설정 앱(TestFlight, com.nhis.testapp.mobilesetting 2.0) 서버 목록에서 읽은 이름·주소(2026-11-25 WDA로 읽음).
# 위 SERVERS(예전 웹페이지에서 포트까지 확인한 값)에 없는 것만 더한다. 앱 화면에 포트가 없어 포트는 비운다(미확인).
# 앱의 탭(운영/테스트·mts·mtsd·mtsi)은 한 목록 안의 바로가기다. 앱에는 'msti166'으로 잘못 적혀 있다(mtsi166).
APP_SERVERS = [
    ("아마존클라우드", "13.124.234.97"), ("mts100", "121.131.217.151"), ("mts101", "121.131.217.152"),
    ("mts102", "121.131.217.153"), ("mts103", "121.131.217.154"), ("mts104", "121.131.217.155"),
    ("mts105", "121.131.217.156"), ("mts106", "121.131.217.157"), ("mts107", "121.131.217.158"),
    ("mts108", "121.131.217.159"), ("mts109", "121.131.217.160"), ("mts122", "121.131.217.162"),
    ("mts123", "121.131.217.163"), ("mts124", "121.131.217.164"), ("mts125", "121.131.217.165"),
    ("mts126", "121.131.217.166"), ("mts127", "121.131.217.167"), ("mts128", "121.131.217.168"),
    ("mts129", "121.131.217.173"), ("mts130", "121.131.217.174"), ("mts131", "121.131.217.175"),
    ("mts132", "121.131.217.176"), ("mts133", "121.131.217.177"), ("mts211", "121.131.217.211"),
    ("mts212", "121.131.217.212"), ("mts213", "121.131.217.213"), ("mts214", "121.131.217.214"),
    ("mts215", "121.131.217.215"), ("mtsd131", "211.60.232.151"), ("mtsd132", "211.60.232.152"),
    ("mtsd133", "211.60.232.153"), ("mtsd134", "211.60.232.154"), ("mtsd135", "211.60.232.155"),
    ("mtsd136", "211.60.232.156"), ("mtsd137", "211.60.232.157"), ("mtsd138", "211.60.232.158"),
    ("mtsd139", "211.60.232.159"), ("mtsd140", "211.60.232.160"), ("mtsd144", "211.60.232.162"),
    ("mtsd145", "211.60.232.163"), ("mtsd146", "211.60.232.164"), ("mtsd147", "211.60.232.165"),
    ("mtsd173", "211.60.232.166"), ("mtsd174", "211.60.232.167"), ("mtsd175", "211.60.232.168"),
    ("mtsd176", "211.60.232.169"), ("mtsd177", "211.60.232.173"), ("mtsd178", "211.60.232.174"),
    ("mtsd179", "211.60.232.175"), ("mtsd180", "211.60.232.176"), ("mtsd181", "211.60.232.177"),
    ("mtsd214", "211.60.232.214"), ("mtsd215", "211.60.232.215"), ("mtsd216", "211.60.232.216"),
    ("mtsd217", "211.60.232.217"), ("mtsd218", "211.60.232.218"), ("mtsi166", "121.65.247.151"),
    ("mtsi167", "121.65.247.152"), ("mtsi168", "121.65.247.153"), ("mtsi169", "121.65.247.154"),
    ("mtsi170", "121.65.247.155"), ("mtsi171", "121.65.247.156"), ("mtsi172", "121.65.247.157"),
    ("mtsi173", "121.65.247.158"), ("mtsi174", "121.65.247.159"), ("mtsi175", "121.65.247.160"),
    ("mtsi177", "121.65.247.162"), ("mtsi178", "121.65.247.163"), ("mtsi179", "121.65.247.164"),
    ("mtsi180", "121.65.247.165"), ("mtsi181", "121.65.247.166"), ("mtsi182", "121.65.247.167"),
    ("mtsi183", "121.65.247.168"), ("mtsi200", "121.65.247.173"), ("mtsi201", "121.65.247.174"),
    ("mtsi202", "121.65.247.175"), ("mtsi203", "121.65.247.176"), ("mtsi204", "121.65.247.177"),
    ("mtsi208", "121.65.247.186"), ("mtsi209", "121.65.247.187"), ("mtsi210", "121.65.247.188"),
    ("mtsi214", "121.65.247.189"), ("mtsi215", "121.65.247.190"),
]
for _n, _ip in APP_SERVERS:
    SERVERS.setdefault(_n, {a: (_ip, "") for a in ("나무", "엔투", "WMP")})

SERVER_ALIAS = {"prod": "운영", "운영서버": "운영", "test": "테스트", "테스트서버": "테스트", "tmts184": "테스트",
                "시세": "시세TEST", "시세test": "시세TEST", "devwap": "시세TEST", "147": "mtsd147", "211": "mts211",
                "214": "mtsd214", "mtsd211": "mts211", "mts214": "mtsd214", "mts147": "mtsd147",
                "msti166": "mtsi166", "aws": "아마존클라우드", "아마존": "아마존클라우드", "아마존클라우드운영테스트": "아마존클라우드"}

# download.nhqv.com/download/mugsmart/iPhone/ 의 설치 목록(plist). 2026-11-16 기준 ipa는 2022~2024년 파일이라
# 지금 테스트 빌드는 TestFlight로 받는다(사용자 확인). 이 목록은 예전 빌드 확인용이다.
MANIFEST = "https://download.nhqv.com/download/mugsmart/iPhone/{}.plist"
BUNDLES = {
    "나무": {"test": "txSmart", "release": "txSmart_release", "project": "txSmart_project",
           "project_md5": "txSmart_project_md5", "project_release": "Namuh_Project_Release"},
    "엔투": {"test": "mugSmart", "release": "mugSmart_release", "project": "mugSmart_project",
           "project_md5": "mugSmart_project_md5", "project_release": "QV_Project_Release"},
    "WMP": {"test": "wmpartner", "release": "wmpartner_release", "nxt": "wmpartner_nxt"},
    "testset": {"test": "testset"},
}


def app_name(app):
    a = ALIAS.get(str(app).lower().replace(" ", ""), app)
    if a not in APPS:
        raise SystemExit(f"앱 '{app}'를 모릅니다. 고를 수 있는 값: {', '.join(APPS)}")
    return a


def server_name(server):
    s = SERVER_ALIAS.get(str(server).lower(), server)
    if s not in SERVERS:
        raise SystemExit(f"서버 '{server}'를 모릅니다. 고를 수 있는 값: {', '.join(SERVERS)}")
    return s


# ---------------- devicectl ----------------

def _devicectl(*args, timeout=60):
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
        path = f.name
    try:
        p = subprocess.run(["xcrun", "devicectl", *args, "--json-output", path, "--quiet"],
                           capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            data = {}
        if p.returncode != 0:
            err = (data.get("error") or {}).get("userInfo", {}).get("NSLocalizedDescription", {})
            msg = err.get("string") if isinstance(err, dict) else None
            _PICKED.clear()                  # 기기가 빠졌을 수 있다 → 다음 pick은 새로 찾는다
            raise RuntimeError(f"devicectl {' '.join(args[:3])} 실패: {_mask(msg or p.stderr.strip()[-300:])}")
        return data.get("result", {})
    finally:
        os.unlink(path)


_NAMES = set()          # 이번 실행에서 본 기기 이름(오류 문구에서 가린다)
_PICKED = {}            # pick() 결과: 원하는 값 → (시각, 기기). 한 명령 안에서 devicectl을 되풀이하지 않는다
PICK_TTL = 15           # 초. 페이지 서버처럼 오래 도는 프로세스도 꽂고 뽑은 것을 곧 알아챈다


def _mask(text):
    for n in _NAMES:
        if n and n in text:
            text = text.replace(n, "아이폰")
    return text


def label(d):
    """출력에 쓰는 기기 이름 대신 쓰는 말: 모델 · iOS 버전(사용자가 붙인 이름은 쓰지 않는다)."""
    return f"{d.get('model') or '아이폰'} · iOS {d.get('os') or '?'}"


def devices():
    out = []
    for d in _devicectl("list", "devices").get("devices", []):
        hp, dp, cp = d.get("hardwareProperties", {}), d.get("deviceProperties", {}), d.get("connectionProperties", {})
        if hp.get("platform") != "iOS":
            continue
        if os.environ.get("PHONE_UNIVERSAL_SETUP") == "1" and hp.get("deviceType") != "iPhone":
            continue
        out.append({"id": d.get("identifier"), "name": dp.get("name"), "model": hp.get("marketingName"),
                    "os": dp.get("osVersionNumber"), "transport": cp.get("transportType"),
                    "tunnel": cp.get("tunnelState"), "paired": cp.get("pairingState") == "paired",
                    "udid": hp.get("udid")})
        _NAMES.add(dp.get("name") or "")
    return out


def find_device(want, ds=None):
    """번호(USB 아이폰 중 몇 번째, 1부터)·모델·이름·ID로 기기를 찾는다. 없으면 None."""
    ds = devices() if ds is None else ds
    wired = [d for d in ds if d["transport"] == "wired"]
    w = str(want).strip()
    if w.isdigit() and len(w) <= 2 and 1 <= int(w) <= len(wired):
        return wired[int(w) - 1]
    for d in ds:
        if w in (d["id"], d["name"], d["udid"]):
            return d
    key = lambda v: str(v or "").replace(" ", "").lower()
    same = [d for d in wired if key(d["model"]) == key(w)]
    return same[0] if len(same) == 1 else None


_TARGET = {"id": None}   # target()으로 잠깐 정한 폰(페이지가 카드에 보인 폰에 WDA를 설치할 때)


@__import__("contextlib").contextmanager
def target(device_id):
    """이 블록 안에서 pick()이 이 폰을 고르게 한다(WDA 설치·다시 설치는 한 번에 하나라 겹치지 않는다)."""
    before = _TARGET["id"]
    _TARGET["id"] = device_id
    _forget_session()
    try:
        yield
    finally:
        _TARGET["id"] = before
        _forget_session()


def pick(device=None):
    """테스트 아이폰: 인자 > target() > PHONE_IOS_DEVICE > `phone use iphone`으로 정한 기기 > 유선 연결이 한 대뿐일 때 그 기기."""
    from . import config
    explicit = device or _TARGET["id"] or os.environ.get("PHONE_IOS_DEVICE")
    want = explicit or config.load().get("iphone")
    if os.environ.get("PHONE_UNIVERSAL_SETUP") == "1":
        # A setup step can run after the user unplugs or replaces a phone.
        return _pick(want, strict=True, require_choice=True, exact_id=not explicit)
    key = f"{want or ''}|{bool(explicit)}"
    hit = _PICKED.get(key)
    if hit and time.monotonic() - hit[0] < PICK_TTL:
        return hit[1]
    d = _pick(want, strict=bool(explicit))
    _PICKED[key] = (time.monotonic(), d)
    return d


NOTE = {"msg": ""}      # 여러 대 중 하나를 저절로 골랐을 때 한 줄 안내(cli가 한 번 찍는다)


def _pick(want, strict=True, require_choice=False, exact_id=False):
    """strict: 이번 명령에서 콕 집은 폰(인자·PHONE_IOS_DEVICE)은 꼭 그 폰.
    `phone use iphone`으로 정해 둔 폰이 빠져 있으면 꽂힌 다른 아이폰으로 한다(정해 둔 값은 그대로 둔다).
    USB 아이폰이 여러 대면 정해 둔 폰 → 없으면 첫 번째를 쓰고 NOTE로 알린다(2026-11-26: 2~3대 넘어도 멈추지 않게)."""
    ds = devices()
    wired = [d for d in ds if d["transport"] == "wired"]
    NOTE["msg"] = ""
    if want:
        d = next((phone for phone in ds if phone["id"] == want), None) if exact_id else find_device(want, ds)
        if d and d["transport"] == "wired":
            return d
        if strict:
            if not d:
                raise SystemExit("정해 둔 테스트 아이폰이 연결돼 있지 않습니다. 케이블을 확인하거나 "
                                 "`phone use iphone <번호>`로 다시 정하세요")
            raise SystemExit(f"테스트 아이폰({label(d)})이 USB로 연결돼 있지 않습니다. 케이블을 꽂아 주세요")
    if not wired:
        raise SystemExit("USB로 연결된 아이폰이 없습니다. 케이블을 꽂고 폰에서 '이 컴퓨터를 신뢰'를 누르세요")
    if require_choice and len(wired) > 1:
        raise SystemExit("USB 아이폰이 여러 대 연결돼 있습니다. 연결 준비 화면에서 준비할 아이폰을 선택하세요")
    d = wired[0]
    if want:
        NOTE["msg"] = f"정해 둔 아이폰이 꽂혀 있지 않아 연결된 {label(d)}로 합니다"
    if len(wired) > 1:
        rows = " · ".join(f"{i} {label(x)}" for i, x in enumerate(wired, 1))
        NOTE["msg"] = (NOTE["msg"] + " · " if NOTE["msg"] else "") + \
            f"USB 아이폰 {len(wired)}대({rows}) 중 1번 {label(d)}로 합니다(바꾸기: `phone use iphone <번호>` 또는 -i 와 PHONE_IOS_DEVICE)"
    return d


def devmode_on(v):
    """devicectl의 developerModeStatus는 글자('enabled'·'disabled')다. bool()로 보면 'disabled'도 참이 된다(실기 2026-11-20:
    꺼진 아이폰이 '켜짐'으로 보임). 켜짐이면 True, 꺼짐이면 False, 값이 없으면(iOS 15 이하 등) None."""
    if isinstance(v, bool):
        return v
    t = str(v or "").strip().lower()
    if t in ("enabled", "on", "true", "1"):
        return True
    if t in ("disabled", "off", "false", "0"):
        return False
    return None


def devmode_off_error(e):
    """devicectl 오류가 '개발자 모드 꺼짐' 때문인가."""
    t = str(e).lower()
    return "developer mode is disabled" in t or "developer mode disabled" in t or "개발자 모드가 꺼" in t


def details(device=None):
    d = pick(device)
    r = _devicectl("device", "info", "details", "--device", d["id"])
    dp, cp = r.get("deviceProperties", {}), r.get("connectionProperties", {})
    try:
        lock = _devicectl("device", "info", "lockState", "--device", d["id"])
        locked = bool(lock.get("passcodeRequired"))
    except RuntimeError:
        locked = None
    return {"name": dp.get("name"), "model": r.get("hardwareProperties", {}).get("marketingName"),
            "os": dp.get("osVersionNumber"), "developer_mode": dp.get("developerModeStatus"),
            "ddi": dp.get("ddiServicesAvailable"), "paired": cp.get("pairingState"),
            "transport": cp.get("transportType"), "locked": locked}


def _apps_raw(device=None):
    d = pick(device)
    return d, _devicectl("device", "info", "apps", "--device", d["id"], "--include-all-apps").get("apps", [])


def apps(device=None):
    _, raw = _apps_raw(device)
    by = {a["bundleIdentifier"]: a for a in raw}
    out = []
    for name, info in APPS.items():
        a = by.get(info["bundle"])
        out.append({"app": name, "bundle": info["bundle"], "installed": bool(a),
                    "version": a.get("version") if a else None, "label": a.get("name") if a else None})
    a = settings_app(raw)
    out.append({"app": SETTINGS_APP, "bundle": a["bundleIdentifier"] if a else SETTINGS_BUNDLES[0],
                "installed": bool(a), "version": a.get("version") if a else None,
                "label": a.get("name") if a else None})
    for bid, label in ((TESTSET, "testset(사내 배포 테스트 설정앱)"), ("com.apple.TestFlight", "TestFlight")):
        a = by.get(bid)
        out.append({"app": label, "bundle": bid, "installed": bool(a), "version": a.get("version") if a else None})
    try:
        from . import wda as W
        mine = W.runner_id()
    except Exception:  # noqa: BLE001  (Xcode 계정이 없으면 이 맥 WDA를 알 수 없다)
        mine = None
    runners = [a for a in raw if a["bundleIdentifier"].endswith(".xctrunner") and "WebDriverAgent" in a.get("name", "")]
    wda_app = next((a for a in runners if a["bundleIdentifier"] == mine), None)
    out.append({"app": "WDA", "bundle": "(실행 때 읽음)", "installed": bool(wda_app), "mine": bool(wda_app),
                "others": len([a for a in runners if a["bundleIdentifier"] != mine]),
                "version": wda_app.get("version") if wda_app else None})
    return out


def latest(app="나무", bundle="test"):
    """설치 목록 plist(작다)를 읽어 버전과 ipa 수정일을 본다. ipa는 받지 않는다(HEAD만)."""
    import plistlib
    key = "testset" if app == "testset" else app_name(app)
    name = BUNDLES[key][bundle]
    with urllib.request.urlopen(MANIFEST.format(name), timeout=15) as r:
        p = plistlib.loads(r.read())
    it = p["items"][0]
    m = it["metadata"]
    ipa = next(a["url"] for a in it["assets"] if a.get("kind") == "software-package")
    req = urllib.request.Request(ipa, method="HEAD")
    with urllib.request.urlopen(req, timeout=15) as r:
        lm, size = r.headers.get("Last-Modified"), r.headers.get("Content-Length")
    return {"bundle_id": m.get("bundle-identifier"), "version": m.get("bundle-version"), "title": m.get("title"),
            "ipa": ipa, "ipa_modified": lm, "ipa_bytes": int(size or 0),
            "install_link": f"itms-services://?action=download-manifest&url={MANIFEST.format(name)}"}


# ---------------- 실행·종료 ----------------

LAUNCHED = {"at": None}       # 마지막으로 앱을 띄운 때(막 켜져 그리는 중인 화면을 '모르는 화면'으로 보지 않게)


def just_launched(within=15):
    return LAUNCHED["at"] is not None and time.monotonic() - LAUNCHED["at"] < within


def launch(app, device=None, url=None, fresh=True):
    LAUNCHED["at"] = time.monotonic()
    d = pick(device)
    bundle = APPS[app_name(app)]["bundle"] if app_name_ok(app) else app
    args = ["device", "process", "launch", "--device", d["id"]]
    if fresh:
        args.append("--terminate-existing")
    if url:
        args += ["--payload-url", url]
    _devicectl(*args, bundle)
    return bundle


def open_settings(device=None):
    """모바일설정 앱을 앞으로 띄운다(사람이 서버를 직접 고를 때). 없으면 TestFlight를 띄우고 False."""
    a = settings_app(_apps_raw(device)[1])
    launch_bundle(a["bundleIdentifier"] if a else "com.apple.TestFlight", device)
    return bool(a)


def launch_bundle(bundle, device=None):
    """번들 ID로 앱을 앞으로 띄운다(TestFlight, 설정 등)."""
    d = pick(device)
    _devicectl("device", "process", "launch", "--device", d["id"], bundle)


def app_name_ok(app):
    try:
        app_name(app)
        return True
    except SystemExit:
        return False


def _pid(device, bundle):
    r = _devicectl("device", "info", "processes", "--device", device["id"])
    raw = _devicectl("device", "info", "apps", "--device", device["id"], "--include-all-apps").get("apps", [])
    path = next((a.get("url", "") for a in raw if a["bundleIdentifier"] == bundle), "")
    path = path.replace("file://", "").rstrip("/")
    for p in r.get("runningProcesses", []):
        exe = p.get("executable", "").replace("file://", "")
        if path and exe.startswith(path):
            return p.get("processIdentifier")
    return None


def terminate(app, device=None):
    d = pick(device)
    bundle = APPS[app_name(app)]["bundle"]
    pid = _pid(d, bundle)
    if not pid:
        return False
    _devicectl("device", "process", "terminate", "--device", d["id"], "--pid", str(pid))
    return True


# ---------------- 테스트 서버 설정 ----------------

def server_url(app, server="테스트", download=True):
    a, s = app_name(app), server_name(server)
    if a not in SERVERS[s]:
        raise SystemExit(f"{s} 서버는 {a}를 지원하지 않습니다")
    svr, port = SERVERS[s][a]
    return f"{APPS[a]['scheme']}://setting/settingapp?svr={svr}&useformde=1&download={1 if download else 0}&port={port}"


def set_server(app, server="테스트", download=True, device=None):
    """사람이 모바일설정 앱(예전 testios.html)에서 서버·앱을 고르고 '실행'을 누르는 것과 같다.
    앱이 '앱을 설정하였습니다. 확인을 누르면 종료합니다' 창을 띄우면, WDA가 있으면 '닫기'를 눌러 앱이 스스로
    끝나게 하고, 없으면 종료시킨다. 그다음 앱을 다시 띄운다."""
    a = app_name(app)
    url = server_url(a, server, download)
    launch(a, device, url=url)
    closed = "WDA 없음: 앱을 종료함"
    if wda():
        closed = "설정 완료 창을 찾지 못함"
        hit = _wait_set_done()
        if hit:
            img, box = hit
            s = _scale(img)
            tap(box["cx"] / s, box["cy"] / s)
            closed = f"'{box['t'].strip()}' 누름"
    else:
        time.sleep(4)
    time.sleep(1.5)                       # 앱이 설정을 저장하고 스스로 끝날 시간
    launch(a, device, fresh=True)         # --terminate-existing: 아직 떠 있으면 끝내고 다시 띄운다
    return f"{a}: {server_name(server)} 서버({url.split('?')[1]}) · {closed} · 다시 실행"


def _wait_set_done(timeout=8.0):
    """'앱을 설정하였습니다' 창이 뜰 때까지 화면 글자를 읽는다. (그림, 닫기·확인 상자) 또는 None.
    이 창을 알아본 뒤에만 그 안의 닫기·확인을 누른다(모르는 창의 확인은 누르지 않는다)."""
    from . import ocr
    end = time.time() + timeout
    while True:
        img = shot_img()
        b = ocr.read(img)
        msg = ocr.find(b, r"설정하였습니다")
        if msg:
            btn = ocr.find(b, r"^(닫기|확인)$", y_min=msg["cy"])
            if btn:
                return img, btn
        if time.time() >= end:
            return None
        time.sleep(0.4)


# ---------------- WDA (화면 요소·탭) ----------------

W3C_ELEMENT = "element-6066-11e4-a52e-4f735466cecf"
_SID = {"id": None}        # WDA 세션 ID(한 프로세스 안에서 다시 쓴다)
_START = {"err": None}     # 이번 실행에서 WDA 띄우기가 실패했으면 그 오류(다시 띄우지 않고 그대로 알린다)


def _forget_session():
    _SID["id"] = None


def _bad_session(e):
    """WDA가 '없는 세션'이라고 답했나(WDA가 다시 떴거나 다른 도구가 새 세션을 만들었을 때)."""
    if e.code != 404:
        return False
    try:
        body = e.read().decode("utf-8", "replace").lower()
    except Exception:  # noqa: BLE001
        return False
    return "invalid session" in body or "does not exist" in body


# 응답을 받다 끊겨도 다시 보내도 되는 호출(읽기·세션 만들기·요소 찾기·결과가 같은 설정). 누르기·글자 넣기·지우기·버튼은
# 이미 됐을 수 있어 다시 보내지 않는다(보안 키패드 숫자가 두 번 눌리면 틀린 비밀번호가 들어간다).
_REPLAY_POST = re.compile(r"^/session$|/elements?$|^/wda/(homescreen|unlock|device/appearance)$")


def _replay_ok(method, path):
    return method.upper() == "GET" or bool(_REPLAY_POST.search(path.split("?")[0]))


def _http(method, path, body=None, timeout=20, retry=True):
    """WDA 호출. 보내기 전에 끊겼으면(연결 거부: WDA가 멈춤) 이 맥의 WDA를 다시 띄우고 한 번만 다시 한다.
    보낸 뒤 응답을 받다 끊겼으면 그 동작이 이미 됐을 수 있어, 읽기·세션·요소 찾기만 다시 하고
    누르기·글자 넣기는 다시 보내지 않고 알린다.
    세션이 바뀌었으면(404 invalid session: 실행되지 않음) 세션 ID만 새로 받아 한 번 다시 한다."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"http://127.0.0.1:{WDA_PORT}{path}", data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if retry and "/session/" in path and _bad_session(e):
            _forget_session()
            path = re.sub(r"/session/[^/]+", "/session/" + _session(), path, count=1)
            return _http(method, path, body, timeout, retry=False)
        raise
    except (ConnectionError, urllib.error.URLError) as e:
        if not retry:
            raise
        # urllib은 보내기 단계의 실패만 URLError로 감싼다. 감싸지 않은 ConnectionError는 응답을 받다 끊긴 것.
        sent = isinstance(e, ConnectionError) and not isinstance(e, urllib.error.URLError)
        _forget_session()
        if sent and not _replay_ok(method, path):
            raise RuntimeError("WDA 연결이 응답 중에 끊겨 방금 한 동작(누르기·글자 넣기)이 됐는지 알 수 없습니다. "
                               "같은 동작을 다시 보내지 않았습니다. 화면을 확인한 뒤 처음부터 다시 하세요") from e
        if not wda(launch=True):
            raise RuntimeError("WDA 연결이 끊겼고 다시 띄우지 못했습니다(`phone onboard --only 아이폰`)") from e
        if "/session/" in path:            # 새 WDA는 세션이 바뀐다
            path = re.sub(r"/session/[^/]+", "/session/" + _session(), path)
        return _http(method, path, body, timeout, retry=False)


def _port_open():
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", WDA_PORT)) == 0


def _ready():
    try:
        return _port_open() and _http("GET", "/status", timeout=3, retry=False).get("value", {}).get("ready")
    except Exception:  # noqa: BLE001
        return False


def wda(start_forward=True, launch=None):
    """폰에서 WDA가 응답하면 주소를, 아니면 None. 맥 포트(18100)→폰 8100 연결을 필요하면 띄운다.
    launch: 응답이 없으면 이 맥의 WDA를 띄운다(None이면 이 맥이 만든 WDA가 있을 때만 — 처음 만들기는 onboard가 한다)."""
    url = f"http://127.0.0.1:{WDA_PORT}"
    if _ready() and _forward_matches():
        return url
    if not start_forward or not os.path.exists(PMD):
        return None
    if _forward() and _ready():
        return url
    if launch is False:                    # 확인만: 만들기·띄우기·팀 확인은 하지 않는다(Xcode 계정이 없어도 None)
        return None
    from . import wda as W
    try:
        run = W.xctestrun()
    except W.NeedPerson:                   # Xcode에 Apple 계정이 아직 없다(처음 준비 중)
        if launch is None:
            return None
        run = None
    if launch is None and not run:
        if W.busy():                       # 다른 작업이 WDA를 다시 만드는 중(결과물이 잠시 없다) → 끝난 뒤 다시
            raise W.Busy(W.BUSY_MSG)
        if not W.built_before():           # 이 맥에서 처음 만들기는 onboard가 한다
            return None
        launch = True                      # 팀을 바꿔 그 팀 것이 아직 없다 → 고른 팀으로 새로 만든다
    if _START["err"] is not None:          # 이번 실행에서 이미 실패했다 → 2분을 또 기다리지 않는다
        if launch:
            raise _START["err"]
        return None
    d = pick()
    info = W.profile_info() if run else None
    if not run and W.built_before():
        msg = "· 고른 Apple 팀으로 아이폰 조종 앱(WDA)을 다시 만듭니다(2~5분)…"
    elif not run:
        msg = "· 아이폰 조종 앱(WDA)을 이 맥에서 처음 만듭니다(2~5분)…"
    elif info and info["days"] <= 0:
        msg = "· 무료 Apple 계정 서명(7일)이 끝나 아이폰 조종 앱을 다시 만듭니다(2~5분)…"
    else:
        msg = "· 아이폰 WDA를 띄웁니다(10~30초)…"
    print(msg, flush=True)
    from . import runlog
    runlog.write(msg)
    try:
        W.start(d["udid"], d.get("os") or "", ready=lambda: _forward() and _ready(), log=lambda *a: None)
    except W.Busy:                         # 다른 작업이 띄우는 중: 이번 실행의 실패로 기억하지 않고 그대로 알린다
        raise
    except RuntimeError as e:
        _START["err"] = e
        if launch:
            raise
        return None
    _forget_session()
    return url


def _forward_serial():
    """포트(WDA_PORT)를 잡고 있는 우리 포트 연결(usbmux forward)이 가리키는 폰 udid. 우리 것이 아니면 (None, None).
    기록 파일(FWD_PID)만 믿지 않고 실제로 포트를 잡은 프로세스를 본다: 두 명령이 동시에 연결을 열면 기록에는 바로 죽은
    쪽이 남고 살아 있는 연결은 다른 폰을 가리킬 수 있다(2026-11-26 실기: 13 Pro Max에 띄운 WDA 대신 17 Pro에 물음)."""
    pids = []
    try:
        out = subprocess.run(["lsof", "-tnP", f"-iTCP:{WDA_PORT}", "-sTCP:LISTEN"], capture_output=True, text=True,
                             timeout=10).stdout
        pids = [int(x) for x in out.split() if x.strip().isdigit()]
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        pids.append(int(open(FWD_PID).read().strip()))
    except (OSError, ValueError):
        pass
    for pid in pids:
        try:
            args = subprocess.run(["ps", "-o", "args=", "-p", str(pid)], capture_output=True, text=True).stdout
        except OSError:
            continue
        m = re.search(r"usbmux forward --serial (\S+) %d " % WDA_PORT, args)
        if m:
            return pid, m.group(1)
    return None, None


_FWD_OK = {"at": 0.0, "udid": None}


def _forward_matches():
    """맥 포트가 지금 고른 아이폰으로 이어져 있나(우리 연결이 다른 폰을 가리키면 False → _forward()가 바꿔 연다).
    아이폰 두 대를 꽂고 폰을 바꿔 고르면, 포트는 대답해도 다른 폰의 화면을 찍고 누른다. 5초 동안은 다시 보지 않는다."""
    try:
        udid = pick()["udid"]
    except SystemExit:
        return True                        # 고를 폰이 없으면 여기서 막지 않는다(뒤에서 알맞은 안내가 나온다)
    if _FWD_OK["udid"] == udid and time.monotonic() - _FWD_OK["at"] < 5:
        return True
    _, serial = _forward_serial()
    if serial and serial != udid:
        _FWD_OK["udid"] = None
        return False
    _FWD_OK.update(at=time.monotonic(), udid=udid)
    return True


def _forward():
    """맥 포트 → 폰 8100 연결. 이미 열려 있으면(다른 도구가 연 것 포함) 그대로 쓴다.
    단 우리가 연 연결이 다른 폰을 가리키면(폰을 바꿔 꽂음) 닫고 지금 폰으로 다시 연다."""
    udid = pick()["udid"]
    if _port_open():
        pid, serial = _forward_serial()
        if not serial or serial == udid:
            return True
        try:
            os.kill(pid, 15)
        except OSError:
            pass
        _forget_session()
        for _ in range(15):
            if not _port_open():
                break
            time.sleep(0.2)
    os.makedirs(os.path.dirname(FWD_PID), exist_ok=True)
    p = subprocess.Popen([PMD, "usbmux", "forward", "--serial", udid, str(WDA_PORT), "8100"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    with open(FWD_PID, "w") as f:
        f.write(str(p.pid))
    for _ in range(15):
        time.sleep(0.4)
        if _port_open():
            return True
    return False


def _session():
    if _SID["id"]:
        return _SID["id"]
    st = _http("GET", "/status", timeout=5)
    sid = st.get("sessionId")
    if not sid:
        r = _http("POST", "/session", {"capabilities": {"alwaysMatch": {}}}, timeout=60)
        sid = r.get("sessionId") or r.get("value", {}).get("sessionId")
    _SID["id"] = sid
    return sid


def elements(visible_only=True):
    """화면 요소 목록(좌표는 포인트: 스크린샷 픽셀 ÷ 3). 나무 앱은 요소 이름에 화면 ID(X56mH001 등)가 붙는다.
    WDA가 요소마다 '보이는지'를 계산하면 4~16초 걸린다(2026-11-17 실기). 그 계산을 빼고(0.6~1.5초)
    대신 화면(앱 틀) 밖에 있는 요소를 뺀다."""
    if not wda():
        raise RuntimeError("WDA가 응답하지 않습니다(phone/docs/iphone.md의 'WDA' 참고)")
    src = _http("GET", "/source?format=json&excluded_attributes=visible", timeout=60)["value"]
    root = src.get("rect") or {}
    fw, fh = root.get("width") or 10 ** 6, root.get("height") or 10 ** 6
    out = []

    def inside(x, y, w, h):
        return 0 <= x + w / 2 <= fw and 0 <= y + h / 2 <= fh

    def walk(n):
        r = n.get("rect") or {}
        lab = n.get("label") or n.get("name") or n.get("value")
        if lab and r.get("width", 0) > 0 and (not visible_only or (n.get("isVisible", True) and
                                                                   inside(r.get("x", 0), r.get("y", 0), r.get("width", 0), r.get("height", 0)))):
            x, y, w, h = r.get("x", 0), r.get("y", 0), r.get("width", 0), r.get("height", 0)
            out.append({"type": n.get("type"), "label": str(lab), "value": n.get("value"), "x": x, "y": y, "w": w,
                        "h": h, "cx": x + w / 2, "cy": y + h / 2})
        for c in n.get("children") or []:
            walk(c)
    walk(src)
    return out


def _pred_words(words):
    """글자 목록 → WDA 술어의 MATCHES 정규식(글자 사이 띄어쓰기는 있어도 없어도 된다)."""
    alts = ["[ ]*".join(ch if ch.isalnum() else "." for ch in w.replace(" ", "")) for w in words]
    return "[ ]*(" + "|".join(alts) + ")[ ]*"


def find(words, types=("Button",), visible=True):
    """글자가 words 중 하나인 요소를 WDA 술어로 찾는다(전체 요소를 받지 않아 0.3~1초).
    [{type, label, x, y, w, h, cx, cy}] — 화면(앱 틀) 밖 요소는 뺀다."""
    if not wda():
        raise RuntimeError("WDA가 응답하지 않습니다(phone/docs/iphone.md의 'WDA' 참고)")
    sid = _session()
    q = f"label MATCHES '{_pred_words(words)}'"
    if types:
        q = "type IN {" + ", ".join(f"'XCUIElementType{t}'" for t in types) + "} AND " + q
    if visible:
        q += " AND visible == 1"
    found = _http("POST", f"/session/{sid}/elements", {"using": "predicate string", "value": q})["value"] or []
    size = _http("GET", f"/session/{sid}/window/size")["value"] or {}
    fw, fh = size.get("width") or 10 ** 6, size.get("height") or 10 ** 6
    out = []
    for el in found[:6]:
        eid = el.get("ELEMENT") or el.get(W3C_ELEMENT)
        r = _http("GET", f"/session/{sid}/element/{eid}/rect")["value"] or {}
        x, y, w, h = r.get("x", 0), r.get("y", 0), r.get("width", 0), r.get("height", 0)
        if w <= 0 or not (0 <= x + w / 2 <= fw and 0 <= y + h / 2 <= fh):
            continue
        lab = _http("GET", f"/session/{sid}/element/{eid}/attribute/label")["value"] or ""
        out.append({"id": eid, "type": types[0] if types and len(types) == 1 else None, "label": str(lab),
                    "x": x, "y": y, "w": w, "h": h, "cx": x + w / 2, "cy": y + h / 2})
    return out


def _find_pred(q, limit=6):
    """WDA 술어(predicate) 그대로 요소를 찾는다. [{label, cx, cy, ...}]"""
    sid = _session()
    found = _http("POST", f"/session/{sid}/elements", {"using": "predicate string", "value": q})["value"] or []
    out = []
    for el in found[:limit]:
        eid = el.get("ELEMENT") or el.get(W3C_ELEMENT)
        r = _http("GET", f"/session/{sid}/element/{eid}/rect")["value"] or {}
        x, y, w, h = r.get("x", 0), r.get("y", 0), r.get("width", 0), r.get("height", 0)
        if w <= 0:
            continue
        lab = _http("GET", f"/session/{sid}/element/{eid}/attribute/label")["value"] or ""
        out.append({"id": eid, "label": str(lab), "x": x, "y": y, "w": w, "h": h, "cx": x + w / 2, "cy": y + h / 2})
    return out


def has(words, types=None):
    """화면에 이 글자(words 중 하나) 요소가 보이나. 로그인 화면 확인 등에 쓴다(전체 요소를 받지 않는다)."""
    return bool(find(words, types=types))


def tap(x, y):
    sid = _session()
    _http("POST", f"/session/{sid}/actions", {"actions": [{
        "type": "pointer", "id": "finger1", "parameters": {"pointerType": "touch"},
        "actions": [{"type": "pointerMove", "duration": 0, "x": int(x), "y": int(y)},
                    {"type": "pointerDown", "button": 0}, {"type": "pause", "duration": 80},
                    {"type": "pointerUp", "button": 0}]}]})
    return {"x": x, "y": y}


_LITERAL = re.compile(r"^\^\(?([^\\()\[\]{}.*+?^$|]+(?:\|[^\\()\[\]{}.*+?^$|]+)*)\)?\$$")


def tap_label(pattern, types=None):
    """라벨(공백 뺀 글자 정규식)로 찾아 탭. '^(닫기|확인)$'처럼 글자만 고르는 꼴이면 술어 검색으로 빨리 찾는다."""
    rx = re.compile(pattern)
    screen_w = 430
    m = _LITERAL.match(pattern)
    if m:
        try:
            hits = find(m.group(1).split("|"), types=tuple(types) if types else None)
        except urllib.error.HTTPError:
            hits = None                       # 술어를 못 알아듣는 WDA → 아래 전체 목록으로
        if hits is not None:
            e = next((e for e in hits if rx.search(e["label"].replace(" ", "")) and 0 <= e["cx"] <= screen_w), None)
            if not e:
                raise LookupError(f"'{pattern}' 요소가 화면에 없습니다")
            tap(e["cx"], e["cy"])
            return e
    for e in elements():
        if types and e["type"].replace("XCUIElementType", "") not in types:
            continue
        if rx.search(e["label"].replace(" ", "")) and 0 <= e["cx"] <= screen_w:
            tap(e["cx"], e["cy"])
            return e
    raise LookupError(f"'{pattern}' 요소가 화면에 없습니다")


def type_text(text):
    sid = _session()
    _http("POST", f"/session/{sid}/wda/keys", {"value": list(text)})


# 앱 안에서 한 화면 뒤로 갈 때 누를 위쪽 버튼 이름(접근성 라벨). 아이폰에는 뒤로 키가 없어서
# 화면 위쪽의 '뒤로'·'이전'·'닫기' 버튼을 먼저 찾고, 없으면 왼쪽 끝에서 오른쪽으로 민다(iOS 뒤로 몸짓).
BACK_WORDS = ("뒤로", "뒤로가기", "이전", "이전화면", "Back", "닫기", "Close", "nds icon header back")   # 나무 99.93 새 머리줄 아이콘(2026-11-26 13 Pro Max 관심그룹)


def _chevron_back():
    """이름 없는 뒤로 아이콘(WDA 목록에 이름이 없다: 나무 주식검색 2026-11-26). 화면 글자 읽기는 '<'를 '^'로 읽는다.
    왼쪽 위(가로 15%·세로 12%) 안에 그 한 글자만 있을 때 그 자리(포인트). 없으면 None."""
    from . import ocr
    try:
        img = shot_img()
        b = ocr.read(img)
    except Exception:  # noqa: BLE001
        return None
    s = _scale(img)
    hit = next((x for x in b if re.fullmatch(r"[\^<‹〈]", x["n"]) and x["cx"] <= img.width * 0.15
                and img.height * 0.04 <= x["cy"] <= img.height * 0.12), None)
    return (hit["cx"] / s, hit["cy"] / s) if hit else None


def go_back():
    """한 화면 뒤로. 앱을 껐다 켜지 않으므로 로그인이 그대로다. 무엇을 했는지 글로 돌려준다.
    버튼은 화면 위 15% 안의 것만 누른다(아래쪽 '닫기'는 공지 창 단추일 수 있어 dismiss_notices가 맡는다)."""
    if not wda():
        raise RuntimeError("WDA가 응답하지 않습니다(phone/docs/iphone.md의 'WDA' 참고)")
    sid = _session()
    size = _http("GET", f"/session/{sid}/window/size")["value"] or {}
    fw, fh = size.get("width") or 390, size.get("height") or 844
    try:
        hits = find(BACK_WORDS, types=("Button",))
    except (RuntimeError, OSError, urllib.error.HTTPError, KeyError, TypeError):
        hits = []
    hit = next((e for e in hits if e["cy"] <= fh * 0.15), None)
    if not hit:
        # 이름이 아이콘 이름인 뒤로 버튼(예: '... header back'). 위쪽 15% 왼쪽 절반에서 이름에 back이 든 버튼만
        try:
            # 웹으로 그린 머리줄은 WDA가 visible=0으로 알려 준다(2026-11-26 실기) → 보이는지 대신 화면 안 자리로 거른다
            hit = next((e for e in _find_pred("type == 'XCUIElementTypeButton' AND label CONTAINS[c] 'back'")
                        if 0 < e["cy"] <= fh * 0.15 and 0 <= e["cx"] <= fw * 0.5), None)
        except (RuntimeError, OSError, urllib.error.HTTPError, KeyError, TypeError):
            hit = None
    if hit:
        tap(hit["cx"], hit["cy"])
        return f"위쪽 '{hit['label']}' 버튼"
    chev = _chevron_back()
    if chev:
        tap(*chev)
        return "왼쪽 위 '<' 자리"
    y = int(fh * 0.5)
    _http("POST", f"/session/{sid}/actions", {"actions": [{
        "type": "pointer", "id": "finger1", "parameters": {"pointerType": "touch"},
        "actions": [{"type": "pointerMove", "duration": 0, "x": 2, "y": y},
                    {"type": "pointerDown", "button": 0}, {"type": "pause", "duration": 60},
                    {"type": "pointerMove", "duration": 250, "x": int(fw * 0.75), "y": y},
                    {"type": "pointerUp", "button": 0}]}]})
    return "왼쪽 끝에서 밀기"


# 앱을 새로 켜면 뜨는 공지·안내 창을 닫는 버튼(공백 뺀 글자). '확인'은 무엇을 확인하는지 모를 수 있어 누르지 않는다.
NOTICE_WORDS = ("닫기", "오늘그만보기", "오늘하루보지않기", "다음에보기", "나중에", "다음에")   # 다음에: PUSH 알림 권유 시트(나무 99.93)
NOTICE_CLOSE = r"^(" + "|".join(NOTICE_WORDS) + r")$"


def shot_img():
    """WDA 화면 캡처 → 그림(RGB, 픽셀)."""
    import io
    from PIL import Image
    if not wda():
        raise RuntimeError("WDA가 응답하지 않습니다(phone/docs/iphone.md의 'WDA' 참고)")
    b = base64.b64decode(_http("GET", "/screenshot", timeout=30)["value"])
    return Image.open(io.BytesIO(b)).convert("RGB")


_WIN = {"sid": None, "w": 0}     # 이 세션에서 물어 둔 화면 폭(포인트)


def _scale(img):
    """스크린샷 픽셀 ÷ 이 값 = WDA 포인트.
    화면 폭(포인트)은 기종마다 다르다(iPhone 13 390 · iPhone 17 402 · Pro Max 430). 예전에는 390/430 둘 중
    하나로 나눠 iPhone 17(1206px)에서 배율이 3.09가 되어 아래·오른쪽일수록 좌표가 밀렸다(2026-11-17 실기:
    보안 키패드 3행을 5~6개로 읽고, 공지 '닫기' 자리를 못 맞춤). 그래서 WDA에 화면 크기를 한 번 물어 둔다.
    물을 수 없으면 아이폰 배율로 본다(폭 1000px 이상 3배, 그 아래 2배).
    배율 하나 때문에 WDA를 띄우거나 세션을 만들지 않는다: 이미 쓰는 세션이 있을 때만 묻는다."""
    try:
        sid = _SID["id"]
        if sid and (_WIN["sid"] != sid or not _WIN["w"]):
            size = _http("GET", f"/session/{sid}/window/size", timeout=5)["value"] or {}
            _WIN.update(sid=sid, w=float(size.get("width") or 0))
        if sid and _WIN["sid"] == sid and _WIN["w"]:
            s = img.width / _WIN["w"]
            if 1.5 <= s <= 3.5:
                return s
    except (Exception, SystemExit):  # noqa: BLE001  (WDA가 답하지 않으면 아래 기본 배율)
        pass
    return 3.0 if img.width >= 1000 else 2.0


def _near(btn, box, s, pad=12):
    """WDA 버튼과 글자 인식 상자(픽셀)가 같은 자리인가."""
    return (abs(btn["cx"] - box["cx"] / s) <= btn["w"] / 2 + pad and
            abs(btn["cy"] - box["cy"] / s) <= btn["h"] / 2 + pad)


def dismiss_notices(log=None, rounds=4, img=None, boxes=None):
    """화면 안에 보이는 공지 창의 '닫기'를 누른다(2026-11-16 실기: 나무를 새로 켜면 '알려드립니다.' 공지가
    로그인 아이콘을 가렸다). 닫은 버튼 글자 목록을 돌려준다.
    먼저 화면 글자(OCR)에 닫기류 글자가 있을 때만 WDA에 묻는다(공지가 없으면 0.5초 안에 끝난다).
    누르는 것은 그 글자 자리에 있는 WDA 버튼뿐이다. img·boxes: 이미 읽은 화면이 있으면 넘긴다."""
    from . import ocr
    closed = []
    for _ in range(rounds):
        if img is None or boxes is None:
            img = shot_img()
            boxes = ocr.read(img)
        seen = [b for b in boxes if re.search(NOTICE_CLOSE, b["n"])]
        if not seen:
            break
        try:
            btns = find(NOTICE_WORDS)
        except urllib.error.HTTPError:          # 술어를 못 알아듣는 WDA → 전체 요소 목록에서 버튼만
            btns = [e for e in elements() if str(e["type"]).replace("XCUIElementType", "") == "Button"]
        btns = [e for e in btns if re.search(NOTICE_CLOSE, e["label"].replace(" ", ""))]
        if not btns:      # 웹으로 그린 시트 버튼은 visible=0으로 온다(2026-11-26 실기) → 글자 자리와 같은 버튼만 쓴다(아래 _near)
            try:
                btns = [e for e in find(NOTICE_WORDS, visible=False)
                        if re.search(NOTICE_CLOSE, e["label"].replace(" ", ""))]
            except (RuntimeError, OSError, urllib.error.HTTPError, KeyError, TypeError):
                btns = []
        s = _scale(img)                    # 세션이 생긴 뒤에 잰다(WDA 화면 크기로 맞춘다)
        hit = next((e for e in btns if any(_near(e, b, s) for b in seen)), None)
        if not hit:
            # 웹으로 그린 아래 시트('오늘 그만보기 · 닫기')는 WDA 목록에 없다(2026-11-26 13 Pro Max 실기: 그 밑의 홈 막대만 보임).
            # WDA가 닫기 버튼을 하나도 못 찾았고, '닫기'와 같은 줄에 '오늘 그만보기'가 있는 시트 모양일 때만 그 글자 자리를 누른다
            # (WDA가 다른 자리에 닫기 버튼을 알려 주면 이 글자는 본문 글자다). 매수·매도 같은 글자 근처면 누르지 않는다.
            from . import ocr as _ocr
            close = next((b for b in seen if b["n"] == "닫기"), None)
            today = next((b for b in seen if re.fullmatch(r"오늘그만보기|오늘하루보지않기", b["n"])), None)
            if btns or not close or not today or abs(close["cy"] - today["cy"]) > 60 * s:
                break
            pick_box = close
            try:
                _ocr.no_tap_near(boxes, pick_box["cx"], pick_box["cy"], 120, 40, "공지 닫기")
            except Exception:  # noqa: BLE001  (위험한 글자가 가까우면 누르지 않는다)
                break
            hit = {"cx": pick_box["cx"] / s, "cy": pick_box["cy"] / s, "label": pick_box["t"].replace(" ", "")}
        tap(hit["cx"], hit["cy"])
        closed.append(hit["label"])
        if log:
            log(f"· 안내 닫기 → '{hit['label']}'")
        time.sleep(1.2)
        img = boxes = None                 # 닫은 뒤 화면은 새로 읽는다(늦게 뜨는 다음 공지도 본다)
    return closed


def clear_focused():
    """지금 입력 중인 칸을 비우고 그 요소 id를 돌려준다(WDA element clear, 길이와 상관없이 비운다).
    /wda/keys 로 WebDriver 지우기 키(U+E003)를 보내면 지워지지 않고 그 글자가 그대로 들어가
    아이폰에서 💋로 보인다(2026-11-16 실기, 앱이 'ID는 8자리 이하' 창을 띄움). 지우기 키를 보내지 않는다."""
    sid = _session()
    act = _http("GET", f"/session/{sid}/element/active")["value"] or {}
    eid = act.get("ELEMENT") or act.get(W3C_ELEMENT)
    if not eid:
        raise RuntimeError("아이폰에서 입력 중인 칸을 찾지 못했습니다")
    _http("POST", f"/session/{sid}/element/{eid}/clear", {})
    return eid


def element_value(eid):
    sid = _session()
    return _http("GET", f"/session/{sid}/element/{eid}/attribute/value")["value"] or ""


# ---------------- 화면 캡처 ----------------

def _wda_or_busy(**kw):
    """wda()와 같지만, 다른 작업이 WDA를 다시 만드는 중(Busy)이면 None(WDA 없이 할 수 있는 일은 그대로 한다)."""
    from . import wda as W
    try:
        return wda(**kw)
    except W.Busy:
        return None


def screenshot(path, device=None):
    if wda(start_forward=False) or (os.path.exists(PMD) and _wda_or_busy()):
        try:
            b = base64.b64decode(_http("GET", "/screenshot", timeout=30)["value"])
            with open(path, "wb") as f:
                f.write(b)
            return path
        except Exception:  # noqa: BLE001
            pass
    if not os.path.exists(PMD):
        raise RuntimeError("화면 캡처 도구가 없습니다: python3 -m venv ~/.cache/phone-test/venv && "
                           "~/.cache/phone-test/venv/bin/pip install pymobiledevice3")
    pick(device)                     # USB 아이폰이 있는지만 확인(dvt screenshot은 기기 지정 옵션이 없다)
    p = subprocess.run([PMD, "developer", "dvt", "screenshot", path],   # iOS 17+: 루트 없이 userspace 터널로 붙는다
                       capture_output=True, text=True, timeout=60)
    if p.returncode != 0 or not os.path.exists(path):
        raise RuntimeError("화면 캡처 실패: " + p.stderr.strip()[-300:])
    return path


# ---------------- 사람 안내 ----------------

def install_steps(app="나무", source="testflight"):
    if is_settings(app):
        return (f"[폰] TestFlight 앱을 연다 → '{SETTINGS_APP}' → '설치' 또는 '업데이트'.\n"
                "  처음이면 초대 메일·링크의 '수락'부터 한다. 예전처럼 Safari로 testios.html을 열 필요는 없다.\n"
                "  서버 바꾸기는 AI가 설정 URL로 직접 하므로, 이 앱은 사람이 폰에서 서버를 고를 때 쓴다.")
    a = app_name(app)
    if source == "testflight":
        return (f"[폰] TestFlight 앱을 연다 → '{a if a != '엔투' else 'NH투자증권'}' 테스트 빌드 → '설치' 또는 '업데이트'.\n"
                "  처음이면 초대 메일·링크의 '수락'부터 한다. 설치가 끝나면 AI에게 '설치했어'라고 말한다.\n"
                "  (AI는 `xcrun devicectl ... launch com.apple.TestFlight`로 TestFlight를 띄워 줄 수 있다)")
    key = {"test": "test"}.get(source, source)
    name = BUNDLES[a][key]
    return (f"[폰] Safari로 download.nhqv.com 다운로드 페이지를 열고 '{name}' 줄을 누른다 → '설치'.\n"
            f"  처음 사내 배포 앱이면 설정 › 일반 › VPN 및 기기 관리 › (회사 이름) › 신뢰.\n"
            f"  주의: 2026-11-16 기준 이 페이지의 아이폰 ipa는 2022~2024년 파일이다. 최신 테스트 빌드는 TestFlight.")


def status(device=None):
    lines = []
    try:
        d = details(device)
    except SystemExit as e:
        return str(e)
    dm = {True: "켜짐", False: "꺼짐"}.get(devmode_on(d["developer_mode"]), d["developer_mode"])
    lines.append(f"아이폰: {d['model']} · iOS {d['os']} · 개발자 모드 {dm}"
                 f" · 페어링 {d['paired']} · 연결 {d['transport']} · 잠김 {d['locked']}")
    for a in apps(device):
        lines.append(f"  {a['app']:<28} {'설치 ' + str(a['version']) if a['installed'] else '없음'}")
    w = _wda_or_busy()
    lines.append(f"  WDA 응답: {'예 (' + w + ')' if w else '아니오 → 탭·입력은 사람이 한다'}")
    lines.append(f"  화면 캡처: {'WDA' if w else ('pymobiledevice3' if os.path.exists(PMD) else '도구 없음')}")
    return "\n".join(lines)

"""폰 설정을 말로 바꾸기: `phone set 다크모드 켜`, `phone open 와이파이`.

같은 이름으로 안드로이드(adb 설정 명령)와 아이폰(WDA로 설정 앱을 열고 스위치·슬라이더 조작) 둘 다 다룬다.
아이폰 설정 화면 바로가기(prefs:root=...)는 iPhone 13 · iOS 18.6.2에서 확인했다(2026-11-16).
바꾼 뒤 값을 다시 읽어 '이전 → 지금'으로 보고한다.
"""
import re, time

ON = {"on", "켜", "켜줘", "켬", "켜기", "켜짐", "1", "true", "yes", "예", "활성", "사용"}
OFF = {"off", "꺼", "꺼줘", "끔", "끄기", "꺼짐", "0", "false", "no", "아니오", "비활성", "사용안함", "안함"}


def onoff(v):
    s = str(v).strip().lower().replace(" ", "")
    if s in ON:
        return True
    if s in OFF:
        return False
    raise SystemExit(f"'{v}'는 켜기/끄기로 알아듣지 못했습니다(켜 / 꺼)")


AUTO = {"자동", "auto", "자동밝기", "자동모드", "자동조절"}
MANUAL = {"수동", "manual", "수동모드"}


def percent(v):
    s = str(v).strip().lower().replace(" ", "").rstrip("%")
    named = {"최대": 100, "max": 100, "최소": 0, "min": 0, "중간": 50, "반": 50, "half": 50}
    if s in named:
        return named[s]
    try:
        n = float(s)
    except ValueError:
        raise SystemExit(f"'{v}'는 0~100 사이 숫자로 알아듣지 못했습니다(예: 80, 최대, 중간)") from None
    return max(0, min(100, n * 100 if 0 < n < 1 and "." in s else n))


def _word(v):
    return str(v).strip().lower().replace(" ", "")


def seconds(v):
    s = str(v).strip().lower().replace(" ", "")
    if s in ("안함", "never", "없음", "끔", "off"):
        return 0
    m = re.fullmatch(r"(\d+)(초|s|sec|분|m|min|시간|h)?", s)
    if not m:
        raise SystemExit(f"'{v}'는 시간으로 알아듣지 못했습니다(30초 / 1분 / 10분 / 안 함)")
    n, u = int(m.group(1)), m.group(2) or "초"
    return n * (60 if u in ("분", "m", "min") else 3600 if u in ("시간", "h") else 1)


# ---------------- 안드로이드 ----------------

def _a(cmd):
    from . import adb
    return adb.sh(cmd).strip()


def _a_flag(get_cmd, on_cmd, off_cmd, truthy=("1", "true", "yes", "enabled")):
    def get():
        out = _a(get_cmd).lower()
        return any((t in out) if " " in t else out == t for t in truthy)

    def put(v):
        _a(on_cmd if onoff(v) else off_cmd)
    return get, put


def _a_setting(ns, key, on="1", off="0"):
    return _a_flag(f"settings get {ns} {key}", f"settings put {ns} {key} {on}", f"settings put {ns} {key} {off}",
                   truthy=(on,))


def _a_brightness():
    """밝기 0~100%. 자동 밝기면 '자동 · N%'로 읽는다. `set 밝기 자동`/`수동`으로 모드만 바꾼다.
    숫자를 주면 수동으로 바꾸고 그 값으로 둔다(자동이면 폰이 곧 값을 바꿔 버린다)."""
    def get():
        val = round(int(_a("settings get system screen_brightness") or 0) / 2.55)
        return f"자동 · {val}%" if _a("settings get system screen_brightness_mode") == "1" else val

    def put(v):
        w = _word(v)
        if w in AUTO:
            _a("settings put system screen_brightness_mode 1")
            return
        if w in MANUAL:
            _a("settings put system screen_brightness_mode 0")
            return
        n = percent(v)
        _a("settings put system screen_brightness_mode 0")
        _a(f"settings put system screen_brightness {round(n * 2.55)}")
    return get, put


def _a_volume():
    def rng():
        out = _a("cmd media_session volume --stream 3 --get")
        m = re.search(r"volume is (\d+) in range \[(\d+)\.\.(\d+)\]", out)
        return (int(m.group(1)), int(m.group(3))) if m else (0, 15)

    def get():
        cur, top = rng()
        return round(cur * 100 / top)

    def put(v):
        _, top = rng()
        _a(f"cmd media_session volume --stream 3 --set {round(percent(v) * top / 100)}")
    return get, put


def _a_timeout():
    def get():
        ms = int(_a("settings get system screen_off_timeout") or 0)
        return "안 함" if ms >= 2_000_000_000 else f"{ms // 1000}초" if ms < 60000 else f"{ms // 60000}분"

    def put(v):
        s = seconds(v)
        _a(f"settings put system screen_off_timeout {2147483647 if s == 0 else s * 1000}")
    return get, put


def _a_number(ns, key, lo, hi):
    def get():
        return _a(f"settings get {ns} {key}")

    def put(v):
        n = float(str(v).replace("배", "").replace("x", ""))
        if not lo <= n <= hi:
            raise SystemExit(f"{lo}~{hi} 사이로 주세요")
        _a(f"settings put {ns} {key} {n}")
    return get, put


def _a_anim():
    keys = ("window_animation_scale", "transition_animation_scale", "animator_duration_scale")

    def get():
        return _a("settings get global window_animation_scale") not in ("0", "0.0")

    def put(v):
        for k in keys:
            _a(f"settings put global {k} {1 if onoff(v) else 0}")
    return get, put


def _a_dark():
    def get():
        return _a("cmd uimode night").endswith("yes")

    def put(v):
        _a(f"cmd uimode night {'yes' if onoff(v) else 'no'}")
    return get, put


# ---------------- 아이폰 ----------------

I_SETTINGS = "com.apple.Preferences"
OPEN_WAIT = 6.0            # 설정 화면이 앞에 뜰 때까지 기다리는 최대 시간(초). 늦게 뜨는 설정 앱(처음 켜기)도 이 안에 뜬다
I_SETTLE = 0.8             # 설정 앱이 앞에 뜬 뒤 하위 화면(Wi-Fi 등)이 밀려 들어오는 시간
I_MIN_WAIT = 2.0           # 실행부터 화면을 읽기까지 최소 시간(2026-11-16 iPhone 13에서 2초로 확인)


def _i_front():
    """아이폰 앞에 설정 앱이 떠 있나. WDA가 없거나 읽지 못하면 None(모름)."""
    from . import ios
    try:
        if not ios.wda(start_forward=False, launch=False):
            return None
        info = ios._http("GET", "/wda/activeAppInfo", timeout=3, retry=False).get("value") or {}
    except Exception:  # noqa: BLE001
        return None
    return info.get("bundleId") == I_SETTINGS


def _i_open(page, ready=None, timeout=OPEN_WAIT):
    """설정 앱의 그 화면을 연다. ready(): 화면이 떴으면 참(주면 고정 2초 대신 그때까지만 기다린다).
    ready를 안 주면: WDA가 응답할 때는 설정 앱이 앞에 뜰 때까지 기다리고(안 뜨면 오류), 없으면 2초 기다린다."""
    from . import ios
    d = ios.pick()
    url = "prefs:root=" + page if page else "prefs:root="
    try:
        ios._devicectl("device", "process", "launch", "--device", d["id"], "--terminate-existing",
                       "--payload-url", url, "com.apple.Preferences")
    except RuntimeError as e:
        raise RuntimeError(f"아이폰 설정 화면을 열지 못했습니다: {e}") from None
    strict, t0 = False, time.time()
    if ready is None:
        if _i_front() is None:             # 앞에 뜬 앱을 알 수 없다 → 예전처럼 잠깐 기다린다
            time.sleep(2.0)
            return
        ready, strict = (lambda: _i_front() is True), True
    end = time.time() + timeout
    time.sleep(0.4)
    ok = ready()
    while not ok and time.time() < end:
        time.sleep(0.25)
        ok = ready()
    if strict:
        if not ok:
            raise RuntimeError(f"아이폰 설정 화면을 열라고 보냈지만 {int(timeout)}초 안에 앞에 뜨지 않았습니다 "
                               "→ 잠금이 풀려 있는지 보고 `phone shot -i`로 화면을 확인하세요")
        time.sleep(max(I_SETTLE, t0 + I_MIN_WAIT - time.time()))   # 실기에서 맞춘 2초보다 빨리 끝내지 않는다


def _a_component(name):
    """'pkg/.Act' → 'pkg/pkg.Act'(비교용)."""
    name = name.strip()
    if "/" not in name:
        return name
    p, act = name.split("/", 1)
    return f"{p}/{p}{act}" if act.startswith(".") else f"{p}/{act}"


def _a_open(intent, title, timeout=OPEN_WAIT):
    """안드로이드 설정 화면을 열고, 그 화면이 앞에 뜰 때까지 기다린다(설정 앱을 처음 켜면 1~2초 늦게 뜬다).
    True: 그 화면이 앞에 떴다. False: 같은 앱은 떴지만 그 화면인지 모른다. 다른 앱이 앞이면 오류."""
    from . import adb
    out = _a(f"am start -W -a {intent}")       # -W: 화면이 다 뜰 때까지 기다린 뒤 끝난다
    if "Error" in out:
        raise RuntimeError(out[-200:])
    m = re.search(r"^Activity:\s*(\S+)", out, re.M)
    if not m:                                  # 어떤 화면이 떴는지 알려 주지 않는 폰 → -W가 기다린 것으로 둔다
        return True
    want = _a_component(m.group(1))
    end = time.time() + timeout
    while True:
        now = adb.resumed()
        if now and _a_component(now) == want:
            return True
        if time.time() >= end:
            break
        time.sleep(0.25)
    if now and now.split("/")[0] == want.split("/")[0]:
        return False
    raise RuntimeError(f"{title} 화면을 열라고 보냈지만 {int(timeout)}초 안에 앞에 뜨지 않았습니다 "
                       "→ 잠금이 풀려 있는지 보고 `phone shot -a`로 화면을 확인하세요")


def _i_find(pattern, kind):
    from . import ios
    rx = re.compile(pattern)
    for e in ios.elements():
        if e["type"].endswith(kind) and rx.search(e["label"].replace("‑", "-").replace("\xa0", " ")):
            return e
    return None


def _i_switch(page, pattern):
    def get():
        _i_open(page)
        e = _i_find(pattern, "Switch")
        if not e:
            raise RuntimeError(f"설정 화면에서 '{pattern}' 스위치를 찾지 못했습니다")
        return str(e.get("value")) == "1"

    def put(v):
        from . import ios
        want = onoff(v)
        e = _i_find(pattern, "Switch")
        if not e:
            raise RuntimeError(f"설정 화면에서 '{pattern}' 스위치를 찾지 못했습니다")
        if (str(e.get("value")) == "1") != want:
            ios.tap(e["x"] + e["w"] - 35 if e["w"] > 120 else e["cx"], e["cy"])
            time.sleep(1.2)
    return get, put


def _sliders():
    """설정 화면의 슬라이더 요소 ID들(클래스로 바로 찾는다: 0.1초. 전체 요소 목록은 1~4초)."""
    from . import ios
    if not ios.wda():
        raise RuntimeError("WDA가 응답하지 않습니다(phone/docs/iphone.md의 'WDA' 참고)")
    sid = ios._session()
    found = ios._http("POST", f"/session/{sid}/elements", {"using": "class name", "value": "XCUIElementTypeSlider"})
    return [e.get("ELEMENT") or next(iter(e.values())) for e in (found.get("value") or [])]


def _stale_again(fn, tries=3):
    """설정 앱을 새로 켜는 중에는 WDA가 잠깐 '오래된 요소'(404 stale element)라고 답한다(실기 2026-11-17:
    `get 밝기` 바로 뒤 `set 밝기`가 둘에 한 번 꼴로 실패). 슬라이더를 다시 찾아 tries번까지 한다.
    fn은 처음부터 다시 해도 되는 일(읽기·같은 값으로 끌기)만 넣는다."""
    import urllib.error
    for i in range(tries):
        try:
            return fn()
        except urllib.error.HTTPError as e:
            if e.code != 404 or i == tries - 1:
                raise
            time.sleep(0.5)


def _i_slider(page, index=0, auto_note=None):
    """auto_note: 자동·수동을 말하면 보여 줄 안내(아이폰 자동 밝기는 손쉬운 사용에 있다)."""
    st = {"open": False}           # 바꾼 뒤 다시 읽을 때는 화면을 새로 열지 않는다

    def el():
        from . import ios
        ids = _sliders()
        if len(ids) <= index:
            raise RuntimeError("설정 화면에서 슬라이더를 찾지 못했습니다")
        return f"/session/{ios._session()}/element/{ids[index]}"

    def ready():
        try:
            return len(_sliders()) > index
        except Exception:  # noqa: BLE001  (오래된 요소 404 등: 아직 안 뜬 것으로 본다)
            return False

    def get():
        from . import ios
        if not st["open"]:
            _i_open(page, ready=ready)
            st["open"] = True
        return _stale_again(lambda: ios._http("GET", f"{el()}/attribute/value")["value"])

    def put(v):
        from . import ios
        if auto_note and _word(v) in AUTO | MANUAL:
            raise SystemExit(auto_note)
        n = percent(v)

        def drag():
            e = el()
            # 아이폰 슬라이더를 멀리서 끌면 1~3% 어긋난다(실기 2026-11-17: 80 → 81%, 75 → 77%).
            # 가까이서 같은 값으로 한 번 더 끌면 맞는다(실기 7번 모두 1번 더에 맞음). 많이 어긋나면 그대로 둔다.
            for _ in range(3):
                ios._http("POST", f"{e}/value", {"value": [str(n / 100)]})
                time.sleep(0.8)
                try:
                    got = float(str(ios._http("GET", f"{e}/attribute/value")["value"]).strip().rstrip("%"))
                except (ValueError, TypeError, KeyError):
                    return
                if not 0 < abs(got - n) <= 3:
                    return
        _stale_again(drag)
    return get, put


def _i_appearance():
    def get():
        from . import ios
        ios.wda()
        return ios._http("GET", "/wda/device/info")["value"].get("userInterfaceStyle") == "dark"

    def put(v):
        from . import ios
        ios._http("POST", "/wda/device/appearance", {"name": "dark" if onoff(v) else "light"})
        time.sleep(0.5)
    return get, put


def _i_autolock():
    labels = {30: "30초", 60: "1분", 120: "2분", 180: "3분", 240: "4분", 300: "5분", 0: "안 함"}

    def get():
        from . import ios
        _i_open("DISPLAY&path=AUTOLOCK")
        els = ios.elements()
        ck = next((e for e in els if e["label"] == "checkmark"), None)
        if not ck:
            return "?"
        row = min((e for e in els if e["label"] in labels.values()), key=lambda e: abs(e["cy"] - ck["cy"]), default=None)
        return row["label"] if row else "?"

    def put(v):
        from . import ios
        s = seconds(v)
        if s not in labels:
            raise SystemExit("아이폰 자동 잠금은 30초·1분~5분·안 함만 고를 수 있습니다")
        ios.tap_label("^" + re.escape(labels[s]) + "$")
        time.sleep(0.8)
    return get, put


def _i_volume():
    def get():
        return "?(아이폰은 음량 값을 읽지 못합니다)"

    def put(v):
        from . import ios
        p = percent(v)
        sid = ios._session()
        # 16단계. 끝까지 내린 뒤 원하는 만큼 올린다
        for _ in range(16):
            ios._http("POST", f"/session/{sid}/wda/pressButton", {"name": "volumeDown"})
        for _ in range(round(p * 16 / 100)):
            ios._http("POST", f"/session/{sid}/wda/pressButton", {"name": "volumeUp"})
    return get, put


# ---------------- 표 ----------------
# 키: (제목, 별칭, 값 종류, 안드로이드 (get, put) 또는 None, 아이폰 (get, put) 또는 None)
SETTINGS = {
    "dark": ("다크 모드", "다크모드 다크 야간모드 어두운화면 dark darkmode", "켜기/끄기", _a_dark, _i_appearance),
    "brightness": ("밝기", "밝기 화면밝기 brightness", "0~100% · 자동", _a_brightness,
                   lambda: _i_slider("DISPLAY", auto_note="아이폰 자동 밝기는 설정 › 손쉬운 사용 › 디스플레이 및 텍스트 크기 "
                                                          "맨 아래에서 켜고 끕니다(`phone open 접근성`). 숫자만 바꿀 수 있습니다")),
    "volume": ("미디어 음량", "음량 볼륨 소리 volume", "0~100%", _a_volume, _i_volume),
    "wifi": ("Wi-Fi", "와이파이 wifi 무선랜", "켜기/끄기",
             lambda: _a_flag("cmd wifi status", "cmd wifi set-wifi-enabled enabled", "cmd wifi set-wifi-enabled disabled",
                             truthy=("wifi is enabled",)),
             lambda: _i_switch("WIFI", r"^Wi-?Fi$")),
    "bluetooth": ("블루투스", "블루투스 bluetooth bt", "켜기/끄기",
                  lambda: _a_flag("settings get global bluetooth_on", "cmd bluetooth_manager enable",
                                  "cmd bluetooth_manager disable"),
                  lambda: _i_switch("Bluetooth", r"^Bluetooth$")),
    "airplane": ("비행기 모드", "비행기모드 에어플레인모드 airplane 비행모드", "켜기/끄기",
                 lambda: _a_flag("settings get global airplane_mode_on", "cmd connectivity airplane-mode enable",
                                 "cmd connectivity airplane-mode disable"),
                 lambda: _i_switch("", r"에어플레인|비행기")),
    "data": ("모바일 데이터", "모바일데이터 셀룰러 셀룰러데이터 데이터 lte 5g", "켜기/끄기",
             lambda: _a_flag("settings get global mobile_data", "svc data enable", "svc data disable"),
             lambda: _i_switch("MOBILE_DATA_SETTINGS_ID", r"^셀룰러 데이터$")),
    "location": ("위치", "위치 위치서비스 gps location", "켜기/끄기",
                 lambda: _a_flag("cmd location is-location-enabled", "cmd location set-location-enabled true",
                                 "cmd location set-location-enabled false"),
                 lambda: _i_switch("Privacy&path=LOCATION", r"^위치 서비스$")),
    "timeout": ("화면 꺼짐 시간", "화면꺼짐 화면시간 자동잠금 잠금시간 timeout", "30초·1분·10분·안 함", _a_timeout, _i_autolock),
    "rotate": ("자동 회전", "자동회전 화면회전 rotate", "켜기/끄기", lambda: _a_setting("system", "accelerometer_rotation"), None),
    "font": ("글자 크기", "글자크기 폰트 글꼴크기 font", "0.85~2.0배", lambda: _a_number("system", "font_scale", 0.5, 2.0),
             lambda: _i_slider("DISPLAY&path=TEXT_SIZE")),
    "animation": ("애니메이션", "애니메이션 animation 전환효과", "켜기/끄기", _a_anim, None),
    "stayawake": ("충전 중 화면 켜짐", "화면켜짐 켜짐유지 stayawake", "켜기/끄기",
                  lambda: _a_setting("global", "stay_on_while_plugged_in", on="15"), None),
    "showtaps": ("터치 표시", "터치표시 탭표시 showtaps", "켜기/끄기", lambda: _a_setting("system", "show_touches"), None),
    "24h": ("24시간제", "24시간 24시간제 시간형식", "켜기/끄기", lambda: _a_setting("system", "time_12_24", on="24", off="12"),
            lambda: _i_switch("General&path=DATE_AND_TIME", r"^24시간제$")),
    "battery%": ("배터리 % 표시", "배터리퍼센트 배터리잔량 배터리% battery", "켜기/끄기",
                 lambda: _a_setting("system", "display_battery_percentage"),
                 lambda: _i_switch("BATTERY_USAGE", r"배터리 잔량 표시")),
    "lowpower": ("절전 모드", "절전 절전모드 저전력 저전력모드 lowpower", "켜기/끄기",
                 lambda: _a_setting("global", "low_power"), lambda: _i_switch("BATTERY_USAGE", r"^저전력 모드$")),
    "uiautomation": ("UI 자동화(아이폰)", "ui자동화 uiautomation", "켜기/끄기", None,
                     lambda: _i_switch("DEVELOPER_SETTINGS", r"UI 자동화")),
}

# 설정 화면 열기: (제목, 별칭, 안드로이드 인텐트, 아이폰 prefs:root 값)
PAGES = {
    "settings": ("설정 첫 화면", "설정 세팅 settings", "android.settings.SETTINGS", ""),
    "wifi": ("Wi-Fi", "와이파이 wifi", "android.settings.WIFI_SETTINGS", "WIFI"),
    "bluetooth": ("블루투스", "블루투스 bluetooth", "android.settings.BLUETOOTH_SETTINGS", "Bluetooth"),
    "display": ("디스플레이·밝기", "디스플레이 화면 밝기 display", "android.settings.DISPLAY_SETTINGS", "DISPLAY"),
    "sound": ("소리·진동", "소리 사운드 진동 sound", "android.settings.SOUND_SETTINGS", "Sounds"),
    "battery": ("배터리", "배터리 battery", "android.intent.action.POWER_USAGE_SUMMARY", "BATTERY_USAGE"),
    "data": ("모바일 데이터", "모바일데이터 셀룰러 데이터", "android.settings.DATA_USAGE_SETTINGS", "MOBILE_DATA_SETTINGS_ID"),
    "location": ("위치", "위치 gps", "android.settings.LOCATION_SOURCE_SETTINGS", "Privacy&path=LOCATION"),
    "privacy": ("개인정보·보안", "개인정보 보안 privacy security", "android.settings.SECURITY_SETTINGS", "Privacy"),
    "about": ("휴대전화 정보", "휴대전화정보 폰정보 정보 about 기기정보", "android.settings.DEVICE_INFO_SETTINGS", "General&path=About"),
    "developer": ("개발자 옵션", "개발자 개발자옵션 developer", "android.settings.APPLICATION_DEVELOPMENT_SETTINGS",
                  "DEVELOPER_SETTINGS"),
    "devmode": ("개발자 모드(아이폰)", "개발자모드 devmode", None, "Privacy&path=DEVELOPER_MODE"),
    "vpn": ("VPN·기기 관리", "vpn 기기관리 프로파일 신뢰", "android.settings.VPN_SETTINGS",
            "General&path=ManagedConfigurationList"),
    "datetime": ("날짜·시간", "날짜 시간 date time", "android.settings.DATE_SETTINGS", "General&path=DATE_AND_TIME"),
    "language": ("언어·지역", "언어 지역 language", "android.settings.LOCALE_SETTINGS", "General&path=INTERNATIONAL"),
    "notification": ("알림", "알림 notification", "android.settings.ALL_APPS_NOTIFICATION_SETTINGS", "NOTIFICATIONS_ID"),
    "accessibility": ("접근성·손쉬운 사용", "접근성 손쉬운사용 accessibility", "android.settings.ACCESSIBILITY_SETTINGS",
                      "ACCESSIBILITY"),
    "storage": ("저장 공간", "저장공간 용량 storage", "android.settings.INTERNAL_STORAGE_SETTINGS", "General&path=STORAGE_MGMT"),
    "update": ("소프트웨어 업데이트", "업데이트 update", "android.settings.SYSTEM_UPDATE_SETTINGS",
               "General&path=SOFTWARE_UPDATE_LINK"),
    "apps": ("앱 목록", "앱 애플리케이션 apps", "android.settings.APPLICATION_SETTINGS", None),
    "autoblock": ("보안 위험 자동 차단(삼성)", "자동차단 오토블로커 autoblock", "com.samsung.android.rampart.action.MAIN_SETTING_ACTIVITY",
                  None),
}


def _key(word, table):
    w = str(word).strip().lower().replace(" ", "").replace("-", "")
    if w in table:
        return w
    for k, row in table.items():
        if w in row[1].lower().split() or w == row[0].lower().replace(" ", "").replace("-", ""):
            return k
    for k, row in table.items():           # 앞부분만 맞아도(예: '다크' → 다크 모드)
        if any(a.startswith(w) or w.startswith(a) for a in row[1].lower().split() if len(a) >= 2):
            return k
    raise SystemExit(f"'{word}'는 목록에 없습니다. `phone settings`로 고를 수 있는 이름을 보세요")


def _show(v):
    return "켬" if v is True else "끔" if v is False else (f"{v}%" if isinstance(v, (int, float)) else str(v))


def set_value(word, value, platform):
    """platform: android | ios. '이전 → 지금' 문장을 돌려준다."""
    k = _key(word, SETTINGS)
    title, _, kind, a_fn, i_fn = SETTINGS[k]
    fn = a_fn if platform == "android" else i_fn
    if fn is None:
        raise SystemExit(f"{title}은(는) {'안드로이드' if platform == 'android' else '아이폰'}에서 바꿀 수 없습니다")
    get, put = fn()
    before = get()
    put(value)
    time.sleep(0.6)
    after = get()
    return f"{title}: {_show(before)} → {_show(after)}"


def get_value(word, platform):
    k = _key(word, SETTINGS)
    title, _, _, a_fn, i_fn = SETTINGS[k]
    fn = a_fn if platform == "android" else i_fn
    if fn is None:
        raise SystemExit(f"{title}은(는) 이 폰에서 읽을 수 없습니다")
    return f"{title}: {_show(fn()[0]())}"


def open_page(word, platform, app_pkg=None):
    if app_pkg:            # 앱 정보 화면(권한·저장공간·강제 종료)
        if platform == "android":
            _a(f"am start -W -a android.settings.APPLICATION_DETAILS_SETTINGS -d package:{app_pkg}")
            return "앱 정보 화면을 열었습니다"
        raise SystemExit("아이폰은 앱별 설정 화면 바로가기를 지원하지 않습니다. `phone open 설정` 뒤 '앱'에서 찾습니다")
    k = _key(word, PAGES)
    title, _, intent, pref = PAGES[k]
    if platform == "android":
        if not intent:
            raise SystemExit(f"{title}은(는) 아이폰 전용입니다")
        if not _a_open(intent, title):
            return f"{title} 화면 열기를 보냈습니다(설정 앱은 앞에 떴지만 그 화면인지는 확인하지 못했습니다 → `phone shot -a`로 보세요)"
    else:
        if pref is None:
            raise SystemExit(f"{title}은(는) 안드로이드 전용입니다")
        _i_open(pref)
    return f"{title} 화면을 열었습니다"


def listing():
    rows = []
    for k, (title, alias, kind, a, i) in SETTINGS.items():
        rows.append({"kind": "set", "key": k, "title": title, "alias": alias.split(), "value": kind,
                     "android": a is not None, "ios": i is not None})
    for k, (title, alias, intent, pref) in PAGES.items():
        rows.append({"kind": "open", "key": k, "title": title, "alias": alias.split(),
                     "android": intent is not None, "ios": pref is not None})
    return rows

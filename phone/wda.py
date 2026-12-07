"""이 맥 전용 WebDriverAgent(WDA): 만들기(서명)·설치·실행.

- 한 아이폰에 WDA가 여러 개 있어도 된다(다른 맥이 깐 것은 그대로 둔다). 이 맥은 자기 번들 ID만 쓴다:
  kr.phonetest.w<팀 ID 해시 8자리>.WebDriverAgentRunner — 팀 ID는 출력·기록하지 않는다.
- 팀: Xcode에 로그인된 Apple 계정의 팀(유료 우선, 무료 개인 팀은 7일마다 다시 서명·폰 한 대에 3개까지).
  여러 개면 환경변수 PHONE_WDA_TEAM(팀 ID)로 고른다.
- 처음 한 번 만들고(build-for-testing, 2~5분), 다음부터는 실행만 한다(test-without-building, 10~30초).
  실행한 xcodebuild가 살아 있는 동안 폰의 WDA가 돈다(맥이 잠자기·재부팅하면 다시 실행).
- 아이폰은 UI 자동화를 한 번에 하나만 돌린다. 다른 맥이 같은 폰에서 WDA를 돌리면 서로 끊긴다.

- 서명 기간: 무료 개인 팀은 7일, 유료 팀은 1년. 연결된 폰에 깔린 프로필(phone_expiry), 못 읽으면 만든 WDA 안의
  embedded.mobileprovision에서 끝나는 날을 읽어 페이지에 남은 날과 권장 재설치일(끝나기 전 마지막 영업일,
  workdays.py)을 보여 주고(profile_info), 끝났으면 띄울 때 저절로 다시 만든다(start). 미리 하려면 renew.

- 띄우기(start)·다시 만들기(renew)는 한 번에 하나만 한다(~/.cache/phone-test/wda.lock). 다른 작업이 하는 중이면 Busy.
  다시 만들기는 폰을 쓰는 명령(go·login 등)이 도는 동안에도 Busy(그 명령이 쓰는 WDA를 끄지 않는다).
- renew는 예전 결과물을 Products.bak으로 옮겨 두고 만든다. 만들기가 실패하면 되돌려 쓰던 WDA를 그대로 쓴다.

xcodebuild 출력은 ~/.cache/phone-test/logs/wda-xcodebuild.log 에 남는다(로그 묶음에 들어간다).
"""
import contextlib, fcntl, glob, hashlib, json, os, plistlib, re, shutil, signal, subprocess, threading, time

HOME = os.path.expanduser("~")
CACHE = os.path.join(HOME, ".cache", "phone-test")
DD = os.path.join(CACHE, "wda-dd")
PIDF = os.path.join(CACHE, "wda-run.pid")
LOG = os.path.join(CACHE, "logs", "wda-xcodebuild.log")
LOCKF = os.path.join(CACHE, "wda.lock")
DEVICE_PORT = 8100
SOON_DAYS = 2          # 서명이 이만큼(일) 남았거나 덜 남았으면 '곧 끝남'(페이지·CLI·점검이 같은 값을 쓴다)
BUSY_MSG = "아이폰 조종 앱(WDA)을 다른 작업이 만지는 중입니다. 끝난 뒤 다시 하세요"
LOCK_GRACE = 0.3       # 잠금이 잠깐(들여다보기) 잡혀 있으면 이만큼(초)은 기다린다


class NeedPerson(RuntimeError):
    """사람이 폰·맥에서 해야 풀리는 실패(신뢰·UI 자동화·잠금·Xcode 계정)."""


class Busy(RuntimeError):
    """다른 명령·페이지가 WDA를 띄우거나 다시 만드는 중."""


_held = {"fd": None, "depth": 0, "owner": None}
_guard = threading.Lock()


@contextlib.contextmanager
def lock():
    """WDA 띄우기·다시 만들기 잠금(기다리지 않음). 다른 프로세스·스레드가 쥐고 있으면 Busy.
    같은 스레드 안에서는 겹쳐 써도 된다(renew 안의 start)."""
    me = threading.get_ident()
    with _guard:
        mine = _held["depth"] > 0 and _held["owner"] == me
        if mine:
            _held["depth"] += 1
    if not mine:
        os.makedirs(os.path.dirname(LOCKF), exist_ok=True)
        fd = os.open(LOCKF, os.O_RDWR | os.O_CREAT, 0o600)
        end = time.time() + LOCK_GRACE           # busy()가 잠깐 들여다보는 순간과 겹쳐도 Busy로 잘못 멈추지 않게
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.time() >= end:
                    os.close(fd)
                    raise Busy(BUSY_MSG) from None
                time.sleep(0.05)
        with _guard:
            _held.update(fd=fd, depth=1, owner=me)
    try:
        yield
    finally:
        with _guard:
            _held["depth"] -= 1
            fd = _held["fd"] if _held["depth"] == 0 else None
            if fd is not None:
                _held.update(fd=None, owner=None)
        if fd is not None:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            finally:
                os.close(fd)


def busy():
    """다른 프로세스·스레드가 WDA를 띄우거나 다시 만드는 중이면 True(잠그지 않고 들여다보기만 한다).
    같은 스레드가 쥐고 있으면 False(renew 안에서 부르는 경우)."""
    with _guard:
        if _held["depth"] > 0:
            return _held["owner"] != threading.get_ident()
    if not os.path.exists(LOCKF):
        return False
    try:
        fd = os.open(LOCKF, os.O_RDONLY)
    except OSError:
        return False
    try:
        for i in range(3):                       # 다른 명령이 들여다보는 순간과 겹친 것은 Busy가 아니다
            try:
                fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
                fcntl.flock(fd, fcntl.LOCK_UN)
                return False
            except OSError:
                if i < 2:
                    time.sleep(0.1)
        return True
    finally:
        os.close(fd)


PHONE_BUSY_MSG = ("폰을 쓰는 명령(go·login 등)이 도는 중이라 WDA를 다시 설치하지 않았습니다. "
                  "그 명령이 끝난 뒤 다시 하세요")


def _phone_busy():
    """다른 명령(go·login·launch 등)이 폰을 쓰는 중인가. onboard가 알려 준다(없거나 실패하면 False)."""
    try:
        from . import onboard
        fn = getattr(onboard, "phone_is_busy", None) or getattr(onboard, "phone_in_use", None)
        return bool(fn and fn())
    except Exception:  # noqa: BLE001
        return False


def project():
    """Appium XCUITest 드라이버에 들어 있는 WDA 프로젝트."""
    pats = [os.path.join(HOME, ".appium/node_modules/appium-xcuitest-driver/node_modules/appium-webdriveragent/WebDriverAgent.xcodeproj"),
            os.path.join(HOME, ".appium/node_modules/appium-webdriveragent/WebDriverAgent.xcodeproj")]
    for p in pats:
        if os.path.isdir(p):
            return p
    hit = glob.glob(os.path.join(HOME, ".appium/node_modules/**/WebDriverAgent.xcodeproj"), recursive=True)
    return hit[0] if hit else None


PREFS = ("com.apple.dt.Xcode.plist", "com.apple.dt.xcodebuild.plist")


def _prefs(name):
    try:
        import plistlib
        with open(os.path.join(HOME, "Library/Preferences", name), "rb") as f:
            return plistlib.load(f)
    except Exception:  # noqa: BLE001  (없거나 읽을 수 없음)
        return {}


def teams():
    """Xcode 계정의 팀 [(팀 ID, 유료?)]. 팀 ID는 이 함수 밖으로 출력하지 않는다.
    Xcode 26은 계정을 넣어도 프로젝트에서 팀을 한 번 고르기 전에는 팀 목록을 저장하지 않을 수 있어
    xcodebuild 쪽 설정도 함께 본다(실기 2026-11-20)."""
    seen, res = set(), []
    for name in PREFS:
        data = _prefs(name).get("IDEProvisioningTeamByIdentifier") or {}
        for ts in (data.values() if isinstance(data, dict) else []):
            for t in ts or []:
                tid = t.get("teamID") if isinstance(t, dict) else None
                if tid and tid not in seen:
                    seen.add(tid)
                    res.append((tid, not t.get("isFreeProvisioningTeam")))
    return res


def no_team_msg():
    if accounts():
        return ("Xcode에 Apple 계정은 있지만 팀이 아직 없습니다. Xcode 26은 프로젝트에서 팀을 한 번 골라야 저장합니다: "
                "`phone wda open`으로 조종 앱 프로젝트를 열고 TARGETS 'WebDriverAgentRunner' › 'Signing & Capabilities' › "
                "'Team'에서 내 이름(Personal Team)을 고르세요")
    return ("Xcode에 Apple 계정이 없습니다. Xcode 설정 › Apple Accounts에서 Apple 계정을 넣어 주세요(WDA 서명에 필요). "
            "이미 넣었는데도 이 말이 나오면 Xcode 26이라 팀을 한 번 골라야 합니다: `phone wda open` › 'Signing & Capabilities' › 'Team'")


def accounts():
    """Xcode에 넣은 Apple 계정 수(개수만 본다. 이메일은 읽어 내보내지 않는다)."""
    lists = _prefs(PREFS[0]).get("DVTDeveloperAccountManagerAppleIDLists") or {}
    try:
        return sum(len(v or []) for v in lists.values())
    except (AttributeError, TypeError):
        return 0


def open_project():
    """팀을 고르도록 WDA 프로젝트를 Xcode로 연다. 열었으면 True."""
    proj = project()
    if not proj:
        return False
    return subprocess.run(["open", "-a", "Xcode", proj], capture_output=True, timeout=30).returncode == 0


def team():
    """서명할 팀 ID: `phone wda team <번호>`로 고른 팀(설정에는 해시만) → PHONE_WDA_TEAM → 유료 팀 → 첫 팀."""
    ts = teams()
    try:
        from . import config
        key = config.load().get("wda_team")
    except Exception:  # noqa: BLE001
        key = None
    if key:
        got = next((t for t, _ in ts if hashlib.sha1(t.encode()).hexdigest()[:8] == key), None)
        if got:
            return got
    want = os.environ.get("PHONE_WDA_TEAM")
    if want:
        return want
    if not ts:
        raise NeedPerson(no_team_msg())
    paid = [t for t, p in ts if p]
    return (paid or [ts[0][0]])[0]


def team_kind():
    try:
        t = team()
    except NeedPerson:
        return None
    return "유료" if dict(teams()).get(t, True) else "무료 개인"


def bundle(team_id=None):
    h = hashlib.sha1((team_id or team()).encode()).hexdigest()[:8]
    return f"kr.phonetest.w{h}.WebDriverAgentRunner"


def runner_id(team_id=None):
    return bundle(team_id) + ".xctrunner"


def xctestrun():
    """이 맥이 만든 실행 파일(.xctestrun) 중 지금 팀 번들과 맞는 최신 것."""
    want = runner_id()
    best = None
    for f in glob.glob(os.path.join(DD, "Build", "Products", "*.xctestrun")):
        try:
            with open(f, "rb") as fp:
                p = plistlib.load(fp)
        except (OSError, ValueError, plistlib.InvalidFileException):
            continue
        blob = json.dumps(p, default=str)
        if want in blob and (not best or os.path.getmtime(f) > os.path.getmtime(best)):
            best = f
    return best


def built_before():
    """이 맥이 WDA를 만든 적이 있나(지금 팀 것이 아니어도). 팀을 바꾼 뒤 '처음 만들기'와 '다시 만들기'를 가른다."""
    return bool(glob.glob(os.path.join(DD, "Build", "Products", "*.xctestrun")))


def _app_id(app):
    """러너 앱의 번들 ID(Info.plist). 읽지 못하면 None."""
    try:
        with open(os.path.join(app, "Info.plist"), "rb") as fp:
            return plistlib.load(fp).get("CFBundleIdentifier")
    except (OSError, ValueError, AttributeError, plistlib.InvalidFileException):
        return None


def runner_app():
    """이 맥이 지금 팀으로 만든 WDA 러너 앱(폰에 깔리는 것). 없으면 None.
    팀을 바꿨으면 예전 팀 앱의 서명 기간을 보여 주지 않는다(번들 ID를 읽지 못하면 그대로 쓴다)."""
    hits = glob.glob(os.path.join(DD, "Build", "Products", "*-iphoneos", "WebDriverAgentRunner-Runner.app"))
    ids = {h: _app_id(h) for h in hits}
    if any(ids.values()):
        try:
            want = runner_id()
        except NeedPerson:
            want = None
        if want:
            hits = [h for h in hits if ids[h] in (None, want)]
    return max(hits, key=os.path.getmtime) if hits else None


def _profile(path):
    """.mobileprovision → dict(서명된 plist를 풀어 읽는다)."""
    out = subprocess.run(["security", "cms", "-D", "-i", path], capture_output=True, timeout=15).stdout
    return plistlib.loads(out) if out else {}


def phone_profiles(udid):
    """폰에 설치된 프로비저닝 프로필 목록(pymobiledevice3 provision list). 못 읽으면 []."""
    from . import ios
    try:
        out = subprocess.run([ios.PMD, "provision", "list", "--udid", udid], capture_output=True, text=True,
                             timeout=30).stdout
        data = json.loads(out or "[]")
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    return data if isinstance(data, list) else []


def _utc_ts(v):
    import datetime as dt
    if isinstance(v, dt.datetime):
        d = v
    else:
        d = dt.datetime.fromisoformat(str(v).replace("Z", ""))
    if d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    return d.timestamp()


def phone_expiry(udid, profiles=None):
    """연결된 폰에 깔린 이 맥 WDA의 서명이 끝나는 시각(epoch 초). 이 맥 WDA 서명이 폰에 없으면 None.
    맥에서 만든 WDA 안 프로필(UUID)이 폰에 있으면 그것, 없으면 이 맥 팀·번들에 맞는 프로필 중 가장 늦게 끝나는 것."""
    import fnmatch
    try:
        rid = runner_id()
    except Exception:  # noqa: BLE001  (Xcode 계정이 없으면 이 맥 WDA를 알 수 없다)
        return None
    if not rid:
        return None
    mine, team = None, None
    app = runner_app()
    if app and os.path.exists(os.path.join(app, "embedded.mobileprovision")):
        try:
            p = _profile(os.path.join(app, "embedded.mobileprovision"))
            mine, team = p.get("UUID"), (p.get("TeamIdentifier") or [None])[0]
        except (OSError, ValueError, subprocess.SubprocessError, plistlib.InvalidFileException):
            pass
    hits = []
    for p in (profiles if profiles is not None else phone_profiles(udid)):
        appid = str((p.get("Entitlements") or {}).get("application-identifier") or "")
        pteam, _, pattern = appid.partition(".")
        if not pattern or (team and pteam != team) or not fnmatch.fnmatchcase(rid, pattern):
            continue
        try:
            exp = _utc_ts(p["ExpirationDate"])
        except (KeyError, ValueError, TypeError):
            continue
        if mine and str(p.get("UUID", "")).lower() == str(mine).lower():
            return exp
        hits.append(exp)
    return max(hits) if hits else None


def profile_info(now=None, udid=None):
    """WDA 서명 기간 {expires(초), days(남은 날, 소수), free(무료 7일 팀?), soon, source, renewDay·renewText·notice·due}.
    udid를 주면 그 폰에 실제로 깔린 서명(source='phone')을, 못 읽으면 맥에서 만든 WDA(source='mac')를 쓴다.
    soon: SOON_DAYS일 이하이거나 권장 재설치일(끝나기 전 마지막 영업일)이 됐을 때. 아직 안 만들었으면 None."""
    app = runner_app()
    if not app or not os.path.exists(os.path.join(app, "embedded.mobileprovision")):
        return None
    try:
        p = _profile(os.path.join(app, "embedded.mobileprovision"))
        exp = p["ExpirationDate"].replace(tzinfo=__import__("datetime").timezone.utc).timestamp()
    except (OSError, ValueError, KeyError, AttributeError, subprocess.SubprocessError, plistlib.InvalidFileException):
        return None
    ttl = int(p.get("TimeToLive") or 0)
    info = with_expiry({"free": 0 < ttl <= 7, "ttl": ttl, "source": "mac"}, exp, now)
    if udid:
        pe = phone_expiry(udid)
        if pe:
            info = with_expiry({**info, "source": "phone"}, pe, now)
    return info


PHONES_F = os.path.join(CACHE, "wda-phones.json")   # 이 맥 WDA를 깐 폰들의 서명 기한(폰을 빼도 기한을 안내하려고)


def _phone_key(udid):
    """기록에 남기는 폰 키(UDID 대신 해시 8자리). UDID·기기 이름은 파일에 쓰지 않는다."""
    return hashlib.sha1(str(udid).encode()).hexdigest()[:8]


def _load_phones():
    try:
        with open(PHONES_F, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def phone_wdas(raw_apps, profiles, now=None):
    """폰에 깔린 WDA마다(이 맥 것·다른 맥 것) 서명 기한. 여러 맥이 각자 Xcode 계정으로 같은 폰을 쓸 수 있다.
    WDA 번들 ID kr.phonetest.w<팀 해시>에서 팀 해시를 읽고, 폰의 프로필 중 같은 팀(해시)·번들에 맞는 것의 기한을 쓴다.
    → [{team: 팀 해시, mine, expires(None이면 못 읽음), free}] (팀 ID 원문은 쓰지 않는다)"""
    import fnmatch
    try:
        mine = bundle_hash()
    except Exception:  # noqa: BLE001
        mine = None
    out = []
    for a in raw_apps:
        bid = a.get("bundleIdentifier", "")
        m = re.match(r"kr\.phonetest\.w([0-9a-f]{8})\.WebDriverAgentRunner\.xctrunner$", bid)
        if not m:
            continue
        h, best, ttl = m.group(1), None, 0
        for p in profiles:
            appid = str((p.get("Entitlements") or {}).get("application-identifier") or "")
            pteam, _, pattern = appid.partition(".")
            if not pattern or hashlib.sha1(pteam.encode()).hexdigest()[:8] != h or not fnmatch.fnmatchcase(bid, pattern):
                continue
            try:
                exp = _utc_ts(p["ExpirationDate"])
            except (KeyError, ValueError, TypeError):
                continue
            if best is None or exp > best:
                best, ttl = exp, int(p.get("TimeToLive") or 0)
        out.append({"team": h, "mine": h == mine, "expires": best, "free": 0 < ttl <= 7})
    return sorted(out, key=lambda x: (not x["mine"], x["expires"] or 0))


def bundle_hash():
    """이 맥(지금 팀)의 WDA 번들 해시 8자리."""
    m = re.match(r"kr\.phonetest\.w([0-9a-f]{8})\.", runner_id())
    return m.group(1) if m else None


def _device_apps(d):
    from . import ios
    return ios._devicectl("device", "info", "apps", "--device", d["id"], "--include-all-apps").get("apps", [])


def _runners(raw):
    """폰 앱 목록 → (이 맥 WDA가 있나, 다른 맥 WDA 개수)."""
    try:
        mine = runner_id()
    except Exception:  # noqa: BLE001
        mine = None
    rs = [a.get("bundleIdentifier", "") for a in raw
          if a.get("bundleIdentifier", "").endswith(".xctrunner") and "WebDriverAgent" in (a.get("name") or "")]
    return (mine in rs), len([r for r in rs if r != mine])


def _with_left(w, now=None):
    """다른 맥 WDA 한 줄: 남은 날(못 읽으면 None)."""
    now = now or time.time()
    return {**w, "days": round((w["expires"] - now) / 86400, 2) if w.get("expires") else None}


def scan_phones(devices, now=None, apps_of=None, profiles_of=None):
    """USB로 꽂힌 아이폰마다 깔린 이 맥 WDA 서명 기한을 읽어 기록한다.
    돌려주는 값: {on: 기한을 읽은 폰 키, missing: 이 맥 WDA가 없는 폰 [{key, model, os, others}], ids: 키 → 기기 ID}.
    ids(기기 ID)는 페이지 서버 메모리에서만 쓰고 파일에는 쓰지 않는다. 이 맥 WDA가 없어진 폰의 기록은 지운다."""
    now = now or time.time()
    apps_of = apps_of or _device_apps
    profiles_of = profiles_of or phone_profiles
    known, on, missing, ids = _load_phones(), [], [], {}
    for d in devices:
        if d.get("transport") != "wired" or not d.get("paired") or not d.get("udid"):
            continue
        key = _phone_key(d["udid"])
        ids[key] = d.get("id") or d["udid"]
        profs = profiles_of(d["udid"])
        try:
            raw = apps_of(d)
        except Exception:  # noqa: BLE001  (앱 목록을 못 읽으면 다른 맥 WDA는 모르고, '없음'으로 단정하지 않는다)
            raw = None
        wdas = [{k: v for k, v in w.items() if k != "mine"} for w in phone_wdas(raw or [], profs, now) if not w["mine"]]
        exp = phone_expiry(d["udid"], profiles=profs)
        if exp:
            known[key] = {"model": d.get("model") or "아이폰", "os": d.get("os") or "", "expires": exp, "seen": now,
                          "others": wdas}
            on.append(key)
            continue
        known.pop(key, None)
        if raw is None:
            continue
        mine, others = _runners(raw)
        if not mine:
            missing.append({"key": key, "model": d.get("model") or "아이폰", "os": d.get("os") or "", "others": others,
                            "otherWdas": [_with_left(w, now) for w in wdas]})
    known = {k: v for k, v in known.items() if v.get("expires", 0) > now - 30 * 86400}   # 끝난 지 30일 넘으면 잊는다
    try:
        os.makedirs(CACHE, exist_ok=True)
        with open(PHONES_F, "w", encoding="utf-8") as f:
            json.dump(known, f, ensure_ascii=False, indent=1)
    except OSError:
        pass
    return {"on": on, "missing": missing, "ids": ids}


def phones(info, connected=(), now=None):
    """기록된 폰마다 info(맥 WDA의 팀·무료 여부)에 그 폰의 기한을 얹은 목록. 급한(먼저 끝나는) 순."""
    out = []
    for key, v in _load_phones().items():
        x = with_expiry({**info, "source": "phone"}, v["expires"], now)
        out.append({**x, "key": key, "model": v.get("model") or "아이폰", "os": v.get("os") or "",
                    "connected": key in connected, "otherWdas": [_with_left(w, now) for w in v.get("others") or []]})
    return sorted(out, key=lambda x: x["expires"])


def with_expiry(info, exp, now=None):
    """끝나는 시각(exp)으로 남은 날·곧 끝남·권장 재설치일을 다시 계산한 info."""
    from . import workdays
    now = now or time.time()
    days = round((exp - now) / 86400, 2)
    plan = workdays.renew_plan(exp, now)
    return {**info, "expires": exp, "days": days, "soon": days <= SOON_DAYS or plan["due"],
            "renewDay": plan["day"], "renewText": plan["text"], "notice": plan["notice"], "due": plan["due"]}


def expiry_text(info):
    """페이지·점검표에 쓰는 한 줄."""
    if not info:
        return ""
    if info["days"] <= 0:
        return "서명 기간이 끝났습니다(다음에 아이폰을 쓸 때 AI가 다시 설치)"
    left = f"{int(info['days'])}일" if info["days"] >= 1 else f"{max(1, int(info['days'] * 24))}시간"
    plan = ""
    if info.get("renewText") and (info.get("notice") or info.get("due")):
        plan = (" · 오늘 다시 설치하세요" if info["renewText"] == "오늘" else
                f" · {info['renewText']}에 다시 설치하세요") + "(끊기기 전 평일)"
    return f"서명 {left} 남음" + plan + (" · 무료 계정은 7일마다 다시 설치" if info["free"] else "")


def _clear_build(log=print):
    """다시 서명하게 만든 결과물을 지운다. 무료 팀이면 이 WDA 전용 프로필(캐시)도 지워 Xcode가 새 7일짜리를 받게 한다.
    유료 팀의 와일드카드(*) 프로필이나 다른 앱의 프로필은 건드리지 않는다."""
    want = runner_id()
    for d in (os.path.join(HOME, "Library/Developer/Xcode/UserData/Provisioning Profiles"),
              os.path.join(HOME, "Library/MobileDevice/Provisioning Profiles")):
        for f in glob.glob(os.path.join(d, "*.mobileprovision")):
            try:
                ent = _profile(f).get("Entitlements") or {}
            except (OSError, ValueError, subprocess.SubprocessError, plistlib.InvalidFileException):
                continue
            appid = str(ent.get("application-identifier", ""))
            if appid.endswith("." + want):          # 정확히 이 맥 WDA의 것만(와일드카드 *는 해당 없음)
                os.remove(f)
    shutil.rmtree(os.path.join(DD, "Build", "Products"), ignore_errors=True)


_run = {"pos": None}       # 이번 실행이 로그에 쓰기 시작한 자리(앞선 실행의 오류 문구로 원인을 잘못 짚지 않게)


def _log_open():
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    f = open(LOG, "a", encoding="utf-8")
    _run["pos"] = f.tell()
    f.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n")
    f.flush()
    return f


def _tail(n=12000):
    """로그 끝 n바이트. 이번 실행이 쓴 부분만(그 앞은 읽지 않는다)."""
    try:
        size = os.path.getsize(LOG)
        with open(LOG, "rb") as f:
            f.seek(max(0, size - n, min(_run["pos"] or 0, size)))
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


# xcodebuild 출력 → 사람이 할 일(쉬운 말). 위에서부터 먼저 맞는 것. 키는 글자(대소문자 무시) 또는 정규식.
HINTS = [
    (("profile has not been explicitly trusted", "not trusted", "invalid code signature, inadequate entitlements"),
     True, "폰에서 이 맥의 WDA를 '신뢰'해야 합니다: 설정 › 일반 › VPN 및 기기 관리 › 개발자 앱 › 신뢰"),
    (("Timed out while enabling automation mode",),
     True, "아이폰 잠금을 풀고 화면을 켜 둔 채 다시 하세요. 잠금이 풀려 있었는데도 같으면 설정 › 개발자 › 'UI 자동화 활성화'를 켜세요"),
    (("Enable UI Automation", "UI Automation", "automation mode"),
     True, "폰에서 설정 › 개발자 › 'UI 자동화 활성화'를 켜야 합니다"),
    (("is locked", "passcode", "Unlock"),
     True, "아이폰 잠금을 풀어 주세요(화면이 켜진 채로 두면 됩니다)"),
    (("Developer Mode", "developer mode is disabled"),
     True, "폰에서 설정 › 개인정보 보호 및 보안 › 개발자 모드를 켜야 합니다"),
    (("No Account for Team", "No accounts", "requires a development team", "Signing for"),
     True, "Xcode에 Apple 계정을 넣거나 다시 로그인해야 합니다(Xcode 설정 › Accounts)"),
    (("errSecInternalComponent", "User interaction is not allowed", "unable to build chain"),
     True, "맥 키체인이 서명 키 사용을 막았습니다. 맥에 뜬 '키체인 접근' 창에서 맥 암호를 넣고 '항상 허용'을 누른 뒤 다시 하세요"),
    ((re.compile(r"provisioning profile[^\n]{0,300}?expired", re.I),
      re.compile(r"(signing|development) certificate[^\n]{0,200}?(expired|revoked|no longer valid)", re.I)),
     True, "Apple 서명이 끝났습니다. Xcode 설정 › Accounts에서 Apple 계정에 다시 로그인한 뒤 `phone wda renew`를 한 번만 하세요"),
    (("Maximum number of apps", "maximum number of installed apps"),
     True, "폰에 넣을 수 있는 앱 수(무료 개인 계정은 3개)가 찼습니다. 폰에서 앱을 직접 지우지 말고 담당자에게 알려 주세요(유료 팀 계정을 넣으면 풀립니다)"),
    (("is busy", "Making iPhone ready", "Copying shared cache"),
     True, "아이폰을 개발용으로 준비하는 중입니다(처음 한 번 2~10분). 잠금을 풀고 케이블을 꽂아 둔 채 기다렸다가 다시 하세요"),
    (("is not supported by this version of Xcode", "not installed. To use with Xcode"),
     True, "Xcode가 이 아이폰 iOS보다 오래됐습니다. App Store에서 Xcode를 업데이트하세요"),
    (("Your team has no devices", "No profiles for '", "Team Agent", "not permitted to register"),
     True, "Xcode에 넣은 팀 계정으로는 이 아이폰을 등록할 수 없습니다. 담당자에게 기기 등록을 부탁하거나, "
           "Xcode 설정 › Accounts에 개인 Apple 계정을 넣고 그 팀으로 하세요"),
    (("Unable to find a destination", "not connected", "is not available"),
     False, "아이폰이 맥에 연결돼 있지 않거나 준비가 안 됐습니다(케이블·신뢰 확인)"),
]


def explain(text):
    """xcodebuild 출력 → (사람 일인가, 쉬운 설명) 또는 None."""
    low = text.lower()
    for keys, human, msg in HINTS:
        if any(k.search(text) if hasattr(k, "search") else k.lower() in low for k in keys):
            return human, msg
    return None


def build(udid, os_version="", timeout=1200, log=print):
    """이 맥 팀으로 WDA를 만든다(설치는 실행할 때). 성공하면 xctestrun 경로."""
    proj = project()
    if not proj:
        raise RuntimeError("아이폰을 조종할 준비(조종 앱 만들기 도구)가 아직 없습니다. 연결 준비 페이지에서 '한 번에 설치'를 누르거나 `phone onboard --fix`를 실행하세요")
    t = team()
    args = ["xcodebuild", "build-for-testing", "-allowProvisioningUpdates", "-allowProvisioningDeviceRegistration",
            "-project", proj, "-scheme", "WebDriverAgentRunner", "-derivedDataPath", DD,
            "-destination", f"id={udid}", f"DEVELOPMENT_TEAM={t}", "CODE_SIGN_IDENTITY=Apple Development",
            "CODE_SIGN_STYLE=Automatic", f"PRODUCT_BUNDLE_IDENTIFIER={bundle(t)}",
            "GCC_TREAT_WARNINGS_AS_ERRORS=0", "COMPILER_INDEX_STORE_ENABLE=NO"]
    m = re.match(r"(\d+)\.(\d+)", os_version or "")
    if m:
        args.append(f"IPHONEOS_DEPLOYMENT_TARGET={m.group(1)}.{m.group(2)}")
    log(f"이 맥 전용 WDA를 만듭니다({team_kind()} 팀 서명, 처음 한 번 2~5분)…")
    log("맥 키체인 창이 뜨면 맥 로그인 암호를 넣고 '항상 허용'을 누르세요(서명에 쓰는 인증서를 쓰도록 허락하는 창입니다)")
    from . import osguide
    f = _log_open()
    try:
        with osguide.watching("아이폰 조종 앱(WebDriverAgent) 서명", signing=True):   # 키체인 창이 뜨면 맥 화면 카드로 알린다
            p = subprocess.run(args, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"WDA 만들기가 {timeout // 60}분 안에 끝나지 않았습니다. 인터넷 연결을 보고 다시 해 보세요(계속되면 로그 내려받기)")
    finally:
        f.close()
    run = xctestrun()
    if p.returncode != 0 or not run:
        hint = explain(_tail())
        if hint and hint[0]:
            raise NeedPerson(hint[1])
        raise RuntimeError("WDA를 만들지 못했습니다" + (f": {hint[1]}" if hint else "(자세한 내용은 페이지 위 '로그 내려받기'로 보내 주세요)"))
    return run


def running():
    try:
        with open(PIDF) as f:
            pid = int(f.read().strip())
        os.kill(pid, 0)
        return pid
    except (OSError, ValueError):
        return None


def stop():
    pid = running()
    if pid:
        try:
            os.killpg(pid, signal.SIGTERM)
        except OSError:
            pass
    try:
        os.unlink(PIDF)
    except OSError:
        pass


def renew(udid, os_version="", ready=None, log=print):
    """서명을 새로 받아 다시 만들고 폰에 설치·실행한다(무료 계정 7일마다). 새 서명 정보를 돌려준다.
    만들기 전에 쓰던 결과물을 Products.bak으로 옮겨 두고, 만들기가 실패하면 되돌린다(쓰던 WDA는 남는다)."""
    with lock():
        if _phone_busy():                         # go·login이 쓰는 WDA를 끄면 그 명령이 중간에 끊긴다(비밀번호 입력 중 등)
            raise Busy(PHONE_BUSY_MSG)
        stop()
        prod = os.path.join(DD, "Build", "Products")
        bak = prod + ".bak"
        shutil.rmtree(bak, ignore_errors=True)
        if os.path.isdir(prod):
            os.rename(prod, bak)
        try:
            _clear_build(log)
            build(udid, os_version, log=log)
        except BaseException:
            if os.path.isdir(bak):
                shutil.rmtree(prod, ignore_errors=True)
                os.rename(bak, prod)
            raise
        shutil.rmtree(bak, ignore_errors=True)
        start(udid, os_version, ready=ready, log=log)
        return profile_info()


def start(udid, os_version="", ready=None, wait=120, log=print):
    """WDA를 폰에서 띄운다(없거나 팀이 바뀌었으면 먼저 만든다). ready(): 응답하면 참인 함수.
    서명 기간이 끝났으면 먼저 다시 만든다(무료 계정 7일). 다른 작업이 띄우는 중이면 Busy."""
    with lock():
        return _start(udid, os_version, ready, wait, log)


def _start(udid, os_version, ready, wait, log):
    info = profile_info()
    if xctestrun() and info and info["days"] <= 0:
        log("WDA 서명 기간이 끝나 새로 만듭니다(2~5분)…")
        _clear_build(log)
    run = xctestrun() or build(udid, os_version, log=log)
    stop()
    f = _log_open()
    env = dict(os.environ, USE_PORT=str(DEVICE_PORT), WDA_PRODUCT_BUNDLE_IDENTIFIER=bundle())
    p = subprocess.Popen(["xcodebuild", "test-without-building", "-xctestrun", run, "-destination", f"id={udid}"],
                         stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env, start_new_session=True)
    f.close()
    with open(PIDF, "w") as fp:
        fp.write(str(p.pid))
    end = time.time() + wait
    while time.time() < end:
        time.sleep(2)
        if ready and ready():
            return True
        if p.poll() is not None:              # xcodebuild가 끝났다 = 실패
            break
    hint = explain(_tail(6000))
    if p.poll() is None:
        stop()
    if hint and hint[0]:
        raise NeedPerson(hint[1])
    raise RuntimeError("WDA를 띄우지 못했습니다" + (f": {hint[1]}" if hint else "(자세한 내용은 페이지 위 '로그 내려받기'로 보내 주세요)"))

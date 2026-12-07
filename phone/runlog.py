"""문제를 바로 확인하고 고치기 위한 기록과 로그 묶음.

기록(이 맥 안에만, ~/.cache/phone-test/logs):
  runs/<시각>-<명령>.log   명령마다: 입력한 명령·출력·끝난 코드·예상 못 한 오류의 자세한 위치
  page-events.log          페이지에서 누른 일·서버 오류·브라우저 오류
  term/<시각>-<AI>.log     페이지 안 터미널(온보딩 에이전트) 출력
  shots/<시각>-<기기>.png  명령이 실패한 순간의 폰 화면
  wda-xcodebuild.log       아이폰 WDA 만들기·실행 출력

`phone log` 또는 페이지 '로그 내려받기'가 위 기록과 환경 요약을 zip 하나로 묶는다.
묶을 때 비밀번호(키체인에 저장한 값 그대로)·페이지 토큰·UDID·시리얼·기기 이름·팀 ID·서명 인증서 이름·
이메일·전화번호·계좌번호 모양·'○○○님' 이름을 가린다. 폰 화면 사진은 가릴 수 없어 넣을지 고른다.
"""
import contextlib, io, json, os, platform, re, subprocess, time, traceback, zipfile

HOME = os.path.expanduser("~")
CACHE = os.path.join(HOME, ".cache", "phone-test")
LOG_ROOT = os.path.join(CACHE, "universal") if os.environ.get("PHONE_UNIVERSAL_SETUP") == "1" else CACHE
LOGS = os.environ.get("PHONE_LOG_DIR") or os.path.join(LOG_ROOT, "logs")   # 시험은 임시 폴더로 바꾼다
RUNS = os.path.join(LOGS, "runs")
TERM = os.path.join(LOGS, "term")
SHOTS = os.path.join(LOGS, "shots")
EVENTS = os.path.join(LOGS, "page-events.log")
SENT = os.path.join(LOGS, "last-export")        # 마지막으로 로그 묶음을 만든 시각(YYYYMMDD-HHMMSS)
KEEP_DAYS = 14


def _version():
    """배포 앱이 넣은 VERSION 파일(예: 1.0.0 (20261116.1 · b4d9eaa)). 없으면 개발 폴더."""
    try:
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "VERSION"),
                  encoding="utf-8") as f:
            return f.read().strip() or "개발"
    except OSError:
        return "개발"


TOOL_VERSION = _version()

_cur = {"f": None, "path": None, "cmd": None}


# ---------------- 기록 ----------------

def _prune():
    """오래된 기록을 지운다(14일, 종류마다 최대 300개)."""
    cut = time.time() - KEEP_DAYS * 86400
    for d in (RUNS, TERM, SHOTS):
        try:
            fs = sorted((os.path.join(d, x) for x in os.listdir(d)), key=os.path.getmtime)
        except OSError:
            continue
        for i, f in enumerate(fs):
            if os.path.getmtime(f) < cut or i < len(fs) - 300:
                try:
                    os.remove(f)
                except OSError:
                    pass


def _rotate(path, limit=2_000_000):
    try:
        if os.path.getsize(path) > limit:
            os.replace(path, path + ".1")
    except OSError:
        pass


def start(argv):
    """명령 하나의 기록을 연다. 기록 파일 경로."""
    try:
        os.makedirs(RUNS, exist_ok=True)
        _prune()
        cmd = re.sub(r"[^\w가-힣-]", "", (argv[0] if argv else "status"))[:20] or "status"
        path = os.path.join(RUNS, time.strftime("%Y%m%d-%H%M%S-") + cmd + ".log")
        f = open(path, "a", encoding="utf-8")
        f.write(f"# phone {' '.join(argv)}\n# {time.strftime('%Y-%m-%d %H:%M:%S')} · 도구 {TOOL_VERSION} · "
                f"macOS {platform.mac_ver()[0]} · Python {platform.python_version()}\n")
        f.flush()
        _cur.update(f=f, path=path, cmd=cmd)
        return path
    except OSError:
        return None


def _stamp():
    t = time.time()
    return time.strftime("%H:%M:%S", time.localtime(t)) + f".{int(t * 1000) % 1000:03d} "


def write(text):
    f = _cur["f"]
    if not f:
        return
    try:
        for line in str(text).splitlines() or [""]:
            f.write(_stamp() + line + "\n")
        f.flush()
    except (OSError, ValueError):
        pass


@contextlib.contextmanager
def step(name):
    """걸린 시간을 기록에만 남긴다(화면에는 찍지 않음): '⏱ 이름 1.23s'. 실패해도 남긴다."""
    t = time.time()
    try:
        yield
    finally:
        write(f"⏱ {name} {time.time() - t:.2f}s")


# 마지막으로 `phone go`한 앱(전체메뉴·실행에서 앱을 안 줬을 때 쓴다). 기록 폴더에 둔다(시험은 임시 폴더).
def _last_file():
    return os.path.join(LOGS, "last-go.json")


def remember_app(plat, app):
    try:
        os.makedirs(LOGS, exist_ok=True)
        d = last_apps()
        d[plat] = app
        with open(_last_file(), "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
    except OSError:
        pass


def remember_go(info):
    """마지막으로 끝난 `phone go`(번호-계정·기기·앱·서버). `phone report start`가 환경을 채울 때 쓴다. 비밀번호·아이디는 넣지 않는다."""
    try:
        os.makedirs(LOGS, exist_ok=True)
        d = last_apps()
        d["go"] = info
        with open(_last_file(), "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
    except OSError:
        pass


def last_apps():
    try:
        with open(_last_file(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def finish(code, exc=None):
    """명령 기록을 닫는다. exc가 있으면 자세한 오류 위치(traceback)를 남긴다."""
    if exc is not None:
        write("[오류 자세히]\n" + "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
    write(f"[끝] 코드 {code}")
    f = _cur["f"]
    _cur.update(f=None)
    if f:
        try:
            f.close()
        except OSError:
            pass


def current():
    return _cur["path"]


def event(msg, exc=None):
    """페이지 쪽 일(누른 버튼·서버 오류·브라우저 오류)을 남긴다."""
    try:
        os.makedirs(LOGS, exist_ok=True)
        _rotate(EVENTS)
        with open(EVENTS, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + str(msg).replace("\n", " ⏎ ")[:4000] + "\n")
            if exc is not None:
                f.write("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
    except OSError:
        pass


def note(msg, exc=None):
    """명령 안이면 그 명령 기록에, 아니면(페이지 서버) 페이지 기록에 남긴다."""
    if _cur["f"]:
        write(msg)
        if exc is not None:
            write("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
    else:
        event(msg, exc)


def term_file(agent):
    os.makedirs(TERM, exist_ok=True)
    _prune()
    return os.path.join(TERM, time.strftime("%Y%m%d-%H%M%S-") + re.sub(r"\W", "", agent or "agent") + ".log")


def fail_shot(plat):
    """실패한 순간의 폰 화면을 남긴다(가능할 때만, 10초 안에). 저장 경로 또는 None."""
    os.makedirs(SHOTS, exist_ok=True)
    path = os.path.join(SHOTS, time.strftime("%Y%m%d-%H%M%S-") + plat + ".png")
    try:
        if plat == "android":
            from . import adb
            adb.cap().save(path)
        else:
            from . import ios
            if not ios.wda(start_forward=False, launch=False):
                return None
            ios.screenshot(path)
        write(f"[실패 화면] {os.path.basename(path)}")
        return path
    except Exception:  # noqa: BLE001  (사진은 덤: 못 찍어도 원래 오류를 가리지 않는다)
        return None


# ---------------- 가리기 ----------------

ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(\x07|\x1b\\)|\x1b[()][A-Z0-9]|\x1b[=>78DEHMc]|\r")
PATTERNS = [
    (re.compile(r"((?:Apple|iPhone) (?:Development|Developer|Distribution)|Developer ID Application)[:=]\s*[^\"'\n(]+(\([A-Z0-9]{10}\))?"),
     r"\1: «서명 인증서»"),
    (re.compile(r"(DEVELOPMENT_TEAM|xcodeOrgId|TeamIdentifier|teamID)([\"'\s:=]+)[A-Z0-9]{10}\b"), r"\1\2«팀ID»"),
    (re.compile(r"([?&]t=)[\w-]{8,}"), r"\1«토큰»"),
    (re.compile(r"(X-Token[\"':\s]+)[\w-]{8,}", re.I), r"\1«토큰»"),
    (re.compile(r"\b[0-9A-Fa-f]{8}-[0-9A-Fa-f]{16}\b"), "«기기ID»"),
    (re.compile(r"\b[0-9a-f]{40}\b"), "«기기ID»"),
    (re.compile(r"\b[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}\b"), "«기기ID»"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "«이메일»"),
    (re.compile(r"\b01[016789]-?\d{3,4}-?\d{4}\b"), "«전화번호»"),
    (re.compile(r"\b\d{15}\b"), "«번호»"),
    (re.compile(r"\b\d{3,4}-\d{2,4}-\d{4,6}(?:-\d{1,2})?\b"), "«계좌»"),
    (re.compile(r"(?<![가-힣])(?!고객님|회원님|담당자님)[가-힣]{2,4}님"), "«이름»님"),
]


def _keychain_values():
    """키체인에 넣은 비밀번호들(가리기에만 쓰고 어디에도 쓰지 않는다)."""
    vals = set()
    try:
        from . import profiles
        for r in profiles._read():
            for a in r.get("accounts") or []:
                for kind in ("pw", "trade"):
                    v = profiles._kc_get(f"{kind}-{r['no']}-{a.get('k')}")
                    if v and len(v) >= 4:
                        vals.add(v)
    except Exception:  # noqa: BLE001
        pass
    return vals


def _device_values():
    """가릴 기기 값: 설정의 아이폰 이름·안드로이드 시리얼, 지금 연결된 시리얼, Xcode 팀 ID."""
    vals = {}
    try:
        from . import config
        c = config.load()
        for k, tag in (("iphone_name", "«아이폰 이름»"), ("android", "«시리얼»"), ("iphone", "«기기ID»")):
            if c.get(k):
                vals[str(c[k])] = tag
    except Exception:  # noqa: BLE001
        pass
    try:
        from .adb import path as adb_path
        out = subprocess.run([adb_path(), "devices"], capture_output=True, text=True, timeout=5).stdout
        for line in out.splitlines()[1:]:
            if "\t" in line:
                vals[line.split("\t")[0]] = "«시리얼»"
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        from . import wda
        for t, _ in wda.teams():
            vals[t] = "«팀ID»"
    except Exception:  # noqa: BLE001
        pass
    return vals


class Redactor:
    def __init__(self, secrets=None, values=None):
        self.secrets = sorted(secrets if secrets is not None else _keychain_values(), key=len, reverse=True)
        self.values = values if values is not None else _device_values()
        self.home = HOME

    def __call__(self, text):
        for s in self.secrets:
            text = text.replace(s, "«비밀번호»")
        for v, tag in sorted(self.values.items(), key=lambda kv: len(kv[0]), reverse=True):
            if len(v) >= 4:
                text = text.replace(v, tag)
        for rx, rep in PATTERNS:
            text = rx.sub(rep, text)
        return text.replace(self.home, "~")


def clean_term(raw):
    """터미널 출력(ANSI 색·커서 이동)을 읽을 수 있는 글자로."""
    return ANSI.sub("", raw)


# ---------------- 묶기 ----------------

def _run(args, timeout=6):
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return (p.stdout or p.stderr).strip().splitlines()[0][:200] if (p.stdout or p.stderr).strip() else ""
    except (OSError, subprocess.SubprocessError, IndexError):
        return ""


def _tail(path, n=400_000):
    try:
        with open(path, "rb") as f:
            size = os.path.getsize(path)
            f.seek(max(0, size - n))
            data = f.read().decode("utf-8", "replace")
        return ("…(앞부분 생략)\n" if size > n else "") + data
    except OSError:
        return None


def summary():
    """환경 요약(개인 식별값 없이): 도구·맥·개발 도구 버전, 준비 상태, 연결된 폰의 화면·앱 버전."""
    from . import onboard
    from concurrent.futures import ThreadPoolExecutor
    from .adb import path as adb_path
    from .onboard import which
    tool = lambda n: which(n) or n
    cmds = {"xcode": ["xcodebuild", "-version"], "adb": [adb_path(), "version"], "node": [tool("node"), "-v"],
            "appium": [tool("appium"), "-v"], "claude": [tool("claude"), "--version"], "codex": [tool("codex"), "--version"],
            "model": ["sysctl", "-n", "hw.model"]}
    with ThreadPoolExecutor(8) as ex:
        got = dict(zip(cmds, ex.map(lambda c: _run(c, 12), cmds.values())))
    model = got.pop("model")
    s = {"made_at": time.strftime("%Y-%m-%d %H:%M:%S"), "tool": TOOL_VERSION,
         "mac": {"macOS": platform.mac_ver()[0], "arch": platform.machine(), "model": model},
         "python": platform.python_version(), "versions": got, "onboard_at": onboard.load().get("at"),
         "mac_locked": onboard.mac_locked()}
    try:
        from . import setup
        ok, items = setup.status()
        s["setup"] = {"ok": ok, "items": items}
    except Exception as e:  # noqa: BLE001
        s["setup"] = {"error": str(e)}
    try:
        from . import wda
        s["wda"] = {"team": wda.team_kind(), "built": bool(wda.xctestrun()), "running": bool(wda.running())}
    except Exception as e:  # noqa: BLE001
        s["wda"] = {"error": str(e)}
    rows = {r["id"]: r for r in onboard.load().get("rows", [])}
    s["devices"] = {}
    from . import userskill
    for plat, rid in (("android", "android"), ("ios", "iphone")):
        if rows.get(rid, {}).get("ok"):
            try:
                s["devices"][plat] = userskill.device(plat)
            except Exception as e:  # noqa: BLE001
                s["devices"][plat] = {"error": str(e)}
    return s


def _recent(d, days, limit):
    cut = time.time() - days * 86400
    try:
        fs = [os.path.join(d, x) for x in os.listdir(d)]
    except OSError:
        return []
    fs = [f for f in fs if os.path.isfile(f) and os.path.getmtime(f) >= cut]
    return sorted(fs, key=os.path.getmtime)[-limit:]


README = """테스트폰 연결 도구 로그 묶음
만든 시각: {at}

이 파일을 도구 담당자에게 보내 주시면 무엇이 어디서 막혔는지 바로 확인할 수 있습니다.
가린 것: 비밀번호, 페이지 토큰, UDID·시리얼 같은 기기 고유번호, 기기 이름, Apple 팀 ID·서명 인증서 이름,
이메일, 전화번호, 계좌번호 모양의 숫자, '○○○님' 형태의 이름.
{shots}

들어 있는 것
  summary.json        도구·맥·개발 도구 버전, 준비 상태 요약, 연결된 폰의 모델·OS·화면 크기·앱 버전
  onboard.json        연결 준비 점검표(각 줄의 결과와 고치기 메시지)
  profiles.json       에이전트 번호(비밀번호 없음)
  runs/               명령마다 기록(입력·출력·끝난 코드·예상 못 한 오류의 위치), 최근 {days}일
  page-events.log     페이지에서 누른 일·서버 오류·브라우저 오류
  term/               페이지 안 터미널(온보딩 에이전트) 출력
  wda-xcodebuild.log  아이폰 WDA 만들기·실행 출력(끝부분)
  appium.log, page.log  보조 서버 기록(끝부분)
  shots/              명령이 실패한 순간의 폰 화면(넣기로 했을 때만)
"""


def export(out=None, shots=True, days=7, redactor=None):
    """로그 묶음 zip을 만든다. out: 폴더 또는 .zip 경로(없으면 ~/Downloads). 만든 파일 경로."""
    red = redactor or Redactor()
    name = time.strftime("테스트폰-로그-%Y%m%d-%H%M%S.zip")
    if out and out.endswith(".zip"):
        path = out
    else:
        d = out or os.path.join(HOME, "Downloads")
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, name)
    data = build(shots=shots, days=days, redactor=red)
    with open(path, "wb") as f:
        f.write(data)
    return path


def build(shots=True, days=7, redactor=None):
    """로그 묶음 zip을 바이트로 만든다(페이지 다운로드용)."""
    from . import onboard, profiles
    red = redactor or Redactor()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        def put(arc, text):
            if text is not None:
                z.writestr(arc, red(text))
        nshots = 0
        try:
            put("summary.json", json.dumps(summary(), ensure_ascii=False, indent=1))
        except Exception as e:  # noqa: BLE001
            put("summary.json", json.dumps({"error": f"요약을 만들지 못했습니다: {e}"}, ensure_ascii=False))
        put("onboard.json", json.dumps(onboard.load(), ensure_ascii=False, indent=1))
        try:
            put("profiles.json", json.dumps(profiles.export_data(), ensure_ascii=False, indent=1))
        except Exception as e:  # noqa: BLE001
            put("profiles.json", json.dumps({"error": str(e)}, ensure_ascii=False))
        for f in _recent(RUNS, days, 80):
            put("runs/" + os.path.basename(f), _tail(f, 300_000))
        for f in _recent(TERM, days, 10):
            t = _tail(f, 400_000)
            put("term/" + os.path.basename(f), clean_term(t) if t else t)
        for f in (EVENTS + ".1", EVENTS):
            put(os.path.basename(f), _tail(f))
        put("wda-xcodebuild.log", _tail(os.path.join(LOGS, "wda-xcodebuild.log"), 300_000))
        put("appium.log", _tail(os.path.join(CACHE, "appium.log"), 200_000))
        put("page.log", _tail(os.path.join(CACHE, "page.log"), 200_000))
        if shots:
            for f in _recent(SHOTS, days, 20):
                z.write(f, "shots/" + os.path.basename(f))
                nshots += 1
        note = (f"폰 화면 사진 {nshots}장이 들어 있습니다(사진 속 이름·계좌는 가릴 수 없습니다)." if shots
                else "폰 화면 사진은 넣지 않았습니다.")
        z.writestr("README.txt", README.format(at=time.strftime("%Y-%m-%d %H:%M:%S"), shots=note, days=days))
    mark_exported()
    return buf.getvalue()


def mark_exported(stamp=None):
    """로그 묶음을 만들었다고 적는다. 그 전에 실패한 명령은 '보낼 실패' 숫자에서 뺀다."""
    try:
        os.makedirs(LOGS, exist_ok=True)
        with open(SENT, "w") as f:
            f.write(stamp or time.strftime("%Y%m%d-%H%M%S"))
    except OSError:
        pass


def last_exported():
    """마지막 로그 묶음 시각 'YYYYMMDD-HHMMSS'(없으면 '')."""
    try:
        with open(SENT) as f:
            return f.read().strip()[:15]
    except OSError:
        return ""


# 실패로 세지 않는 끝난 코드: 0 성공 · 2 사람 확인 필요 · 3 안전 멈춤 · 4 준비 안 됨 · 130 사람이 멈춤
NOT_FAIL = {None, 0, 2, 3, 4, 130}
# 점검 명령의 코드 1은 '아직 남은 일이 있음'이다(남은 일은 연결 준비 탭이 보여 준다, 오류 아님)
CHECK_CMDS = {"onboard", "check", "guide", "doctor", "setup"}
# 아이디·비밀번호가 틀려 난 로그인 실패(코드 5)는 프로필을 고칠 일이지 로그를 보낼 일이 아니다(flow.CRED_HINT 문구)
CRED_MARK = "아이디나 비밀번호가 맞지 않는 것 같습니다"


def _cmd(name):
    """'20261118-084603-go.log' → 'go'."""
    return name[16:].rsplit(".", 1)[0]


def failures(runs, read=None):
    """로그를 보낼 만한 실패 [이름]. runs는 오래된 것부터 [(이름, 코드)].
    남은 일 알림(점검 코드 1)·사람 차례·안전 멈춤·틀린 비밀번호는 빼고, 같은 명령이 뒤에 성공했으면 앞 실패는 풀린 것으로 본다."""
    read = read or (lambda n: _tail(os.path.join(RUNS, n), 4000) or "")
    out = []
    for i, (n, c) in enumerate(runs):
        if c in NOT_FAIL or (c == 1 and _cmd(n) in CHECK_CMDS):
            continue
        if c == 5 and CRED_MARK in read(n):
            continue
        if any(_cmd(m) == _cmd(n) and d == 0 for m, d in runs[i + 1:]):
            continue
        out.append(n)
    return out


def count_runs():
    """남아 있는 명령 기록 수(KEEP_DAYS일 안)."""
    return len(_recent(RUNS, KEEP_DAYS, 10 ** 9))


def recent_runs(n=15):
    """최근 명령 기록 [(파일 이름, 끝난 코드 또는 None)]."""
    res = []
    for f in _recent(RUNS, KEEP_DAYS, n):
        code = None
        t = _tail(f, 400) or ""
        m = re.search(r"\[끝\] 코드 (\d+)", t)
        if m:
            code = int(m.group(1))
        res.append((os.path.basename(f), code))
    return res


def _light_values():
    """목록용 가리기 값(설정에 적힌 기기 이름·시리얼). 키체인·adb는 부르지 않는다(빨리 보이게)."""
    vals = {}
    try:
        from . import config
        c = config.load()
        for k, tag in (("iphone_name", "«아이폰 이름»"), ("android", "«시리얼»"), ("iphone", "«기기ID»")):
            if c.get(k):
                vals[str(c[k])] = tag
    except Exception:  # noqa: BLE001
        pass
    return vals


def recent_details(n=20, redactor=None):
    """최근 명령 기록 [{name, code, cmd, why}]. 실패한 것(코드 0·끝나지 않음 말고)은 입력한 명령과
    마지막 '실패:/멈춤:/로그인 실패' 줄을 가려서(약 120자) 붙인다. 비밀번호는 명령줄로 받지 않아 들어 있지 않다."""
    red = redactor or Redactor(secrets=set(), values=_light_values())
    res = []
    for name, code in recent_runs(n):
        r = {"name": name, "code": code, "cmd": "", "why": ""}
        if code not in (0, None):
            t = _tail(os.path.join(RUNS, name), 300_000) or ""
            m = re.search(r"^# (phone .*)$", t, re.M)
            r["cmd"] = red(m.group(1))[:80] if m else ""
            whys = re.findall(r"^\S+ ((?:실패|멈춤|로그인 실패)[:(\s—].*)$", t, re.M)
            r["why"] = red(whys[-1])[:120] if whys else ""
        res.append(r)
    return res

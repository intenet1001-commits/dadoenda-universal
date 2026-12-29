"""사람이 보는 로컬 페이지(127.0.0.1). 연결 준비 진행 상황, 에이전트 번호 입력, 에이전트 대화법 예시.

표준 라이브러리만 쓴다. 주소에 붙는 일회용 토큰이 없으면 403 이라 다른 웹페이지가 값을 바꾸지 못한다.
비밀번호는 저장(키체인)만 하고 페이지로 다시 내보내지 않는다.
"""
import base64, json, mimetypes, os, secrets, subprocess, threading, time
from urllib.parse import quote
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import devset, onboard, profiles, runlog, servers, term

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")
URL_FILE = os.path.join(onboard.SETUP_CACHE, "page.url")
SETUP_POST = {
    "/api/check", "/api/check-one", "/api/later", "/api/reopen", "/api/fix", "/api/fix-all",
    "/api/prefs", "/api/use", "/api/setup/prompt", "/api/term/start", "/api/term/input", "/api/term/resize",
    "/api/term/stop", "/api/ai-login", "/api/open-site", "/api/log/client",
}


def _devices():
    """지금 연결된 기기(새 프로필의 기본 기기로 쓴다). 점검 결과에서 읽어 빠르다."""
    rows = {r["id"]: r for r in onboard.load().get("rows", [])}
    return {"안드로이드": bool(rows.get("android", {}).get("ok")), "아이폰": bool(rows.get("iphone", {}).get("ok"))}


EXPIRED_HTML = """<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>테스트폰</title><style>body{margin:0;background:#fafafa;color:#111113;font:15px/1.6 -apple-system,"Apple SD Gothic Neo",sans-serif}
div{max-width:520px;margin:12vh auto;padding:0 16px}h1{font-size:17px;margin:0 0 8px}p{color:#4b4b53;margin:0}</style></head>
<body><div><h1>이 주소는 만료됐습니다</h1><p>테스트폰 앱을 다시 여세요(응용 프로그램 폴더 또는 Spotlight에서 '테스트폰').
새 창이 열리면 이 탭은 닫아도 됩니다. 넣어 둔 번호와 설정은 그대로 있습니다.</p></div></body></html>"""


def _fmt_run(name):
    """'20261117-080351-go.log' → '11월 17일 08:03 · go'(형식이 다르면 그대로)."""
    import re
    m = re.match(r"(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})\d{2}-(.+?)(?:\.log)?$", name or "")
    if not m:
        return name
    return f"{int(m.group(2))}월 {int(m.group(3))}일 {m.group(4)}:{m.group(5)} · {m.group(6)}"


def _wda_busy_type():
    from . import wda
    return getattr(wda, "Busy", None)


def _byte_range(header, size):
    """'bytes=a-b' · 'bytes=a-' · 'bytes=-n' → (처음, 끝) 포함 범위. 없거나 잘못되면 None(전체를 보낸다)."""
    import re
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", (header or "").strip())
    if not m or size <= 0 or (not m.group(1) and not m.group(2)):
        return None
    if m.group(1):
        a = int(m.group(1))
        z = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
    else:
        a, z = max(0, size - int(m.group(2))), size - 1
    return (a, z) if a <= z < size else None


AUTO_TRIES = 3            # 같은 기한(서명)으로 저절로 다시 설치를 해 보는 최대 횟수
AUTO_GAP = 30 * 60        # 저절로 다시 설치가 실패했을 때 다음 시도까지(초)
AUTO_EVERY = 60           # 페이지 서버가 기한을 다시 보는 간격(초)


def auto_renew_pick(info, on, tries, now):
    """저절로 다시 설치할 폰 키(없으면 None, 이유). 꽂힌 폰에 이 맥 WDA가 있고 기한이 '곧 끝남'일 때만.
    tries: {(키, 기한): (횟수, 마지막 시각)} — 다시 설치해도 기한이 그대로인 경우(유료 팀 프로필 등) 되풀이하지 않는다."""
    if not on:
        return None, "꺼짐"
    if not info or info.get("none"):
        return None, "이 맥 WDA 없음"
    if not info.get("soon"):
        return None, "기한 넉넉함"
    if info.get("connected") is False:
        return None, "폰 안 꽂힘"
    key = info.get("key")
    n, last = tries.get((key, info.get("expires")), (0, 0))
    if n >= AUTO_TRIES:
        return None, "여러 번 해도 기한이 그대로"
    if n and now - last < AUTO_GAP:
        return None, "방금 해 봄"
    return (key or ""), "곧 끝남"


def serve(port=8765, minutes=120, open_browser=True, tab="", auto_base=False):
    """auto_base: 열리자마자 필수 프로그램(onboard.BASE)을 설치한다(앱으로 열 때만, 테스트는 끔)."""
    token = secrets.token_urlsafe(16)
    busy = {"check": False, "job": None}   # job: 지금(또는 방금) '한 번에 설치'가 다루는 항목·시작·끝 시각
    want_login = {"agent": None}           # 필수 설치 중에 누른 로그인: 설치가 끝나면 바로 그 로그인 창을 연다
    onboard.adopt_serial_from_config()     # 시작할 때 설정에서 옮겨 적은 ANDROID_SERIAL은 설정을 따라 바뀌게
    plock = threading.Lock()
    pending = {"all": False, "groups": set()}   # 다른 확인·작업 중에 들어온 다시 확인(버리지 않고 끝난 뒤 한다)

    def run_job(kind, ids, fn):
        """fn을 뒤에서 돌린다. fn(started)는 실제 일을 시작했을 때 started.set()을 부를 수 있다.
        돌려주는 Event는 일이 시작됐거나 끝나면 켜진다."""
        with plock:
            busy["check"] = True
        busy["job"] = job = {"kind": kind, "ids": ids, "started": time.time(), "done": False, "ended": None, "error": None}
        started = threading.Event()
        def go():
            runlog.event(f"작업 시작: {kind} {ids}")
            awake = None
            try:                                      # 긴 설치 중 맥이 잠들거나 잠기지 않게(-w: 이 서버가 어떻게 끝나든 같이 끝난다)
                awake = subprocess.Popen(["caffeinate", "-dims", "-w", str(os.getpid())], stdin=subprocess.DEVNULL,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                awake = None
            try:
                fn(started)
            except BaseException as e:  # noqa: BLE001
                runlog.event(f"작업 오류: {kind}", e)
                job["error"] = str(e) or "끝내지 못했습니다"
            finally:
                if awake:
                    try:
                        awake.terminate()
                    except OSError:
                        pass
                runlog.event(f"작업 끝: {kind}")
                job.update(done=True, ended=time.time())
                with plock:
                    busy["check"] = False
                    more = pending["all"] or bool(pending["groups"])
                started.set()
                if more:                              # 작업 중에 들어온 다시 확인
                    threading.Thread(target=refresh, kwargs={"add": False}, daemon=True).start()
        threading.Thread(target=go, daemon=True).start()
        return started

    def _job_log(*a):
        runlog.event("설치: " + " ".join(str(x) for x in a))

    logs_cache = {"at": 0, "v": None}

    def logs_info():
        """최근 명령 기록 요약(페이지 '로그' 카드). 5초 동안 같은 값을 쓴다."""
        if time.time() - logs_cache["at"] > 5:
            runs = runlog.recent_runs(20)
            fails = runlog.failures(runs)          # 남은 일 알림·사람 차례·틀린 비밀번호·뒤에 성공한 명령은 빼고
            last = fails[-1] if fails else None
            sent = runlog.last_exported()
            new = [n for n in fails if n[:15] > sent]      # 숫자 표시는 마지막 로그 내려받기 뒤에 난 실패만
            logs_cache.update(at=time.time(), v={"runs": len(runs), "fails": len(new), "failsAll": len(fails),
                                                 "sentAt": sent or None, "lastFail": last,
                                                 "lastFailText": _fmt_run(last) if last else None})
        return logs_cache["v"]

    jev_cache = {"at": 0, "v": None, "busy": False}

    def _jev_read():
        from . import agent
        try:
            c = agent.settings()
            v = {"engine": c["engine"], "model": c["jev_model"], "hasKey": bool(agent.jev_key()), "usage": agent.jev_usage()}
        except Exception as e:  # noqa: BLE001  (키체인을 못 읽어도 페이지 상태는 보여 준다)
            runlog.event("Jev 설정 읽기 실패", e)
            v = {"engine": "claude", "model": "", "hasKey": False}
        jev_cache.update(at=time.time(), v=v, busy=False)
        return v

    def jev_info(now=False):
        """화면 조작 엔진(`phone do`): 기본 엔진·Jev 키 있음 여부(키 값은 내보내지 않는다).
        키체인 조회는 뒤에서 한다(30초마다) — 상태 응답이 키체인을 기다리지 않게."""
        if now:
            return _jev_read()
        if time.time() - jev_cache["at"] > 30 and not jev_cache["busy"]:
            jev_cache["busy"] = True
            threading.Thread(target=_jev_read, daemon=True).start()
        return jev_cache["v"]

    wda_cache = {"at": 0, "v": None}
    phone_ids = {}                                   # 폰 키(해시) → 기기 ID: 페이지가 고른 폰에 설치할 때만 쓴다

    def wda_info():
        """아이폰 조종 앱(WDA) 서명 남은 기간과 권장 재설치일(1분 캐시). 아이폰이 연결돼 있으면 그 폰에 깔린 서명 기준.
        만든 적 없으면 None."""
        if time.time() - wda_cache["at"] > 60:
            from . import wda
            try:
                info = wda.profile_info()
                if info:
                    # 꽂힌 아이폰마다(어느 단말이든) 깔린 서명 기한을 읽어 기록하고, 빠진 폰도 기록으로 안내한다.
                    # 카드는 가장 먼저 끝나는 폰 기준(끊기기 전에 그 폰부터 다시 설치하도록).
                    try:
                        from . import ios
                        scan = wda.scan_phones(ios.devices())
                    except BaseException as e:  # noqa: BLE001  (devicectl이 없거나 실패해도 맥 기준은 보여 준다)
                        runlog.event("아이폰 서명 기한 읽기 실패", e)
                        scan = {"on": [], "missing": [], "ids": {}}
                    phone_ids.clear()
                    phone_ids.update(scan["ids"])           # 기기 ID는 이 메모리에만(응답·파일에는 해시 키만)
                    ph = wda.phones(info, connected=scan["on"])
                    if ph:
                        info = {**ph[0], "phones": ph}
                    elif scan["missing"]:                   # 꽂힌 폰에 이 맥 WDA가 없다: 맥 빌드 기한을 그 폰 것처럼 보이지 않는다
                        info = {**info, "none": True}
                    info["missing"] = scan["missing"]
                    try:
                        info["mac"] = wda.bundle_hash()          # 이 맥 WDA 표시(팀 해시): 다른 맥 WDA와 맞춰 보는 용도
                    except Exception:  # noqa: BLE001
                        pass
            except Exception as e:  # noqa: BLE001  (기한을 못 읽어도 페이지 상태는 보여 준다)
                runlog.event("WDA 기한 읽기 실패", e)
                info = None
            if info:
                sd = onboard.soon_days()
                info = {**info, "text": wda.expiry_text(info), "soonDays": sd,
                        "soon": bool(info["soon"]) if "soon" in info else info["days"] <= sd}
            wda_cache.update(at=time.time(), v=info)
        return wda_cache["v"]

    def renew_wda(started, key=None, install=False):
        """key: 카드에 보인 폰(해시 키). install: 이 맥 WDA가 없는 폰에 처음 설치(서명은 그대로, 없으면 만든다)."""
        from . import ios, wda
        import contextlib
        Busy = _wda_busy_type()                      # 없으면(옛 wda) 그 RuntimeError 문구를 그대로 알린다
        if key and key not in phone_ids:
            raise RuntimeError("그 아이폰이 지금 연결돼 있지 않습니다. 케이블을 꽂고 잠금을 푼 뒤 다시 눌러 주세요")
        with (ios.target(phone_ids[key]) if key else contextlib.nullcontext()):
            _renew_on(started, ios, wda, Busy, install)

    auto = {"tries": {}, "note": ""}          # 저절로 다시 설치: 시도 기록·지금 상태(페이지에 보여 줌)

    def auto_renew_tick():
        """WDA 기한이 '곧 끝남'인 아이폰이 꽂혀 있으면 사람이 누르지 않아도 다시 설치한다(무료 계정 7일)."""
        if busy["check"] or onboard.phone_is_busy():
            return
        info = wda_info()
        key, why = auto_renew_pick(info, onboard.prefs().get("wdaAuto"), auto["tries"], time.time())
        if key is None:
            auto["note"] = ""
            return
        if onboard._iphone_locked():                 # 잠긴 채면 기다린다(시도로 세지 않음)
            auto["note"] = "locked"
            return
        k = (info.get("key"), info.get("expires"))
        n, _ = auto["tries"].get(k, (0, 0))
        auto["tries"][k] = (n + 1, time.time())
        auto["note"] = ""
        runlog.event(f"WDA 저절로 다시 설치 시작({why}, {n + 1}번째)")
        run_job("wda-renew", ["wda", "wda-run"], lambda st: renew_wda(st, key=key or None))
        busy["job"]["auto"] = True

    def auto_renew_loop():
        time.sleep(AUTO_EVERY)                       # 처음 점검이 먼저 끝나게
        while True:
            try:
                auto_renew_tick()
            except Exception as e:  # noqa: BLE001  (저절로 하는 일은 페이지를 멈추지 않는다)
                runlog.event("WDA 저절로 다시 설치 확인 실패", e)
            time.sleep(AUTO_EVERY)

    def _renew_on(started, ios, wda, Busy, install):
        d = ios.pick()
        if onboard._iphone_locked():                 # 잠긴 채면 빌드 뒤 2분을 헛기다린다
            raise RuntimeError("아이폰 잠금을 풀고 화면을 켜 둔 채 다시 눌러 주세요")
        def log(*a):
            started.set()                            # 잠금을 잡고 일을 시작했다
            _job_log(*a)
        try:
            ready = lambda: ios._forward() and ios._ready()  # noqa: E731
            if install:
                started.set()
                wda.start(d["udid"], d.get("os") or "", ready=ready, log=log)
                info = wda.profile_info()
            else:
                info = wda.renew(d["udid"], d.get("os") or "", ready=ready, log=log)
        except Exception as e:  # noqa: BLE001
            if Busy and isinstance(e, Busy):
                busy["job"]["busy"] = True
                raise RuntimeError("다른 명령이 아이폰 조종 앱을 쓰는 중입니다. 그 일이 끝난 뒤 다시 눌러 주세요") from e
            raise
        finally:
            wda_cache["at"] = 0
        _job_log(("WDA 설치: " if install else "WDA 다시 설치: ") + wda.expiry_text(info))
        onboard.run_checks(groups=["아이폰"])

    def refresh(groups=None, add=True):
        """다시 확인. 다른 확인·작업 중이면 버리지 않고 모아 두었다가 지금 도는 일이 끝난 뒤 한다."""
        with plock:
            if add:
                if groups is None:
                    pending["all"] = True
                else:
                    pending["groups"].update(groups)
            if busy["check"]:
                return
            busy["check"] = True
        try:
            while True:
                with plock:
                    if pending["all"]:
                        g = None
                    elif pending["groups"]:
                        g = [x for x in onboard.PHONES if x in pending["groups"]] + \
                            sorted(x for x in pending["groups"] if x not in onboard.PHONES)
                    else:
                        busy["check"] = False
                        return
                    pending["all"], pending["groups"] = False, set()
                onboard.run_checks(groups=g)
        except BaseException:
            with plock:
                busy["check"] = False
            raise

    def use_device(what, no, label, key):
        """페이지에서 고른 테스트폰을 저장한다(`phone use`와 같은 설정). 목록이 바뀌었으면 다시 고르게 한다."""
        from . import config
        if what not in ("iphone", "android"):
            raise ValueError("iphone 또는 android")
        try:
            no = int(no)
        except (TypeError, ValueError):
            raise ValueError("번호가 필요합니다")
        items = onboard.iphone_choices() if what == "iphone" else onboard.android_choices()
        hit = next((x for x in items if x[0] == no), None)
        if (not hit or (label and hit[1] != label)
                or (onboard.UNIVERSAL and key != onboard._choice_list([hit])[0]["key"])):
            return {"ok": False, "error": "연결된 폰 목록이 바뀌었습니다. '다시 확인'을 누른 뒤 다시 골라 주세요"}
        if what == "iphone":
            d = hit[2]
            config.save(iphone=d["id"], iphone_name=d["name"])
            group = "아이폰"
        else:
            config.save(android=hit[2])
            onboard._pin_serial()                 # 설정에서 옮겨 적은 값으로(나중에 `phone use android`로 바꿔도 따른다)
            group = "안드로이드"
        runlog.event(f"기기 선택: {group} {no}번")
        threading.Thread(target=refresh, kwargs={"groups": [group]}, daemon=True).start()
        if onboard.UNIVERSAL:
            return {"ok": True, "msg": f"연결 준비 기기: {hit[1]}"}
        return {"ok": True, "msg": f"테스트{'할 아이폰' if what == 'iphone' else '할 안드로이드'}: {hit[1]}"}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json; charset=utf-8"):
            b = body if isinstance(body, bytes) else body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def _json(self, obj, code=200):
            self._send(code, json.dumps(obj, ensure_ascii=False))

        def _stream(self, u):
            """터미널 출력(SSE). id는 출력 위치라 끊겨도 EventSource가 그 뒤부터 다시 받는다."""
            s = term.current()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if not s:
                self.wfile.write(b"event: none\ndata: \n\n")
                return
            q = parse_qs(u.query)
            try:
                pos = int(self.headers.get("Last-Event-ID") or q.get("from", ["0"])[0])
            except ValueError:
                pos = 0
            try:
                while True:
                    pos, data, done = s.read(pos, timeout=15)
                    if data:
                        self.wfile.write(f"id: {pos}\ndata: {base64.b64encode(data).decode()}\n\n".encode())
                    elif done:
                        self.wfile.write(f"event: exit\ndata: {s.code}\n\n".encode())
                        self.wfile.flush()
                        return
                    else:
                        self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
                    if term.current() is not s:      # 새 세션이 시작되면 이 연결은 닫는다
                        return
            except (BrokenPipeError, ConnectionResetError):
                return

        def _ok_token(self):
            q = parse_qs(urlparse(self.path).query)
            return q.get("t", [""])[0] == token or self.headers.get("X-Token") == token

        def do_GET(self):
            u = urlparse(self.path)
            if u.path.startswith(("/img/", "/vendor/")):     # 사진·xterm.js(비밀 없음)
                f = os.path.join(ASSETS, u.path.split("/")[1], os.path.basename(u.path))
                if os.path.isfile(f):
                    ctype = {".js": "text/javascript", ".css": "text/css", ".mp4": "video/mp4"}.get(os.path.splitext(f)[1])
                    data = open(f, "rb").read()
                    rng = _byte_range(self.headers.get("Range"), len(data))
                    if rng:                            # Safari는 영상을 나눠 받기(Range)로만 재생한다
                        a, z = rng
                        self.send_response(206)
                        self.send_header("Content-Type", ctype or "application/octet-stream")
                        self.send_header("Content-Range", f"bytes {a}-{z}/{len(data)}")
                        self.send_header("Accept-Ranges", "bytes")
                        self.send_header("Content-Length", str(z - a + 1))
                        self.end_headers()
                        self.wfile.write(data[a:z + 1])
                        return
                    return self._send(200, data, ctype or mimetypes.guess_type(f)[0] or "image/jpeg")
                return self._send(404, "{}")
            if not self._ok_token():
                if u.path == "/":                      # 예전 탭을 새로고침: 한국어로 다시 여는 법
                    return self._send(403, EXPIRED_HTML, "text/html; charset=utf-8")
                return self._send(403, "forbidden", "text/plain")
            if u.path == "/":
                html = open(os.path.join(ASSETS, "page.html"), encoding="utf-8").read()
                if onboard.UNIVERSAL:
                    html = html.replace("<body>", '<body class="universal-setup">', 1)
                    html = html.replace("<title>다된다! 테스트를 꼼꼼히</title>", "<title>다된다 유니버셜 · 휴대폰 연결 준비</title>", 1)
                return self._send(200, html, "text/html; charset=utf-8")
            if onboard.UNIVERSAL and u.path not in ("/api/state", "/api/term/stream"):
                return self._json({"ok": False, "error": "연결 준비 전용 화면입니다"}, 404)
            if u.path == "/api/log/export":          # 로그 묶음(zip) 다운로드
                q = parse_qs(u.query)
                shots = q.get("shots", ["1"])[0] != "0"
                runlog.event(f"로그 내려받기(사진 {'포함' if shots else '뺌'})")
                try:
                    data = runlog.build(shots=shots)
                    logs_cache["at"] = 0                      # 숫자(새 실패)를 바로 0으로
                except Exception as e:  # noqa: BLE001
                    runlog.event("로그 묶음 실패", e)
                    return self._json({"ok": False, "error": "로그 묶음을 만들지 못했습니다. '다시 확인'을 눌러 보고, 계속 안 되면 테스트폰 앱을 다시 여세요."}, 500)
                name = time.strftime("테스트폰-로그-%Y%m%d-%H%M%S.zip")
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition",
                                 f"attachment; filename=\"phone-log-{time.strftime('%Y%m%d-%H%M%S')}.zip\"; filename*=UTF-8''{quote(name)}")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            if u.path == "/api/state":
                if onboard.UNIVERSAL:
                    return self._json({"onboard": onboard.load(), "devices": _devices(), "checking": busy["check"],
                                       "job": busy["job"], "prompts": onboard.agent_prompts(), "prefs": onboard.prefs(),
                                       "term": term.current() and term.current().info(), "guideReq": term.guide_request(),
                                       "noacct": onboard.noacct(), "version": runlog.TOOL_VERSION})
                return self._json({"logs": logs_info(), "profiles": profiles.rows(), "skills": profiles.skill_choices(), "servers": servers.listing(),
                                   "builds": profiles.BUILDS, "auths": profiles.AUTHS, "devices": _devices(), "onboard": onboard.load(), "checking": busy["check"],
                                   "job": busy["job"], "prompts": onboard.agent_prompts(), "settings": devset.listing(),
                                   "term": term.current() and term.current().info(), "guideReq": term.guide_request(),
                                   "prefs": onboard.prefs(), "noacct": onboard.noacct(), "version": runlog.TOOL_VERSION, "wda": wda_info(), "wdaAuto": auto["note"], "jev": jev_info(),
                                   "phoneBin": os.path.join(onboard.ROOT, "bin", "phone"), "base": list(onboard.BASE),
                                   "wantLogin": want_login["agent"], "cacheAsk": term.ask_texts(),
                                   "fromDmg": os.path.exists(os.path.join(onboard.CACHE, "opened-from-dmg"))})
            if u.path == "/api/term/stream":
                return self._stream(u)
            if u.path == "/api/profiles/export":       # 비밀번호 없는 JSON
                return self._json(profiles.export_data())
            self._send(404, "{}")

        def do_POST(self):
            if not self._ok_token():
                return self._send(403, "forbidden", "text/plain")
            path = urlparse(self.path).path
            if onboard.UNIVERSAL and path not in SETUP_POST:
                return self._json({"ok": False, "error": "연결 준비 전용 화면입니다"}, 404)
            n = int(self.headers.get("Content-Length", "0"))
            try:
                data = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
            except ValueError:
                return self._json({"ok": False, "error": "잘못된 요청"}, 400)
            if path not in ("/api/term/input", "/api/term/resize", "/api/log/client"):
                runlog.event(f"페이지: {path} " + json.dumps({k: v for k, v in data.items() if k not in ("accounts", "data", "pw", "trade", "key")},
                                                            ensure_ascii=False)[:300])
            try:
                if path == "/api/log/client":          # 페이지(브라우저)에서 난 오류
                    runlog.event("브라우저 오류: " + str(data.get("msg", ""))[:1500])
                    return self._json({"ok": True})
                if path == "/api/profile":
                    secrets = {}
                    for a in data.get("accounts") or []:
                        secrets[int(a.get("k") or 0)] = {"pw": a.pop("pw", "") or "", "trade": a.pop("trade", "") or ""}
                    term.known_secrets()              # 바꾸기 전 값도 터미널 기록에서 가리게 기억해 둔다(메모리에만)
                    term.remember_secrets([v for x in secrets.values() for v in x.values()])
                    r = profiles.upsert(data, secrets)
                    return self._json({"ok": True, "msg": f"{r['no']}번을 저장했습니다(계정 {len(r['accounts'])}개)"})
                if path == "/api/profiles/import":
                    res = profiles.import_data(data.get("data"))
                    rows = res["rows"]
                    need = [f"{r['no']}번 {', '.join(r['need_pw'])}" for r in rows if r["need_pw"]]
                    msg = (f"{len(rows)}개를 가져왔습니다(추가 {sum(r['new'] for r in rows)} · 바꿈 {sum(not r['new'] for r in rows)})"
                           + (f". 비밀번호를 넣어 주세요: {' / '.join(need)}" if need else "")
                           + (". 파일 안의 비밀번호는 저장하지 않았습니다" if res["dropped_secret"] else ""))
                    return self._json({"ok": True, "msg": msg})
                if path == "/api/profile/delete":
                    profiles.delete(data["no"])
                    return self._json({"ok": True, "msg": f"{data['no']}번을 지웠습니다"})
                if path == "/api/prefs":              # 쓸 폰·함께할 AI(안 쓰는 폰 묶음은 개수·한 번에 설치에서 뺀다)
                    na = data.get("noacct")
                    if isinstance(na, dict):           # '계정이 없어요'(on) · '되돌리기'(off): 그 서비스 로그인은 건너뛴다
                        left = onboard.set_noacct(str(na.get("service", "")), bool(na.get("on", True)))
                        runlog.event(f"계정 없음: {left}")
                        return self._json({"ok": True, "prefs": onboard.prefs(), "noacct": left})
                    dev = data.get("phones")
                    phones = list(onboard.PHONES) if dev == "둘 다" else [dev] if dev in onboard.PHONES else None
                    before = set(onboard.prefs()["phones"] or onboard.PHONES)
                    wa = data.get("wdaAuto")
                    p = onboard.set_prefs(phones, data.get("agent"), wda_auto=wa if isinstance(wa, bool) else None)
                    if isinstance(wa, bool):
                        runlog.event(f"WDA 저절로 다시 설치: {'켬' if wa else '끔'}")
                    added = [g for g in (p["phones"] or []) if g not in before]
                    if added:                         # 새로 고른 폰 묶음은 확인하지 않고 둔 줄이라 지금 확인한다
                        threading.Thread(target=refresh, kwargs={"groups": added}, daemon=True).start()
                    return self._json({"ok": True, "prefs": p})
                if path == "/api/jev":                # 화면 조작 엔진: 키 저장·지우기·기본 엔진(키는 키체인에만, 기록·응답에 남기지 않음)
                    from . import agent
                    msg = []
                    if data.get("forget"):
                        agent.forget_jev_key()
                        if agent.settings()["engine"] == "jev":
                            agent.set_engine("claude")
                        msg.append("키를 지웠습니다")
                    if (data.get("key") or "").strip():
                        agent.save_jev_key(data["key"])
                        msg.append("키를 키체인에 저장했습니다")
                    if data.get("engine"):
                        if data["engine"] == "jev" and not agent.jev_key():
                            return self._json({"ok": False, "error": "Jev API 키를 먼저 넣어 주세요"}, 400)
                        agent.set_engine(data["engine"])
                        msg.append("기본 엔진: " + ("Jev API" if data["engine"] == "jev" else "Claude(기존)"))
                    return self._json({"ok": True, "msg": " · ".join(msg) or "바뀐 것 없음", "jev": jev_info(now=True)})
                if path == "/api/use":                # 표시 번호와 이름표, 유니버셜에서는 기기 확인용 키도 보낸다
                    return self._json(use_device(str(data.get("what", "")), data.get("no"), str(data.get("label", "")),
                                                 str(data.get("key", ""))))
                if path == "/api/wda/renew":         # 무료 계정 7일: 서명을 새로 받아 다시 설치
                    if busy["check"]:
                        return self._json({"ok": False, "error": "다른 작업이 진행 중입니다. 끝난 뒤 다시 눌러 주세요"}, 409)
                    if onboard.phone_is_busy():
                        return self._json({"ok": False, "busy": True,
                                           "error": "폰을 쓰는 명령(테스트·로그인 등)이 도는 중입니다. 그 일이 끝난 뒤 다시 눌러 주세요"}, 409)
                    key = str(data.get("key") or "") or None
                    install = bool(data.get("install"))
                    started = run_job("wda-renew", ["wda", "wda-run"],
                                      lambda st: renew_wda(st, key=key, install=install))
                    started.wait(8)                   # 바로 거절되는 경우(다른 명령이 쓰는 중·잠김)는 바로 알린다
                    job = busy["job"]
                    if job.get("done") and job.get("error"):
                        return self._json({"ok": False, "error": job["error"], "busy": bool(job.get("busy"))}, 409)
                    return self._json({"ok": True})
                if path == "/api/check":
                    threading.Thread(target=refresh, daemon=True).start()
                    return self._json({"ok": True})
                if path == "/api/fix-all":           # AI가 할 수 있는 것을 한 번에(사람 차례는 화면만 열어 둔다)
                    picked = onboard.prefs()["phones"] if onboard.UNIVERSAL else None
                    if picked == []:
                        return self._json({"ok": False, "error": "먼저 준비할 휴대폰을 선택하세요"}, 400)
                    s = term.current() if onboard.UNIVERSAL else None
                    if s and s.running:
                        return self._json({"ok": False, "error": "AI 터미널에서 진행 중입니다"}, 409)
                    job = busy["job"]
                    if busy["check"] and job and job.get("kind") == "watch" and not job.get("done"):
                        for cid in job["ids"]:        # 안내 창에서 연 차례 하나를 지켜보는 중: 놓고 전체 설치로 넘어간다
                            onboard.later(cid)       # (로그인 창은 그대로 두니 전체 설치가 그 창을 이어서 쓴다)
                        end = time.time() + 10
                        while busy["check"] and time.time() < end:
                            time.sleep(0.2)
                    if busy["check"]:
                        return self._json({"ok": False, "error": "이미 진행 중입니다"}, 409)
                    scope = {"groups": ["맥", *picked]} if onboard.UNIVERSAL else {}
                    ids = onboard.fix_targets(need_pick=True, human=True, **scope)
                    def touch(cid):                   # 이번에 새로 손댄 줄(연결 뒤에 생긴 일·사람 차례)도 진행 목록에 넣는다
                        job = busy["job"]
                        if job and cid not in job["ids"]:
                            job["ids"] = job["ids"] + [cid]
                    run_job("fix-all", ids, lambda _s: onboard.fix_all(
                        log=_job_log, need_pick=True, wait_human=True, touch=touch, **scope))
                    return self._json({"ok": True, "ids": ids})
                if path == "/api/open-site":          # 기다리는 동안 미리 로그인: 정해 둔 사이트만 기본 브라우저로
                    return self._json({"ok": onboard.open_site(str(data.get("site", "")))})
                if path in ("/api/check-one", "/api/later", "/api/reopen"):
                    cid = str(data.get("id", ""))       # 사람 차례 창: 다 했어요(그 줄만 확인) · 나중에 하기 · 다시 열기
                    if cid not in {r[0] for r in onboard.CHECKS}:
                        return self._json({"ok": False, "error": "없는 항목"}, 400)
                    if path == "/api/later":
                        return self._json({"ok": onboard.later(cid)})
                    fn = onboard.check_one if path == "/api/check-one" else onboard.reopen
                    box = {}
                    def go():
                        try:
                            box["msg"] = fn(cid)
                        except Exception as e:  # noqa: BLE001
                            runlog.event(f"{path} 실패 {cid}", e)
                            box["err"] = "하지 못했습니다. 다시 눌러 주세요"
                    t = threading.Thread(target=go, daemon=True)
                    t.start()
                    t.join(8)                         # 대부분 바로 끝난다. 길면(폰 확인) 뒤에서 마저 하고 페이지가 다시 읽는다
                    if "err" in box:
                        return self._json({"ok": False, "error": box["err"]}, 500)
                    msg = box.get("msg")
                    return self._json({"ok": True, "msg": msg if isinstance(msg, str) else None})
                if path == "/api/setup/prompt" and onboard.UNIVERSAL:
                    from . import universal_skill
                    agent, device = str(data.get("agent", "")), str(data.get("device", ""))
                    if agent not in term.AGENTS:
                        return self._json({"ok": False, "error": "Claude Code 또는 Codex를 선택하세요"}, 400)
                    picked = onboard.prefs()["phones"]
                    if not picked or picked != term.DEVICES.get(device):
                        return self._json({"ok": False, "error": "준비할 휴대폰을 먼저 선택하세요"}, 400)
                    try:
                        universal_skill.install(agent)
                    except RuntimeError as e:
                        return self._json({"ok": False, "error": str(e)}, 409)
                    return self._json({"ok": True, "text": onboard.universal_prompt(device, agent)})
                if path == "/api/term/start":         # 테스트 온보딩 에이전트에게 맡기기
                    agent, device = str(data.get("agent", "")), str(data.get("device", ""))
                    bypass = bool(data.get("bypass"))
                    if onboard.UNIVERSAL:
                        if busy["check"]:
                            return self._json({"ok": False, "error": "설치나 확인이 끝난 뒤 터미널을 열어 주세요"}, 409)
                        picked = onboard.prefs()["phones"]
                        if not picked or picked != term.DEVICES.get(device):
                            return self._json({"ok": False, "error": "준비할 휴대폰을 먼저 선택하세요"}, 400)
                        if agent not in term.AGENTS:
                            return self._json({"ok": False, "error": "Claude Code 또는 Codex를 선택하세요"}, 400)
                        from . import universal_skill
                        try:
                            universal_skill.install(agent)
                        except RuntimeError as e:
                            return self._json({"ok": False, "error": str(e)}, 409)
                        onboard.set_prefs(agent=agent)
                        bypass = False
                    else:
                        from . import setup
                        if not setup.status()[0]:       # 에이전트가 쓸 스킬을 이 맥에 먼저 넣어 둔다
                            setup.install(make_app=False, force=False)
                    try:
                        s = term.start(agent, device, bypass,
                                       int(data.get("cols") or 100), int(data.get("rows") or 30))
                    except RuntimeError as e:
                        return self._json({"ok": False, "error": str(e)}, 409)
                    return self._json({"ok": True, "term": s.info()})
                if path == "/api/term/ask":           # 정해 둔 일(캐시 지우기)을 AI 터미널에: 돌고 있으면 입력창에 써 넣고, 없으면 그 일로 띄운다
                    plat = str(data.get("plat", ""))
                    text = term.ask_text(str(data.get("kind", "")), str(data.get("app", "")), plat)
                    s = term.current()
                    if s and s.running:
                        s.write(text.encode("utf-8"))
                        time.sleep(0.4)                      # 한 번에 보내면 Claude·Codex가 붙여 넣기로 보고 줄바꿈만 넣는다
                        s.write(b"\r")
                        return self._json({"ok": True, "how": "typed", "term": s.info()})
                    from . import setup
                    if not setup.status()[0]:
                        setup.install(make_app=False, force=False)
                    try:
                        s = term.start(str(data.get("agent", "")), term.ASK_PLATS[plat], bool(data.get("bypass")),
                                       int(data.get("cols") or 100), int(data.get("rows") or 30), job=text)
                    except RuntimeError as e:
                        return self._json({"ok": False, "error": str(e)}, 409)
                    return self._json({"ok": True, "how": "started", "term": s.info()})
                if path == "/api/term/input":
                    s = term.current()
                    if not s or not s.running:
                        return self._json({"ok": False, "error": "실행 중인 에이전트가 없습니다"}, 409)
                    s.write(str(data.get("data", "")).encode("utf-8"))
                    return self._json({"ok": True})
                if path == "/api/term/resize":
                    s = term.current()
                    if s:
                        s.resize(int(data.get("cols") or 100), int(data.get("rows") or 30))
                    return self._json({"ok": True})
                if path == "/api/term/stop":
                    term.stop()
                    return self._json({"ok": True})
                if path == "/api/ai-login":          # 처음: Claude나 Codex(ChatGPT) 하나에 로그인부터(없으면 설치 먼저)
                    k = str(data.get("agent", ""))
                    if k not in ("claude", "codex"):
                        return self._json({"ok": False, "error": "없는 AI"}, 400)
                    job = busy["job"]
                    if busy["check"] and job and job.get("kind") == "base" and not job.get("done"):
                        want_login["agent"] = k             # 필수 설치가 끝나는 대로 로그인 창을 연다
                        return self._json({"ok": True, "queued": True,
                                           "msg": "필수 프로그램 설치가 끝나는 대로 로그인 창을 엽니다"})
                    if busy["check"]:
                        return self._json({"ok": False, "error": "이미 진행 중입니다. 끝난 뒤 다시 눌러 주세요"}, 409)
                    def ai_login(_s, k=k):
                        if onboard.ai_login_state(k)[0] is None:          # 프로그램이 없거나 아직 안 돌면 먼저 설치
                            onboard.fix_all(log=_job_log, only_id=f"{k}-cli")
                        onboard.fix_all(log=_job_log, only_id=f"{k}-login", wait_human=True)
                    run_job("watch", [f"{k}-cli", f"{k}-login"], ai_login)
                    return self._json({"ok": True})
                if path == "/api/fix":
                    cid = str(data.get("id", ""))
                    if cid not in {r[0] for r in onboard.CHECKS}:
                        return self._json({"ok": False, "error": "없는 항목"}, 400)

                    if onboard.watched_elsewhere(cid):   # AI 터미널의 phone 명령이 이 차례를 지켜보는 중: 창만 다시 연다
                        return self._json({"ok": True, "msg": onboard.reopen(cid)})
                    if busy["check"]:
                        return self._json({"ok": False, "error": "이미 진행 중입니다"}, 409)
                    if onboard.watchable(cid):      # 사람 차례: 화면을 열고 끝날 때까지 지켜본다('허용' 대신 누르기·맥 화면 카드)
                        run_job("watch", [cid], lambda _s: onboard.fix_all(log=_job_log, only_id=cid, wait_human=True))
                    else:
                        run_job("fix", [cid], lambda _s: onboard.fix_all(log=_job_log, only_id=cid))
                    return self._json({"ok": True})
            except (ValueError, KeyError, SystemExit) as e:
                runlog.event(f"페이지 요청 거절 {path}: {e}")
                return self._json({"ok": False, "error": str(e)}, 400)
            except Exception as e:  # noqa: BLE001
                runlog.event(f"페이지 서버 오류 {path}", e)
                return self._json({"ok": False, "error": "처리하지 못했습니다. '다시 확인'을 눌러 보고, 계속 안 되면 테스트폰 앱을 다시 여세요."}, 500)
            self._json({"ok": False, "error": "없는 경로"}, 404)

    srv = None
    for p in (port, port + 1, port + 2, 0):
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", p), H)
            break
        except OSError:
            continue
    url = f"http://127.0.0.1:{srv.server_address[1]}/?t={token}" + (f"#{tab}" if tab else "")
    ready_file = os.environ.get("PHONE_SETUP_READY_FILE") if onboard.UNIVERSAL else None
    address_file = ready_file or URL_FILE
    os.makedirs(os.path.dirname(address_file), exist_ok=True)
    with open(address_file, "w", opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
        f.write(url)
    os.chmod(address_file, 0o600)
    print("페이지:", url.split("?")[0], "(토큰 주소는", address_file, ")", flush=True)
    if open_browser:                    # 브라우저가 늦게 떠도 서버는 바로 응답하게(뒤에서 연다)
        threading.Thread(target=subprocess.run, args=(["open", url],), daemon=True).start()
    def start_base():
        """필수 프로그램 설치(앱으로 열 때). 처음 점검이 끝난 뒤 안 된 것이 있으면 한 번만 돈다.
        설치 중에 누른 로그인은 끝나자마자 이어서 연다."""
        refresh()
        if not onboard.base_todo():
            return
        for _ in range(60):                      # 다른 작업(사람이 먼저 누른 설치 등)이 끝나길 잠깐 기다린다
            if not busy["check"]:
                break
            time.sleep(1)
        if busy["check"] or not onboard.base_todo():
            return
        def go(_s):
            onboard.install_base(log=_job_log)
            k, want_login["agent"] = want_login["agent"], None
            if k:
                if onboard.ai_login_state(k)[0] is False:
                    onboard.fix_all(log=_job_log, only_id=f"{k}-login", wait_human=True)
        run_job("base", list(onboard.BASE), go)

    threading.Thread(target=start_base if auto_base else refresh, daemon=True).start()
    if auto_base:                                     # 앱으로 열었을 때만(시험 서버는 저절로 설치하지 않는다)
        threading.Thread(target=auto_renew_loop, daemon=True).start()
    def expire():                       # 에이전트가 일하는 중이거나 설치 작업 중이면 닫지 않고 5분 뒤 다시 본다
        s = term.current()
        job = busy["job"]
        if (s and s.running) or (job and not job.get("done")):
            schedule(300)
        else:
            srv.shutdown()
    def schedule(seconds):
        timer = threading.Timer(seconds, expire)
        timer.daemon = True
        timer.start()
    schedule(minutes * 60)
    if ready_file:
        def parent_closed():
            import sys
            sys.stdin.buffer.read()
            srv.shutdown()
        threading.Thread(target=parent_closed, daemon=True).start()
    try:
        srv.serve_forever()
    finally:
        term.stop()
        srv.server_close()
        try:
            os.remove(address_file)
        except OSError:
            pass
        print("페이지를 닫았습니다.", flush=True)


def _live_url(timeout=3):
    """page.url이 가리키는 곳이 정말 이 페이지 서버면 그 주소, 아니면 None.
    다른 로컬 서버가 같은 포트에서 200을 줘도 속지 않게 응답의 onboard·version 키를 본다.
    파일은 확실히 없어졌을 때만 지운다(연결 거절·남의 응답). 늦게 답하는 서버(브라우저를 띄우는 중·
    확인이 오래 걸림)는 살아 있는 것으로 보고 그 주소를 돌려준다."""
    try:
        url = open(URL_FILE).read().strip()
    except OSError:
        return None
    import socket, urllib.error, urllib.request
    try:
        with urllib.request.urlopen(url.split("#")[0].replace("/?", "/api/state?"), timeout=timeout) as r:
            body = json.loads(r.read().decode("utf-8"))
        if isinstance(body, dict) and "onboard" in body and "version" in body:
            return url
    except urllib.error.HTTPError:            # 응답은 왔지만 우리 서버가 아님(토큰이 다른 옛 서버·남의 서버)
        pass
    except urllib.error.URLError as e:
        if isinstance(e.reason, (socket.timeout, TimeoutError)):
            return url
        if not isinstance(e.reason, ConnectionRefusedError):
            return None                       # 확실하지 않으면 지우지 않는다
    except (socket.timeout, TimeoutError):
        return url
    except ConnectionRefusedError:
        pass
    except ValueError:                        # JSON이 아님: 남의 서버
        pass
    except Exception:  # noqa: BLE001
        return None
    try:
        os.remove(URL_FILE)
    except OSError:
        pass
    return None


def running():
    return bool(_live_url())


def start_background(tab="", minutes=180):
    """페이지 서버를 따로 띄우고(이 명령이 끝나도 계속) 브라우저를 연다."""
    import sys
    root = os.path.dirname(HERE)
    logf = open(os.path.join(onboard.CACHE, "page.log"), "a")
    subprocess.Popen([sys.executable, "-m", "phone", "page", "--serve", "--minutes", str(minutes)] + ([tab] if tab else []),
                     cwd=root, stdout=logf, stderr=logf, stdin=subprocess.DEVNULL, start_new_session=True,
                     env={**os.environ, "PYTHONPATH": root})
    for _ in range(30):
        time.sleep(0.3)
        if running():
            return True
    return False


def open_existing(tab=""):
    """이미 떠 있는 페이지를 다시 연다(새 창). 없으면 False."""
    url = _live_url()
    if not url:
        return False
    subprocess.run(["open", url.split("#")[0] + (f"#{tab}" if tab else "")])
    return True

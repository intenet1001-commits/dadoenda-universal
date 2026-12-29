"""phone — USB로 연결한 테스트폰(안드로이드·아이폰)을 말 한마디로 준비하고 쓰는 도구.

  phone                       지금 상태(연결된 폰, 페이지, 에이전트 번호)
  phone onboard [--fix] [--wait 분]   연결 준비 점검(--fix면 AI가 고칠 수 있는 것을 고친다)
                [--no-account claude|codex|figma]  그 계정이 없으면 로그인을 건너뛴다(--has-account로 되돌림)
  phone setup                 이 맥에 설치: 어느 폴더에서나 쓰는 전역 스킬(Claude·Codex)과 앱 아이콘 '테스트폰'
  phone page [사번|대화법|준비] 사람이 보는 로컬 페이지 열기(안 주면 에이전트 번호, 처음이면 연결 준비)
  phone use iphone <번호|모델> | android <번호|시리얼> | default 안드로이드|아이폰
  phone profiles              에이전트 번호 목록(비밀번호는 저장 여부만)
  phone profiles export [파일|-] / import <파일>   번호를 JSON으로 내보내기·가져오기(비밀번호는 빠짐)
  phone guide [항목]           페이지에 따라하기 사진을 크게 띄우기(안 주면 지금 사람 차례 첫 항목)
  phone pw <번호> [계정] [--trade]   비밀번호를 표준 입력으로 받아 키체인에 넣기(대화창으로 받은 것)
  phone profile <번호> 서버=운영 화면다운로드=끔 ...   비밀번호 아닌 값 바꾸기(서버=그대로 · 프롬프트="…")
  phone go <번호> [계정] [--android|--iphone] [--relogin]   그 번호대로 설치·서버·실행·로그인·시작 메뉴까지
                              (--relogin: 이미 로그인돼 있으면 로그아웃하고 그 계정으로 다시)
  phone prod [나무|엔투] [--no-download]   운영(실거래) 서버로 쉽게 접속(초보자용) · 로그인 화면까지만
  phone install [나무|엔투|설정] [--build test] [--force]   (안드로이드)
  phone server <서버> [--app 나무|엔투] [--download on|off]   서버 바꾸고 앱 다시 실행(앱을 안 주면 앞에 있는 앱)
  phone launch [나무|엔투] [--fresh]                         (앱을 안 주면 앞에 있는 앱, 없으면 마지막 go 앱)
  phone login <번호> [계정]
  phone menu [메뉴 이름] [--app 나무|엔투]   전체메뉴 열기 / 그 메뉴로 이동(앱을 안 주면 앞에 있는 앱)
  phone set <설정> <값>        예: phone set 다크모드 켜 · phone set 밝기 80 · phone set 화면꺼짐 10분
  phone get <설정>
  phone open <화면>            예: phone open 개발자옵션 · phone open 와이파이 · phone open 앱정보 나무
  phone cache [나무|엔투]       앱 캐시만 지우기(로그인·설정은 그대로). 아이폰은 방법을 알려 주고 묻는다(--iphone [--open])
  phone settings              바꿀 수 있는 설정·열 수 있는 화면 목록
  phone shot [파일]            화면 캡처(경로를 알려 준다)
  phone read                  화면 글자 읽기
  phone type "<글자>" [--enter]  입력 중인 칸에 글자 넣기(챗봇 질문·검색어, 안드로이드는 영어·숫자만). 비밀번호는 안 넣는다
  phone report start "<제목>" [번호-계정]   테스트 결과 묶음 시작(환경: 기기·앱 버전·번호-계정·서버, 번호를 안 주면 마지막 go)
  phone report add "<단계>" [--result "<결과>"] [--file 그림]   지금 화면을 찍어 단계로 넣기
  phone report export [--figma] [--excel] [--local] [--out 폴더]   캡처 저장(안 고르면 번호의 '캡처 저장 장소', 없으면 로컬 폴더)
  phone report status | list   지금 묶음 · 최근 묶음
  phone tap "<글자>" | <x> <y> [--base WxH]  글자를 찾아 누르기(아이폰 좌표는 포인트, --base: 기록 해상도 좌표를 지금 화면 비율로)
                              매매·이체 버튼(매수·매도·주문하기·이체·송금 등)은 누르지 않고 코드 3으로 멈춘다
  phone device [--json]       지금 기기 정보(모델·OS·해상도·밀도·글자 크기·앱 버전) — 스킬에 남는 그대로
  phone skill new "<제목>" --app 나무|엔투|공통 [--id 이름]   반복 작업 스킬 뼈대(기기 정보 포함)를 만든다
  phone skill stamp|check|sync <스킬> · phone skill list   기기 다시 기록 · 지금 기기와 비교 · 두 사본 맞추기 · 목록
  phone back | home | wake
  phone log [--no-shots] [--out 폴더] [--open]   문제 확인용 로그 묶음(zip)을 다운로드 폴더에 만든다(비밀번호·기기 고유번호는 가림)
  phone log list              최근 명령 기록과 끝난 코드
  phone wda                   아이폰 조종 앱(WDA) 서명 남은 기간(무료 Apple 계정은 7일)
  phone wda renew             서명을 새로 받아 WDA를 다시 설치·실행(아이폰 연결·잠금 해제, 2~5분)
  phone wda teams | team <번호>   서명할 Xcode 팀 목록(번호만, 팀 ID는 안 보임) · 그 번호로 고르기

기기 고르기: --android / --iphone. 안 주면 연결된 한쪽, 둘 다면 `phone use default`로 정한 쪽.
끝난 코드: 0 성공 · 1 실패 · 2 사람 확인 필요 · 3 위험 화면·누르지 않는 버튼이라 멈춤 · 4 준비 안 됨
          · 5 로그인 실패(다시 시도 금지) · 64 명령을 잘못 씀 · 130 중단
"""
import argparse, difflib, json, os, re, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
TPL = os.path.join(HERE, "assets", "keypad")
SHOTS = os.path.expanduser("~/Library/Caches/phone-test/shots")


def log(*a):
    print(*a, flush=True)
    from . import runlog
    runlog.write(" ".join(str(x) for x in a))


_PLAT = {"last": None}   # 이 명령이 다룬 기기(실패 화면을 찍을 때 쓴다)


def _mask(serial):
    """시리얼·기기 ID는 앞뒤 2글자만 보인다(개인정보)."""
    s = str(serial or "")
    return s if len(s) <= 4 else s[:2] + "…" + s[-2:]


# ---------------- 기기 ----------------

_NOTES = {"android": "", "shown": set()}


def _setup_env():
    """안드로이드가 여러 대거나 정해 둔 폰이 빠져 있어도 쓸 폰 하나를 ANDROID_SERIAL로 정한다(사람이 정해 둔 값은 바꾸지 않음)."""
    if os.environ.get("PHONE_UNIVERSAL_SETUP") == "1":
        from . import onboard
        onboard._pin_serial()
        return
    from . import config
    c = config.load()
    if os.environ.get("ANDROID_SERIAL"):
        return
    try:
        from . import adb
        serial, note = adb.choose(c.get("android"))
    except Exception:  # noqa: BLE001  (adb가 없어도 다른 명령은 된다)
        serial, note = c.get("android"), ""
    if serial:
        os.environ["ANDROID_SERIAL"] = serial
        if serial != c.get("android"):
            os.environ["PHONE_ANDROID_PINNED"] = serial   # 저절로 고른 값(사람이 직접 정한 값 아님, onboard.PINNED_ENV)
    _NOTES["android"] = note


def _note(plat):
    """여러 대 중 저절로 고른 폰이면 한 번만 알린다."""
    if plat == "android":
        msg = _NOTES["android"]
    else:
        from . import ios
        msg = ios.NOTE["msg"]
    if msg and msg not in _NOTES["shown"]:
        _NOTES["shown"].add(msg)
        log("· " + msg)


def android_on():
    try:
        from . import adb
        return bool(adb.devices())
    except Exception:  # noqa: BLE001
        return False


def iphone_on():
    try:
        from . import ios
        ios.pick()
        return True
    except BaseException:  # noqa: BLE001
        return False


def platform(args=None, want=None):
    _PLAT["last"] = p = _platform(args, want)
    try:
        _note(p)
    except Exception:  # noqa: BLE001
        pass
    return p


def _platform(args=None, want=None):
    if args is not None and getattr(args, "android", False):
        return "android"
    if args is not None and getattr(args, "iphone", False):
        return "ios"
    if want in ("안드로이드", "android"):
        return "android"
    if want in ("아이폰", "iphone", "ios"):
        return "ios"
    a, i = android_on(), iphone_on()
    if a and not i:
        return "android"
    if i and not a:
        return "ios"
    if not a and not i:
        raise SystemExit("연결된 폰이 없습니다. USB를 꽂고 `phone onboard`로 연결 준비를 확인하세요")
    from . import config
    d = config.load().get("default")
    if d in ("android", "ios"):
        return d
    raise SystemExit("안드로이드와 아이폰이 둘 다 연결돼 있습니다. --android 또는 --iphone 을 붙이거나 "
                     "`phone use default 안드로이드|아이폰`으로 정해 주세요")


# ---------------- 상태 ----------------

def connected_summary():
    """연결된 폰 모두(번호는 `phone use android|iphone <번호>`의 번호). 쓰는 폰에 ●."""
    parts = []
    try:
        from . import adb
        ds = adb.devices()
        cur = os.environ.get("ANDROID_SERIAL")
        if ds:
            parts.append(f"안드로이드 {len(ds)}대(" + " · ".join(f"{'●' if x == cur else ''}{i} {adb.model(x)}" for i, x in enumerate(ds, 1)) + ")")
    except Exception:  # noqa: BLE001
        pass
    try:
        from . import ios
        wired = [d for d in ios.devices() if d["transport"] == "wired"]
        if wired:
            try:
                cur = ios.pick()["id"]
            except BaseException:  # noqa: BLE001
                cur = None
            parts.append(f"아이폰 {len(wired)}대(" + " · ".join(f"{'●' if d['id'] == cur else ''}{i} {ios.label(d)}" for i, d in enumerate(wired, 1)) + ")")
    except Exception:  # noqa: BLE001
        pass
    return "연결된 폰: " + (" · ".join(parts) if parts else "없음") + ("  (● 지금 쓰는 폰)" if parts else "")


def cmd_status(a):
    from . import profiles, web, config
    c = config.load()
    log(connected_summary())
    if android_on():
        from . import adb, apps
        model = adb.sh("getprop ro.product.model").strip()
        ver = adb.sh("getprop ro.build.version.release").strip()
        log(f"안드로이드: {model} · Android {ver}" + (f" (지정 {_mask(c['android'])})" if c.get("android") else ""))
        for app in ("나무", "엔투"):
            log("  " + apps.describe(app))
        log(f"  앞에 있는 앱: {_app_name(adb.focus())}")
    else:
        log("안드로이드: 연결 안 됨")
    try:
        from . import ios
        d = ios.pick()
        log(f"아이폰: {d['model']} · iOS {d['os']}")
        for x in ios.apps():
            if x["app"] in ("나무", "엔투", ios.SETTINGS_APP, "WDA"):
                log(f"  {x['app'] if x['app'] != 'WDA' else '아이폰 조종 앱(WDA)'}: {x['version'] or '없음'}")
        log("  조종 앱 상태: " + ("응답함" if ios.wda(launch=False) else "꺼짐(쓸 때 자동으로 띄움 · 안 되면 `phone onboard`)"))
        from . import wda
        info = wda.profile_info()           # security cms를 한 번만 부른다
        if info:
            log("  조종 앱 " + wda.expiry_text(info) + (" → `phone wda renew`" if _wda_soon(info) else ""))
    except SystemExit as e:
        log(f"아이폰: {e}")
    rows = profiles.rows()
    log(f"에이전트 번호 {len(rows)}개" + ("" if rows else " — `phone page`로 넣어 주세요"))
    for r in rows:
        log("  " + profiles.describe(r))
    log("페이지: " + ("열려 있음" if web.running() else "닫힘(`phone page`)"))


def _app_name(focus):
    """앞에 있는 화면(패키지/액티비티) → 사람이 아는 이름(나무·엔투·모바일환경설정). 모르는 앱만 패키지 이름."""
    from . import apps
    f = focus or ""
    if not f:
        return "?"
    names = {v["pkg"]: ("모바일환경설정" if k == "설정" else k) for k, v in apps.APPS.items()}
    names.update({"com.sec.android.app.launcher": "홈 화면", "com.android.settings": "설정",
                  "com.android.vending": "Play 스토어"})
    pkg = f.split("/")[0].strip()
    return names.get(pkg, pkg or f)


# ---------------- 페이지 ----------------

TABS = {"준비": "setup", "연결": "setup", "setup": "setup", "프로필": "profiles", "계정": "profiles", "사번": "profiles",
        "에이전트사번": "profiles", "profiles": "profiles", "말": "say", "say": "say", "명령": "say", "대화법": "say",
        "대화": "say", "에이전트대화법": "say", "개발자": "dev", "개발자정보": "dev", "dev": "dev"}


def cmd_page(a):
    from . import onboard, web
    tab = TABS.get(a.tab, "setup") if a.tab else ""     # 안 주면 페이지가 고른다(번호가 있으면 에이전트 번호, 처음이면 연결 준비)
    if a.serve:
        if onboard.UNIVERSAL:
            return web.serve(port=0, minutes=a.minutes, open_browser=not a.no_open, tab="setup")
        return web.serve(minutes=a.minutes, open_browser=not a.no_open, tab=tab, auto_base=True)
    if web.open_existing(tab):
        log("페이지를 다시 열었습니다(브라우저 새 탭).")
        return
    if not web.start_background(tab=tab, minutes=a.minutes):
        raise RuntimeError("페이지를 띄우지 못했습니다. 잠시 뒤 다시 열어 보고, 그래도 안 되면 `phone log`로 로그를 보내 주세요")
    log(f"페이지를 열었습니다({a.minutes}분 동안). 아이디·비밀번호는 이 페이지나 AI 대화창으로 넣습니다(키체인에만 저장).")


# ---------------- 온보딩 ----------------

def cmd_setup(a):
    from . import onboard

    if onboard.UNIVERSAL:
        from . import universal_skill
        log(universal_skill.install())
        return
    from . import setup
    for line in setup.install():
        log(line)
    ok, detail = setup.status()
    if not ok:
        raise RuntimeError(detail)
    log(f"\n이 맥에 설치 끝({setup.ROOT})." + ("" if setup.bundled() else
        " 폴더를 옮기거나 다른 맥에 복사하면 그 자리에서 `bin/phone setup`을 다시 실행합니다."))


def cmd_onboard(a):
    from . import onboard, web
    for svc in a.no_account:
        onboard.set_noacct(svc, True)
        log(f"{onboard.SERVICE_LABEL[svc]} 계정 없음: 그 로그인은 건너뜁니다(되돌리기: --has-account {svc})")
    for svc in a.has_account:
        onboard.set_noacct(svc, False)
        log(f"{onboard.SERVICE_LABEL[svc]} 계정 있음: 로그인 차례에 다시 넣습니다")
    if not a.no_page and not web.running():
        web.start_background(tab="setup", minutes=180)
    groups = a.only or None
    rows = onboard.run_checks(groups, log=_row_log)
    if a.fix and a.wait:                # 사람 차례도 한 번에 하나씩 띄워 끝날 때까지 지켜본다(페이지 '한 번에 설치'와 같다:
        log("\nAI가 설치하고, 사람 차례는 맥 화면 카드와 페이지 창으로 하나씩 띄웁니다. "   # '허용' 대신 누르기·맥 화면 카드)
            "로그인 창의 '허용'은 AI가 누릅니다.")
        rows = onboard.fix_all(groups, log=log, wait_human=True)
        a.wait = 0                      # 이미 기다렸다(아래 되풀이 안 함)
    elif a.fix:
        rows = onboard.fix_all(groups, log=log)
    mine = lambda rs: [r for r in rs if not groups or r["group"] in groups]   # --only면 그 묶음만(나머지는 예전 저장값)
    left = [r for r in mine(rows) if r["ok"] is False]
    if not left:
        if onboard.UNIVERSAL:
            log("\n연결 준비가 끝났습니다. 유니버셜에서 기기를 다시 검색하세요.")
        else:
            log("\n연결 준비 끝. `phone go <번호>`로 바로 쓰면 됩니다." if not groups else f"\n{', '.join(groups)} 준비 끝.")
        return
    if a.wait:
        log(f"\n사람 차례 {len(left)}개를 페이지에 띄워 두고 {a.wait}분까지 기다립니다.")
        end = time.time() + a.wait * 60
        while time.time() < end and left:
            time.sleep(8)
            rows = onboard.run_checks(groups)
            if a.fix:
                rows = onboard.fix_all(groups, log=log, quiet=True)
            now = [r for r in mine(rows) if r["ok"] is False]
            for r in left:
                if r["id"] not in {x["id"] for x in now}:
                    log(f"  ✓ {r['title']}")
            left = now
    if left:
        log("\n남은 일(사진 안내: `phone guide <항목>`):")
        for r in left:
            who = {"ai": "AI", "phone": "폰에서", "input": "입력", "approve": "승인"}.get(r["who"], r["who"])
            log(f"  [{who}] {r['group']} · {r['title']} (항목 {r['id']}): {r['detail']}"
                + (f"\n         → {r['human']}" if r["human"] else ""))
        # 끝난 코드: AI가 고칠 일이 실패로 남았으면 1, 사람 차례만 남았으면 2
        sys.exit(1 if any(r["who"] == "ai" for r in left) else 2)


def _row_log(r):
    mark = {True: "✓", False: "✗", None: "·"}[r["ok"]]
    log(f"{mark} {r['group']} · {r['title']}: {r['detail']}")


def cmd_guide(a):
    from . import term
    try:
        cid, title = term.request_guide(" ".join(a.what))
    except ValueError as e:
        raise SystemExit(str(e))
    log(f"페이지에 '{title}' 사진 안내를 띄웠습니다(id {cid}).")


def cmd_log(a):
    from . import runlog
    if a.action == "list":
        shown = runlog.recent_details(20)
        for r in shown:
            code = r["code"]
            log(f"{'진행 중/끊김' if code is None else ('성공' if code == 0 else f'코드 {code}'):<10} {r['name']}"
                + (f"\n           {r['cmd']}" if r["cmd"] else "") + (f"\n           {r['why']}" if r["why"] else ""))
        total = runlog.count_runs()
        if total > len(shown):
            log(f"(최근 {len(shown)}개만 보였습니다 · 모두 {total}개, 더 오래된 것은 기록 폴더에서 보거나 "
                "`phone log`로 묶어 받으세요)")
        log(f"기록 폴더: {runlog.RUNS}")
        return
    log("로그 묶음을 만드는 중(비밀번호·토큰·기기 고유번호·이름은 가립니다)…")
    path = runlog.export(a.out, shots=not a.no_shots, days=a.days)
    log(f"만들었습니다: {path}")
    log("이 파일을 도구 담당자에게 보내 주세요." + ("" if a.no_shots else " 실패 순간의 폰 화면 사진이 들어 있습니다(빼려면 --no-shots)."))
    if a.open:
        subprocess.run(["open", "-R", path])


def _wda_soon(info):
    from . import wda
    return bool(info.get("soon", info["days"] <= getattr(wda, "SOON_DAYS", 2)))


def _team_key(tid):
    """팀 ID 대신 설정에 남기는 값(번들 ID에 쓰는 것과 같은 해시 8자리). 팀 ID는 파일·화면에 쓰지 않는다."""
    import hashlib
    return hashlib.sha1(tid.encode()).hexdigest()[:8]


def _wda_teams(a):
    """`phone wda teams` · `phone wda team <번호>`: Xcode 계정의 팀을 번호로만 보여 주고 고른다(팀 ID는 안 보임)."""
    from . import config, wda
    ts = wda.teams()
    if not ts:
        raise wda.NeedPerson(wda.no_team_msg())
    try:
        now = wda.team()
    except RuntimeError:
        now = None
    if a.action == "teams":
        for i, (tid, paid) in enumerate(ts, 1):
            log(f"{i}: {'유료 팀(서명 1년)' if paid else '무료 개인 팀(서명 7일)'}" + (" ← 지금 씀" if tid == now else ""))
        log("바꾸려면 `phone wda team <번호>` 다음 `phone wda renew`(그 팀으로 WDA를 새로 만듭니다, 2~5분)")
        return
    v = (a.value or "").strip()
    if not v.isdigit() or not 1 <= int(v) <= len(ts):
        raise SystemExit(f"팀 번호는 1~{len(ts)}입니다. `phone wda teams`로 목록을 보세요")
    tid, paid = ts[int(v) - 1]
    config.save(wda_team=_team_key(tid))
    kind = "유료 팀" if paid else "무료 개인 팀"
    if tid == now:
        log(f"{v}번({kind})을 이미 쓰고 있습니다. 그대로 둡니다")
    else:
        log(f"WDA 서명 팀을 {v}번({kind})으로 정했습니다. 아직 이 팀의 WDA는 없습니다 → 지금 `phone wda renew`를 "
            "한 번 하세요(2~5분, 아이폰 연결·잠금 해제). 그 전까지는 예전 팀 WDA가 켜져 있으면 그것을 쓰고, "
            "꺼져 있으면 아이폰 명령이 'WDA가 응답하지 않습니다'로 멈춥니다")


def cmd_wda(a):
    from . import ios, wda
    if a.action in ("teams", "team"):
        return _wda_teams(a)
    if a.action == "open":               # Xcode 26 팀 고르기: 조종 앱 프로젝트를 Xcode로 연다(사람이 'Team'만 고른다)
        if not wda.open_project():
            raise SystemExit("아이폰을 조종할 준비(조종 앱 만들기 도구)가 아직 없습니다. 연결 준비 페이지에서 '한 번에 설치'를 누르거나 `phone onboard --fix`를 실행하세요")
        log("Xcode에 조종 앱 프로젝트를 열었습니다. TARGETS 'WebDriverAgentRunner' › 'Signing & Capabilities' › "
            "'Team'에서 내 이름(Personal Team)을 골라 주세요(빨간 오류 글은 괜찮습니다)")
        return
    info = wda.profile_info()
    if a.action != "renew":
        if not info:
            log("이 맥의 WDA를 아직 만들지 않았습니다(`phone onboard --fix --only 아이폰`)")
            return
        try:
            d = ios.pick()
        except SystemExit:
            d = None
        pe = wda.phone_expiry(d["udid"]) if d else None
        if pe:
            info = wda.with_expiry({**info, "source": "phone"}, pe)
        where = "연결된 아이폰 기준" if info.get("source") == "phone" else "이 맥에서 만든 WDA 기준"
        log(f"아이폰 조종 앱(WDA): {wda.expiry_text(info)} · 끝나는 때 "
            f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(info['expires']))}({where})"
            + (f" · 권장 재설치일 {info['renewText']}" if info.get("renewText") else ""))
        if _wda_soon(info):
            log("곧 끝납니다. `phone wda renew`로 미리 다시 설치하세요(끝나도 다음에 아이폰을 쓸 때 저절로 다시 설치합니다).")
        return
    d = ios.pick()
    log("WDA 서명을 새로 받아 다시 설치합니다(2~5분, 아이폰 잠금을 풀어 두세요)…")
    # 사람 할 일(wda.NeedPerson)은 그대로 올려 보낸다 → main이 코드 2(사람 확인 필요)로 끝낸다
    info = wda.renew(d["udid"], d.get("os") or "", ready=lambda: ios._forward() and ios._ready(), log=log)
    log(f"다시 설치했습니다 · {wda.expiry_text(info)}")


def _pick_device(value, wired, every):
    """번호(1부터, USB 연결 순서) · 모델(하나뿐일 때) · 이름·ID(예전 방식)로 고른다."""
    v = (value or "").strip()
    if v.isdigit() and 1 <= int(v) <= len(wired):
        return wired[int(v) - 1]
    same = [x for x in wired if (x.get("model") or "").replace(" ", "").lower() == v.replace(" ", "").lower()]
    if len(same) == 1:
        return same[0]
    return next((x for x in every if v in (x.get("name"), x.get("id"), x.get("udid"))), None)


def cmd_use(a):
    from . import config
    if a.what == "iphone":
        from . import ios
        ds = ios.devices()
        wired = [x for x in ds if x["transport"] == "wired"]
        d = _pick_device(a.value, wired, ds)
        if not d:
            raise SystemExit(f"아이폰 '{a.value}'를 고르지 못했습니다. 번호나 모델로 고르세요: "
                             + (", ".join(f"{i}: {x['model']} · iOS {x['os']}" for i, x in enumerate(wired, 1))
                                or "USB로 연결된 아이폰 없음"))
        config.save(iphone=d["id"], iphone_name=d["name"])     # 이름은 설정에만(로그 묶음에서 가릴 때 쓴다)
        log(f"테스트 아이폰: {d['model']} · iOS {d['os']}")
    elif a.what == "android":
        from . import adb
        serials = adb.devices()
        v = a.value
        if v.isdigit() and 1 <= int(v) <= len(serials) and v not in serials:
            v = serials[int(v) - 1]
        config.save(android=v)
        log(f"테스트 안드로이드: {_mask(v)}" + ("" if v in serials else " (지금 연결돼 있지 않음)"))
    else:
        v = {"안드로이드": "android", "android": "android", "아이폰": "ios", "iphone": "ios", "ios": "ios"}.get(a.value)
        if not v:
            raise SystemExit("default 는 안드로이드 또는 아이폰")
        config.save(default=v)
        log(f"둘 다 연결돼 있으면 {a.value}에서 합니다")


# ---------------- 프로필 ----------------

KEYS = {"서버": "server", "server": "server", "안드로이드서버": "server", "아이폰서버": "server_ios", "server_ios": "server_ios",
        "iphone서버": "server_ios", "ios서버": "server_ios", "앱": "app", "app": "app", "기기": "device", "device": "device",
        "빌드": "build", "build": "build", "화면다운로드": "download", "다운로드": "download", "download": "download",
        "아이디": "id", "id": "id", "로그인": "login", "login": "login", "새로시작": "fresh", "fresh": "fresh",
        "로그인방식": "auth", "방식": "auth", "auth": "auth",
        "시작메뉴": "start", "메뉴": "start", "start": "start", "별칭": "name",
        "스킬": "skill", "skill": "skill", "슬래시명령": "skill",
        "프롬프트": "prompt", "prompt": "prompt", "할일": "prompt", "메모": "prompt", "memo": "prompt",
        "이름": "name", "name": "name", "계정": "account", "account": "account", "기본계정": "account",
        "계정메모": "acct_memo", "캡처저장": "export", "캡처저장장소": "export", "저장장소": "export",
        "결과내보내기": "export", "내보내기": "export", "export": "export",
        "캡처기준": "capture", "캡처범위": "capture", "캡처": "capture", "capture": "capture"}


def cmd_profiles(a):
    from . import profiles
    act = {"내보내기": "export", "가져오기": "import"}.get(a.action, a.action)
    if act == "export":
        return _profiles_export(a.file)
    if act == "import":
        return _profiles_import(a.file)
    rows = profiles.rows()
    if not rows:
        log("에이전트 번호이 없습니다. `phone page 프로필`로 페이지를 열어 넣어 주세요.")
    for r in rows:
        log(profiles.describe(r))
        for line in r.get("prompt", "").splitlines():
            log(f"    {line}")


def _profiles_export(path=None):
    from . import profiles
    data = profiles.export_data()
    if path == "-":
        print(json.dumps(data, ensure_ascii=False, indent=1))
        return
    path = os.path.expanduser(path or os.path.join("~/Downloads", time.strftime("phone-profiles-%Y%m%d-%H%M.json")))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    log(f"번호 {len(data['profiles'])}개를 내보냈습니다(비밀번호 없음): {path}")


def _profiles_import(path):
    from . import profiles
    if not path:
        raise SystemExit("가져올 JSON 파일을 주세요: phone profiles import <파일>")
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        raise SystemExit(f"파일이 없습니다: {path}")
    except ValueError as e:
        raise SystemExit(f"JSON이 아닙니다: {e}")
    try:
        res = profiles.import_data(data)
    except ValueError as e:
        raise SystemExit(f"가져오지 않았습니다(아무것도 바꾸지 않음): {e}")
    for r in res["rows"]:
        need = f" · 비밀번호 필요: {', '.join(r['need_pw'])}" if r["need_pw"] else ""
        log(f"{r['no']}번 {'추가' if r['new'] else '바꿈'} (계정 {r['accounts']}개){need}")
    if res["dropped_secret"]:
        log("파일 안의 비밀번호 칸은 저장하지 않았습니다(비밀번호는 키체인에만 둡니다)")
    if any(r["need_pw"] for r in res["rows"]):
        log("비밀번호는 `phone page 프로필`에서 넣거나, 대화창에 알려 주면 AI가 `phone pw`로 넣습니다")


def cmd_pw(a):
    """비밀번호를 표준 입력으로 받아 키체인에 넣는다(명령줄 인자로 받지 않는다 — ps에 보이지 않게)."""
    from . import profiles
    if sys.stdin.isatty():
        import getpass
        pw = getpass.getpass(f"{a.no}-{a.account or '기본'} 계정 {'거래 ' if a.trade else ''}비밀번호: ")
    else:
        pw = sys.stdin.read()
    r = profiles.set_password(a.no, a.account, pw, trade=a.trade)
    log(f"{profiles.label(r['no'], r['k'])} 계정({r['id']}) {'거래 ' if r['trade'] else ''}비밀번호를 키체인에 넣었습니다")


def _log_prompt(p):
    """`phone go`가 끝난 뒤 AI가 이어서 할 일: 번호에 걸어 둔 스킬 → 프롬프트. 둘 다 없으면 사람이 말한 테스트를 한다."""
    from . import profiles, servers
    srv = "폰 설정 그대로" if p["server"] == servers.KEEP else f"{p['server']} 서버"
    if p.get("kept"):       # 확인하지 않은 계정의 아이디는 찍지 않는다
        who = "이미 로그인된 계정(어느 계정인지 확인 안 함 · 바꾸려면 --relogin)"
    elif p.get("id"):
        who = f"계정 {profiles.label(p['no'], p['k'])} {p['id']}" + (" 로그인" if p["login"] else " (로그인 안 함)")
    else:
        who = "계정 없음"
    log(f"준비됨: {p['no']}번 · {p['app']} · {srv} · {who}")
    cap = p.get("capture", "")
    if cap == "off":
        log("캡처 기준: 끔 — 화면을 찍을 때 기준을 정하지 않습니다. 사람이 말한 범위대로만 찍으세요")
    else:
        from . import explore
        log(f"캡처 기준: {explore.describe_scopes(profiles.capture_scope(cap))} — 화면을 캡처하라고 하면 `phone capture`"
            "(이 기준으로 탭·버튼까지 누르며 끝까지 찍음). 사람이 다르게 말하면 그 말대로")
    if not p.get("prompt") and not p.get("skill"):
        log("준비 끝(프롬프트 없음). 이어서 할 테스트를 말해 주세요.")
        return
    if p.get("skill") and profiles.own_skill(p["skill"]):
        log(f"(스킬 칸의 {p['skill'].strip()}는 테스트폰 자체 스킬이라 따로 쓰지 않습니다. 페이지 4단계에서 직접 만든 스킬로 바꾸세요)")
        p = {**p, "skill": ""}
        if not p.get("prompt"):
            log("준비 끝(프롬프트 없음). 이어서 할 테스트를 말해 주세요.")
            return
    if p.get("skill"):
        path = profiles.find_skill(p["skill"])
        name = p["skill"].strip()
        log(f"\n이어서 쓸 스킬({p['no']}번): {name}")
        if path:
            log(f"  {path}")
            log("→ AI는 이 파일을 읽고 그대로 이어서 한다(Claude의 /이름, Codex의 $이름으로 부르는 것과 같다).")
        else:
            log(f"→ 이 맥의 스킬 폴더(~/.claude·~/.codex)에서 찾지 못했다. AI는 '{profiles.skill_name(name)}' 이름의 스킬을 부르고"
                "(Claude는 플러그인 스킬·슬래시 명령 포함, Codex는 $이름), "
                "그것도 없으면 사람에게 스킬 이름을 묻는다(추측해서 다른 일을 하지 않는다).")
        log("  '하지 않는 것'(매매·이체·정보변경 등)과 위험 화면 멈춤, 로그인 재시도 금지가 스킬보다 먼저다.")
        if not p.get("prompt"):
            return
    log(f"\n이어서 할 일({p['no']}번 프롬프트):")
    for line in p["prompt"].splitlines():
        log(f"  {line}")
    log("→ AI는 위 내용을 phone 명령으로 이어서 한다. '하지 않는 것'(매매·이체·정보변경 등)과 위험 화면 멈춤이 프롬프트보다 먼저다.")


def cmd_profile(a):
    """비밀번호가 아닌 값 바꾸기. 아이디=… 는 기본 계정(또는 계정=K 로 고른 계정)의 아이디."""
    from . import profiles
    cur = next((r for r in profiles.rows() if r["no"] == a.no), None) or {"no": a.no, "accounts": []}
    accs = [{"k": x["k"], "id": x["id"], "memo": x["memo"]} for x in cur.get("accounts", [])]
    pairs = [kv.partition("=")[::2] for kv in a.pairs]
    k_pick = next((int(v) for k, v in pairs if k.strip() in ("계정", "account")), None) or getattr(a, "acc_ref", None)
    for k, v in pairs:
        key = KEYS.get(k.strip().replace(" ", "").lower())
        if not key:
            raise SystemExit(f"'{k}'는 바꿀 수 없는 항목입니다(비밀번호는 `phone pw {a.no}`에 표준 입력으로 또는 페이지에서): "
                             f"{', '.join(sorted(set(KEYS)))}")
        v = v.strip()
        if key == "account":
            cur["account"] = int(v)
        elif key in ("id", "acct_memo"):
            k_t = k_pick or cur.get("account") or 1
            acc = next((x for x in accs if x["k"] == k_t), None)
            if not acc:
                acc = {"k": k_t, "id": "", "memo": ""}
                accs.append(acc)
            acc["id" if key == "id" else "memo"] = v
        else:
            cur[key] = v
    cur["accounts"] = accs
    r = profiles.upsert(cur)
    log("저장: " + profiles.describe(next(x for x in profiles.rows() if x["no"] == r["no"])))
    if any(not x["has_pw"] for x in next(x for x in profiles.rows() if x["no"] == r["no"])["accounts"]):
        log("비밀번호가 없는 계정이 있습니다. `phone page 프로필`에서 넣거나 대화창에 알려 주세요(AI가 `phone pw`로 넣음)")


# ---------------- 실행 흐름 ----------------

def _android_app(app):
    from . import flow
    return flow.App(app, TPL, log=log)


def ensure_build(app, build="test", force=False):
    from . import apps
    s = apps.status(app)                  # dumpsys package를 한 번만 읽는다
    st = s["installed"]
    ours = s.get("ours")
    line = apps.describe(app, build, s=s)
    server_ok = "확인 실패" not in line     # 서버에 못 닿으면 어차피 내려받지 못하므로 다시 깔지 않는다
    if force or not st or st["installer"] == "com.android.vending" or "더 새 빌드" in line \
            or (server_ok and ours and ours.get("bundle") != build):   # 깔린 게 다른 빌드(예: test↔release)면 바꿔 깐다
        log(f"· {app} {build} 빌드 설치: {line}")
        apps.install(app, build, force=force, log=lambda *m: log("  ", *m))
        return True
    log(f"· {line}")
    return False


def go_android(p):
    from . import servers
    ensure_build(p["app"], p["build"])
    A = _android_app(p["app"])
    A.installed = True                    # 방금 설치를 확인했다
    if p["server"] == servers.KEEP:     # 모바일환경설정에서 앱만 고르고 서버·화면 다운로드는 그대로 둔 채 '앱 실행'
        A.launch(server=None, fresh=p["fresh"], download=None)
    else:
        A.launch(server=servers.for_platform(p["server"], "android"), fresh=p["fresh"], download=p["download"])
    if p["login"] and p["id"]:
        p["kept"] = A.login(p, relogin=p.get("relogin")) is False
    if p["start"]:
        open_menu_android(A, p["start"])


def go_ios(p):
    from . import ios, servers
    a = p["app"]
    prod = p.get("prod")     # 운영 접속: App Store 운영앱 기준(TestFlight 테스트빌드가 아니라)
    have = {x["app"]: x for x in ios.apps()}
    if not have.get(a, {}).get("installed"):
        if prod:
            store = "나무증권" if a == "나무" else "NH투자증권"
            ios.launch_bundle("com.apple.AppStore")
            raise SystemExit(f"아이폰에 {a} 앱이 없습니다. App Store를 띄웠습니다 — '{store}'을(를) 검색해 설치한 뒤 "
                             "다시 '운영 접속'을 하세요. (TestFlight 테스트빌드가 깔려 있으면 지우고 App Store 버전으로 설치하세요)")
        ios.launch_bundle("com.apple.TestFlight")
        raise SystemExit(f"아이폰에 {a} 앱이 없습니다. TestFlight를 띄웠습니다.\n" + ios.install_steps(a))
    if prod:     # App Store 운영앱은 기본이 운영서버 — 설정 URL을 넘기지 않고 그대로 띄운다
        ios.launch(a, fresh=p["fresh"])
        log(f"· {a} 실행(App Store 운영앱 기준 · 운영서버). TestFlight 테스트빌드가 깔려 있으면 App Store로 재설치해야 운영입니다")
    elif p["server"] == servers.KEEP:     # 설정 URL을 넘기지 않으면 앱이 마지막으로 맞춘 서버로 붙는다
        ios.launch(a, fresh=p["fresh"])
        log(f"· {a} 실행(서버·화면 다운로드는 폰 설정 그대로)")
    else:
        log(f"· {a} 서버 맞추는 중(앱을 설정 주소로 켰다가 다시 켭니다)")
        log("· " + ios.set_server(a, servers.for_platform(p["server"], "ios"), p["download"]))
    if p["login"] and p["id"]:
        p["kept"] = ios_login(p, relogin=p.get("relogin"), launched=True) is False   # 방금 띄웠으니 다시 띄우지 않는다
    if p["start"]:
        log(f"· 시작 메뉴 '{p['start']}'는 아이폰에서 아직 자동으로 열지 않습니다")


def _relogin(a, will_login):
    """계정 번호를 직접 주면 그 계정이 맞는지 모르므로 이미 로그인돼 있어도 다시 로그인한다.
    안내는 실제로 로그인할 때만 한다(go: 프로필이 로그인=끔이거나 아이디가 없으면 로그인하지 않는다)."""
    if a.account is not None and not a.relogin and will_login:
        log(f"· 계정 {a.account}번을 정해 줘서, 이미 로그인돼 있으면 로그아웃하고 그 계정으로 다시 로그인합니다")
    return bool(a.relogin or a.account is not None)


def _is_prod(server):
    """서버가 운영(실거래)인가. 모르는 값이면 운영 아님."""
    from . import servers
    try:
        return servers.resolve(server) == "운영"
    except SystemExit:
        return False


def _prod_adjust(p, plat):
    """서버가 운영(실거래)이면 운영 전용 값으로 맞춘다 — 접속(로그인 화면)까지만.
    안드로이드는 release 빌드(사이드로드라야 디버깅 감지에 안 막힘 · Play스토어 운영앱은 막힘),
    아이폰은 App Store 운영앱(prod), 로그인·주문·이체는 사람이 직접 하도록 AI 로그인은 끈다.
    운영이면 True(그 외는 프로필 값 그대로)."""
    if not _is_prod(p["server"]):
        return False
    p["prod"] = True
    if plat == "android":
        p["build"] = "release"
    p["login"] = False
    return True


def _auth_gate(p):
    """로그인 방식이 '아이디'가 아니면 자동 로그인하지 않는다(아이디만 보안 키패드로 자동).
    간편·생체·공동인증서는 기기·인증서 비밀번호가 필요해 사람이 직접 — 방식은 저장(기록)만 한다. 비아이디면 True."""
    if p.get("login") and p.get("auth", "아이디") != "아이디":
        p["login"] = False
        return True
    return False


def _profile(a, cmd):
    """에이전트 번호(계정). 없는 계정 번호면 다음에 할 일(→)을 붙여 멈춘다(폰은 건드리지 않았다)."""
    from . import profiles
    try:
        return profiles.get(a.no, a.account)
    except SystemExit as e:
        msg = e.code if isinstance(e.code, str) else ""
        if a.account is not None and re.search(r"계정 \d+번이 없습니다", msg) and "→" not in msg:
            raise SystemExit(f"{msg}\n→ 있는 계정으로 다시 하세요(`phone {cmd} {a.no}-<계정 번호>`, 안 주면 기본 계정). "
                             f"계정 {a.account}번을 새로 쓰려면 `phone page 프로필`에서 넣어 주세요. 폰은 건드리지 않았습니다")
        raise


def cmd_go(a):
    """사번으로 진행. 이 명령 동안은 그 사번 서버로 안전장치 범위를 정하고(테스트=제한 없음 · 운영=두 번 확인) 끝나면 되돌린다
    (다음 명령은 main이 마지막 go 기록으로 다시 정한다)."""
    from . import ocr
    before = ocr.SAFETY["mode"]
    try:
        return _cmd_go(a)
    finally:
        ocr.set_mode(before)


def _cmd_go(a):
    from . import profiles
    from . import runlog
    p = _profile(a, "go")
    plat = platform(a)                  # 테스트할 폰은 사번이 아니라 연결된 폰으로 정한다(둘 다면 기본 폰·-a/-i)
    p["server"] = profiles.server_for(p, plat)     # 기기 '자동'이면 연결된 폰의 서버 칸(안드로이드·아이폰)을 쓴다
    prod = _prod_adjust(p, plat)     # 서버=운영이면 release 빌드·App Store 운영앱·로그인 끔으로 맞춘다
    from . import ocr
    ocr.set_mode(safety_mode_for(p["server"]))
    nonid = _auth_gate(p)            # 로그인 방식이 아이디가 아니면 자동 로그인 안 함(저장만)
    p["relogin"] = _relogin(a, bool(p["login"] and p["id"]))
    log(f"{profiles.label(a.no, p['k'])}로 진행({a.no}번 프로필 · 계정 {p['k']}) → {'안드로이드' if plat == 'android' else '아이폰'}: " + profiles.describe({**p, "has_pw": True}))
    if nonid:
        log(f"· 로그인 방식 '{p.get('auth')}'은(는) 자동 로그인하지 않습니다 — 접속 화면까지만, 로그인은 사람이 직접(방식은 저장만)")
    if prod:
        log("⚠ 운영(실거래) 서버입니다. 접속(로그인 화면)까지만 하고, 로그인·주문·이체는 사람이 직접 하세요(AI는 로그인하지 않습니다).")
        log("· " + ("운영이라 안드로이드는 release 빌드로 맞춥니다(Play스토어 운영앱은 디버깅 감지로 막혀, 사이드로드 빌드로 접속)"
                    if plat == "android" else
                    "운영이라 아이폰은 App Store 운영앱 기준입니다 — TestFlight 테스트빌드가 깔려 있으면 App Store로 재설치해야 운영"))
    runlog.remember_app(plat, p["app"])
    t = time.time()
    (go_android if plat == "android" else go_ios)(p)
    log(f"끝 ({time.time() - t:.0f}초)" + ("  — 로그인 화면이 떴으면 사람이 직접 로그인하세요(실계좌·실거래)" if prod else ""))
    runlog.remember_go({"no": p["no"], "k": p["k"], "plat": plat, "app": p["app"], "server": p["server"],
                        "login": bool(p["login"] and p["id"]), "export": p.get("export", ""), "capture": p.get("capture", ""),
                        "at": time.strftime("%Y-%m-%d %H:%M")})
    if not prod:     # 운영은 접속까지만 — 프로필 프롬프트/스킬로 이어서 하지 않는다
        _log_prompt(p)


def cmd_prod(a):
    """운영(실거래) 서버로 쉽게 접속(초보자용). 안드로이드=release 빌드+운영서버, 아이폰=App Store 운영앱.
    실계좌 로그인·주문·이체는 넣지 않는다 — 접속(로그인 화면)까지만 한다. 에이전트 번호·계정이 필요 없다."""
    from . import apps, runlog
    app = apps.app_key(a.app) if a.app else "나무"
    if app == "설정":
        raise SystemExit("운영 접속은 나무 또는 엔투만 됩니다")
    download = not getattr(a, "no_download", False)
    p = {"no": "운영", "k": 1, "name": "운영 접속", "device": "자동",
         "app": app, "build": "release", "server": "운영", "download": download,
         "login": False, "fresh": True, "start": "", "prompt": "", "skill": "", "export": "",
         "id": "", "pw": None, "acct_memo": "", "accounts": [], "account": 1,
         "prod": True, "relogin": False}
    plat = platform(a, None)
    log("⚠ 운영(실거래) 환경입니다. 접속(로그인 화면)까지만 하고, 로그인·주문·이체는 사람이 직접 하세요.")
    log(f"운영 접속 → {'안드로이드' if plat == 'android' else '아이폰'}: {app}"
        f"{' · 화면 다운로드' if download else ''}")
    runlog.remember_app(plat, app)
    t = time.time()
    (go_android if plat == "android" else go_ios)(p)
    log(f"끝 ({time.time() - t:.0f}초) — 로그인 화면이 떴으면 사람이 직접 로그인하세요(실계좌·실거래)")


def cmd_install(a):
    plat = platform(a)
    if plat == "ios":
        from . import ios
        ios.launch_bundle("com.apple.TestFlight")
        names = [a.app] if a.app else [ios.SETTINGS_APP, "나무", "엔투"]
        log("아이폰 앱은 TestFlight에서 사람이 설치합니다. TestFlight를 띄웠습니다.\n"
            + "\n".join(ios.install_steps(n) for n in names))
        return
    for app in ([a.app] if a.app else ["설정", "나무", "엔투"]):
        ensure_build(app, a.build, a.force)


def cmd_debug_check(a):
    """디버깅 감지로 테스트가 막히는지 미리 보고, --fix면 테스트 빌드로 덮어쓴다(안드로이드)."""
    plat = platform(a)
    if plat == "ios":
        log("아이폰은 디버깅 감지로 막히지 않습니다(테스트는 TestFlight 빌드로 합니다). 이 점검은 안드로이드 전용입니다.\n"
            "아이폰 앱 설치는 `phone install -i`로 TestFlight를 띄웁니다.")
        return
    from . import debugcheck
    apps_list = [a.app] if a.app else list(debugcheck.CHECK_APPS)
    if a.fix:
        done = debugcheck.fix(apps_list, log=log)
        log("")
    rep = debugcheck.report(apps_list)
    if a.memo:
        log(debugcheck.memo(rep))
    else:
        log(debugcheck.text(rep))
    if not a.fix and rep["blocked"]:
        raise SystemExit(2)         # 사람(또는 AI)이 조치할 일이 있음: `--fix` 또는 `phone install`


def _front_app():
    """안드로이드 앞에 있는 나무·엔투(없으면 None)."""
    try:
        from . import adb, flow
        f = adb.focus()
        return next((k for k, v in flow.PKG.items() if v in f), None)
    except Exception:  # noqa: BLE001
        return None


def _pick_app(app, plat):
    """--app을 안 주면: 앞에 있는 나무·엔투(안드로이드) → 마지막 `phone go`의 앱 → 나무."""
    if app:
        if app not in ("나무", "엔투"):
            raise SystemExit(f"앱은 나무 또는 엔투입니다('{app}')")
        return app
    from . import runlog
    front = _front_app() if plat == "android" else None
    if front:
        log(f"· 앱: {front}(앞에 있는 앱)")
        return front
    got = runlog.last_apps().get(plat)
    if got in ("나무", "엔투"):
        log(f"· 앱: {got}(마지막으로 `phone go`한 앱 · 다르면 --app)")
        return got
    log("· 앱을 정하지 않아 나무로 합니다(엔투면 --app 엔투)")
    return "나무"


def cmd_server(a):
    from . import servers
    if servers.resolve(a.server) == servers.KEEP:
        raise SystemExit("'그대로'는 서버를 바꾸지 않는다는 뜻이라 에이전트 번호에서만 고릅니다. 앱만 켜려면 `phone launch`")
    plat = platform(a)
    dl = None if a.download is None else a.download in ("on", "켬", "켜", "1", "true", "받음")
    app = _pick_app(a.app, plat)
    if plat == "android":
        A = _android_app(app)
        A.launch(server=servers.for_platform(a.server, "android"), fresh=True, download=dl)
    else:
        from . import ios
        log(ios.set_server(app, servers.for_platform(a.server, "ios"), True if dl is None else dl))


def cmd_launch(a):
    plat = platform(a)
    app = _pick_app(a.app, plat)
    if plat == "android":
        _android_app(app).launch(fresh=a.fresh)
    else:
        from . import ios
        ios.launch(app, fresh=a.fresh)
        from .flow import josa
        log(f"{josa(app)} 새로 켰습니다(앱을 껐다 다시 켬)" if a.fresh else f"{josa(app)} 앞으로 띄웠습니다(하던 화면 그대로)")


def cmd_login(a):
    from . import profiles
    p = _profile(a, "login")
    if p.get("auth", "아이디") != "아이디":
        raise SystemExit(f"{profiles.label(a.no, p['k'])}의 로그인 방식은 '{p['auth']}'입니다 — 자동 로그인은 '아이디' 방식만 됩니다. "
                         f"간편·생체·공동인증서는 사람이 직접 로그인하세요(방식은 저장만 합니다). 아이디로 바꾸려면 `phone page 프로필`에서 로그인 방식을 '아이디'로 하세요.")
    plat = platform(a)                  # 테스트할 폰은 사번이 아니라 연결된 폰으로 정한다(둘 다면 기본 폰·-a/-i)
    relogin = _relogin(a, bool(p["id"]))
    if plat == "android":
        A = _android_app(p["app"])
        if A.login(p, relogin=relogin) is False:
            log("이미 로그인돼 있어 그대로 뒀습니다. 이 계정으로 새로 로그인하려면 --relogin")
    elif ios_login(p, relogin=relogin) is False:
        log("이미 로그인돼 있어 그대로 뒀습니다. 이 계정으로 새로 로그인하려면 --relogin")


# ---------------- 아이폰 로그인 ----------------
# 나무 99.93.01 · iPhone 13 기준 좌표(포인트). 'ID 로그인' 화면의 입력칸은 WDA 요소로 보이지 않는다.
IOS_TAPS = {"나무": {"menu": (25, 780), "id": (127, 192), "pw": (127, 248), "close": (366, 72)}}
# menu: 홈 왼쪽 아래 ☰(전체메뉴). 전체메뉴 아래 막대에 '로그인'/'로그아웃'이 있다(2026-11-16 실기, 나무 iOS).
# 오른쪽 위(361,80)는 홈에선 내정보, 전체메뉴에선 'PC 로그인'(QR 카메라)이라 누르지 않는다.
# 엔투 ID 로그인 화면은 나무와 같은 배치(2026-11-16 OCR: ID 192pt, ID 비밀번호 248pt). 홈 화면 아이콘 위치는 미확인.
IOS_TAPS["엔투"] = dict(IOS_TAPS["나무"])
# ID 로그인 화면까지 누를 글자(공백 뺀 OCR). 엔투: NH투자인증서 → 취소 → 다른 로그인 방법 → 더보기 → 아이디.
IOS_LOGIN_PICK = r"^취소$|^다른로그인방법|^더보기|^아이디[>〉]?$"
# 홈 화면 아래 막대 글자(공백 뺀 OCR). 실기 OCR은 '=홈'·'=홈 곽실'·'_홈 관심'으로 읽거나 '홈'을 못 읽고,
# '현재가'를 '현재7'로도 읽는다(2026-11-16~17 스크린샷). '주식'은 같은 줄 '국내주식'에도 있어 세지 않는다.
# 전체메뉴 아래 막대(홈 · 설정 · 로그인)는 하나만 맞으므로 홈으로 보지 않는다.
IOS_HOME_WORDS = (r"홈$", r"관심", r"현재[가7]", r"주문", r"잔고")
# 홈 막대 글자로 세는 상자: 잡티를 뺀 글자가 막대 낱말로만 이루어진 상자('=홈 곽실'·'그룹 현재7'·'잔고 •').
# '매수주문'처럼 다른 말이 섞인 상자는 세지 않는다(주문 화면 아래 버튼을 홈 막대로 잘못 보고 ☰ 자리를 누르지 않게).
IOS_TAB_BOX = re.compile(r"[A-Za-z0-9]?(홈|관심|곽실|그룹|국내주식|해외주식?|주식|현재[가7]|주문|주스|잔고)+")


def _ios_look():
    """아이폰 화면 한 장 (그림, 글자 상자)."""
    from . import ocr
    img = _ios_img()
    return img, ocr.read(img)


def _ios_read():
    return _ios_look()[1]


def _ios_wait(cond, timeout, gap=0.5, first=None):
    """cond(그림, 상자)가 참이 될 때까지 gap초마다 다시 본다(최대 timeout초). 마지막 (그림, 상자)를 돌려준다."""
    end = time.time() + timeout
    look = first or _ios_look()
    while not cond(*look) and time.time() < end:
        time.sleep(gap)
        look = _ios_look()
    return look


IOS_LOGIN_TITLE = r"^(ID|아이디)로그인$"     # 나무 99.93 새 화면은 '아이디 로그인'(2026-11-26 13 Pro Max)


def _ios_login_points(taps):
    """ID·비밀번호 칸 누를 자리(포인트). 칸 안 글자('ID 저장' · 'ID 비밀번호')로 찾고, 못 찾으면 잰 좌표.
    폰마다 칸 높이가 달라(13: 192·248, 13 Pro Max: 207·268) 좌표만 쓰면 다른 칸을 누른다."""
    from . import ocr
    try:
        img, b = _ios_look()
        s = _ios_scale(img)
        idb = ocr.find(b, r"^ID저장$", y_max=img.height * 0.4)
        pwb = ocr.find(b, r"^ID비밀번호$", y_max=img.height * 0.45)
    except Exception:  # noqa: BLE001
        return taps["id"], taps["pw"]
    pid = (taps["id"][0], round(idb["cy"] / s)) if idb else taps["id"]
    ppw = (taps["pw"][0], round(pwb["cy"] / s)) if pwb else taps["pw"]
    return pid, ppw


def _ios_on_id_login(b):
    from . import ocr
    return bool(ocr.find(b, IOS_LOGIN_TITLE) and ocr.find(b, r"^ID비밀번호$"))


def _ios_login_title(b):
    """ID 로그인 화면 제목만 본다(로그인을 누른 뒤용). 'ID 비밀번호'는 칸 안내 글자라 칸을 채우면 사라질 수 있다."""
    from . import ocr
    return bool(ocr.find(b, IOS_LOGIN_TITLE))


IOS_BASE_H = 844          # IOS_TAPS를 잰 폰(iPhone 13)의 화면 높이(포인트)


def _ios_menu_point(taps, img, s):
    """☰(전체메뉴) 누를 자리(포인트). WDA가 아래 막대의 ☰ 버튼(이름에 fullmenu)을 알려 주면 그 자리,
    아니면 잰 좌표를 화면 높이에 맞춰 늘린다(13 Pro Max는 막대가 더 아래: 2026-11-26 실기, 780 → 858)."""
    from . import ios
    x, y = taps["menu"]
    h = img.height / s if s else IOS_BASE_H
    if abs(h - IOS_BASE_H) <= 12:            # 잰 폰과 같은 높이: 좌표 그대로
        return x, y
    try:
        hit = next((e for e in ios.find(["ss img quickbar fullmenu"], types=("Button",))
                    if e["cy"] * s >= img.height * 0.85), None)
    except Exception:  # noqa: BLE001  (찾지 못하면 좌표로)
        hit = None
    if hit:
        return hit["cx"], hit["cy"]
    return x, round(y * h / IOS_BASE_H)


def _ios_scale(img):
    from . import ios
    return ios._scale(img)


def _ios_tap_box(box, img):
    from . import ios
    s = _ios_scale(img)
    ios.tap(box["cx"] / s, box["cy"] / s)


def _ios_bar(b, img):
    """전체메뉴 아래 막대의 ('로그인' 상자, '로그아웃' 상자). 위쪽 'PC 로그인'은 빼려고 아래 12%만 본다."""
    from . import ocr
    y = img.height * 0.88
    return ocr.find(b, r"로그인$", y_min=y), ocr.find(b, r"로그아웃$", y_min=y)


def _ios_is_menu(b, img):
    from . import ocr
    return bool(ocr.find(b, r"상품을검색|^전체메뉴$") and any(_ios_bar(b, img)))


def _ios_is_home(b, img):
    """홈 화면: 아래 12%에 홈 막대 글자(IOS_HOME_WORDS)가 둘 이상."""
    from . import ocr
    low = [ocr.clean(x["n"]) for x in b if x["cy"] >= img.height * 0.88]
    low = [n for n in low if IOS_TAB_BOX.fullmatch(n)]
    return sum(1 for w in IOS_HOME_WORDS if any(re.search(w, n) for n in low)) >= 2


def _ios_notice(b):
    from . import ios, ocr
    return bool(ocr.find(b, ios.NOTICE_CLOSE))


def _ios_known(img, b):
    """앱이 뜬 뒤 알아볼 수 있는 화면: ID 로그인 · 처음 화면 '로그인하기' · 공지 · 홈 · 전체메뉴."""
    from . import ocr
    return bool(_ios_on_id_login(b) or ocr.find(b, r"^로그인하기$") or _ios_notice(b)
                or _ios_is_home(b, img) or _ios_is_menu(b, img))


def _ios_close_guide(b, img):
    """전체메뉴를 처음 열면 덮는 '전체메뉴 이용가이드'(엔투 iOS, 2026-11-16)를 오른쪽 위 X로 닫는다."""
    from . import ios, ocr
    # 오른쪽 위 'PC 로그인' 글자와 겹쳐 '이용가이드'가 '이용감이든로'로 읽히기도 한다(2026-11-26 13 Pro Max 나무)
    g = ocr.find(b, r"이용가이드|전체메뉴이용", y_max=img.height * 0.12)
    if not g:
        return False
    s = _ios_scale(img)
    ocr.no_tap_near(b, img.width * 0.913, g["cy"], 60 * s, 20 * s, "이용가이드 닫기")
    ios.tap(img.width * 0.913 / s, g["cy"] / s); time.sleep(1.2)
    log("· 전체메뉴 이용가이드 닫기")
    return True


IOS_BACKS = 3        # 홈이 아닐 때 앱을 새로 켜기 전에 뒤로 가 보는 횟수(새로 켜면 로그인이 풀린다)


def _ios_menu(taps, app, look=None, info=None):
    """전체메뉴를 연다. (화면, 글자 상자) — 메뉴가 아니면 화면은 None.
    ☰(왼쪽 아래 좌표)는 홈 화면(아래 막대)이 보일 때만 누른다. 공지가 보이면 먼저 닫고,
    홈도 메뉴도 아니면 먼저 뒤로 가서(위쪽 뒤로·닫기 버튼 또는 왼쪽 끝 밀기, 최대 IOS_BACKS번 · 로그인 유지) 홈을 찾고,
    그래도 안 되면 그때만 앱을 한 번 새로 켠다. 처음 뜨는 이용가이드는 닫는다. 로그인 전 첫 화면이면 새로 켜지 않는다.
    look: 방금 읽은 (화면, 상자)가 있으면 넘긴다(다시 찍지 않는다).
    info: dict를 주면 relaunched(앱을 새로 켰나) · welcome(로그인 전 첫 화면이었나)을 채운다."""
    from . import ios, ocr
    img, b = look or _ios_look()
    if ios.just_launched() and not _ios_known(img, b):
        # 앱이 막 켜져 아직 그리는 중이면 알아볼 화면(공지·홈·메뉴·로그인)이 뜰 때까지 본다. 그 전에 뒤로(왼쪽 끝 밀기)를
        # 누르면 뜨는 공지·홈을 건드린다(2026-11-26 13 Pro Max 실기: 켜자마자 뒤로 3번 → 앱을 다시 켬)
        img, b = _ios_wait(_ios_known, 6)
    relaunched, tapped, backs, stuck, after = False, 0, 0, 0, 0
    info = {} if info is None else info
    info.update(relaunched=False, welcome=False)
    for _ in range(12 + IOS_BACKS):
        if _ios_close_guide(b, img):
            img, b = _ios_look()
        if _ios_is_menu(b, img):
            return img, b
        if _ios_notice(b):
            if ios.dismiss_notices(log, img=img, boxes=b):
                # 닫은 뒤 화면을 다시 보고 판단한다. 아래에서 올라온 공지는 내려가는 동안 홈 막대를 가린다
                # (2026-11-17 iPhone 17 실기: 그 순간을 '홈 아님'으로 보고 앱을 다시 켰다) → 잠깐 기다린다
                img, b = _ios_wait(lambda i, bb: _ios_is_home(bb, i) or _ios_is_menu(bb, i), 3)
                continue
            if stuck < 3 and not _ios_is_home(b, img):
                # 공지가 보이는데 버튼을 아직 못 짚었다(겹친 공지가 움직이는 중) → 뒤로·다시 켜기 대신 잠깐 뒤 다시 닫는다
                stuck += 1
                time.sleep(1.2)
                img, b = _ios_look()
                continue
        if not _ios_is_home(b, img):
            if ocr.find(b, r"^로그인하기$"):          # 로그인 전 첫 화면: 전체메뉴가 없다(새로 켜도 같다)
                info["welcome"] = True
                break
            if backs < IOS_BACKS and not relaunched:
                backs += 1
                how = ios.go_back()
                log(f"· 홈 화면이 아니라서 뒤로 갑니다({backs}/{IOS_BACKS} · {how} · 앱을 새로 켜지 않아 로그인 유지)")
                img, b = _ios_wait(lambda i, bb: _ios_is_home(bb, i) or _ios_is_menu(bb, i) or _ios_notice(bb), 2.5)
                continue
            if relaunched:
                if after >= 2:
                    break
                after += 1                             # 다시 켠 뒤 늦게 뜨는 공지·홈을 조금 더 본다
                img, b = _ios_wait(_ios_known, 4)
                continue
            log("· 뒤로 가도 홈이 나오지 않아 앱을 새로 켜고 홈부터 엽니다(로그인이 풀릴 수 있습니다)")
            ios.launch(app, fresh=True)
            relaunched = info["relaunched"] = True
            img, b = _ios_wait(_ios_known, 10)
            continue
        if tapped >= 3:
            break
        ocr.guard(b, "전체메뉴")
        s = _ios_scale(img)
        mx, my = _ios_menu_point(taps, img, s)
        ocr.no_tap_near(b, mx * s, my * s, 60 * s, 20 * s, "전체메뉴")
        ios.tap(mx, my)
        tapped += 1
        # 공지가 닫히는 중이면 누름이 먹지 않는다(실기 2026-11-17) → 열릴 때까지 보고, 안 열리면 위에서 다시 판단한다
        img, b = _ios_wait(lambda i, bb: _ios_is_menu(bb, i) or bool(ocr.find(bb, r"이용가이드|전체메뉴이용", y_max=i.height * 0.12))
                           or _ios_notice(bb), 2 + tapped)
    if _ios_close_guide(b, img):
        img, b = _ios_look()
    return (img if _ios_is_menu(b, img) else None), b


def _ios_logout_yes(b, img):
    """로그아웃 확인 창의 '로그아웃'(같은 줄 오른쪽에 있는 버튼, 왼쪽은 '취소')."""
    from . import ocr
    no = ocr.find(b, r"^취소$")
    near = 80 * img.width / 1080
    return next((x for x in b if no and re.search(r"로그아웃$", x["n"]) and abs(x["cy"] - no["cy"]) < near
                 and x["cx"] > no["cx"]), None)


def ios_logout(taps, app, look=None):
    """아이폰 전체메뉴 › 로그아웃 › 확인 창 '로그아웃'. 이미 로그아웃이면 False, 했으면 그 뒤 (화면, 상자)."""
    from . import ocr
    img, b = _ios_menu(taps, app, look)
    if img is None:
        raise RuntimeError(f"아이폰 전체메뉴를 열지 못했습니다. {ocr.screen(b, top=150)} → `phone shot`으로 화면을 확인하세요. 다시 해도 됩니다(비밀번호를 넣기 전)")
    _, out = _ios_bar(b, img)
    if not out:
        return False
    _ios_tap_box(out, img)
    img, b = _ios_wait(lambda i, bb: _ios_logout_yes(bb, i) is not None, 5)
    yes = _ios_logout_yes(b, img)
    if not yes:
        raise RuntimeError(f"로그아웃 확인 창을 찾지 못했습니다. {ocr.screen(b, top=150)} → `phone shot`으로 화면을 확인하세요. 다시 해도 됩니다(비밀번호를 넣기 전)")
    _ios_tap_box(yes, img)
    time.sleep(0.8)
    # 아래 막대가 '로그인'으로 바뀌거나 홈으로 갈 때까지 본다
    look = _ios_wait(lambda i, bb: _ios_logout_yes(bb, i) is None and
                     ((_ios_bar(bb, i)[0] and not _ios_bar(bb, i)[1]) or _ios_is_home(bb, i)), 5)
    log("· 로그아웃함")
    return look


def _same_box(a, b, img):
    near = 40 * img.width / 1170
    return bool(a and b and a["n"] == b["n"] and abs(a["cx"] - b["cx"]) < near and abs(a["cy"] - b["cy"]) < near)


def _ios_pick(b, img, last):
    """로그인 방법 화면에서 누를 글자. 방금 누른 것과 같은 자리의 같은 글자(아직 바뀌기 전 화면)는 빼고 고른다."""
    rx = re.compile(IOS_LOGIN_PICK)
    return next((x for x in b if rx.search(x["n"]) and not _same_box(x, last, img)), None)


def _ios_to_id_login(taps, app, relogin=False, rounds=6, look=None):
    """아이폰 ID 로그인 화면까지 간다. 이미 로그인돼 있고 relogin이 아니면 False(그대로 둠).
    공지 닫기 → 처음 화면 '로그인하기' 또는 전체메뉴 아래 '로그인' →
    인증서 로그인이 먼저 뜨면 취소·다른 로그인 방법·더보기·아이디 순으로 누른다(글자 인식, 위험 문구면 멈춤).
    look: 방금 읽은 (화면, 상자)가 있으면 넘긴다."""
    from . import ios, ocr
    img, b = look or _ios_look()
    if _ios_on_id_login(b):
        return True
    if _ios_notice(b):
        log("· 공지 확인 중")
        if ios.dismiss_notices(log, img=img, boxes=b):     # 새로 켜면 뜨는 공지가 로그인 버튼을 가린다
            img, b = _ios_look()
    welcome = ocr.find(b, r"^로그인하기$")                    # 처음 화면: WDA 요소로 안 보여 글자 인식으로
    if welcome:
        ocr.guard([welcome], "누르기")
        _ios_tap_box(welcome, img)
        log("· 처음 화면 → '로그인하기'")
    else:
        log("· 전체메뉴 여는 중")
        img, b = _ios_menu(taps, app, look=(img, b))
        if img is None:
            raise RuntimeError(f"아이폰 전체메뉴를 열지 못했습니다. {ocr.screen(b, top=150)} → `phone shot`으로 화면을 확인하세요. 다시 해도 됩니다(비밀번호를 넣기 전)")
        login, out = _ios_bar(b, img)
        if out and not relogin:
            # 뒤에서 깨어난 앱은 예전 화면(로그아웃 막대)을 잠깐 보여 주고, 세션이 끝났으면 곧 '로그인'으로 바뀐다
            # (2026-11-17 실기, 엔투) → 조금 뒤 한 번 더 보고 그래도 로그아웃이 있을 때만 그대로 둔다
            time.sleep(1.5)
            img, b = _ios_menu(taps, app)
            if img is None:
                raise RuntimeError(f"아이폰 전체메뉴를 열지 못했습니다. {ocr.screen(b, top=150)} → `phone shot`으로 화면을 확인하세요. 다시 해도 됩니다(비밀번호를 넣기 전)")
            login, out = _ios_bar(b, img)
            if out:
                log("· 이미 로그인돼 있어 그대로 둡니다(어느 계정인지는 확인하지 않음 · 새로 로그인하려면 --relogin)")
                return False
        if out:
            log("· 로그아웃 중")
            after = ios_logout(taps, app, look=(img, b))
            img, b = _ios_menu(taps, app, look=after if isinstance(after, tuple) else None)
            login = _ios_bar(b, img)[0] if img is not None else None
        if not login:
            raise RuntimeError(f"전체메뉴에서 '로그인'을 찾지 못했습니다. {ocr.screen(b, top=150)} → `phone shot`으로 화면을 확인하세요. 다시 해도 됩니다(비밀번호를 넣기 전)")
        _ios_tap_box(login, img)
        log("· 전체메뉴 → '로그인'")
    last = None          # 마지막에 누른 상자. 화면이 바뀌기 전에는 같은 자리의 같은 글자를 다시 누르지 않는다
    for _ in range(rounds):
        img, b = _ios_wait(lambda i, bb: _ios_on_id_login(bb) or _ios_pick(bb, i, last) is not None, 6)
        if _ios_on_id_login(b):
            return True
        hit = _ios_pick(b, img, last) or ocr.find(b, IOS_LOGIN_PICK)   # 6초 동안 그대로면 같은 글자를 한 번 더 누른다
        if not hit:
            break
        ocr.guard([hit], "누르기")
        ocr.no_tap(hit, "누르기")
        _ios_tap_box(hit, img)
        log(f"· 로그인 방법 → '{hit['t']}'")
        last = hit
    raise RuntimeError(f"아이폰 ID 로그인 화면으로 가지 못했습니다. {ocr.screen(b, top=150)} → `phone shot`으로 화면을 확인하세요. 다시 해도 됩니다(비밀번호를 넣기 전)")


def _ios_after_login(new_err, timeout=15.0):
    """'로그인'을 누른 뒤 0.5초마다 본다. 새 오류 글자가 보이면 바로 LoginFailed(다시 시도 금지, 코드 5).
    성공은 홈 · 전체메뉴 · 공지 닫기 글자가 보일 때만이다. 로딩 막처럼 모르는 화면이 이어지면 계속 보고,
    시간 안에 성공 화면이 안 나오면 LoginFailed(ID 로그인 화면 그대로면 '넘어가지 않았습니다', 아니면 '결과 모름').
    (화면, 상자)"""
    from . import flow, ocr
    end = time.time() + timeout
    while True:
        img, b = _ios_look()
        err = new_err(b)
        if err:
            raise flow.login_error(err, b, top=150)
        if not _ios_login_title(b) and (_ios_is_home(b, img) or _ios_is_menu(b, img) or _ios_notice(b)):
            return img, b
        if time.time() >= end:
            if _ios_login_title(b):
                raise flow.LoginFailed(f"로그인 화면에서 넘어가지 않았습니다. {ocr.screen(b, top=150)}")
            raise flow.LoginFailed(f"{flow.UNSURE}(로그인 뒤 홈·전체메뉴가 보이지 않습니다). {ocr.screen(b, top=150)}")
        time.sleep(0.5)


def ios_login(p, relogin=False, launched=False):
    """아이폰 ID 로그인. 이미 로그인돼 있고 relogin이 아니면 False(그대로 둠).
    launched: 방금 앱을 띄웠으면(go) 다시 띄우지 않는다."""
    from . import flow, ios, keypad_ios, ocr, runlog
    app = p["app"]
    taps = IOS_TAPS.get(app)
    if not taps:
        raise SystemExit(f"아이폰 {app}은 자동 로그인이 아직 준비되지 않았습니다. 지금은 폰에서 직접 로그인해 주세요")
    if not launched:
        ios.launch(app, fresh=False)
    log("· 앱 화면 확인 중")
    look = _ios_wait(_ios_known, 6, gap=0.4)        # 알아볼 수 있는 화면이 뜰 때까지(최대 6초)
    if _ios_to_id_login(taps, app, relogin=relogin, look=look) is False:
        return False
    log("· 아이디·비밀번호 입력 중")
    pid, ppw = _ios_login_points(taps)
    ios.tap(*pid); time.sleep(0.8)
    eid = ios.clear_focused()
    ios.type_text(p["id"]); time.sleep(0.5)
    got = ios.element_value(eid)
    if got != p["id"]:      # 비밀번호를 넣기 전에 멈춘다(틀린 아이디로 로그인 시도를 만들지 않게)
        raise RuntimeError(f"아이폰 ID 칸에 아이디가 제대로 들어가지 않았습니다(칸 글자 {len(got)}자). `phone shot`으로 확인하세요")
    ios.tap(*ppw); time.sleep(1.2)
    log("· 보안 키패드로 비밀번호 입력 중")
    with runlog.step("보안 키패드 입력"):
        ok, err = keypad_ios.type_secure(p["pw"])
    if not ok:
        raise RuntimeError(f"아이폰 비밀번호 입력 실패: {err} → `phone shot`으로 키패드를 확인하세요. '로그인'은 누르지 않았습니다")
    base = {x["n"] for x in ocr.find_all(_ios_read(), flow.LOGIN_ERR)}   # 로그인 화면에 원래 있는 안내는 뺀다
    new_err = lambda b: next((x for x in ocr.find_all(b, flow.LOGIN_ERR) if x["n"] not in base), None)
    try:
        ios.tap_label("^로그인$", types=("Button",))
    except LookupError as e:          # 버튼을 못 찾았다 = 누르지 않았다
        raise RuntimeError(f"'로그인' 버튼을 찾지 못했습니다({e}) → `phone shot`으로 화면을 확인하세요. '로그인'은 누르지 않았습니다")
    except BaseException as e:  # noqa: BLE001  (눌렀는지 모른다 → 다시 시도 금지)
        with flow.submitted():
            raise e
    log("· 로그인 확인 중")
    # 여기부터는 비밀번호를 넣고 로그인을 누른 뒤다. 무엇이 실패하든 LoginFailed(다시 시도 금지, 코드 5).
    with runlog.step("로그인 뒤 확인"), flow.submitted():
        img, b = _ios_after_login(new_err)
        if ios.dismiss_notices(log, img=img, boxes=b):   # 로그인 뒤 안내(예: 최선집행기준 설명서)는 '닫기'만 누른다
            b = _ios_read()           # '확인'만 있는 오류 창은 닫지 않았으니 여기서 보인다
            if new_err(b):
                raise flow.login_error(new_err(b), b, top=150)
            if _ios_login_title(b):
                raise flow.LoginFailed(f"로그인 뒤에도 ID 로그인 화면입니다. {ocr.screen(b, top=150)}")
    log(f"· 아이폰 로그인: {p['no']}-{p['k']} 계정 {p['id']}")
    return True


# ---------------- 메뉴 ----------------

RELAUNCH_LOGOUT = ("{why} 앱을 새로 켰더니 로그인이 풀렸습니다. 캡처마다 로그인이 되풀이되지 않게 다시 로그인하지 않고 멈춥니다 → "
                   "로그인이 필요하면 `phone login <번호>{opt}`를 한 번만 하고 같은 명령을 다시 하세요. "
                   "로그아웃 상태로 계속하려면 같은 명령을 그대로 다시 하면 됩니다(지금은 전체메뉴가 열려 있어 다시 켜지 않습니다)")


def _stop_if_relogin_needed(logged_out, opt="", cold=False):
    """앱을 새로 켜서 로그인이 풀렸으면 Blocked(코드 2). AI가 로그인 → 캡처 → 새로 켬 → 로그인을 되풀이하지 않게 한다."""
    from . import flow
    if logged_out is True:           # 참·거짓만 본다(모르는 값이면 멈추지 않는다)
        why = "앱이 꺼져 있어서" if cold else "뒤로 가도 홈·전체메뉴로 돌아가지 못해"
        raise flow.Blocked(RELAUNCH_LOGOUT.format(why=why, opt=opt))


def open_menu_android(A, name, stop_on_logout=True):
    from . import adb as dev, flow, ocr
    ocr.no_tap(None, "전체메뉴", want=name)
    b = A.menu()
    if stop_on_logout:
        _stop_if_relogin_needed(A.logged_out_after_relaunch(b), cold=getattr(A, "cold", False) is True and not getattr(A, "relaunched", False))
    want = re.sub(r"\s+", "", name)
    # 전체메뉴는 지난번에 보던 위치에서 열린다 → 아래 끝까지 찾고, 없으면 위 끝까지 올라가며 찾는다.
    words = lambda bb: tuple(x["t"] for x in bb)
    for down in (True, False):
        for _ in range(10):
            hit = ocr.find(b, re.escape(want), y_min=200)
            if hit:
                ocr.no_tap(hit, "전체메뉴")
                dev.tap(hit["cx"], hit["cy"]); time.sleep(2)
                A.settle("메뉴 이동")
                log(f"· '{name}' 메뉴를 눌러 열었습니다")      # OCR 상자 글자는 옆 아이콘 이름까지 붙어 읽혀서 쓰지 않는다
                return hit
            if down:
                dev.swipe(540, 1700, 540, 900, 400)
            else:
                dev.swipe(540, 900, 540, 1700, 400)
            time.sleep(0.8)
            before, b = b, A.see("전체메뉴")
            if words(b) == words(before):     # 더 움직이지 않는다 = 끝
                break
    raise RuntimeError(f"전체메뉴에서 '{name}'{flow.josa(name)[len(name):]} 찾지 못했습니다 → `phone menu`로 메뉴 묶음을 보고, "
                       "`phone read`로 이름을 확인하세요(메뉴 이름이 조금 다를 수 있습니다)")


def _menu_sections(b, height):
    """전체메뉴 위쪽 메뉴 묶음 이름(예: 발견 · 국내 · 해외 …). '투자하기' 탭 바로 아래 줄을 쓰고,
    없으면 낱말이 가장 많이 늘어선 줄. OCR이 한 줄을 한 상자로 읽기도 해서 띄어쓰기로 나눈다.
    오른쪽 끝에서 잘린 낱말과 '○○○님' 이름, 검색칸 안내는 뺀다."""
    width = height * 0.4615                          # 두 폰 모두 화면 비율이 약 0.46
    rows = []
    for x in sorted(b, key=lambda x: x["cy"]):
        if not (0.13 * height <= x["cy"] <= 0.6 * height) or "검색" in x["n"] or re.search(r"님$", x["n"]):
            continue
        if rows and abs(rows[-1][0]["cy"] - x["cy"]) <= 0.012 * height:
            rows[-1].append(x)
        else:
            rows.append([x])

    def words(row):
        out = []
        for x in sorted(row, key=lambda x: x["cx"]):
            ws = [w for w in x["t"].split() if re.search(r"[가-힣A-Za-z]{2}", w)]
            if ws and x["x"] + x["w"] >= 0.95 * width:
                ws = ws[:-1]                         # 화면 끝에서 잘린 낱말('자동투' → '자동트')
            out += ws
        return out

    from . import ocr
    tab = ocr.find(b, r"^투자하기$")
    if tab:
        below = [r for r in rows if r[0]["cy"] > tab["cy"] + 0.012 * height and len(words(r)) >= 3]
        if below:
            return words(below[0])
    best = max((words(r) for r in rows), key=len, default=[])
    return best if len(best) >= 4 else []


def _menu_done(b, height):
    sec = _menu_sections(b, height)
    log("전체메뉴를 열었습니다." + (f" 메뉴 묶음: {' · '.join(sec)}" if sec else "")
        + " (메뉴 이름을 모두 보려면 `phone read`)")


def cmd_menu(a):
    plat = platform(a)
    app = _pick_app(a.app, plat)
    name = " ".join(a.name)
    if plat != "android":
        return _ios_menu_cmd(app, name)
    A = _android_app(app)
    A.ensure_front()
    if name:
        open_menu_android(A, name)
    else:
        b = A.menu()
        _stop_if_relogin_needed(A.logged_out_after_relaunch(b), cold=getattr(A, "cold", False) is True and not getattr(A, "relaunched", False))
        _menu_done(b, 2340)


def _ios_menu_cmd(app, name):
    """아이폰 전체메뉴 열기(☰). 이름을 주면 지금 보이는 메뉴에서 그 글자를 누른다(위험 문구·매매 버튼이면 멈춤)."""
    from . import flow, ios, ocr
    if name:
        ocr.no_tap(None, "전체메뉴", want=name)
    log("· 전체메뉴 여는 중")
    info = {}
    img, b = _ios_menu(IOS_TAPS[app], app, info=info)
    if info.get("welcome"):
        raise flow.Blocked("로그인 전 첫 화면이라 전체메뉴가 없습니다. 먼저 `phone login <번호> -i`"
                           + ("(홈으로 돌아가지 못해 앱을 새로 켰더니 로그인이 풀렸습니다)" if info.get("relaunched") else ""))
    if img is None:
        raise RuntimeError(f"아이폰 전체메뉴를 열지 못했습니다. {ocr.screen(b, top=150)} → `phone shot`으로 화면을 확인하세요. "
                           "다시 해도 됩니다")
    login_bar, logout_bar = _ios_bar(b, img)
    _stop_if_relogin_needed(info.get("relaunched") and bool(login_bar) and not logout_bar, opt=" -i")
    if not name:
        return _menu_done(b, img.height)
    ocr.guard(b, "전체메뉴")
    hit = ocr.find(b, re.escape(re.sub(r"\s+", "", name)), y_min=img.height * 0.06)
    if not hit:
        raise RuntimeError(f"전체메뉴 첫 화면에서 '{flow.josa(name)}' 찾지 못했습니다(아이폰은 아직 내려 가며 찾지 않습니다) → "
                           "`phone read -i`로 이름을 확인하고 `phone tap \"글자\" -i`로 누르세요")
    ocr.no_tap(hit, "전체메뉴")
    _ios_tap_box(hit, img); time.sleep(2)
    ios.dismiss_notices(log)
    log(f"· '{name}' 메뉴를 눌러 열었습니다")


# ---------------- 설정 ----------------

def cmd_set(a):
    from . import devset
    log(devset.set_value(a.key, " ".join(a.value), platform(a)))


def cmd_get(a):
    from . import devset
    log(devset.get_value(a.key, platform(a)))


def cmd_open(a):
    from . import devset, flow
    words = a.page
    plat = platform(a)
    if words[0] in ("앱정보", "앱설정", "appinfo") and len(words) > 1:
        log(devset.open_page(None, plat, app_pkg=flow.PKG.get(words[1], words[1])))
    else:
        log(devset.open_page(" ".join(words), plat))


def cmd_cache(a):
    from . import cache, devset
    plat = platform(a)
    app = _pick_app(a.app, plat)
    if plat == "android":
        cache.clear_android(app, log=log)
        return
    if a.open:
        devset.open_page("저장공간", plat)
        log(f"아이폰 저장 공간 화면을 열었습니다. 목록에서 {cache.NAMES.get(app, app)} › '앱 삭제'를 누르고 TestFlight에서 다시 설치하세요"
            "(로그인 정보·설정도 지워집니다)")
        return
    log(cache.ios_guide(app))
    sys.exit(2)


def cmd_settings(a):
    from . import devset
    for r in devset.listing():
        where = "/".join(x for x, ok in (("안드로이드", r["android"]), ("아이폰", r["ios"])) if ok)
        if r["kind"] == "set":
            log(f"set  {r['title']:<14} 값: {r['value']:<16} [{where}]  부르는 말: {' '.join(r['alias'][:4])}")
        else:
            log(f"open {r['title']:<14} [{where}]  부르는 말: {' '.join(r['alias'][:4])}")


# ---------------- 화면 ----------------

def _ios_img():
    import base64, io
    from PIL import Image
    from . import ios, wda as W
    # 꺼져 있으면 한 번만 띄운다(launch=True면 실패 이유가 그대로 올라온다 → 두 번째 2분 기다림이 없다)
    if not ios.wda(launch=False) and not ios.wda(launch=True if W.xctestrun() else None):
        raise RuntimeError("아이폰 조종 앱(WDA)이 응답하지 않습니다 → `phone onboard --only 아이폰`으로 확인하세요")
    b = base64.b64decode(ios._http("GET", "/screenshot", timeout=30)["value"])
    return Image.open(io.BytesIO(b)).convert("RGB")


def _ios_ocr_tap(pattern, look=None):
    """아이폰 화면을 글자 인식해 pattern(공백 뺀 글자 정규식)을 누른다. (누른 상자 또는 None, 글자 상자들).
    WDA가 요소로 내주지 않는 화면(나무 처음 화면 '로그인하기' 등)에 쓴다. 위험 문구면 ocr.guard가 멈춘다.
    look: 방금 읽은 (화면, 상자)가 있으면 다시 찍지 않는다."""
    from . import ocr, ios
    img, b = look or _ios_look()
    scale = _ios_scale(img)
    hit = _find_tap(b, pattern)
    if hit:
        ocr.guard(b, "누르기")              # 확인 창 전체를 본다('확인' 상자 하나만 보면 해지 신청 창의 '확인'도 누른다)
        ocr.no_tap(hit, "누르기")
        ios.tap(hit["cx"] / scale, hit["cy"] / scale)
    return hit, b


def _find_tap(b, pattern):
    """누를 상자: 잡티를 뺀 글자가 pattern과 똑같은 상자를 먼저, 없으면 pattern이 들어 있는 첫 상자.
    ('확인'을 누르라면 '주문확인' 제목보다 '확인' 버튼을 고른다.)"""
    from . import ocr
    rx = re.compile(r"^\W*(?:" + pattern + r")\W*$")
    return next((x for x in b if rx.search(x["n"]) or rx.search(ocr.clean(x["n"]))), None) or ocr.find(b, pattern)


def cmd_shot(a):
    plat = platform(a)
    os.makedirs(SHOTS, exist_ok=True)
    path = a.path or os.path.join(SHOTS, time.strftime(f"{plat}-%m%d-%H%M%S.png"))
    if plat == "android":
        from . import adb
        adb.cap().save(path)
    else:
        from . import ios
        ios.screenshot(path)
    log(path)


def cmd_capture(a):
    """지금 화면을 빠짐없이 캡처: 탭·하위 탭을 모두 누르고 화면마다 위에서 아래까지 밀며 찍는다(AI 안 부름)."""
    from . import explore
    plat = platform(a)
    scope = a.scope
    if scope is None:                                 # 마지막 `phone go` 사번의 캡처 기준(끔이면 모두 = 이 명령을 부른 것 자체가 사람의 뜻)
        from . import runlog
        cap = (runlog.last_apps().get("go") or {}).get("capture", "")
        scope = "" if cap == "off" else cap
    try:
        r = explore.capture_here(plat, a.title, log=log, to_report=not a.no_report, pages=a.pages, scope=scope,
                                 all_rows=a.all_rows)
    except ValueError as e:
        raise SystemExit(str(e))
    if not r["captures"]:
        raise SystemExit("찍은 화면이 없습니다(같은 화면만 보였음). `phone shot`으로 화면을 확인하세요")
    log(f"캡처 {r['captures']}장 · {r['s']}초 → {r['dir']}")
    if r["report"]:
        log(f"· 결과 묶음에 {r['report']}단계로 넣었습니다(`phone report export`로 내보내기)")
    if r["repeats"]:
        log(f"· 되풀이 목록이라 한 번만 내려 찍은 화면 {len(r['repeats'])}개: {' · '.join(r['repeats'])}(끝까지 찍으려면 --all-rows)")
    if r["more"]:
        log(f"· 아래에 더 있을 수 있는 화면 {len(r['more'])}개(한 화면에 {a.pages}번까지 내려 찍음): {' · '.join(r['more'])}")
    for e in r["app_errors"]:
        log(f"⚠ 앱 오류 안내: {e}")


def cmd_type(a):
    """지금 입력 중인 칸에 글자를 넣는다(챗봇 질문·검색어). 비밀번호 칸(보안 키패드)에는 쓰지 않는다."""
    plat = platform(a)
    text = " ".join(a.text)
    if not text:
        raise SystemExit("넣을 글자를 주세요. 예: phone type \"담보대출비율\"")
    if plat == "android":
        from . import adb
        if not text.isascii():
            raise SystemExit("안드로이드는 영어·숫자·기호만 넣을 수 있습니다(adb 입력은 한글을 못 넣음). "
                             "한글은 아이폰에서 하거나 사람이 폰에서 넣어 주세요")
        adb.text(text)
    else:
        from . import ios, keypad_ios
        if keypad_ios.is_open():
            raise SystemExit("보안 키패드가 열려 있습니다. 비밀번호는 phone type으로 넣지 않습니다(`phone login`)")
        ios.type_text(text)
    if a.enter:
        if plat == "android":
            from . import adb
            adb.key("ENTER")
        else:
            from . import ios
            ios.type_text("\n")
    log(f"글자 {len(text)}자를 넣었습니다" + (" · 엔터" if a.enter else ""))


def _report_env(ref=None, plat=None):
    """결과 묶음 환경: 기기·OS·앱 버전 + 번호-계정·서버(번호를 안 주면 마지막 `go`). 아이디는 넣지 않는다."""
    from . import profiles, runlog, userskill
    go = runlog.last_apps().get("go") or {}
    no, k = (profiles.parse_ref(ref) if ref else (go.get("no"), go.get("k")))
    prof = next((r for r in profiles.rows() if no and r["no"] == no), None)
    app = (prof or {}).get("app") or go.get("app")
    plat = plat or go.get("plat") or platform()
    env = {}
    try:
        dv = userskill.device(plat)
        env["기기"] = f"{dv['model']} ({dv['os']})"
        if app and dv["apps"].get(app):
            env["앱"] = f"{app} {dv['apps'][app]}"
    except (SystemExit, RuntimeError, OSError) as e:
        env["기기"] = "안드로이드" if plat == "android" else "아이폰"
        log(f"· 기기 정보를 읽지 못했습니다({e}). 기기 이름만 적습니다")
    if app and "앱" not in env:
        env["앱"] = app
    if prof:
        env["서버"] = prof.get("server") or ""
        k = k or prof.get("account")
        env["계정"] = profiles.label(no, k)
    return env, (prof or {}).get("export") or go.get("export") or ""


def cmd_report(a):
    from . import report
    act = {"시작": "start", "추가": "add", "넣기": "add", "내보내기": "export", "목록": "list", "상태": "status"}.get(a.action, a.action)
    try:
        if act == "start":
            words = list(a.what)
            ref = None
            if words and re.fullmatch(r"\d+(?:\s*번)?(?:[-–]\d+)?", words[-1]):
                ref = words.pop()
            title = " ".join(words)
            plat = "android" if a.android else ("ios" if a.iphone else None)
            env, exp = _report_env(ref, plat)
            d, m = report.start(title, env, export=a.export or exp)
            log(f"결과 묶음 시작: {m['title']}")
            log("  환경: " + (" · ".join(f"{k} {v}" for k, v in env.items() if v) or "없음"))
            log(f"  캡처 저장: {report.describe_kinds(m['export'] or ['image'])}" + ("" if m["export"] else "(번호에 정한 것이 없어 로컬 폴더)"))
            log("  단계마다: phone report add \"단계\" --result \"결과\"  ·  끝나면: phone report export")
        elif act == "add":
            step = " ".join(a.what)
            if a.file:
                n = report.add(os.path.expanduser(a.file), step, a.result, ok=not a.fail)
            else:
                plat = platform(a)
                if plat == "android":
                    from . import adb
                    img = adb.cap()
                else:
                    from . import ios
                    img = ios.shot_img()
                n = report.add(img, step, a.result, ok=not a.fail)
            log(f"{n}단계 넣음: {step}" + (f" → {a.result}" if a.result else "") + (" × 실패" if a.fail else " ✓"))
        elif act == "result":
            n = int(a.what[0]) if a.what and a.what[0].isdigit() else 0
            report.set_result(n, a.result or " ".join(a.what[1:]), ok=False if a.fail else (True if a.passed else None))
            log(f"{n}단계 결과를 고쳤습니다")
        elif act == "export":
            ks = [k for k, f in (("excel", "excel"), ("figma", "figma"), ("image", "local")) if getattr(a, f)]
            if a.what:
                ks += report.kinds(a.what)
            done, out = report.export(ks or None, out=os.path.expanduser(a.out) if a.out else None)
            log(f"내보냈습니다: {out}")
            for k, paths in done.items():
                for p in paths:
                    log(f"  {report.KINDS[k]}: {p}")
            if "figma" in done:
                log("피그마: 도구는 Figma에 직접 쓰지 못합니다. AI가 Figma 연결(MCP)로 figma.json을 읽어 새 디자인 파일(드래프트)에 붙입니다"
                    "(phone-use 스킬 '테스트 결과 캡처'). Figma 연결이 없으면 한 장 이미지를 Figma에 끌어다 놓으면 됩니다")
        elif act == "status":
            d, m = report.current()
            if not d:
                log("진행 중인 결과 묶음이 없습니다. phone report start \"제목\"")
                return
            log(f"{m['title']} · {len(m['steps'])}단계 · 캡처 저장 {report.describe_kinds(m['export'] or ['image'])}")
            if m["steps"]:
                log(f"  {report.env_line(m)}")
                log(f"  결과: {report.verdict(m)}")
            for s in m["steps"]:
                log(f"  {report.caption(s)}")
            if m.get("exported"):
                log(f"  내보낸 곳: {m['exported']['dir']}")
        elif act == "list":
            rows = report.listing()
            if not rows:
                log("결과 묶음이 아직 없습니다")
            for r in rows:
                log(f"{r['started']}  {r['title']} · {r['steps']}단계" + (f" · 내보냄 {r['exported']['dir']}" if r.get("exported") else ""))
    except ValueError as e:
        raise SystemExit(str(e))


def cmd_read(a):
    from . import ocr
    plat = platform(a)
    img = None
    if plat == "ios":
        img = _ios_img()
    b = ocr.read(img)
    log(ocr.text(b))
    ocr.guard(b, "화면 읽기")      # 위험 화면(정보변경·해지 등)이면 글자를 보여 준 뒤 코드 3으로 멈춘다


def _check_point(plat, x, y):
    """좌표 누르기 전: 화면 전체가 위험 화면이 아닌지, (x, y)에 매매·이체 버튼 글자가 없는지 본다."""
    from . import ocr
    if plat == "android":
        b, s = ocr.read(), 1.0
    else:
        img = _ios_img()
        b, s = ocr.read(img), _ios_scale(img)
    ocr.guard(b, "누르기")
    ocr.no_tap(ocr.box_at(b, x * s, y * s, pad=24 * s if plat == "ios" else 24), "누르기")
    # 넓은 버튼은 글자에서 떨어진 곳을 눌러도 눌린다 → 같은 가로 띠(위아래 약 60px·20pt) 옆쪽 약 300px·100pt도 본다
    k = s / 3.0 if plat == "ios" else 1.0
    ocr.no_tap_near(b, x * s, y * s, 300 * k, 60 * k, "누르기")


def cmd_tap(a):
    from . import ocr
    plat = platform(a)
    if len(a.target) == 2 and all(re.fullmatch(r"\d+(\.\d+)?", t) for t in a.target):
        x, y = map(float, a.target)
        if a.base:
            from . import userskill
            m = re.fullmatch(r"(\d+)[x×*](\d+)", a.base.strip())
            if not m:
                raise SystemExit("--base는 기록한 해상도입니다(예: 1080x2340, 아이폰은 390x844)")
            cur = userskill.device(plat)["screen"]
            if not cur:
                raise SystemExit("지금 화면 크기를 읽지 못해 비율을 바꿀 수 없습니다")
            base = (int(m.group(1)), int(m.group(2)))
            if abs(base[0] / base[1] - cur[0] / cur[1]) > 0.02:
                log(f"주의: 화면 비율이 다릅니다({base[0]}x{base[1]} → {cur[0]}x{cur[1]}). 누른 뒤 화면을 확인하세요")
            x, y = userskill.scale(x, y, base, cur)
        _check_point(plat, x, y)
        if plat == "android":
            from . import adb
            adb.tap(x, y)
        else:
            from . import ios
            ios.tap(x, y)
        log(f"({x:.0f}, {y:.0f}) 누름")
        return
    ocr.no_tap(None, "누르기", want=" ".join(a.target))
    want = re.escape(re.sub(r"\s+", "", " ".join(a.target)))
    if plat == "android":
        from . import adb
        b = ocr.read()
        hit = _find_tap(b, want)
        if not hit:
            raise SystemExit(f"화면에 '{' '.join(a.target)}'가 없습니다. 보이는 글자: {ocr.text(b)[:200]}")
        ocr.guard(b, "누르기")              # 화면 전체를 본다(해지 신청·주문 확인 창의 '확인'을 누르지 않게)
        ocr.no_tap(hit, "누르기")
        adb.tap(hit["cx"], hit["cy"])
    else:
        hit, b = _ios_ocr_tap(want)
        if not hit:
            raise SystemExit(f"화면에 '{' '.join(a.target)}'가 없습니다. 보이는 글자: {ocr.text(b)[:200]}")
    log(f"'{hit['t']}' 누름")


def _now_devices(a):
    """고른 기기(없으면 연결된 기기 모두) → {plat: 기기 정보}, 못 읽은 기기 → {plat: 이유}."""
    from . import userskill
    want = ["android"] if getattr(a, "android", False) else ["ios"] if getattr(a, "iphone", False) else []
    if not want:
        want = [p for p, on in (("android", android_on()), ("ios", iphone_on())) if on]
    if not want:
        raise SystemExit("연결된 폰이 없습니다. `phone onboard`로 연결부터 확인하세요")
    got, err = {}, {}
    for p in want:
        try:
            got[p] = userskill.device(p)
        except (SystemExit, RuntimeError, OSError) as e:
            err[p] = str(e)
    return got, err


def cmd_device(a):
    from . import userskill
    got, err = _now_devices(a)
    if a.json:
        print(json.dumps({"devices": got, "errors": err}, ensure_ascii=False, indent=2))
        return
    for p, r in got.items():
        log(userskill.describe(p, r))
    for p, e in err.items():
        log(f"{userskill.PLATS[p]}: 읽지 못함 — {e}")
    if not got:      # 폰이 안 꽂혔거나 준비 전: 프로그램 오류가 아니라 '준비 안 됨'(코드 4, 로그 버튼 숫자에 안 셈)
        sys.exit(4 if all(re.search(r"연결돼 있지 않|연결된 폰이 없|꽂아|응답하지 않|잠겨", e) for e in err.values()) else 1)


def cmd_skill(a):
    from . import userskill as us
    what = " ".join(a.what).strip()
    if a.action == "list":
        rows = us.listing()
        if not rows:
            log("테스트폰 스킬이 아직 없습니다. 예: phone skill new \"나무 잔고 조회\" --app 나무")
        for s in rows:
            log(f"{s['id']}  {s['title']}" + (f" [{s['app']}]" if s.get("app") else "")
                + f"  ({'·'.join(s['copies'])}" + ("" if s["same_copies"] else ", 두 사본 내용 다름 → phone skill sync " + s["id"]) + ")")
            for p in ("android", "ios"):
                if s["devices"].get(p):
                    log("    " + us.describe(p, s["devices"][p]))
        return
    if not what:
        raise SystemExit("스킬 이름이나 경로를 주세요 (phone skill list로 목록)")
    if a.action == "sync":
        src, done = us.sync(what)
        log(f"기준: {src}" + ("".join(f"\n  → {d}" for d in done) if done else "\n  두 사본이 이미 같습니다"))
        return
    if a.action == "new":
        got, err = _now_devices(a) if (android_on() or iphone_on()) else ({}, {})
        sid, paths = us.new(what, app=a.app or "공통", recs=got, sid=a.id,
                            to=("claude", "codex") if a.to == "both" else (a.to,))
        log(f"스킬 '{sid}'를 만들었습니다:")
        for p in paths:
            log(f"  {p}")
        for p, r in got.items():
            log("  기록한 기기 " + us.describe(p, r))
        for p, e in err.items():
            log(f"  {us.PLATS[p]} 기기 정보를 읽지 못했습니다: {e}")
        if not got:
            log("  연결된 폰이 없어 기기 정보는 비워 두었습니다. 폰을 연결하고 좌표를 잡은 뒤 `phone skill stamp " + sid + "`")
        log("다음: 한 번 직접 해 보며 '## 순서' 표를 채운다(글자 누르기 우선, 좌표에는 기기를 함께).")
        return
    if a.action == "stamp":
        got, err = _now_devices(a)
        if not got:
            raise SystemExit("기기 정보를 읽지 못했습니다: " + "; ".join(err.values()))
        for p in us.stamp(what, got):
            log(f"기록함: {p}")
        for p, r in got.items():
            log("  " + us.describe(p, r))
        return
    # check
    paths = us.find(what)
    text = open(paths[0], encoding="utf-8").read()
    recs = us.records(text)
    m = re.search(rf"{us.USER_MARK} \S+ · 앱 (\S+)", text)
    got, err = _now_devices(a)
    worst = 0
    for p, now in got.items():
        verdict, notes = us.compare(p, recs.get(p), now, m.group(1) if m else None)
        log(f"{us.PLATS[p]}: {us.VERDICT[verdict]}")
        for n in notes:
            log("  - " + n)
        if verdict in ("different", "none"):
            worst = 2
    for p, e in err.items():
        log(f"{us.PLATS[p]}: 지금 기기 정보를 읽지 못함 — {e}")
        worst = max(worst, 1)
    if worst:
        sys.exit(worst)


def cmd_key(a):
    plat = platform(a)
    if plat == "android":
        from . import adb
        adb.sh({"back": "input keyevent KEYCODE_BACK", "home": "input keyevent KEYCODE_HOME",
                "wake": "input keyevent KEYCODE_WAKEUP && wm dismiss-keyguard"}[a.cmd])
    else:
        from . import ios
        ios.wda()
        if a.cmd == "home":
            ios._http("POST", "/wda/homescreen")
        elif a.cmd == "wake":
            ios._http("POST", "/wda/unlock")
        else:
            log(f"뒤로 갔습니다({ios.go_back()} · 아이폰에는 뒤로 키가 없어 화면 위쪽 뒤로 버튼이나 왼쪽 끝 밀기로)")
            return
    log({"home": "홈 화면으로 갔습니다", "back": "뒤로 갔습니다", "wake": "화면을 켰습니다"}[a.cmd])


# ---------------- 진입 ----------------

USAGE_CODE = 64      # 명령을 잘못 씀(argparse 기본 2는 '사람 확인 필요'와 겹친다)
_ERR_KO = [(r"invalid choice: '([^']*)' \(choose from (.*)\)", "'{0}'는 없는 {what}입니다"),
           (r"unrecognized arguments: (.*)", "모르는 값·옵션: {0}"),
           (r"the following arguments are required: (.*)", "빠진 값: {0}"),
           (r"argument (\S+): invalid int value: '([^']*)'", "{0}에는 숫자를 넣습니다('{1}')"),
           (r"argument (\S+): not allowed with argument (\S+)", "{0}와 {1}는 함께 쓸 수 없습니다"),
           (r"argument (\S+): expected one argument", "{0} 뒤에 값을 넣습니다")]


def _ref(s):
    """번호 자리: '1' 또는 '1-2'(번호-계정). (번호, 계정|None)"""
    from . import profiles
    try:
        return profiles.parse_ref(s)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e))


def _split_ref(a, ap):
    """a.no=(번호, 계정) → a.no=번호, 계정은 a.account(go·login·pw) 또는 a.acc_ref(profile)."""
    if not isinstance(getattr(a, "no", None), tuple):
        return
    a.no, k = a.no
    if k is None:
        return
    if hasattr(a, "account"):
        if a.account is not None and a.account != k:
            ap.error(f"계정을 두 번 주었습니다({a.no}-{k}와 {a.account}). `{a.no}-{k}` 하나만 쓰세요")
        a.account = k
    else:
        a.acc_ref = k


class Parser(argparse.ArgumentParser):
    """사용법 오류를 한국어 한 줄 + 비슷한 명령 제안으로 알리고 코드 64로 끝낸다."""

    def parse_args(self, args=None, namespace=None):
        a = super().parse_args(args, namespace)
        _split_ref(a, self)          # '1-2' → 번호 1 · 계정 2
        return a

    def error(self, message):
        text, hint = message, ""
        for rx, ko in _ERR_KO:
            m = re.search(rx, message)
            if not m:
                continue
            g = m.groups()
            what = "명령" if self.prog.strip() == "phone" else "값"
            text = ko.format(*g, what=what)
            if len(g) == 2 and ko.startswith("'{0}'"):
                choices = re.findall(r"'([^']*)'", g[1])
                near = difflib.get_close_matches(g[0], choices, n=2, cutoff=0.5)
                hint = (" 혹시 " + " / ".join(f"`{self.prog} {c}`" for c in near) + "?") if near else ""
            break
        text = re.sub(r"^argument \S+: ", "", text)
        sys.stderr.write(f"명령을 잘못 썼습니다: {text}.{hint}\n→ `{self.prog} -h`로 쓰는 법을 보세요\n")
        sys.exit(USAGE_CODE)


# ---------------- 목표로 화면 조작(엔진 비교: claude · jev) ----------------

def cmd_do(a):
    from . import agent
    if a.report:
        rows = agent.history(" ".join(a.goal).strip() or None)
        if not rows:
            log("아직 `phone do` 기록이 없습니다")
            return
        log(f"엔진 비교({len(rows)}회{' · 목표: ' + ' '.join(a.goal) if a.goal else ''}) — 중앙값")
        for r in agent.report(rows):
            log(f"  {r['engine']:<6} 실행 {r['runs']}회 · DONE {r['done']}회" + (f" · 화면 확인 성공 {r['ok']}/{r['checked']}" if r["checked"] else "") + f" · 전체 {r['total_s']}s · 단계 {r['steps']}"
                f" · 결정 {r['decide_ms']}ms · 읽기 {r['read_ms']}ms")
        return
    goal = " ".join(a.goal).strip()
    if not goal:
        log("목표를 말로 주세요. 예: phone do \"전체메뉴에서 공지사항 열기\" -a")
        raise SystemExit(64)
    plat = platform(a)
    cfg = agent.settings()
    if a.claude_model:
        cfg["claude_model"] = a.claude_model
    engine = a.engine or cfg["engine"]
    if not a.engine and not a.compare and engine == "jev" and agent.wants_explore(goal, plat):
        log("· Jev 켜짐: 여러 화면 캡처 목표라 빠른 방식(메뉴 고르기 Jev · 탭 돌기·캡처는 프로그램)으로 합니다")
        engine = "hybrid"
    if engine == "hybrid":                           # 계획 한 번(Jev, 애매하면 Claude) · 화면 종류는 모양 · 탭 돌기·캡처는 프로그램
        from . import explore
        plan = a.plan or ("jev" if agent.jev_key() else "claude")
        nav = None
        if a.start:                                  # 시작 화면까지는 짧은 이동이라 Jev(키 없으면 claude)가 데려간다
            eng = "jev" if agent.jev_key() else "claude"
            log(f"── 시작 화면으로({eng}): {a.start}")
            nav = agent.run(a.start, plat, eng, max_steps=a.max_steps, log=log, cfg=cfg, expect=a.start_expect)
            log(f"   → {nav['status']} · {nav['total_s']}s · {nav['steps']}단계")
            if nav["status"] != "done" or nav.get("verified") is False:
                log("시작 화면에 가지 못해 멈춥니다")
                sys.exit(2)
        log(f"── hybrid 목표: {goal}")
        r = explore.run(goal, plat, log=log, cfg=cfg, plan_engine=plan, judge=a.judge)
        log(f"   → {r['status']} · {r['why']} · {r['total_s']}s · 동작 {r['steps']}번 · AI 호출 {r['ai_calls']}번"
            f" (중앙값 {r['decide_ms']}ms) · 캡처 {r['captures']}장" + (f" → {r['capture_dir']}" if r["capture_dir"] else ""))
        if nav:
            log(f"   전체(시작 화면 이동 포함): {round(nav['total_s'] + r['total_s'], 2)}s")
        if r.get("app_errors"):
            log(f"   ⚠ 앱 오류 안내 {len(r['app_errors'])}번: " + " · ".join(r["app_errors"]))
        if r["status"] != "done":
            sys.exit(2)
        return
    engines = list(agent.ENGINES) if a.compare else [engine]
    if "jev" in engines and not agent.jev_key():
        raise RuntimeError("Jev API 키가 없습니다 → `phone jev key`로 넣으세요(키체인에만 저장)")
    fill = None
    if a.fill or a.sms_mac or a.id_card:                          # 글자 칸·인증번호는 프로그램이 채운다(두 엔진 같은 방식)
        from . import form
        if plat != "android":
            raise SystemExit("--fill·--sms-mac은 안드로이드만 됩니다")
        sms = form.MacSms(log=log).start() if a.sms_mac else None
        fill = form.Filler(form.parse(a.fill), agent.Android(), sms=sms, log=log, idcard=a.id_card)
        log(f"· 칸 채우기: {', '.join(sorted(fill.v)) or '없음'}{' · 인증번호는 맥 문자 알림에서' if sms else ''} (값은 기록에 남기지 않음)")
    if a.consent:
        log("· 이번 실행은 약관 '동의' 단추도 엔진에게 내줍니다(--consent)")
    results = []
    for i in range(a.repeat if a.compare else 1):
        order = engines if i % 2 == 0 else engines[::-1]       # 번갈아 돌려 순서 영향을 줄인다
        for e in order:
            if a.compare or a.reset:
                agent.reset(a.reset, plat)
            log(f"── {e} ({i + 1}/{a.repeat if a.compare else 1}) 목표: {goal}")
            if fill:
                fill.done.clear()
            r = agent.run(goal, plat, e, max_steps=a.max_steps, log=log, cfg=cfg, expect=a.expect, fill=fill, consent=a.consent)
            log(f"   → {r['status']} · {r['why']} · {r['total_s']}s · {r['steps']}단계 · 결정 중앙값 {r['decide_ms']}ms"
                + (f" · 캡처 {r['captures']}장 → {r['capture_dir']}" if r.get("captures") else ""))
            results.append(r)
            if not a.compare and e == "jev" and agent.needs_rescue(r):
                left = max(3, a.max_steps - r["steps"])
                log(f"── Jev가 마치지 못해 Claude가 지금 화면에서 이어받습니다({left}단계까지)")
                r = agent.run(goal, plat, "claude", max_steps=left, log=log, cfg=cfg, expect=a.expect, fill=fill, consent=a.consent)
                log(f"   → {r['status']} · {r['why']} · {r['total_s']}s · {r['steps']}단계")
                results.append(r)
    if a.compare:
        log("비교(이번 실행, 중앙값):")
        for r in agent.report(results):
            log(f"  {r['engine']:<6} DONE {r['done']}/{r['runs']}" + (f" · 화면 확인 성공 {r['ok']}/{r['checked']}" if r["checked"] else "")
                + f" · 전체 {r['total_s']}s · 단계 {r['steps']} · 결정 {r['decide_ms']}ms · 읽기 {r['read_ms']}ms")
    elif results and results[-1]["status"] == "blocked":
        sys.exit(2)
    elif results and results[-1]["status"] != "done":
        sys.exit(1)


def cmd_jev(a):
    import getpass
    from . import agent
    if a.action == "key":
        key = sys.stdin.readline() if not sys.stdin.isatty() else getpass.getpass("TypeSafe API 키: ")
        agent.save_jev_key(key)
        log("Jev API 키를 키체인에 넣었습니다(화면·기록에는 남기지 않음)")
    elif a.action == "forget":
        agent.forget_jev_key()
        log("Jev API 키를 키체인에서 지웠습니다")
    elif a.action in ("on", "off"):
        if a.action == "on" and not agent.jev_key():
            raise RuntimeError("Jev API 키가 먼저 필요합니다 → `phone jev key`")
        agent.set_engine("jev" if a.action == "on" else "claude")
        log("`phone do` 기본 엔진: " + ("jev (화면 글자를 아이디·긴 숫자는 가려 api.typesafe.ai로 보냄)" if a.action == "on"
                                    else "claude (기존 방식)"))
    elif a.action == "model":
        from . import config
        if not a.value:
            raise SystemExit("모델 이름을 주세요(예: jev-latest)")
        config.save(jev_model=a.value)
        log(f"Jev 모델: {a.value}")
    cfg = agent.settings()
    log(f"Jev API 키 {'있음' if agent.jev_key() else '없음'} · `phone do` 기본 엔진 {cfg['engine']} · Jev 모델 {cfg['jev_model']}")


def build():
    ap = Parser(prog="phone", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd")

    def add(name, fn, plat=False, **kw):
        p = sp.add_parser(name, **kw)
        p.set_defaults(fn=fn)
        if plat:
            g = p.add_mutually_exclusive_group()
            g.add_argument("--android", "-a", action="store_true")
            g.add_argument("--iphone", "-i", action="store_true")
            p.add_argument("--confirm", metavar="코드",
                           help="운영 서버에서 매매·이체·주문 확인을 누를 때 도구가 낸 1회용 코드(사람의 동의를 받은 뒤에만)")
        return p

    add("status", cmd_status, plat=True)       # -a/-i는 받기만 한다(기기와 상관없는 명령)
    p = add("onboard", cmd_onboard)
    p.add_argument("--fix", action="store_true")
    p.add_argument("--wait", type=float, default=0,
                   help="사람 차례가 끝나길 기다릴 분(--fix와 함께면 사람 차례를 하나씩 띄워 끝날 때까지 지켜본다)")
    p.add_argument("--only", action="append", choices=["맥", "AI 도구", "안드로이드", "아이폰"])
    p.add_argument("--no-page", action="store_true")
    p.add_argument("--no-account", action="append", choices=["claude", "codex", "figma"], default=[],
                   help="그 서비스 계정이 없다: 그 로그인은 건너뛴다")
    p.add_argument("--has-account", action="append", choices=["claude", "codex", "figma"], default=[],
                   help="계정 없음을 되돌린다(다시 로그인 차례에 넣는다)")
    add("setup", cmd_setup)
    p = add("page", cmd_page)
    p.add_argument("tab", nargs="?")
    p.add_argument("--minutes", type=int, default=180)
    p.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--no-open", action="store_true", help=argparse.SUPPRESS)
    p = add("guide", cmd_guide)
    p.add_argument("what", nargs="*")
    p = add("wda", cmd_wda, plat=True, help="아이폰 조종 앱(WDA) 서명 남은 기간 · 다시 설치 · 서명 팀 고르기")
    p.add_argument("action", nargs="?", choices=["status", "renew", "teams", "team", "open"], default="status")
    p.add_argument("value", nargs="?", help="team: `phone wda teams`의 번호")
    p = add("log", cmd_log, plat=True, help="문제 확인용 로그 묶음(zip) 만들기")
    p.add_argument("action", nargs="?", choices=["export", "list"], default="export")
    p.add_argument("--no-shots", action="store_true", help="실패 순간의 폰 화면 사진을 넣지 않는다")
    p.add_argument("--out", help="저장할 폴더 또는 .zip 경로(기본: 다운로드 폴더)")
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--open", action="store_true", help="만든 뒤 Finder에서 보이기")
    p = add("use", cmd_use)
    p.add_argument("what", choices=["iphone", "android", "default"])
    p.add_argument("value")
    p = add("profiles", cmd_profiles, plat=True)
    p.add_argument("action", nargs="?", choices=["export", "import", "내보내기", "가져오기"])
    p.add_argument("file", nargs="?", help="내보낼/가져올 JSON(내보내기 기본: ~/Downloads, '-'면 화면에)")
    p = add("pw", cmd_pw)
    p.add_argument("no", type=_ref, help="프로필 번호, 또는 번호-계정(1-2 = 1번의 2번째 계정)")
    p.add_argument("account", type=int, nargs="?", help="계정 번호(안 주면 기본 계정)")
    p.add_argument("--trade", action="store_true", help="거래 비밀번호(로그인 비밀번호와 다를 때만)")
    p = add("profile", cmd_profile)
    p.add_argument("no", type=_ref, help="프로필 번호, 또는 번호-계정(1-2 = 1번의 2번째 계정)")
    p.add_argument("pairs", nargs="+")
    p = add("go", cmd_go, plat=True)
    p.add_argument("no", type=_ref, help="프로필 번호, 또는 번호-계정(1-2 = 1번의 2번째 계정)")
    p.add_argument("account", type=int, nargs="?", help="계정 번호(안 주면 기본 계정)")
    p.add_argument("--relogin", action="store_true", help="이미 로그인돼 있으면 로그아웃하고 이 계정으로 다시")
    p = add("prod", cmd_prod, plat=True,
            help="운영(실거래) 서버로 쉽게 접속(초보자용): 안드로이드=release 빌드+운영서버, 아이폰=App Store 운영앱. 로그인 화면까지만")
    p.add_argument("app", nargs="?", help="나무 또는 엔투(안 주면 나무)")
    p.add_argument("--no-download", action="store_true", help="화면 다운로드 받지 않기(기본: 받기)")
    p = add("install", cmd_install, plat=True)
    p.add_argument("app", nargs="?")
    p.add_argument("--build", default="test")
    p.add_argument("--force", action="store_true")
    p = add("debug-check", cmd_debug_check, plat=True,
            help="디버깅 감지로 테스트가 막히는지 미리 점검(안드로이드). --fix면 테스트 빌드로 덮어쓰기")
    p.add_argument("app", nargs="?", help="나무 또는 엔투(안 주면 둘 다)")
    p.add_argument("--fix", action="store_true", help="Play 운영 앱이면 테스트 빌드로 덮어쓰고 안 쓰는 신호를 끈다")
    p.add_argument("--memo", action="store_true", help="담당자에게 보낼 요약만 출력(슬랙 붙여넣기용)")
    p = add("server", cmd_server, plat=True)
    p.add_argument("server")
    p.add_argument("--app", help="나무 또는 엔투(안 주면 앞에 있는 앱 → 마지막 go 앱 → 나무)")
    p.add_argument("--download")
    p = add("launch", cmd_launch, plat=True)
    p.add_argument("app", nargs="?", help="나무 또는 엔투(안 주면 앞에 있는 앱 → 마지막 go 앱 → 나무)")
    p.add_argument("--fresh", action="store_true")
    p = add("login", cmd_login, plat=True)
    p.add_argument("no", type=_ref, help="프로필 번호, 또는 번호-계정(1-2 = 1번의 2번째 계정)")
    p.add_argument("account", type=int, nargs="?", help="계정 번호(안 주면 기본 계정)")
    p.add_argument("--relogin", action="store_true", help="이미 로그인돼 있으면 로그아웃하고 다시")
    p = add("menu", cmd_menu, plat=True)
    p.add_argument("name", nargs="*")
    p.add_argument("--app", help="나무 또는 엔투(안 주면 앞에 있는 앱 → 마지막 go 앱 → 나무)")
    p = add("set", cmd_set, plat=True)
    p.add_argument("key")
    p.add_argument("value", nargs="+")
    p = add("get", cmd_get, plat=True)
    p.add_argument("key")
    p = add("open", cmd_open, plat=True)
    p.add_argument("page", nargs="+")
    p = add("cache", cmd_cache, plat=True)
    p.add_argument("app", nargs="?", help="나무 또는 엔투(안 주면 앞에 있는 앱 → 마지막 go 앱 → 나무)")
    p.add_argument("--open", action="store_true", help="아이폰: 사람이 지우기로 했을 때 저장 공간 화면을 연다")
    add("settings", cmd_settings, plat=True)
    p = add("capture", cmd_capture, plat=True)
    p.add_argument("title", nargs="?", help="캡처 이름(기본: 화면 제목)")
    p.add_argument("--no-report", action="store_true", help="열린 결과 묶음에 넣지 않음")
    p.add_argument("--pages", type=int, default=5, help="화면마다 아래로 내려 찍는 최대 횟수(기본 5 · 끝없는 목록 대비)")
    p.add_argument("--all-rows", action="store_true", help="뉴스·공시처럼 되풀이되는 목록도 --pages까지 끝까지 내려 찍음(기본: 한 번만)")
    p.add_argument("--scope", help="캡처 범위: all(기본) · none(진입 화면 한 장) · scroll,tabs,buttons,tooltip,notice 중 고른 것"
                                   "(한글: 스크롤,하위탭,하위버튼,툴팁,유의사항). 안 주면 마지막 go 사번의 캡처 기준")
    p = add("shot", cmd_shot, plat=True)
    p.add_argument("path", nargs="?")
    add("read", cmd_read, plat=True)
    p = add("type", cmd_type, plat=True, help="입력 중인 칸에 글자 넣기(챗봇 질문·검색어). 비밀번호는 넣지 않는다")
    p.add_argument("text", nargs="+")
    p.add_argument("--enter", action="store_true", help="넣은 뒤 엔터")
    p = add("report", cmd_report, plat=True, help="테스트 결과 묶음: 단계별 캡처 → 피그마·엑셀·로컬 폴더")
    p.add_argument("action", choices=["start", "add", "result", "export", "status", "list",
                                      "시작", "추가", "넣기", "내보내기", "목록", "상태"])
    p.add_argument("what", nargs="*")
    p.add_argument("--result", "-r", default="", help="이 단계의 결과(화면에서 확인한 것)")
    p.add_argument("--fail", "--실패", dest="fail", action="store_true", help="이 단계는 실패(기본은 통과 ✓)")
    p.add_argument("--pass", "--통과", dest="passed", action="store_true", help="result: 이 단계를 통과로 고친다")
    p.add_argument("--file", help="찍어 둔 그림을 넣는다(지금 화면 대신)")
    p.add_argument("--export", help="start: 이 묶음의 캡처 저장 장소(피그마,엑셀,로컬). 안 주면 번호에 정한 것")
    p.add_argument("--figma", action="store_true")
    p.add_argument("--excel", action="store_true")
    p.add_argument("--local", "--image", dest="local", action="store_true", help="로컬 폴더(단계별 캡처 + 한 장 이미지)")
    p.add_argument("--out", help="내보낼 폴더(기본 ~/Downloads/테스트폰-결과)")
    p = add("tap", cmd_tap, plat=True)
    p.add_argument("target", nargs="+")
    p.add_argument("--base", help="좌표를 기록한 해상도(WxH). 지금 화면 크기에 맞춰 비율로 바꾼다")
    p = add("do", cmd_do, plat=True, help="목표를 말로 주면 화면을 읽고 한 단계씩 누른다(결정 엔진: claude 기존 · jev 비교용)")
    p.add_argument("goal", nargs="*")
    p.add_argument("--engine", choices=["claude", "jev", "hybrid"],
                   help="이번만 이 엔진(기본: `phone jev on/off`로 정한 것). hybrid: 메뉴·탭 모두 캡처(계획 한 번·탭 돌기는 프로그램). Jev가 기본 엔진이면 여러 화면 캡처 목표는 자동으로 hybrid")
    p.add_argument("--plan", choices=["claude", "jev", "screen"],
                   help="hybrid의 메뉴 목록(기본: Jev 키가 있으면 jev, 없으면 claude): claude(목표를 읽고 한 번 계획) · "
                        "jev(줄마다 필요/불필요를 한 번에, 애매한 줄이 있으면 Claude) · screen(> 메뉴 줄 전부, AI 안 씀)")
    p.add_argument("--start", help="hybrid 전에 시작 화면까지 갈 짧은 목표(Jev가 데려감, 예: '고객센터에서 금융소비자보호 열기')")
    p.add_argument("--start-expect", help="시작 화면에 있어야 할 글자(엔진의 '끝났다'를 이 글자로 확인)")
    p.add_argument("--judge", choices=["shape", "jev"], default="shape",
                   help="hybrid의 화면 종류 판단: shape(탭 줄·> 모양, 기본) · jev(Jev API, 비교용)")
    p.add_argument("--compare", action="store_true", help="claude와 jev를 번갈아 같은 목표로 돌려 비교")
    p.add_argument("--repeat", type=int, default=1, help="--compare 반복 횟수")
    p.add_argument("--reset", help="실행마다 먼저 돌릴 phone 명령(같은 시작 화면 만들기, 예: 'launch 나무')")
    p.add_argument("--max-steps", type=int, default=12)
    p.add_argument("--claude-model", help="claude 엔진 모델(예: haiku, sonnet)")
    p.add_argument("--report", action="store_true", help="지금까지 기록을 엔진별로 비교")
    p.add_argument("--expect", help="끝난 뒤 화면에 있어야 할 글자(정규식, 공백 무시): 엔진의 '끝났다'를 화면으로 확인")
    p.add_argument("--fill", action="append", metavar="칸=값",
                   help="글자 칸을 프로그램이 채움(엔진은 글자를 넣지 않음): name·rrn(앞6-뒤7)·carrier·phone·workplace·pin(또는 PHONE_FILL_PIN). 값은 기록에 남기지 않음")
    p.add_argument("--sms-mac", action="store_true", help="인증번호를 맥 화면의 문자 알림에서 읽어 넣음")
    p.add_argument("--id-card", action="store_true", help="계좌개설 STEP04 신분증 촬영을 프로그램이 함(카메라 앞에 실물 신분증, 결과 화면은 AI로 보내지 않음)")
    p.add_argument("--consent", action="store_true", help="이번만 약관 '동의' 단추도 엔진에게 내줌(계좌개설 같은 시험용)")
    p = add("jev", cmd_jev, help="Jev API(비교용 화면 조작 엔진): status · key · on · off · forget · model <이름>")
    p.add_argument("action", nargs="?", choices=["status", "key", "on", "off", "forget", "model"], default="status")
    p.add_argument("value", nargs="?")
    p = add("device", cmd_device, plat=True)
    p.add_argument("--json", action="store_true")
    p = add("skill", cmd_skill, plat=True)
    p.add_argument("action", choices=["new", "stamp", "check", "list", "sync"])
    p.add_argument("what", nargs="*")
    p.add_argument("--app", choices=["나무", "엔투", "공통"])
    p.add_argument("--id")
    p.add_argument("--to", choices=["both", "claude", "codex"], default="both")
    for k in ("back", "home", "wake"):
        add(k, cmd_key, plat=True)
    return ap


# 실패하면 폰 화면을 남길 명령(폰을 다루는 것)
SHOT_ON_FAIL = {"do", "go", "login", "launch", "server", "install", "tap", "menu", "back", "home", "set", "open", "read", "type"}
HELP_LOG = "→ 같은 문제가 반복되면 페이지의 '로그 내려받기'(또는 `phone log`)로 받은 파일을 담당자에게 보내 주세요"


def _friendly(e):
    """예상 못 한 오류 → 쉬운 말."""
    import http.client, socket, urllib.error
    if isinstance(e, urllib.error.HTTPError):       # 폰 조종 앱(WDA)이 답은 했지만 그 동작을 못 함(화면이 바뀌는 중 등)
        return (f"아이폰 조종 앱이 이 동작을 하지 못했습니다(HTTP {e.code}). 화면이 바뀌는 중이었을 수 있습니다 — "
                "`phone shot`으로 화면을 보고 한 번 더 해 보세요")
    if isinstance(e, (http.client.RemoteDisconnected, ConnectionError, urllib.error.URLError, socket.timeout)):
        return f"폰과의 연결이 끊겼습니다({type(e).__name__}). 케이블·잠금을 확인하고 `phone onboard`로 다시 점검하세요"
    if isinstance(e, subprocess.TimeoutExpired):
        return f"명령이 시간 안에 끝나지 않았습니다: {' '.join(map(str, e.cmd))[:120]}"
    if isinstance(e, FileNotFoundError):
        return f"필요한 프로그램·파일이 없습니다: {e.filename}. `phone onboard --fix`로 준비 상태를 확인하세요"
    return f"예상 못 한 오류({type(e).__name__}): {e}"


BUSY_CMDS = {"go", "login", "launch", "server", "menu", "install"}


def _busy(cmd):
    """폰을 쓰는 명령이 도는 동안 페이지·onboard 점검이 폰 화면(삼성 설정 등)을 건드리지 않게 표시한다."""
    import contextlib
    if cmd not in BUSY_CMDS:
        return contextlib.nullcontext()
    try:
        from . import onboard
        return onboard.phone_busy()
    except Exception:  # noqa: BLE001  (표시를 못 해도 명령은 한다)
        return contextlib.nullcontext()


def safety_mode_for(server):
    """테스트 서버면 'test'(매매·이체 제한 없음), 운영이면 'prod', 모르면 None(운영처럼 동의를 받는다)."""
    from . import servers
    if servers.is_test(server):
        return "test"
    return "prod" if server == "운영" else None


def _safety_mode(a):
    """마지막 `phone go`의 서버로 안전장치 범위를 정한다(go는 실행하면서 그 사번 서버로 다시 정한다).
    --confirm(또는 PHONE_CONFIRM): 사람이 동의한 1회용 코드."""
    from . import ocr, runlog
    go = runlog.last_apps().get("go") or {}
    ocr.set_mode(safety_mode_for(go.get("server")))
    code = getattr(a, "confirm", None) or os.environ.get("PHONE_CONFIRM")
    if code:
        word = ocr.use_consent(code)
        log(f"· 사람이 동의한 동작: '{word}'(이 명령 한 번만)")


def main(argv=None):
    from . import runlog
    argv = list(sys.argv[1:] if argv is None else argv)
    _setup_env()
    ap = build()
    a = ap.parse_args(argv)
    if not getattr(a, "fn", None):
        a = ap.parse_args(["status"])
    record = not (argv[:1] == ["page"] and "--serve" in argv) and argv[:1] != ["log"]
    if record:
        runlog.start(argv)
    code, err = 0, None
    try:
        _safety_mode(a)
        with _busy(getattr(a, "cmd", None)):
            a.fn(a)
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        if isinstance(e.code, str):
            runlog.write(e.code)
        raise
    except ModuleNotFoundError as e:
        code, err = 4, e
        log(f"준비 안 됨: 파이썬 패키지 {e.name}가 없습니다 → `phone onboard --fix`를 실행하세요")
        sys.exit(4)
    except (RuntimeError, LookupError, ValueError) as e:
        kind = type(e).__name__
        code = {"Blocked": 2, "NeedPerson": 2, "Busy": 2, "NeedConsent": 3, "Unexpected": 3, "LoginFailed": 5}.get(kind, 1)
        if code == 2:
            log(f"멈춤(사람 확인 필요): {e}")
        elif code == 3:
            log(f"멈춤(안전을 위해 자동으로 하지 않는 동작이라 더 누르지 않았습니다): {e}")
        elif code == 5:     # 비밀번호를 넣고 로그인을 누른 뒤의 실패: 다시 하면 계정이 잠길 수 있다
            log(f"로그인 실패 — 다시 시도하지 마세요(계정 잠김 위험): {e}")
            log("→ `phone shot`으로 화면을 보여 주고 사람에게 물어보세요")
        else:
            err = e
            log(f"실패: {e}")
        sys.exit(code)
    except KeyboardInterrupt:
        code = 130
        sys.exit(130)
    except Exception as e:  # noqa: BLE001  (예상 못 한 오류: 사람에겐 쉬운 말, 기록엔 자세한 위치)
        code, err = 1, e
        log("실패: " + _friendly(e))
        sys.exit(1)
    finally:
        from . import ocr
        ocr.set_mode(None)                   # 다음 명령은 다시 마지막 go 기록으로 정한다(시험에서 상태가 새지 않게)
        ocr.SAFETY["consent"] = None
        if record:
            if code and code != 130 and getattr(a, "cmd", None) in SHOT_ON_FAIL and _PLAT["last"]:
                runlog.fail_shot(_PLAT["last"])
            if code == 1 and err is not None:
                print(HELP_LOG, flush=True)
            runlog.finish(code, err)


if __name__ == "__main__":
    main()

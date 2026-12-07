"""디버깅 감지로 테스트가 막히는 것을 테스트 전에 미리 잡는다(안드로이드).

왜 막히나(2026-11-16 확인, apps.py와 같은 사실):
- Play 스토어에서 받은 **운영 앱**은 USB 디버깅을 감지해 "디버깅모드가 감지되었습니다" 창을 띄우고 멈춘다.
- 회사가 주는 **테스트 빌드**(download.wooriwm.com)는 서명이 같아 운영 앱 위에 바로 덮어써지고, 그 감지를 하지 않는다.
- 그래서 올바른 해법은 감지를 속이는 게 아니라 **테스트 빌드로 덮어쓰는 것**이다(apps.install).
- 조심: Play 자동 업데이트가 테스트 빌드를 다시 운영 앱으로 되돌릴 수 있다(설치 출처 installer == com.android.vending).

이 모듈은 설치 출처·기기 신호를 읽어 (1) 지금 테스트가 막히는지 미리 알리고, (2) 막히면 테스트 빌드로 덮어쓰게 하고,
(3) Play 자동 업데이트가 되돌렸는지 알아채고, (4) 담당자에게 보낼 요약 메모를 만든다. 감지를 후킹·패치로 뚫지 않는다.
읽기만 하는 신호는 참고용이다(테스트 빌드는 이것들을 감지하지 않는다).
"""
from . import adb, apps

PLAY = "com.android.vending"        # 설치 출처가 이것이면 Play 스토어 운영 앱(디버깅 감지로 멈춤)
CHECK_APPS = ("나무", "엔투")        # 설정 앱은 감지하지 않아 뺀다


def _props():
    """기기 신호를 한 번에 읽는다(읽기만). model·OS·USB디버깅·개발자옵션·가상위치·빌드태그·디버거블."""
    out = adb.sh(
        "getprop ro.product.model; echo @@; getprop ro.build.version.release; echo @@; "
        "settings get global adb_enabled; echo @@; settings get global development_settings_enabled; echo @@; "
        "settings get secure mock_location; echo @@; getprop ro.build.tags; echo @@; getprop ro.debuggable")
    parts = [p.strip() for p in out.split("@@")]
    parts += [""] * (7 - len(parts))
    model, osver, adbf, devopt, mock, tags, dbg = parts[:7]
    return {"model": model or "?", "os": osver or "?", "adb": adbf, "devopt": devopt,
            "mock": mock, "tags": tags, "debuggable": dbg}


def signals(pr=None):
    """기기 신호 [(라벨, 값 보기, 상태)] — 상태: 'need'(테스트에 필요) · 'info'(운영 앱이 볼 수 있음) · 'warn'(줄이면 좋음) · 'ok'."""
    pr = pr or _props()
    def yn(v):
        return "켜짐" if v == "1" else "꺼짐" if v in ("0", "null", "") else v
    rows = [
        ("USB 디버깅", yn(pr["adb"]), "need" if pr["adb"] == "1" else "warn"),   # 자동화에 꼭 필요(끄면 테스트 못 함)
        ("개발자 옵션", yn(pr["devopt"]), "info" if pr["devopt"] == "1" else "ok"),
        ("가상 위치(mock)", yn(pr["mock"]), "warn" if pr["mock"] not in ("0", "null", "") else "ok"),
        ("빌드 태그", pr["tags"] or "?", "ok" if pr["tags"] == "release-keys" else "info"),
    ]
    if pr["debuggable"] == "1":
        rows.append(("ro.debuggable", "1", "info"))      # 커스텀 ROM/루팅 표식일 수 있음(참고)
    return rows


def app_verdict(app):
    """한 앱의 설치 상태 → dict: block(테스트가 막히나)·fix(덮어쓰면 되나)·reverted(Play가 되돌렸나)·line(사람 말 한 줄)."""
    s = apps.status(app)
    info, ours = s["installed"], s["ours"]
    if not info:
        return {"app": app, "block": False, "fix": False, "reverted": False, "installed": False,
                "line": f"{app}: 설치 안 됨 → `phone install {app}`로 테스트 빌드를 설치하세요"}
    if info["installer"] == PLAY:
        reverted = bool(ours)        # 전에 우리가 테스트 빌드를 깔았는데 지금 Play 운영 앱 = 자동 업데이트가 되돌림
        why = "Play 자동 업데이트가 테스트 빌드를 운영 앱으로 되돌렸습니다" if reverted else "Play 스토어 운영 앱입니다"
        return {"app": app, "block": True, "fix": True, "reverted": reverted, "installed": True,
                "line": f"⛔ {app}: {why} — 디버깅 감지로 테스트 중 멈춥니다. `phone install {app}`로 테스트 빌드를 덮어쓰세요"}
    ours_build = f"{apps.BUNDLES.get(ours['bundle'], ours['bundle'])} 빌드" if ours and ours.get("code") == info["code"] \
        else "사이드로드 빌드"
    return {"app": app, "block": False, "fix": False, "reverted": False, "installed": True,
            "line": f"✅ {app}: {info['version']} ({ours_build}, 출처 {info['installer'] or '직접 설치'}) — 디버깅 감지로 막히지 않습니다"}


def report(apps_list=CHECK_APPS):
    """전체 진단 dict: props·signals·verdicts·blocked(앱 목록)·ok(bool)."""
    pr = _props()
    verdicts = [app_verdict(a) for a in apps_list]
    blocked = [v["app"] for v in verdicts if v["block"]]
    return {"props": pr, "signals": signals(pr), "verdicts": verdicts, "blocked": blocked, "ok": not blocked}


def text(rep=None):
    """사람이 읽을 진단 글."""
    rep = rep or report()
    pr = rep["props"]
    out = [f"기기: {pr['model']} · Android {pr['os']}", ""]
    out += [v["line"] for v in rep["verdicts"]]
    out.append("")
    out.append("감지되는 값(참고 · 테스트 빌드는 이것들을 보지 않습니다):")
    for label, val, state in rep["signals"]:
        tag = {"need": " · 자동화에 필요", "warn": " · 줄이면 좋음", "info": " · 운영 앱이 볼 수 있음", "ok": ""}[state]
        out.append(f"  - {label}: {val}{tag}")
    out.append("")
    if rep["blocked"]:
        out.append("→ 지금 " + "·".join(rep["blocked"]) + " 테스트가 막힙니다. `phone debug-check --fix`로 테스트 빌드를 덮어쓰세요.")
        if any(v["reverted"] for v in rep["verdicts"]):
            out.append("  (Play 자동 업데이트가 되돌린 것이라, 그 기기에서 나무·엔투 자동 업데이트를 꺼 두면 덜 생깁니다.)")
    else:
        out.append("→ 디버깅 감지로 막히지 않습니다. 바로 테스트하세요.")
    return "\n".join(out)


def memo(rep=None):
    """담당자에게 보낼 요약(기기 고유번호·개인정보 없이). 슬랙에 붙여 넣기용."""
    rep = rep or report()
    pr = rep["props"]
    sig = ", ".join(f"{label} {val}" for label, val, _ in rep["signals"])
    lines = ["[테스트폰 디버깅 감지 점검]", f"기기: {pr['model']} · Android {pr['os']}"]
    lines += [v["line"].replace("⛔ ", "").replace("✅ ", "") for v in rep["verdicts"]]
    lines.append(f"감지값: {sig}")
    if any(v["reverted"] for v in rep["verdicts"]):
        lines.append("요청: Play 자동 업데이트가 테스트 빌드를 운영 앱으로 되돌립니다. 이 기기에서 나무·엔투 자동 업데이트를 꺼 주세요.")
    elif rep["blocked"]:
        lines.append("조치: 테스트 빌드로 덮어쓰면 됩니다(phone install).")
    else:
        lines.append("상태: 디버깅 감지로 막히지 않음.")
    return "\n".join(lines)


def reduce_signals(log=print):
    """테스트에 안 쓰는데 감지될 수 있는 신호만 끈다. USB 디버깅·개발자 옵션은 건드리지 않는다
    (USB 디버깅은 자동화에 필요하고, 개발자 옵션을 끄면 기기에 따라 USB 디버깅까지 꺼질 수 있다)."""
    pr = _props()
    changed = []
    if pr["mock"] not in ("0", "null", ""):
        adb.sh("settings put secure mock_location 0")
        changed.append("가상 위치 끔")
    if pr["devopt"] == "1":
        log("  · 개발자 옵션이 켜져 있습니다. 끄면 USB 디버깅까지 꺼질 수 있어 그대로 둡니다(테스트 빌드는 이 값을 보지 않습니다).")
    if not changed:
        log("  · 끌 신호가 없습니다.")
    for c in changed:
        log("  · " + c)
    return changed


def fix(apps_list=CHECK_APPS, log=print):
    """막힌 앱을 테스트 빌드로 덮어쓰고, 안 쓰는 신호를 줄인다. 덮어쓴 앱 목록을 돌려준다."""
    from . import cli
    rep = report(apps_list)
    done = []
    for v in rep["verdicts"]:
        if v["fix"]:
            log(f"· {v['app']}: 테스트 빌드로 덮어씁니다")
            cli.ensure_build(v["app"], "test")       # apps.install(-r -g): 데이터 유지, 운영 앱 위에 덮어씀
            done.append(v["app"])
    if not done:
        log("· 덮어쓸 운영 앱이 없습니다.")
    log("신호 줄이기:")
    reduce_signals(log)
    return done

"""테스트 빌드 받기·설치 (안드로이드).

download.wooriwm.com 다운로드 페이지(http://download.wooriwm.com/download/mugsmart/down.htm)의 APK를
맥으로 받아 adb로 설치한다. 폰 브라우저로 받는 것과 같은 파일이고 로그인은 필요 없다.
`adb install -r -g`: 데이터를 지우지 않고 덮어쓰며 앱 권한을 미리 허용한다(권한 창이 안 뜬다).

주의(2026-11-16 확인): Play 스토어에서 받은 운영 앱은 USB 디버깅을 감지해
"디버깅 모드가 감지되었습니다" 창을 띄우고 멈춘다. 테스트 빌드는 운영 앱과 서명이 같아 그 위에 바로 덮어써지고,
반대로 Play 자동 업데이트가 테스트 빌드를 운영 앱으로 다시 덮어쓸 수 있다(설치 출처가 com.android.vending이면 의심).
"""
import json, os, subprocess, time
from email.utils import parsedate_to_datetime
from . import adb as dev

BASE = "http://download.wooriwm.com/download/mugsmart/Android/"
PAGE = "http://download.wooriwm.com/download/mugsmart/down.htm"
CACHE = os.path.expanduser("~/Library/Caches/phone-test/apk")
STATE = os.path.join(CACHE, "installed.json")

APPS = {
    "나무": {"pkg": "com.wooriwm.txsmart",
             "apk": {"test": "WooriTxSmart.apk", "release": "WooriTxSmart_Release.apk",
                     "project": "WooriTxSmart_Project.apk", "projrel": "Namuh_Project_Release.apk",
                     "gatst": "WooriTxSmart_gatst.apk"}},
    "엔투": {"pkg": "com.wooriwm.mugsmart",
             "apk": {"test": "WooriMugSmart.apk", "release": "WooriMugSmart_Release.apk",
                     "project": "WooriMugSmart_Project.apk", "projrel": "QV_Project_Release.apk"}},
    "설정": {"pkg": "com.nhwm.mobilesettings", "apk": {"test": "MobileSettings.apk"}},
}
ALIAS = {"namuh": "나무", "tx": "나무", "txsmart": "나무", "n2": "엔투", "qv": "엔투", "mug": "엔투",
         "mugsmart": "엔투", "모바일환경설정": "설정", "settings": "설정", "mobilesettings": "설정"}
BUNDLES = {"test": "TEST", "release": "Release", "project": "Project(대체거래소)",
           "projrel": "Project Release", "gatst": "TEST(gatst)"}


def app_key(name):
    k = ALIAS.get(name.lower() if name.isascii() else name, name)
    if k not in APPS:
        raise SystemExit(f"앱 '{name}'을 모릅니다. 나무 / 엔투 / 설정 중에서 고르세요")
    return k


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


def remote(app, bundle="test"):
    """서버 파일 정보: url, size, modified(datetime, KST로 보기 쉽게 문자열도)."""
    name = APPS[app]["apk"].get(bundle)
    if not name:
        raise SystemExit(f"{app}에는 '{bundle}' 묶음이 없습니다: {', '.join(APPS[app]['apk'])}")
    url = BASE + name
    out = subprocess.run(["curl", "-sSI", "--connect-timeout", "3", "--max-time", "8", url], capture_output=True, text=True).stdout
    h = {l.split(":", 1)[0].lower(): l.split(":", 1)[1].strip() for l in out.splitlines() if ":" in l}
    if not out or " 200" not in out.splitlines()[0]:
        raise RuntimeError(f"다운로드 서버에 접속하지 못했습니다: {url}")
    mod = parsedate_to_datetime(h["last-modified"]).astimezone() if "last-modified" in h else None
    return {"url": url, "name": name, "size": int(h.get("content-length", 0)), "modified": mod,
            "modified_s": mod.strftime("%Y-%m-%d %H:%M") if mod else "?"}


def status(app):
    """설치본과 서버 TEST 빌드 비교 dict."""
    info = dev.pkg_info(APPS[app]["pkg"])
    st = _state().get(APPS[app]["pkg"])
    return {"app": app, "pkg": APPS[app]["pkg"], "installed": info, "ours": st}


def describe(app, bundle="test", s=None):
    """설치본 한 줄 설명. s: 방금 읽은 status(app)가 있으면 다시 읽지 않는다."""
    s = s or status(app)
    info, ours = s["installed"], s["ours"]
    try:
        r = remote(app, bundle)
    except Exception as e:  # noqa: BLE001
        r = None
        rs = f"서버 확인 실패({e})"
    else:
        rs = f"서버 {BUNDLES[bundle]} {r['modified_s']} 올림"
    if not info:
        return f"{app}: 설치 안 됨 · {rs}"
    line = f"{app}: {info['version']} (설치 {info['updated']}"
    if info["installer"] == "com.android.vending":
        line += ", Play 스토어 운영 앱 — USB 디버깅 감지로 실행 안 됨"
    elif ours and ours.get("code") == info["code"]:
        line += f", {BUNDLES.get(ours['bundle'], ours['bundle'])} 빌드"
        if r and ours.get("modified") and ours["modified"] < r["modified_s"]:
            line += " → 서버에 더 새 빌드 있음"
        elif r:
            line += ", 최신"
    line += f") · {rs}"
    return line


def download(app, bundle="test", log=print):
    r = remote(app, bundle)
    d = os.path.join(CACHE, bundle)
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, r["name"])
    if os.path.exists(path) and os.path.getsize(path) == r["size"] and r["modified"] and \
            abs(os.path.getmtime(path) - r["modified"].timestamp()) < 2:
        log(f"받아 둔 파일이 최신입니다: {path}")
        return path, r
    log(f"{r['name']} 받는 중 ({r['size'] / 1e6:.0f}MB, 서버 {r['modified_s']})")
    part = path + ".part"
    subprocess.run(["curl", "-sS", "-f", "-L", "-R", "--max-time", "1200", "-o", part, r["url"]], check=True)
    if os.path.getsize(part) != r["size"]:
        raise RuntimeError("받은 파일 크기가 서버와 다릅니다. 다시 받아 주세요")
    os.replace(part, path)
    return path, r


def install(app, bundle="test", force=False, log=print):
    pkg = APPS[app]["pkg"]
    before = dev.pkg_info(pkg)
    path, r = download(app, bundle, log)
    ours = _state().get(pkg)
    if not force and before and ours and ours.get("code") == before["code"] and ours.get("bundle") == bundle \
            and ours.get("modified") == r["modified_s"] and before["installer"] != "com.android.vending":
        log(f"{app}{'은' if app == '설정' else '는'} 이미 이 빌드입니다({before['version']}). 다시 깔려면 --force")
        return before
    log(f"{app} 설치 중 (기존: {before['version'] + (' Play 스토어 운영 앱' if before['installer'] == 'com.android.vending' else '') if before else '없음'})")
    out = dev.run("install", "-r", "-g", path, timeout=600)
    if "Success" not in out:
        if "INSTALL_FAILED_UPDATE_INCOMPATIBLE" in out or "VERSION_DOWNGRADE" in out:
            raise RuntimeError(f"서명이나 버전이 달라 덮어쓸 수 없습니다. 기존 앱을 지워야 합니다(앱 데이터 삭제): "
                               f"사람에게 확인받은 뒤 `adb uninstall {pkg}` 후 다시 설치. 원문: {out.strip()[-200:]}")
        raise RuntimeError("설치 실패: " + out.strip()[-300:])
    after = dev.pkg_info(pkg)
    st = _state()
    st[pkg] = {"bundle": bundle, "file": r["name"], "modified": r["modified_s"], "version": after["version"],
               "code": after["code"], "installed": time.strftime("%Y-%m-%d %H:%M")}
    os.makedirs(CACHE, exist_ok=True)
    json.dump(st, open(STATE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    log(f"{app} 설치 완료: {after['version']} ({BUNDLES[bundle]}, 서버 {r['modified_s']} 빌드)")
    return after

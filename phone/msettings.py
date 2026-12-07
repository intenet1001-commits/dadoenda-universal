"""모바일환경설정 앱(com.nhwm.mobilesettings): 접속 서버·앱·화면 다운로드를 고르고 '앱 실행'으로 띄운다.

이 앱은 일반 안드로이드 화면이라 uiautomator로 라디오 버튼(resource-id)을 읽고 누른다.
'앱 실행'은 고른 값을 인텐트 extras로 넘겨 나무·엔투를 실행한다
(logcat: START cmp=com.wooriwm.txsmart/.TXSmartActivity (has extras), 2026-11-16 확인).
그래서 테스트 서버로 붙으려면 앱 아이콘이 아니라 이 '앱 실행'으로 띄운다.
"""
import time
from . import adb as dev

PKG = "com.nhwm.mobilesettings"

# 화면에 보이는 이름 그대로(2026-11-16 uiautomator로 읽음)
SERVERS = {
    "pda": "운영서버 · pda.nhqv.com",
    "tmts184": "테스트서버 · testmts.nhqv.com, port:8500",
    "tmts184_1": "테스트서버(임시) · testmts.nhqv.com, port:8600",
    "devwap": "시세TEST · 121.65.247.31",
    "devcloud": "Naver 클라우드 운영 테스트 · 39.125.131.80",
    **{f"mts{n}": f"mts{n} · 121.131.217.{ip}" for n, ip in
       [(100, 151), (101, 152), (102, 153), (103, 154), (104, 155), (105, 156), (106, 157), (107, 158),
        (108, 159), (109, 160), (122, 162), (123, 163), (124, 164), (125, 165)]},
}
SERVER_ALIAS = {"테스트": "tmts184", "test": "tmts184", "테스트서버": "tmts184", "8500": "tmts184",
                "임시": "tmts184_1", "테스트임시": "tmts184_1", "test2": "tmts184_1",
                "운영": "pda", "prod": "pda", "운영서버": "pda", "시세": "devwap", "클라우드": "devcloud"}
APPS = {"txSmart": "나무", "mugSmart": "QV MTS(엔투)", "mugSmartPension": "QV MTS 연금"}
APP_ALIAS = {"나무": "txSmart", "namuh": "txSmart", "엔투": "mugSmart", "n2": "mugSmart", "qv": "mugSmart",
             "연금": "mugSmartPension"}
VERSIONS = {"ver_on": "화면 다운로드", "ver_off": "화면 다운로드 받지 않기"}
VER_ALIAS = {"on": "ver_on", "off": "ver_off", "다운로드": "ver_on", "안받기": "ver_off"}


def norm(value, table, alias, what):
    if value is None:
        return None
    v = alias.get(value.lower() if value.isascii() else value, value)
    if v not in table:
        raise SystemExit(f"{what} '{value}'를 모릅니다. 고를 수 있는 값: {', '.join(table)}")
    return v


def open_app(tries=6):
    """모바일환경설정을 앞으로 띄우고 화면 노드를 읽는다. '앱 실행' 버튼이 보일 때까지 다시 읽는다
    (예전엔 늘 0.8초를 기다린 뒤 한 번 읽었다)."""
    if PKG not in dev.focus():
        dev.launch(PKG)
        for _ in range(10):
            time.sleep(0.6)
            if PKG in dev.focus():
                break
    for n in range(tries):
        if n:
            time.sleep(0.4)
        nodes = dev.dump()
        if any(x[1] == "btn_connect" for x in nodes):
            return nodes
    raise RuntimeError("모바일환경설정 화면을 읽지 못했습니다(앱이 없으면 `phone install 설정`)")


def current(nodes=None, restore=False):
    """지금 고른 값. restore=True면 읽은 뒤 원래 앞에 있던 앱으로 돌아간다(상태 확인용)."""
    prev = dev.focus().split("/")[0] if restore else ""
    nodes = nodes or open_app()
    if prev and prev != PKG and "launcher" not in prev:
        dev.launch(prev)
    on = {n[1] for n in nodes if n[3]}
    pick = lambda table: next((k for k in table if k in on), None)
    return {"server": pick(SERVERS), "app": pick(APPS), "version": pick(VERSIONS)}


def describe(cur):
    return (f"서버 {cur['server']}({SERVERS.get(cur['server'], '?')}) · 앱 {APPS.get(cur['app'], '?')}"
            f" · {VERSIONS.get(cur['version'], '?')}")


def set_values(server=None, app=None, version=None):
    return choose(server, app, version)[0]


def choose(server=None, app=None, version=None):
    """값을 고른다. (지금 값, 마지막으로 읽은 화면 노드) — 노드는 launch(nodes=…)가 다시 쓴다."""
    nodes = open_app()
    want = {"server": server, "app": app, "version": version}
    for field, rid in want.items():
        if not rid:
            continue
        for _ in range(3):
            node = next((n for n in nodes if n[1] == rid), None)
            if node is None:
                raise RuntimeError(f"'{rid}' 버튼이 화면에 없습니다")
            if node[3]:
                break
            if node[2][3] - node[2][1] < 40:      # 화면 아래에 잘려 있으면 조금 올린다
                dev.swipe(300, 1800, 300, 1200, 400); time.sleep(0.8)
                nodes = dev.dump()
                continue
            dev.tap_node(node); time.sleep(0.5)
            nodes = dev.dump()
        else:
            raise RuntimeError(f"'{rid}'를 고르지 못했습니다")
    cur = current(nodes)
    for field, rid in want.items():
        if rid and cur[field] != rid:
            raise RuntimeError(f"{field}가 {rid}로 바뀌지 않았습니다(지금 {cur[field]})")
    return cur, nodes


def launch(nodes=None, check_pkg=True):
    """'앱 실행'을 누른다. 고른 앱이 앞으로 나오면 그 패키지를 돌려준다.
    nodes: choose()가 방금 읽은 화면(아직 모바일환경설정이 앞이면 다시 읽지 않는다).
    check_pkg=False: 방금 설치를 확인했으면 dumpsys package를 다시 읽지 않는다."""
    if nodes is None or PKG not in dev.focus():
        nodes = open_app()
    cur = current(nodes)
    pkg = {"txSmart": "com.wooriwm.txsmart", "mugSmart": "com.wooriwm.mugsmart"}.get(cur["app"])
    if pkg and check_pkg and not dev.pkg_info(pkg):
        raise RuntimeError(f"{APPS[cur['app']]} 앱이 설치돼 있지 않습니다. 먼저 `phone install`")
    btn = next(n for n in nodes if n[1] == "btn_connect")
    dev.tap_node(btn)
    for _ in range(20):
        time.sleep(0.5)
        f = dev.focus()
        if pkg and pkg in f:
            return pkg, cur
    return pkg, cur

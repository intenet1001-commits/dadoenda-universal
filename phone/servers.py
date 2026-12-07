"""두 플랫폼 공통 서버 이름.

안드로이드는 모바일환경설정 앱의 라디오 버튼 id, 아이폰은 설정 URL(ios.SERVERS의 키, 예전 testios.html 기준)로 바뀐다.
testmts.nhqv.com 은 211.60.232.184 다(안드로이드 시작 화면과 아이폰 설정 URL이 같은 주소를 보여 줌, 2026-11-16).
"""
import re

KEEP = "그대로"            # 폰에 지금 맞춰진 서버·화면 다운로드를 바꾸지 않는다(두 기기 공통, 에이전트 번호 전용)
KEEP_VALUE = "keep"
KEEP_LABEL = "폰 설정 그대로(바꾸지 않음)"

SERVERS = {
    KEEP: {"android": KEEP_VALUE, "ios": KEEP_VALUE, "desc": "폰에 맞춰 둔 서버·화면 다운로드를 그대로 쓴다"},
    "테스트": {"android": "tmts184", "ios": "테스트", "desc": "testmts.nhqv.com:8500 (211.60.232.184)"},
    "테스트임시": {"android": "tmts184_1", "ios": None, "desc": "testmts.nhqv.com:8600"},
    "운영": {"android": "pda", "ios": "운영", "desc": "운영 서버 pda.nhqv.com"},
    "시세TEST": {"android": "devwap", "ios": "시세TEST", "desc": "121.65.247.31"},
    "클라우드": {"android": "devcloud", "ios": None, "desc": "Naver 클라우드 운영 테스트 39.125.131.80"},
    "mtsd147": {"android": None, "ios": "mtsd147", "desc": "211.60.232.165"},
    "mts211": {"android": None, "ios": "mts211", "desc": "121.131.217.211"},
    "mtsd214": {"android": None, "ios": "mtsd214", "desc": "211.60.232.214"},
}
for _n, _ip in [(100, 151), (101, 152), (102, 153), (103, 154), (104, 155), (105, 156), (106, 157), (107, 158),
                (108, 159), (109, 160), (122, 162), (123, 163), (124, 164), (125, 165)]:
    SERVERS[f"mts{_n}"] = {"android": f"mts{_n}", "ios": None, "desc": f"재단 121.131.217.{_ip}"}

# 아이폰 모바일설정 앱 목록(ios.APP_SERVERS, 2026-11-25). 안드로이드와 이름·주소가 같은 mts는 두 기기 공통으로 묶는다.
def _add_ios_app_servers():
    from .ios import APP_SERVERS
    for name, ip in APP_SERVERS:
        if name in SERVERS:
            if SERVERS[name]["ios"] is None:
                SERVERS[name]["ios"] = name
        else:
            desc = "아마존클라우드 운영 테스트 " + ip if name == "아마존클라우드" else ip
            SERVERS[name] = {"android": None, "ios": name, "desc": desc}


_add_ios_app_servers()

ALIAS = {"test": "테스트", "테스트서버": "테스트", "tmts184": "테스트", "8500": "테스트", "testmts": "테스트",
         "임시": "테스트임시", "테스트서버임시": "테스트임시", "tmts184_1": "테스트임시", "8600": "테스트임시",
         "prod": "운영", "운영서버": "운영", "pda": "운영", "real": "운영",
         "시세": "시세TEST", "시세test": "시세TEST", "devwap": "시세TEST",
         "cloud": "클라우드", "devcloud": "클라우드", "네이버클라우드": "클라우드",
         "aws": "아마존클라우드", "아마존": "아마존클라우드", "msti166": "mtsi166",
         "147": "mtsd147", "mts147": "mtsd147", "211": "mts211", "mtsd211": "mts211", "214": "mtsd214", "mts214": "mtsd214",
         "keep": KEEP, "as-is": KEEP, "폰설정": KEEP, "폰설정그대로": KEEP, "현재": KEEP, "현재설정": KEEP,
         "바꾸지않음": KEEP, "안바꿈": KEEP}


def resolve(name):
    if not name:
        return "테스트"
    key = str(name).strip().replace(" ", "")
    key = ALIAS.get(key.lower() if key.isascii() else key, key)
    if key not in SERVERS:
        raise SystemExit(f"서버 '{name}'를 모릅니다. 고를 수 있는 값: {', '.join(SERVERS)}")
    return key


def for_platform(name, platform):
    """platform: 'android' | 'ios' → 그 플랫폼 설정값. 지원하지 않으면 SystemExit."""
    key = resolve(name)
    v = SERVERS[key][platform]
    if not v:
        other = [k for k, s in SERVERS.items() if s[platform]]
        raise SystemExit(f"'{key}' 서버는 {'안드로이드' if platform == 'android' else '아이폰'}에서 고를 수 없습니다. "
                         f"고를 수 있는 값: {', '.join(other)}")
    return v


def labels(platform):
    """그 기기에서 보이는 서버 이름. 안드로이드는 모바일환경설정 앱, 아이폰은 설정 URL 기준(예전 download.nhqv.com testios.html, 지금은 TestFlight 모바일설정 앱)."""
    if platform == "android":
        from .msettings import SERVERS as A
        out = {}
        for k, v in SERVERS.items():
            if k == KEEP:
                out[k] = KEEP_LABEL
            elif v["android"]:
                out[k] = A.get(v["android"], v["android"])
        return out
    from .ios import SERVERS as I
    out = {}
    for k, v in SERVERS.items():
        key = v["ios"]
        if k == KEEP:
            out[k] = KEEP_LABEL
        elif key:
            host, port = I[key]["나무"]
            out[k] = f"{key} · {host}{':' + port if port else ''}"
    return out


def listing():
    """페이지용: 서버마다 기기별 이름(없으면 None)."""
    a, i = labels("android"), labels("ios")
    return [{"name": k, "android": a.get(k), "ios": i.get(k), "desc": v["desc"]} for k, v in SERVERS.items()]


# 매매·이체를 제한 없이 눌러도 되는 테스트 서버(2026-11-26 요청: 테스트는 다 되게, 운영은 두 번 확인).
# 이름으로 확실히 테스트인 것만 넣는다. 재단 mts·클라우드·'그대로'(폰 설정을 모름)는 운영처럼 동의를 받는다.
TEST_SERVERS = ("테스트", "테스트임시", "시세TEST")


def is_test(name):
    n = str(name or "")
    return n in TEST_SERVERS or bool(re.fullmatch(r"mtsd\d+", n))

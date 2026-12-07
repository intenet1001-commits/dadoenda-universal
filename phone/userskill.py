"""사용자가 만드는 반복 작업 스킬: 좌표와 함께 '기록한 기기'를 남기고, 쓸 때 지금 기기와 비교한다.

나무증권·엔투증권 화면의 좌표는 해상도·화면 배율(밀도)·글자 크기·앱 버전이 바뀌면 어긋난다.
그래서 스킬(SKILL.md)마다 기록한 기기를 기계가 읽는 줄(<!-- phone-device:android {...} -->)과
사람이 읽는 줄로 남긴다. 기기 이름·UDID·시리얼·IMEI 같은 개인 정보는 넣지 않는다.

  phone device                 지금 기기 정보(스킬에 남는 그대로)
  phone skill new <제목> --app 나무|엔투   새 스킬 뼈대(기기 정보 포함)를 ~/.claude/skills·~/.codex/skills에
  phone skill stamp <스킬>     좌표를 새로 잡은 뒤 기기 정보를 지금 기기로 갈아 넣는다
  phone skill check <스킬>     쓰기 전에 기록한 기기와 지금 기기를 비교한다(0 그대로·비율, 2 다름·기록 없음)
  phone skill list             이 맥의 테스트폰 스킬과 기록한 기기
  phone skill sync <스킬>      Claude·Codex 두 사본을 최근 고친 쪽으로 맞춘다

좌표 단위: 안드로이드는 화면 픽셀(`phone shot` 그림의 픽셀), 아이폰은 포인트(그림 픽셀 ÷ 배율).
"""
import json, os, re, shutil, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIRS = {"claude": ".claude/skills", "codex": ".codex/skills"}
PLATS = {"android": "안드로이드", "ios": "아이폰"}
APPS = {"나무": "namuh", "엔투": "n2", "공통": "phone"}
APP_TITLE = {"나무": "나무증권", "엔투": "엔투(NH투자증권)", "공통": "테스트폰"}
SECTION = "## 기록한 기기"
_REC = re.compile(r"<!-- phone-device:(android|ios) (\{.*?\}) -->")
_TOOL = re.compile(r"^> 테스트폰 도구: .*$", re.M)
USER_MARK = "phone-user-skill:"


# ---------------- 지금 기기 ----------------

def _android():
    from . import adb
    out = adb.sh("wm size; echo @@; wm density; echo @@; settings get system font_scale; echo @@; "
                 "getprop ro.product.model; echo @@; getprop ro.build.version.release", timeout=20)
    size, dens, font, model, rel = (x.strip() for x in (out.split("@@") + [""] * 5)[:5])
    pick = lambda txt, rx: (re.findall(rx, txt) or [None])[-1]       # Override(바꾼 값)가 있으면 그 값
    wh = pick(size, r"(\d+)x(\d+)")
    d = pick(dens, r"density: (\d+)")
    if not model or not wh:
        raise RuntimeError("안드로이드 화면 정보를 읽지 못했습니다(연결·USB 디버깅 확인)")
    try:
        fs = round(float(font), 2)
    except ValueError:
        fs = 1.0
    apps = {}
    for name, pkg in (("나무", "com.wooriwm.txsmart"), ("엔투", "com.wooriwm.mugsmart")):
        info = adb.pkg_info(pkg)
        apps[name] = info["version"] if info else None
    return {"model": model, "os": f"Android {rel}", "screen": [int(wh[0]), int(wh[1])], "unit": "px",
            "density": int(d) if d else None, "font": fs, "apps": apps}


def _ios():
    from . import ios
    d = ios.pick()
    rec = {"model": d["model"], "os": f"iOS {d['os']}", "screen": None, "unit": "pt", "scale": None,
           "font": None, "apps": {}}
    if ios.wda(launch=False):
        v = ios._http("GET", "/wda/screen", timeout=8).get("value", {})
        ss = v.get("screenSize") or {}
        if ss.get("width"):
            rec["screen"] = [int(ss["width"]), int(ss["height"])]
        rec["scale"] = v.get("scale")
    for a in ios.apps():
        if a["app"] in ("나무", "엔투"):
            rec["apps"][a["app"]] = a["version"]
    return rec


def device(plat):
    """plat: android | ios → 스킬에 남길 기기 정보(dict). 연결 안 됐으면 SystemExit·RuntimeError."""
    rec = _android() if plat == "android" else _ios()
    rec["at"] = time.strftime("%Y-%m-%d")
    return rec


def describe(plat, r):
    """사람이 읽는 한 줄."""
    if not r:
        return f"{PLATS[plat]}: 기록 없음"
    parts = [r.get("model") or "?", r.get("os") or "?"]
    if r.get("screen"):
        w, h = r["screen"]
        parts.append(f"화면 {w}×{h}{r.get('unit', '')}" + (f"(×{r['scale']:g})" if r.get("scale") else ""))
    elif plat == "ios":
        parts.append("화면 크기 모름(WDA 꺼짐)")
    if r.get("density"):
        parts.append(f"밀도 {r['density']}")
    if r.get("font") is not None:
        parts.append(f"글자 {r['font']:g}배")
    for k, v in (r.get("apps") or {}).items():
        parts.append(f"{k} {v or '없음'}")
    return f"{PLATS[plat]}: " + " · ".join(parts) + (f" ({r['at']} 기록)" if r.get("at") else "")


# ---------------- 비교 ----------------

def _layout(plat, r):
    """앱이 화면을 짜는 기준 크기. 안드로이드는 dp(픽셀 ÷ 밀도/160)와 글자 배수, 아이폰은 포인트."""
    if not r.get("screen"):
        return None
    w, h = r["screen"]
    if plat == "android":
        k = (r.get("density") or 160) / 160
        return (round(w / k), round(h / k), r.get("font") or 1.0)
    return (w, h)


def compare(plat, rec, now, app=None):
    """(판정, 설명 줄들). 판정: same(그대로) · scale(비율로 바꿔 씀) · check(쓰되 화면 확인) · different · none."""
    if not rec:
        return "none", [f"이 스킬에는 {PLATS[plat]} 기록이 없습니다. 좌표 단계는 화면을 보고 새로 찾고, "
                        "끝나면 표의 좌표를 고친 뒤 `phone skill stamp`로 기록하세요."]
    notes, lr, ln = [], _layout(plat, rec), _layout(plat, now)
    if lr is None or ln is None:
        verdict = "check"
        notes.append("화면 크기를 비교하지 못했습니다(아이폰은 WDA가 켜져 있어야 읽힙니다). 누르기 전에 `phone shot`으로 확인하세요.")
    elif lr != ln:
        verdict = "different"
        a, b = describe(plat, rec), describe(plat, now)
        notes.append(f"화면 배치가 다릅니다 — 기록: {a.split(': ', 1)[1]} / 지금: {b.split(': ', 1)[1]}")
        notes.append("좌표를 그대로 쓰지 마세요. 글자로 누르거나(`phone tap \"글자\"`) 화면을 보고 같은 자리를 새로 찾은 뒤, "
                     "표의 좌표를 고치고 `phone skill stamp`로 다시 기록하세요.")
    elif rec.get("screen") != now.get("screen"):
        verdict = "scale"
        w, h = rec["screen"]
        notes.append(f"해상도만 다르고 배치는 같습니다({w}×{h} → {now['screen'][0]}×{now['screen'][1]}). "
                     f"좌표는 `phone tap X Y --base {w}x{h}`로 비율을 바꿔 누르세요.")
    else:
        verdict = "same"
    if rec.get("model") != now.get("model") and verdict in ("same", "scale"):
        notes.append(f"모델은 다릅니다({rec.get('model')} → {now.get('model')}). 화면 크기가 같아 좌표는 맞을 가능성이 큽니다.")
    if rec.get("os") != now.get("os"):
        notes.append(f"OS가 바뀌었습니다({rec.get('os')} → {now.get('os')}).")
    for k in ([app] if app in ("나무", "엔투") else ["나무", "엔투"]):
        a, b = (rec.get("apps") or {}).get(k), (now.get("apps") or {}).get(k)
        if a and b and a != b:
            notes.append(f"{k} 앱 버전이 다릅니다({a} → {b}). 화면이 바뀌었을 수 있으니 좌표를 누르기 전에 `phone shot`으로 확인하세요.")
            if verdict == "same":
                verdict = "check"
        elif a and not b:
            notes.append(f"지금 폰에 {k} 앱이 없습니다.")
    if verdict == "same" and not notes:
        notes.append("기록한 기기와 화면이 같습니다. 좌표를 그대로 씁니다.")
    return verdict, notes


VERDICT = {"same": "같은 화면", "scale": "비율로 바꿔 씀", "check": "확인 필요", "different": "다른 화면", "none": "기록 없음"}


# ---------------- 스킬 파일 ----------------

def records(text):
    """SKILL.md 글에서 {plat: 기록 dict}."""
    out = {}
    for plat, js in _REC.findall(text):
        try:
            out[plat] = json.loads(js)
        except ValueError:
            continue
    return out


def section(recs, sid):
    lines = [SECTION, ""]
    for plat in ("android", "ios"):
        if recs.get(plat):
            lines.append(f"<!-- phone-device:{plat} {json.dumps(recs[plat], ensure_ascii=False, separators=(',', ':'))} -->")
            lines.append(f"- {describe(plat, recs[plat])}")
    if not any(recs.values()):
        lines.append("- 아직 기록 없음(폰을 연결하고 `phone skill stamp`)")
    lines += ["", f"아래 좌표는 이 기기 기준이다. 쓰기 전에 `phone skill check {sid}`로 지금 기기와 비교한다.", ""]
    return "\n".join(lines)


def put_section(text, recs, sid):
    """'## 기록한 기기' 칸을 새로 쓴다. 없으면 첫 '## ' 앞(없으면 끝)에 넣는다."""
    sec = section(recs, sid)
    i = text.find(SECTION)
    if i >= 0:
        j = text.find("\n## ", i + len(SECTION))
        return text[:i] + sec + (text[j + 1:] if j >= 0 else "")
    body_start = text.index("\n---\n", 4) + 5 if text.startswith("---\n") else 0
    j = text.find("\n## ", body_start)
    if j < 0:
        return text.rstrip("\n") + "\n\n" + sec
    return text[:j + 1] + sec + "\n" + text[j + 1:]


def _home():
    return os.path.expanduser("~")


def _sid(text, path):
    m = re.search(r"^name:\s*(\S+)", text, re.M)
    return m.group(1) if m else os.path.basename(os.path.dirname(os.path.abspath(path)))


def find(key, home=None):
    """스킬 이름(id)·SKILL.md 경로·스킬 폴더 → SKILL.md 경로 목록(두 사본이면 둘)."""
    home = home or _home()
    p = os.path.expanduser(key)
    if os.path.isdir(p):
        p = os.path.join(p, "SKILL.md")
    if os.path.isfile(p):
        return [os.path.abspath(p)]
    out = [os.path.join(home, d, key, "SKILL.md") for d in DIRS.values()]
    out = [x for x in out if os.path.isfile(x)]
    if not out:
        names = [s["id"] for s in listing(home)]
        raise SystemExit(f"스킬 '{key}'를 찾지 못했습니다." + (f" 있는 것: {', '.join(names)}" if names else
                                                         " `phone skill new`로 먼저 만드세요."))
    return out


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def _write(path, text):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def tool_line(root=ROOT):
    return f"> 테스트폰 도구: `{os.path.join(root, 'bin', 'phone')}` (경로에 빈칸이 있으면 따옴표로 감싼다). 폰 조작 규칙은 phone-use 스킬을 따른다."


def stamp(key, recs_now, home=None, root=ROOT):
    """기록을 지금 기기로 바꾼다(recs_now: {plat: dict}, 넘긴 기기만 바꾸고 나머지는 둔다). 바꾼 경로 목록."""
    paths = find(key, home)
    for p in paths:
        text = _read(p)
        recs = records(text)
        recs.update({k: v for k, v in recs_now.items() if v})
        text = put_section(text, recs, _sid(text, p))
        text = _TOOL.sub(tool_line(root), text, count=1)
        _write(p, text)
    return paths


def _ascii_id(title, app, home):
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    prefix = APPS.get(app, "phone")
    if base and len(base) >= 3 and re.fullmatch(r"[a-z0-9-]+", base):
        cand = base if base.startswith(prefix) else f"{prefix}-{base}"
        return cand[:60].strip("-")
    n = 1
    while any(os.path.exists(os.path.join(home, d, f"{prefix}-{n}")) for d in DIRS.values()):
        n += 1
    return f"{prefix}-{n}"


def template(sid, title, app, recs, root=ROOT):
    full = APP_TITLE.get(app, "테스트폰")
    desc = (f"{full} '{title}' 반복 작업 — 테스트폰(phone 명령)으로 {app if app != '공통' else '폰'} 앱에서 한다. "
            f"'{title} 해줘', '{title} 스킬'에 쓴다. 기기 좌표가 들어 있어 쓰기 전에 `phone skill check {sid}`로 기기를 비교한다.")
    return f"""---
name: {sid}
description: {json.dumps(desc, ensure_ascii=False)}
---

<!-- {USER_MARK} {sid} · 앱 {app} · `phone skill new`로 만든 사용자 스킬. 기기를 바꾸면 `phone skill stamp {sid}` -->

# {title}

{tool_line(root)}

{section(recs, sid)}
## 쓰기 전에

1. `phone skill check {sid}` — 기록한 기기와 지금 기기를 비교한다.
   - 같은 화면: 아래 좌표를 그대로 쓴다.
   - 비율로 바꿔 씀: 좌표 단계는 `phone tap X Y --base <기록 해상도>`로 누른다.
   - 확인 필요(앱 버전이 다름): 좌표를 누르기 전에 `phone shot`으로 그 자리가 맞는지 본다.
   - 다른 화면·기록 없음(종료 코드 2): 좌표 단계는 화면을 보고 같은 자리를 새로 찾는다. 끝나면 표의 좌표를 고치고 `phone skill stamp {sid}`.
2. 시작 상태: (어디서 시작하는지 적는다. 예: `phone go 1`로 로그인까지 한 뒤 첫 화면)

## 순서

<!-- 한 번 직접 해 보며 실제 단계로 채운다. 글자로 누를 수 있으면 글자(`phone tap "잔고"`), 메뉴는 `phone menu <이름>`,
     글자가 없는 아이콘만 좌표로 적는다. 좌표 칸에는 기기를 함께 적는다(예: 안드로이드 1080×2340px). -->

| 순서 | 할 일 | 명령 | 누르는 방법 |
|---|---|---|---|
| 1 | (채울 것) | | |

## 멈출 때

- 매매·이체·계좌 정보 변경·해지·비밀번호 변경 화면이 나오면 멈추고 알린다(phone 종료 코드 3).
- 로그인이 한 번 실패하면 다시 시도하지 않는다.
- 화면이 표와 다르면 `phone shot`으로 보여 주고 묻는다.
"""


def new(title, app="공통", recs=None, sid=None, to=("claude", "codex"), home=None, root=ROOT):
    """새 스킬. (id, 만든 경로 목록)."""
    home = home or _home()
    if app not in APPS:
        raise SystemExit(f"앱은 {' / '.join(APPS)} 중에서 고르세요")
    sid = sid or _ascii_id(title, app, home)
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,62}", sid):
        raise SystemExit("스킬 이름(--id)은 영어 소문자·숫자·하이픈만 씁니다(예: namuh-balance)")
    targets = [os.path.join(home, DIRS[t], sid) for t in to
               if t == "claude" or os.path.isdir(os.path.join(home, ".codex"))]
    hit = [t for t in targets if os.path.exists(t)]
    if hit:
        raise SystemExit(f"'{sid}' 스킬이 이미 있습니다({hit[0]}). 기기만 새로 남기려면 `phone skill stamp {sid}`")
    text = template(sid, title, app, recs or {}, root)
    out = []
    for t in targets:
        os.makedirs(t, exist_ok=True)
        _write(os.path.join(t, "SKILL.md"), text)
        out.append(os.path.join(t, "SKILL.md"))
    _link_codex(sid, home)
    return sid, out


def _link_codex(sid, home):
    """Codex 사본이 있으면 ~/.agents/skills에도 링크(Codex를 다른 CODEX_HOME으로 띄워도 보이게, setup과 같은 방식)."""
    from . import setup
    if os.path.isfile(os.path.join(home, DIRS["codex"], sid, "SKILL.md")):
        setup.ensure_agents_link(sid, home)


def listing(home=None):
    """이 맥의 테스트폰 스킬(기기 기록이나 사용자 스킬 표시가 있는 것)."""
    home = home or _home()
    by = {}
    for who, d in DIRS.items():
        base = os.path.join(home, d)
        if not os.path.isdir(base):
            continue
        for name in sorted(os.listdir(base)):
            p = os.path.join(base, name, "SKILL.md")
            try:
                text = _read(p)
            except OSError:
                continue
            if "phone-device:" not in text and USER_MARK not in text:
                continue
            s = by.setdefault(name, {"id": name, "title": name, "app": None, "copies": {}, "devices": {}})
            m = re.search(r"^# (.+)$", text, re.M)
            if m:
                s["title"] = m.group(1).strip()
            a = re.search(rf"{USER_MARK} \S+ · 앱 (\S+)", text)
            if a:
                s["app"] = a.group(1)
            s["copies"][who] = {"path": p, "mtime": os.path.getmtime(p), "text": text}
            s["devices"] = s["devices"] or records(text)
    out = []
    for s in by.values():
        texts = {c["text"] for c in s["copies"].values()}
        s["same_copies"] = len(texts) == 1
        for c in s["copies"].values():
            c.pop("text")
        out.append(s)
    return out


def sync(key, home=None):
    """두 사본 중 최근에 고친 것으로 나머지를 덮는다. (기준 경로, 덮은 경로 목록)."""
    home = home or _home()
    s = next((x for x in listing(home) if x["id"] == key), None)
    if not s:
        raise SystemExit(f"스킬 '{key}'를 찾지 못했습니다")
    copies = sorted(s["copies"].values(), key=lambda c: c["mtime"], reverse=True)
    src = copies[0]["path"]
    done = []
    for who, d in DIRS.items():
        dst = os.path.join(home, d, key, "SKILL.md")
        if dst == src or (who == "codex" and not os.path.isdir(os.path.join(home, ".codex"))):
            continue
        if not os.path.exists(dst) or _read(dst) != _read(src):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)
            done.append(dst)
    _link_codex(key, home)
    return src, done


def scale(x, y, base, now):
    """기록 해상도(base: (w,h)) 좌표 → 지금 해상도(now) 좌표."""
    return x * now[0] / base[0], y * now[1] / base[1]

"""에이전트 번호: "1번으로 진행해"에 필요한 값 묶음. 한 번호에 계정을 여러 개 둘 수 있다.

  저장: ~/Library/Application Support/phone-test/profiles.json (권한 600, 저장소 밖)
  비밀번호: macOS 키체인, 서비스 'phone-test', 계정 'pw-<번호>-<계정>'(로그인) / 'trade-<번호>-<계정>'(거래, 다를 때만)

  {"no": 1, "device": "아이폰", "app": "나무", "server": "테스트", ..., "account": 1, "prompt": "...",
   "accounts": [{"k": 1, "id": "...", "memo": ""}, {"k": 2, "id": "...", "memo": "성향진단용"}]}

앱을 먼저 정하고(계정은 그 앱의 계정), 기기를 고르면 서버는 그 기기에 있는 것만 고른다(servers.labels).
'자동'이면 두 기기 공통 서버만 고르고, 같은 계정을 연결된 폰 어느 쪽에서나 쓴다.
서버 '그대로'면 폰에 맞춰 둔 서버·화면 다운로드를 바꾸지 않는다.
prompt: 사용자가 만든 프롬프트. `phone go`가 끝나면 AI가 이어서 한다(예전 이름 memo는 읽을 때 prompt로 옮긴다).
skill: 사용자가 만든 스킬(이름·/슬래시 명령·스킬 폴더·SKILL.md 경로). `phone go`가 끝나면 AI가 그 스킬을 읽고 이어서 한다.
export: 캡처 저장 장소 옵션("figma,excel,image"=피그마·엑셀·로컬 폴더 중 고른 것). `phone report export`가 아무것도 안 고르면 이걸 쓴다.
계정은 "번호-계정"(1-1, 1-2)으로 부른다. `phone go 1-2` = 1번 프로필의 2번째 계정.
비밀번호는 로컬 페이지(`phone page`)에서 넣거나, 사람이 대화창에 준 것을 AI가 `phone pw`(표준 입력)로 넣는다.
어느 쪽이든 키체인에만 저장하고 화면·로그·파일에 다시 내놓지 않는다.
저장할 때마다 이전 파일을 backups/ 에 남기고(최근 20개), 내보내기·가져오기는 비밀번호 없는 JSON으로 한다.
"""
import json, os, re, shutil, subprocess, time

from .servers import KEEP

DIR = os.path.expanduser("~/Library/Application Support/phone-test")
META = os.path.join(DIR, "profiles.json")
KEEP_BACKUPS = 20
EXPORT_FORMAT = "phone-test-profiles"
SECRET_KEYS = ("pw", "password", "trade", "비밀번호", "거래비밀번호")
SERVICE = "phone-test"

APPS = ["나무", "엔투"]
DEVICES = ["안드로이드", "아이폰", "자동"]
BUILDS = {"test": "TEST", "release": "Release", "project": "Project(대체거래소)", "projrel": "Project Release"}
# 로그인 방식(나무·엔투 로그인 화면이 주는 방법). 값: 화면에 보이는 설명.
# 자동 로그인은 '아이디'만 된다(비밀번호를 키패드로 넣음). 나머지는 저장(기록)만 하고 로그인은 사람이 직접 한다
# (간편·생체·인증서는 기기·인증서 비밀번호가 필요해 자동화하지 않는다).
AUTHS = {
    "아이디": "아이디·비밀번호",
    "간편": "간편비밀번호(6자리 PIN)",
    "생체": "지문·Face(생체 인식)",
    "공동인증서": "공동·금융인증서",
}
AUTH_ALIAS = {"id": "아이디", "아이디로그인": "아이디", "비밀번호": "아이디",
              "간편비밀번호": "간편", "간편로그인": "간편", "pin": "간편", "핀": "간편", "6자리": "간편",
              "지문": "생체", "페이스": "생체", "페이스id": "생체", "face": "생체", "faceid": "생체", "생체인식": "생체", "얼굴": "생체",
              "인증서": "공동인증서", "공동인증": "공동인증서", "금융인증서": "공동인증서", "금융인증": "공동인증서", "공인인증서": "공동인증서"}


def resolve_auth(v):
    v = str(v or "").strip()
    if v in AUTHS:
        return v
    return AUTH_ALIAS.get(v.replace(" ", "").lower(), "아이디")
FIELDS = {  # 이름: 기본값
    "name": "", "device": "자동", "app": "나무", "build": "test", "server": "테스트", "server_ios": "", "download": True,
    "login": True, "auth": "아이디", "fresh": True, "start": "", "prompt": "", "skill": "", "export": "",
    "capture": "",      # 캡처 기준: ''(기본=켬·모두) · 'off'(기준 없음, 말한 대로) · 'scroll,tabs,…'(고른 것) · 'none'(진입 화면 한 장)
}
TRUE = ("1", "true", "on", "yes", "예", "켬", "켜", "켜기", "켜줘", "받음", "받기", "함", "사용")
PLATFORM = {"안드로이드": "android", "아이폰": "ios"}


def _kc_set(acct, pw):
    subprocess.run(["security", "add-generic-password", "-U", "-s", SERVICE, "-a", acct,
                    "-l", f"{SERVICE} {acct}", "-w", pw], check=True, capture_output=True)


def _kc_get(acct):
    p = subprocess.run(["security", "find-generic-password", "-s", SERVICE, "-a", acct, "-w"],
                       capture_output=True, text=True)
    return p.stdout.rstrip("\n") if p.returncode == 0 else None


def _kc_del(acct):
    subprocess.run(["security", "delete-generic-password", "-s", SERVICE, "-a", acct], capture_output=True)


def _kc_move(old, new):
    v = _kc_get(old)
    if v:
        _kc_set(new, v)
        _kc_del(old)


def _read():
    try:
        with open(META, encoding="utf-8") as f:
            rows = json.load(f)
    except FileNotFoundError:
        return []
    changed = False
    for r in rows:
        if "memo" in r:                 # 번호 메모 → 프롬프트(2026-11-16)
            old = r.pop("memo")
            if not r.get("prompt"):
                r["prompt"] = old
            changed = True
        for k, v in FIELDS.items():     # 나중에 생긴 항목은 기본값으로
            r.setdefault(k, v)
        if "accounts" not in r:         # 계정이 하나뿐이던 예전 형식 → 계정 목록
            r["accounts"] = [{"k": 1, "id": r.pop("id", ""), "memo": ""}] if r.get("id") else []
            r["account"] = 1
            _kc_move(f"pw-{r['no']}", f"pw-{r['no']}-1")
            _kc_move(f"trade-{r['no']}", f"trade-{r['no']}-1")
            changed = True
    if changed:
        _write(rows)
    return rows


def backups_dir():
    return os.path.join(DIR, "backups")      # DIR을 따라간다(테스트가 DIR만 바꿔도 실제 폴더를 건드리지 않게)


def _backup():
    """바꾸기 전 profiles.json을 backups/profiles-<시각>.json 으로 남긴다(최근 KEEP_BACKUPS개, 600)."""
    if not os.path.exists(META):
        return None
    BACKUPS = backups_dir()
    os.makedirs(BACKUPS, mode=0o700, exist_ok=True)
    from datetime import datetime
    dst = os.path.join(BACKUPS, datetime.now().strftime("profiles-%Y%m%d-%H%M%S-%f.json"))  # 이름 순서 = 시간 순서
    shutil.copy2(META, dst)
    os.chmod(dst, 0o600)
    old = sorted(f for f in os.listdir(BACKUPS) if f.startswith("profiles-") and f.endswith(".json"))
    for f in old[:-KEEP_BACKUPS]:
        os.remove(os.path.join(BACKUPS, f))
    return dst


def _write(rows):
    os.makedirs(DIR, mode=0o700, exist_ok=True)
    os.chmod(DIR, 0o700)
    body = json.dumps(sorted(rows, key=lambda r: r["no"]), ensure_ascii=False, indent=1)
    try:
        with open(META, encoding="utf-8") as f:
            if f.read() == body:
                return
    except FileNotFoundError:
        pass
    _backup()
    tmp = META + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(body)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(tmp, 0o600)
    os.replace(tmp, META)


def _bool(v):
    return v if isinstance(v, bool) else str(v).strip().lower().replace(" ", "") in TRUE


def capture_value(v):
    """사번 '캡처 기준' 값을 저장 모양으로: '' = 켬·모두(기본) · 'off' · 'none' · 'scroll,tabs,…'."""
    from . import explore
    t = str(v or "").strip().lower().replace(" ", "")
    if t in ("off", "끔", "꺼", "기준없음", "내맘대로", "false", "0"):
        return "off"
    ks = explore.scopes(t)
    return "" if ks == explore.ALL_SCOPES else (",".join(ks) or "none")


def capture_scope(v):
    """저장값 → 고른 범위 목록, 'off'면 None(기준 없음)."""
    from . import explore
    return None if v == "off" else explore.scopes(v)


def _clean(r):
    from . import servers
    out = {"no": int(r["no"])}
    for k, default in FIELDS.items():
        v = r.get(k, default)
        out[k] = _bool(v) if isinstance(default, bool) else str(v if v is not None else "").strip()
    if out["app"] not in APPS:
        raise ValueError("앱은 나무 또는 엔투")
    if out["build"] not in BUILDS:
        out["build"] = "test"
    out["auth"] = resolve_auth(out["auth"])
    from . import report
    out["export"] = ",".join(report.kinds(out["export"]))
    out["capture"] = capture_value(out["capture"])
    # 테스트할 폰은 고르지 않는다: `phone go`가 연결된 폰을 보고 정한다(둘 다면 기본 폰·-a/-i).
    # 사번은 안드로이드 서버(server)와 아이폰 서버(server_ios, 비면 server와 같음)를 둘 다 가진다.
    # 예전에 '안드로이드'·'아이폰'으로 고정한 사번은 그 서버를 그 폰 칸으로 옮기고, 다른 폰 칸은 같은 서버(없으면 테스트)로 채운다.
    old_dev = out["device"]
    out["device"] = "자동"
    srv = servers.resolve(out["server"])
    ios_srv = servers.resolve(out["server_ios"]) if out["server_ios"] else srv
    if old_dev == "아이폰" and not out["server_ios"]:
        ios_srv = srv
        srv = srv if servers.SERVERS[srv]["android"] else "테스트"
    elif old_dev == "안드로이드" and not servers.SERVERS[ios_srv]["ios"]:
        ios_srv = "테스트"
    out["server"] = srv
    servers.for_platform(srv, "android")      # 그 폰에 없는 서버면 알려 준다(SystemExit)
    if not servers.SERVERS[ios_srv]["ios"]:
        raise SystemExit(f"'{ios_srv}' 서버는 아이폰에 없습니다. 아이폰 서버를 따로 고르세요"
                         f"(페이지의 '아이폰' 칸, 또는 `phone profile {out['no']} 아이폰서버=테스트`)")
    out["server_ios"] = "" if ios_srv == srv else ios_srv
    accs, seen = [], set()
    for a in r.get("accounts") or []:
        k = int(a.get("k") or 0) or (max(seen) + 1 if seen else 1)
        if k in seen:
            raise ValueError(f"계정 {k}번이 두 번 있습니다")
        seen.add(k)
        accs.append({"k": k, "id": str(a.get("id", "")).strip(), "memo": str(a.get("memo", "")).strip()})
    out["accounts"] = sorted(accs, key=lambda a: a["k"])
    want = int(r.get("account") or 0)
    out["account"] = want if want in seen else (out["accounts"][0]["k"] if accs else 1)
    return out


def label(no, k):
    """계정 이름: 1번 프로필의 2번째 계정 → '1-2'."""
    return f"{no}-{k}"


def parse_ref(s):
    """'1' · '1번' → (1, None), '1-2' · '1–2' · '1번-2' → (1, 2). 틀리면 ValueError."""
    m = re.fullmatch(r"\s*(\d+)\s*번?\s*(?:[-–—_.]\s*(\d+)\s*번?)?\s*", str(s))
    if not m:
        raise ValueError(f"번호는 숫자로 씁니다(1, 또는 1-2 = 1번 프로필의 2번째 계정): '{s}'")
    return int(m.group(1)), (int(m.group(2)) if m.group(2) else None)


SKILL_DIRS = (".claude/skills", ".codex/skills", ".agents/skills")
OWN_SKILLS = {"phone-use", "phone-onboard", "phone-skill", "agent-desktop"}


# 이름 하나짜리 명령 파일: Claude 슬래시 명령(/이름), Codex 프롬프트(/prompts:이름)
COMMAND_DIRS = (".claude/commands", ".codex/prompts")


def skill_name(ref):
    """'/이름'(Claude) · '$이름'(Codex) · '/prompts:이름'(Codex 프롬프트) → '이름'."""
    name = (ref or "").strip()
    if name.startswith("/prompts:"):
        name = name[len("/prompts:"):]
    return name.lstrip("/$").strip()


def find_skill(ref, home=None):
    """번호에 걸어 둔 스킬 → 이 맥의 SKILL.md(또는 명령 .md) 경로. 못 찾으면 ''(플러그인 스킬일 수 있다).
    Claude(~/.claude)와 Codex(~/.codex) 폴더를 모두 본다. 이름은 /이름 · $이름 · 이름 어느 꼴이든 된다."""
    ref = (ref or "").strip()
    if not ref:
        return ""
    home = home or os.path.expanduser("~")
    short = ref.startswith(("/", "$")) and "/" not in ref[1:]     # '/이름'·'$이름'은 이름, '/a/b'는 경로
    p = os.path.expanduser(ref)
    if not short and (os.path.isabs(p) or ref.startswith(("~", "./")) or "/" in ref):
        if os.path.isdir(p):
            p = os.path.join(p, "SKILL.md")
        return os.path.abspath(p) if os.path.isfile(p) else ""
    name = skill_name(ref)
    if not name or "/" in name:
        return ""
    for d in SKILL_DIRS:
        f = os.path.join(home, d, name, "SKILL.md")
        if os.path.isfile(f):
            return f
    for d in COMMAND_DIRS:
        f = os.path.join(home, d, name + ".md")
        if os.path.isfile(f):
            return f
    return ""


def own_skill(ref):
    """테스트폰 자체 스킬(phone-use 등)인가. `go`가 이미 그 스킬로 도니 번호에 걸 필요가 없다."""
    name = os.path.basename(os.path.dirname(ref)) if ref.endswith("SKILL.md") else os.path.basename(skill_name(ref).rstrip("/"))
    return name in OWN_SKILLS


def skill_choices(home=None):
    """페이지 스킬 칸의 추천 목록: 이 맥의 사용자 스킬과 명령 이름(Claude·Codex, 테스트폰 자체 스킬은 뺀다)."""
    home = home or os.path.expanduser("~")
    names = set()
    for d in SKILL_DIRS:
        base = os.path.join(home, d)
        try:
            names |= {n for n in os.listdir(base) if os.path.isfile(os.path.join(base, n, "SKILL.md"))}
        except OSError:
            pass
    for d in COMMAND_DIRS:
        try:
            names |= {n[:-3] for n in os.listdir(os.path.join(home, d)) if n.endswith(".md")}
        except OSError:
            pass
    return sorted(names - OWN_SKILLS)


def _with_flags(r):
    accs = [{**a, "has_pw": _kc_get(f"pw-{r['no']}-{a['k']}") is not None,
             "has_trade": _kc_get(f"trade-{r['no']}-{a['k']}") is not None} for a in r.get("accounts", [])]
    return {**r, "accounts": accs, "skill_path": find_skill(r.get("skill"))}


def rows():
    """비밀번호를 뺀 목록. 계정마다 has_pw / has_trade 로 저장 여부만 알린다."""
    return [_with_flags(r) for r in _read()]


def get(no, account=None):
    """실행에 쓸 프로필 + 고른 계정(id, pw, trade, k). 비밀번호가 들어 있으니 출력하지 말 것."""
    r = next((r for r in _read() if r["no"] == int(no)), None)
    if not r:
        raise SystemExit(f"{no}번 프로필이 없습니다. `phone page 프로필`로 페이지를 열어 넣어 주세요")
    accs = r.get("accounts") or []
    k = int(account or r.get("account") or (accs[0]["k"] if accs else 1))
    acc = next((a for a in accs if a["k"] == k), None)
    if account and not acc:
        raise SystemExit(f"{label(no, account)} 계정이 없습니다({no}번 프로필에 계정 {account}번이 없습니다). 있는 계정: " +
                         (", ".join(f"{label(no, a['k'])} {a['id']}" for a in accs) or "없음"))
    acc = acc or {"k": k, "id": "", "memo": ""}
    pw = _kc_get(f"pw-{r['no']}-{acc['k']}") if acc["id"] else None
    if r["login"] and acc["id"] and not pw:
        raise SystemExit(f"{label(no, acc['k'])} 계정({acc['id']})의 비밀번호가 없습니다. `phone page 프로필`에서 넣어 주세요")
    return {**r, "k": acc["k"], "id": acc["id"], "acct_memo": acc["memo"], "pw": pw,
            "trade": _kc_get(f"trade-{r['no']}-{acc['k']}") or pw}


def upsert(data, secrets=None):
    """data: 프로필(accounts 포함). secrets: {계정번호: {"pw": ..., "trade": ...}} — 빈 값은 그대로 둔다."""
    r = _clean(data)
    old = next((x for x in _read() if x["no"] == r["no"]), None)
    rows_ = [x for x in _read() if x["no"] != r["no"]]
    rows_.append(r)
    _write(rows_)
    keep = {a["k"] for a in r["accounts"]}
    for a in (old or {}).get("accounts", []):
        if a["k"] not in keep:
            _kc_del(f"pw-{r['no']}-{a['k']}"); _kc_del(f"trade-{r['no']}-{a['k']}")
    for k, sec in (secrets or {}).items():
        if int(k) not in keep:
            continue
        if sec.get("pw"):
            _kc_set(f"pw-{r['no']}-{int(k)}", sec["pw"])
        if sec.get("trade"):
            _kc_set(f"trade-{r['no']}-{int(k)}", sec["trade"])
    return r


def set_password(no, k=None, pw="", trade=False):
    """대화창으로 받은 비밀번호를 키체인에 넣는다. 그 번호·계정에 아이디가 있어야 한다. 비밀번호는 돌려주지 않는다."""
    r = next((x for x in _read() if x["no"] == int(no)), None)
    if not r:
        raise SystemExit(f"{no}번 프로필이 없습니다. 먼저 `phone profile {no} 앱=나무 아이디=…`")
    accs = r.get("accounts") or []
    k = int(k or r.get("account") or (accs[0]["k"] if accs else 1))
    acc = next((a for a in accs if a["k"] == k), None)
    if not acc or not acc["id"]:
        raise SystemExit(f"{label(no, k)} 계정 아이디가 없습니다. 먼저 `phone profile {no} 계정={k} 아이디=…`")
    pw = (pw or "").strip("\r\n")
    if not pw:
        raise SystemExit("비밀번호가 비어 있습니다(표준 입력으로 주세요)")
    _kc_set(f"{'trade' if trade else 'pw'}-{r['no']}-{k}", pw)
    return {"no": r["no"], "k": k, "id": acc["id"], "trade": trade}


def export_data():
    """비밀번호 없는 내보내기 JSON(dict). 다른 맥에서 import_data로 가져온다."""
    rows_ = [{**r, "accounts": [{"k": a["k"], "id": a["id"], "memo": a["memo"]} for a in r.get("accounts", [])]}
             for r in _read()]
    return {"format": EXPORT_FORMAT, "version": 1, "exported": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "note": "비밀번호는 들어 있지 않습니다. 가져온 뒤 페이지나 대화로 다시 넣으세요.", "profiles": rows_}


def import_data(data):
    """내보내기 JSON(dict 또는 프로필 목록)을 합친다: 같은 번호는 바꾸고 다른 번호는 그대로 둔다.
    하나라도 틀리면 아무것도 쓰지 않는다. 같은 계정 번호의 아이디가 바뀌면 그 계정 비밀번호는 지운다
    (예전 비밀번호로 다른 아이디 로그인을 시도해 계정이 잠기지 않게). 파일 안의 비밀번호 칸은 무시한다."""
    if isinstance(data, dict):
        if data.get("format") not in (None, EXPORT_FORMAT):
            raise ValueError(f"테스트폰 프로필 파일이 아닙니다(format={data.get('format')})")
        items = data.get("profiles")
    else:
        items = data
    if not isinstance(items, list) or not items:
        raise ValueError("가져올 번호가 없습니다")
    cleaned, seen, dropped_secret = [], set(), False
    for i, raw in enumerate(items, 1):
        if not isinstance(raw, dict) or "no" not in raw:
            raise ValueError(f"{i}번째 항목에 번호(no)가 없습니다")
        raw = dict(raw)
        for key in SECRET_KEYS:
            dropped_secret |= raw.pop(key, None) is not None
        accs = []
        for a in raw.get("accounts") or []:
            a = dict(a)
            for key in SECRET_KEYS + ("has_pw", "has_trade"):
                v = a.pop(key, None)
                dropped_secret |= key in SECRET_KEYS and v not in (None, "")
            accs.append(a)
        raw["accounts"] = accs
        try:
            r = _clean(raw)
        except (ValueError, SystemExit) as e:
            raise ValueError(f"{raw.get('no')}번: {e}")
        if r["no"] in seen:
            raise ValueError(f"{r['no']}번이 파일에 두 번 있습니다")
        seen.add(r["no"])
        cleaned.append(r)
    old = {x["no"]: x for x in _read()}
    _write([x for x in old.values() if x["no"] not in seen] + cleaned)
    out = []
    for r in cleaned:
        before = {a["k"]: a["id"] for a in old.get(r["no"], {}).get("accounts", [])}
        for a in old.get(r["no"], {}).get("accounts", []):          # 없어진 계정
            if a["k"] not in {b["k"] for b in r["accounts"]}:
                _kc_del(f"pw-{r['no']}-{a['k']}"); _kc_del(f"trade-{r['no']}-{a['k']}")
        for a in r["accounts"]:                                      # 아이디가 바뀐 계정
            if a["k"] in before and before[a["k"]] != a["id"]:
                _kc_del(f"pw-{r['no']}-{a['k']}"); _kc_del(f"trade-{r['no']}-{a['k']}")
        need = [a for a in r["accounts"] if _kc_get(f"pw-{r['no']}-{a['k']}") is None]
        out.append({"no": r["no"], "new": r["no"] not in old, "accounts": len(r["accounts"]),
                    "need_pw": [f"{a['k']}번 {a['id']}" for a in need]})
    return {"rows": out, "dropped_secret": dropped_secret}


def delete(no):
    r = next((x for x in _read() if x["no"] == int(no)), None)
    _write([x for x in _read() if x["no"] != int(no)])
    for a in (r or {}).get("accounts", []):
        _kc_del(f"pw-{int(no)}-{a['k']}"); _kc_del(f"trade-{int(no)}-{a['k']}")


def server_for(r, plat):
    """그 폰(android|ios)에서 쓸 서버. 아이폰 서버를 따로 두지 않았으면 안드로이드와 같다.
    예전에 '아이폰'으로 고정해 저장한 사번(다시 저장 전)은 server가 아이폰 서버다."""
    if plat == "ios" and r.get("server_ios"):
        return r["server_ios"]
    if r.get("device") == "아이폰" and plat == "android" and not SERVERS_ANDROID(r["server"]):
        return "테스트"
    return r["server"]


def SERVERS_ANDROID(name):
    from . import servers
    try:
        return bool(servers.SERVERS[servers.resolve(name)]["android"])
    except SystemExit:
        return False


def _srv_text(srv, download):
    return "서버·화면 다운로드는 폰 설정 그대로" if srv == KEEP else f"{srv} 서버·화면 다운로드 {'받음' if download else '안 받음'}"


def describe(r):
    parts = [f"{r['no']}번"]
    if r.get("name"):
        parts.append(f"'{r['name']}'")
    if r.get("server_ios") and r["server_ios"] != r["server"]:
        parts.append(f"[{r['app']}·안드로이드 {_srv_text(r['server'], r['download'])} · 아이폰 {_srv_text(r['server_ios'], r['download'])}]")
    else:
        parts.append(f"[{r['app']}·{_srv_text(r['server'], r['download'])}(두 폰 같음)]")
    accs = r.get("accounts") or []
    if not r["login"]:
        parts.append("로그인 안 함")
    elif not accs:
        parts.append("계정 없음")
    else:
        cur = next((a for a in accs if a["k"] == r.get("account")), accs[0])
        miss = "" if cur.get("has_pw", True) else "(비밀번호 없음)"
        parts.append(f"계정 {len(accs)}개 · 기본 {label(r['no'], cur['k'])} {cur['id']}{miss}")
    if r.get("auth", "아이디") != "아이디":     # 아이디 외 방식은 저장(기록)만 · 로그인은 사람이 직접
        parts.append(f"· 로그인 방식 {r['auth']}(저장만)")
    if r.get("start"):
        parts.append(f"→ {r['start']}")
    if r.get("skill"):
        parts.append(f"· 스킬 {r['skill']}")
    if r.get("export"):
        from . import report
        parts.append("· 캡처 저장 " + report.describe_kinds(report.kinds(r["export"])))
    if r.get("capture"):
        from . import explore
        parts.append("· 캡처 기준 " + ("끔(말한 대로)" if r["capture"] == "off" else explore.describe_scopes(capture_scope(r["capture"]))))
    if r.get("prompt"):
        parts.append("· 프롬프트 있음")
    return " ".join(parts)

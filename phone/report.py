"""테스트 결과 묶음: 단계마다 폰 화면을 찍어 모으고, 끝나면 엑셀·피그마·한 장 이미지로 내보낸다.

  phone report start "제목" [1-1]      새 결과 묶음(환경: 기기·OS·앱 버전, 번호-계정·서버). 번호를 안 주면 마지막 `go`
  phone report add "단계" [--result "결과"]   지금 화면을 찍어 단계로 넣는다(--file 로 찍어 둔 그림도)
  phone report export [--figma] [--excel] [--local] [--out 폴더]
                                       내보낸다. 아무것도 안 고르면 번호에 정해 둔 '캡처 저장 장소', 그것도 없으면 로컬 폴더
  phone report status | list           지금 묶음 / 최근 묶음

캡처 저장 장소(에이전트 번호의 옵션, 여러 개 고를 수 있다. 안 고르면 로컬 폴더):
  image  로컬 폴더: 단계별 캡처(캡처/) + 한 장 이미지(JPG). 한 장 이미지는 제목·환경·날짜 아래에
         단계별 캡처를 이어 붙이고 캡처마다 단계·결과를 단다.
         한 장에 8단계(4열×2줄)까지, 넘으면 다음 장. 사람이 검수하기 좋게 장수를 줄인다(2026-11-17 김나래 제안).
  excel  엑셀(.xlsx): 위에 제목·환경, 아래 표(번호·단계·결과·캡처 그림).
  figma  피그마(드래프트 파일): 도구는 Figma에 직접 쓰지 못한다. 한 장 이미지와 figma.json(제목·환경·단계·그림 경로)을
         만들어 두고, AI가 Figma 연결(MCP)로 새 디자인 파일에 붙인다(phone-use 스킬의 '테스트 결과 캡처').
결과는 ~/Downloads/테스트폰-결과/<날짜-시각>-<제목>/ 에 남는다. 아이디·비밀번호는 넣지 않는다(번호-계정만).
"""
import json, os, re, shutil, sys, time

WORK = os.path.expanduser("~/Library/Caches/phone-test/reports")
OUT = os.path.expanduser("~/Downloads/테스트폰-결과")
CUR = os.path.join(WORK, "current")
KINDS = {"image": "로컬 폴더", "excel": "엑셀", "figma": "피그마"}       # 캡처 저장 장소
ALIAS = {"image": "image", "이미지": "image", "사진": "image", "jpg": "image", "한장": "image", "한장이미지": "image",
         "로컬": "image", "폴더": "image", "로컬폴더": "image", "local": "image", "folder": "image",
         "excel": "excel", "엑셀": "excel", "xlsx": "excel", "액셀": "excel",
         "figma": "figma", "피그마": "figma", "피그마드래프트": "figma", "드래프트": "figma"}
PER_SHEET = 8          # 한 장에 넣는 단계 수(4열 × 2줄)
COLS = 4
FONT = "/System/Library/Fonts/AppleSDGothicNeo.ttc"


def kinds(v):
    """'엑셀, 피그마' · ['excel'] → ['excel', 'figma'](정해진 순서). 모르는 말이면 ValueError."""
    if isinstance(v, (list, tuple)):
        words = [str(x) for x in v]
    else:
        words = re.split(r"[,\s·/]+", str(v or ""))
    out = set()
    for w in words:
        w = w.strip().lower().replace(" ", "")
        if not w or w in ("없음", "안함", "none", "off"):
            continue
        if w not in ALIAS:
            raise ValueError(f"캡처 저장 장소는 피그마·엑셀·로컬 폴더 중에서 고릅니다: '{w}'")
        out.add(ALIAS[w])
    return [k for k in KINDS if k in out]


def describe_kinds(ks):
    return " · ".join(KINDS[k] for k in ks) if ks else "없음"


# ---------------- 묶음 ----------------

def _slug(title):
    s = re.sub(r"[\\/:*?\"<>|\s]+", "-", title.strip())[:40].strip("-")
    return s or "테스트"


def _meta_path(d):
    return os.path.join(d, "report.json")


def _load(d):
    with open(_meta_path(d), encoding="utf-8") as f:
        return json.load(f)


def _save(d, m):
    tmp = _meta_path(d) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _meta_path(d))


def current():
    """(폴더, 메타) 또는 (None, None)."""
    try:
        with open(CUR, encoding="utf-8") as f:
            d = f.read().strip()
        return (d, _load(d)) if d and os.path.isfile(_meta_path(d)) else (None, None)
    except OSError:
        return None, None


def start(title, env, export=None):
    """새 묶음을 만들고 지금 묶음으로 둔다. env: {"기기":…, "앱":…, …}(보이는 순서대로)."""
    title = (title or "").strip()
    if not title:
        raise ValueError("결과 묶음 제목을 주세요. 예: phone report start \"나무 AI챗봇 담보대출비율\"")
    os.makedirs(WORK, exist_ok=True)
    d = os.path.join(WORK, time.strftime("%Y%m%d-%H%M%S-") + _slug(title))
    os.makedirs(d)
    m = {"title": title, "started": time.strftime("%Y-%m-%d %H:%M"), "env": env, "export": kinds(export or []), "steps": []}
    _save(d, m)
    with open(CUR, "w", encoding="utf-8") as f:
        f.write(d)
    return d, m


def add(img, step, result="", ok=True):
    """지금 묶음에 단계를 더한다. img: PIL 그림 또는 그림 파일 경로. ok: 통과(True)·실패(False). 몇 번째 단계인지 돌려준다."""
    from PIL import Image
    d, m = current()
    if not d:
        raise ValueError("진행 중인 결과 묶음이 없습니다. 먼저 phone report start \"제목\"")
    step = (step or "").strip()
    if not step:
        raise ValueError("단계 설명을 주세요. 예: phone report add \"AI챗봇 열기\"")
    n = len(m["steps"]) + 1
    name = f"{n:02d}.png"
    if isinstance(img, str):
        Image.open(img).convert("RGB").save(os.path.join(d, name))
    else:
        img.convert("RGB").save(os.path.join(d, name))
    m["steps"].append({"n": n, "step": step, "result": (result or "").strip(), "ok": bool(ok), "img": name,
                       "at": time.strftime("%H:%M:%S")})
    _save(d, m)
    return n


def set_result(n, result=None, ok=None):
    d, m = current()
    if not d:
        raise ValueError("진행 중인 결과 묶음이 없습니다")
    s = next((s for s in m["steps"] if s["n"] == n), None)
    if not s:
        raise ValueError(f"{n}단계가 없습니다")
    if result is not None and result.strip():
        s["result"] = result.strip()
    if ok is not None:
        s["ok"] = bool(ok)
    _save(d, m)


def listing(limit=10):
    if not os.path.isdir(WORK):
        return []
    out = []
    for name in sorted(os.listdir(WORK), reverse=True):
        d = os.path.join(WORK, name)
        if os.path.isfile(_meta_path(d)):
            m = _load(d)
            out.append({"dir": d, "title": m["title"], "started": m["started"], "steps": len(m["steps"]),
                        "exported": m.get("exported")})
        if len(out) >= limit:
            break
    return out


# ---------------- 한 장 이미지 ----------------
# 현업 예시 장표(김나래, 2026-11-17)를 따른다: 제목 / 날짜·시간 · 기기 · 앱 · 서버 · 계정 / 결과: 통과 (3/3)
# 그 아래 단계마다 '1. 단계 → 결과 ✓'를 캡처 위에 달고 캡처를 가로로 이어 붙인다.

def _font(size, bold=False):
    from PIL import ImageFont
    try:
        return ImageFont.truetype(FONT, size, index=6 if bold else 0)   # 6: Bold, 0: Regular
    except (OSError, IndexError):
        try:
            return ImageFont.truetype(FONT, size)
        except OSError:
            return ImageFont.load_default()


def _wrap(draw, text, font, width, max_lines):
    """글자 단위로 줄을 나눈다(한국어는 띄어쓰기가 적어 낱말 단위로 자르면 넘친다)."""
    lines, cur = [], ""
    for para in str(text).splitlines() or [""]:
        for ch in para:
            if draw.textlength(cur + ch, font=font) > width and cur:
                lines.append(cur)
                cur = ch
            else:
                cur += ch
        lines.append(cur)
        cur = ""
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        while lines[-1] and draw.textlength(lines[-1] + "…", font=font) > width:
            lines[-1] = lines[-1][:-1]
        lines[-1] += "…"
    return lines


def _env_value(k, v):
    v = str(v).strip()
    if k == "서버" and not v.endswith("서버"):
        return f"{v} 서버"
    if k == "계정" and "계정" not in v:
        return f"{v} 계정"
    return v


def _hm(t):
    return (t or "")[:5]


def env_line(m):
    """'2026-11-17 17:21~17:22 · iPhone 17 (iOS 26.3) · 나무 12.74 · 테스트 서버 · 1-1 계정'"""
    date, _, hm = (m.get("started") or "").partition(" ")
    ats = [_hm(s.get("at")) for s in m.get("steps") or [] if s.get("at")]
    a, b = (ats[0], ats[-1]) if ats else (hm, hm)
    when = f"{date} {a}" + (f"~{b}" if b and b != a else "")
    vals = [_env_value(k, v) for k, v in (m.get("env") or {}).items() if str(v or "").strip()]
    return " · ".join([when.strip()] + vals)


def verdict(m):
    """'통과 (3/3)' 또는 '실패 (2/3 통과)'."""
    steps = m.get("steps") or []
    ok = sum(1 for s in steps if s.get("ok", True))
    return f"통과 ({ok}/{len(steps)})" if ok == len(steps) else f"실패 ({ok}/{len(steps)} 통과)"


def _mark(s):
    return " ✓" if s.get("ok", True) else " × 실패"


def caption(s):
    """'1. 홈 퀵메뉴 열기 → AI챗봇 메뉴 보임 ✓' (실패는 끝에 × 실패)."""
    return f"{s['n']}. {s['step']}" + (f" → {s['result']}" if s.get("result") else "") + _mark(s)


def _caption_lines(draw, s, font, width, max_lines):
    """판정 표시(✓)가 혼자 다음 줄로 떨어지지 않게: 본문을 표시만큼 좁게 나눈 뒤 마지막 줄에 붙인다."""
    mark = _mark(s)
    body = caption(s)[:-len(mark)]
    lines = _wrap(draw, body, font, width - draw.textlength(mark, font=font), max_lines)
    lines[-1] += mark
    return lines


def sheets(d, m):
    """한 장 이미지들(PIL). 한 장에 PER_SHEET 단계."""
    from PIL import Image, ImageDraw
    steps = m["steps"]
    if not steps:
        raise ValueError("넣은 단계가 없습니다. phone report add \"단계\"로 화면을 넣어 주세요")
    pages = [steps[i:i + PER_SHEET] for i in range(0, len(steps), PER_SHEET)]
    cw, pad, gap = 380, 48, 36                    # 캡처 칸 폭, 바깥 여백, 칸 사이
    ink, sub, line, bad, bg = (17, 17, 17), (90, 90, 90), (210, 210, 210), (200, 30, 30), (255, 255, 255)
    f_title, f_env, f_step = _font(44, True), _font(24), _font(25, True)
    lh = 34                                        # 단계 글 한 줄 높이
    head = env_line(m)
    res = "결과: " + verdict(m)
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    out = []
    for pi, page in enumerate(pages):
        thumbs = []
        for s in page:
            im = Image.open(os.path.join(d, s["img"])).convert("RGB")
            h = round(im.height * cw / im.width)
            thumbs.append(im.resize((cw, h), Image.LANCZOS))
        caps = [_caption_lines(probe, s, f_step, cw, 4) for s in page]
        cols = min(COLS, len(page))
        W = pad * 2 + cols * cw + (cols - 1) * gap
        heads = _wrap(probe, head, f_env, W - pad * 2, 2)
        idx = [list(range(i, min(i + cols, len(page)))) for i in range(0, len(page), cols)]
        row_cap = [max(len(caps[k]) for k in r) * lh + 18 for r in idx]
        row_img = [max(thumbs[k].height for k in r) for r in idx]
        head_h = pad + 58 + len(heads) * 34 + 34 + 40
        H = head_h + sum(row_cap) + sum(row_img) + gap * (len(idx) - 1) + pad
        sheet = Image.new("RGB", (W, H), bg)
        dr = ImageDraw.Draw(sheet)
        y = pad
        title = m["title"] + (f"  ({pi + 1}/{len(pages)})" if len(pages) > 1 else "")
        dr.text((pad, y), title, font=f_title, fill=ink)
        y += 58
        for ln in heads:
            dr.text((pad, y), ln, font=f_env, fill=sub)
            y += 34
        dr.text((pad, y), res, font=f_env, fill=ink if res.startswith("결과: 통과") else bad)
        y += 34 + 40
        for r, ch, ih in zip(idx, row_cap, row_img):
            for c, k in enumerate(r):
                x = pad + c * (cw + gap)
                color = ink if page[k].get("ok", True) else bad
                for j, ln in enumerate(caps[k]):
                    dr.text((x, y + j * lh), ln, font=f_step, fill=color)
                t = thumbs[k]
                sheet.paste(t, (x, y + ch))
                dr.rectangle((x, y + ch, x + cw - 1, y + ch + t.height - 1), outline=line, width=1)
            y += ch + ih + gap
        out.append(sheet)
    return out


def _out_dir(d, m, out=None):
    base = out or OUT
    o = os.path.join(base, os.path.basename(d))
    os.makedirs(o, exist_ok=True)
    return o


def _copy_caps(d, m, o):
    caps = os.path.join(o, "캡처")
    os.makedirs(caps, exist_ok=True)
    out = []
    for s in m["steps"]:
        name = f"{s['n']:02d}-{_slug(s['step'])}.png"
        shutil.copyfile(os.path.join(d, s["img"]), os.path.join(caps, name))
        out.append(os.path.join(caps, name))
    return out


def export_image(d, m, o):
    paths = []
    ims = sheets(d, m)
    for i, im in enumerate(ims, 1):
        p = os.path.join(o, f"{_slug(m['title'])}" + (f"-{i}" if len(ims) > 1 else "") + ".jpg")
        im.save(p, "JPEG", quality=85, optimize=True)
        paths.append(p)
    return paths


# ---------------- 엑셀 ----------------

def _openpyxl():
    try:
        import openpyxl  # noqa: F401
    except ImportError:
        import subprocess
        print("· 엑셀 만들기 도구(openpyxl)를 처음 한 번 설치합니다", flush=True)
        r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "openpyxl"], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError("엑셀 만들기 도구(openpyxl)를 설치하지 못했습니다(인터넷 연결 확인). "
                               "이미지로는 내보낼 수 있습니다: phone report export --image")
    import openpyxl
    return openpyxl


def export_excel(d, m, o):
    from PIL import Image
    openpyxl = _openpyxl()
    from openpyxl.drawing.image import Image as XImage
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "테스트 결과"
    thin = Side(style="thin", color="D9D9D9")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    ws["A1"] = m["title"]
    ws["A1"].font = Font(size=16, bold=True)
    ws["A2"] = env_line(m)
    ws["A2"].font = Font(color="5A5A5A")
    ws["A3"] = "결과: " + verdict(m)
    ws["A3"].font = Font(bold=True, color="111111" if verdict(m).startswith("통과") else "C81E1E")
    r = 5
    heads = ["번호", "단계", "결과", "판정", "캡처"]
    for c, h in enumerate(heads, 1):
        cell = ws.cell(r, c, h)
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="F2F2F2")
        cell.border = box
    for col, w in zip("ABCDE", (7, 28, 44, 8, 34)):
        ws.column_dimensions[col].width = w
    thumbs = os.path.join(o, ".excel-thumbs")
    os.makedirs(thumbs, exist_ok=True)
    tw = 220                                          # 엑셀 안 캡처 폭(픽셀)
    for s in m["steps"]:
        r += 1
        im = Image.open(os.path.join(d, s["img"])).convert("RGB")
        th = round(im.height * tw / im.width)
        tp = os.path.join(thumbs, s["img"])
        im.resize((tw, th), Image.LANCZOS).save(tp)
        good = s.get("ok", True)
        for c, v in enumerate((s["n"], s["step"], s.get("result") or "", "통과" if good else "실패"), 1):
            cell = ws.cell(r, c, v)
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.border = box
        if not good:
            ws.cell(r, 4).font = Font(bold=True, color="C81E1E")
        ws.cell(r, 5).border = box
        xi = XImage(tp)
        xi.width, xi.height = tw, th
        ws.add_image(xi, f"E{r}")
        ws.row_dimensions[r].height = th * 0.75 + 6         # 픽셀 → 포인트
    p = os.path.join(o, f"{_slug(m['title'])}.xlsx")
    wb.save(p)
    shutil.rmtree(thumbs, ignore_errors=True)
    return [p]


# ---------------- 피그마 ----------------

def export_figma(d, m, o, images=None):
    """AI가 Figma 연결(MCP)로 드래프트를 만들 재료: 한 장 이미지 + 단계별 캡처 + figma.json."""
    images = images or export_image(d, m, o)
    caps = _copy_caps(d, m, o)
    steps = [{"n": s["n"], "step": s["step"], "result": s.get("result") or "", "ok": s.get("ok", True),
              "caption": caption(s), "image": c}
             for s, c in zip(m["steps"], caps)]
    spec = {"format": "phone-test-figma-draft", "title": m["title"], "date": m["started"], "env": m.get("env") or {},
            "envLine": env_line(m), "verdict": "결과: " + verdict(m),
            "sheets": images, "steps": steps,
            "how": "새 Figma 디자인 파일(드래프트)을 만들고 한 프레임에 한 장표로 놓는다. 맨 위에 제목(title), 그 아래 envLine, "
                   "그 아래 verdict를 쓴다. 그 아래로 단계별 캡처를 가로로 이어 붙이고 캡처마다 위에 caption을 단다"
                   "(실패한 단계는 빨간 글씨). 한 장 이미지(sheets)는 참고용으로 옆에 둔다."}
    p = os.path.join(o, "figma.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False, indent=1)
    return [p]


def export(kinds_=None, out=None):
    """지금 묶음을 내보낸다. {kind: [경로…]} 와 결과 폴더."""
    d, m = current()
    if not d:
        raise ValueError("진행 중인 결과 묶음이 없습니다. 먼저 phone report start \"제목\"")
    ks = kinds(kinds_) if kinds_ else (m.get("export") or ["image"])
    o = _out_dir(d, m, out)
    done = {}
    if "image" in ks or "figma" in ks:
        done["image"] = export_image(d, m, o)
    if "image" in ks:
        done["image"] = done["image"] + _copy_caps(d, m, o)
    if "excel" in ks:
        done["excel"] = export_excel(d, m, o)
    if "figma" in ks:
        done["figma"] = export_figma(d, m, o, images=done["image"])
        if "image" not in ks:          # 피그마만 골랐어도 한 장 이미지는 재료로 남는다
            done["figma"] = done["figma"] + done.pop("image")
    m["exported"] = {"at": time.strftime("%Y-%m-%d %H:%M"), "dir": o, "kinds": ks}
    _save(d, m)
    return done, o

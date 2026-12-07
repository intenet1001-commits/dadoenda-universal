"""앱 캐시만 지우기(로그인 정보·설정 같은 앱 데이터는 그대로).

안드로이드: 설정 › 앱 정보 › 저장공간 › '캐시 삭제'를 누르고, 누르기 전후 '캐시' 크기로 확인한다.
  `pm clear --cache-only`는 갤럭시(안드로이드 16)에서 끝나지 않고 멈춰서 쓰지 않는다(2026-11-19 실기).
  '데이터 삭제'는 바로 옆에 있지만 이 모듈은 캐시 단추 글자에만 맞춰 누른다.
아이폰: 앱 하나의 캐시만 지우는 기능이 없다(iOS). 테스트 빌드는 TestFlight로 깔려 맥에서 앱 폴더도 못 연다.
  방법과 잃는 것을 알려 주고 사람에게 묻는다(코드 2). 지우기로 하면 --open으로 저장 공간 화면만 열어 준다.
"""
import re
import time

# 앱 정보 화면의 '저장공간' 줄(삼성 · 픽셀 · 영어)과 저장공간 화면의 캐시 단추. 글자 전체가 같을 때만 맞는다.
STORAGE = r"^(저장공간|저장용량|저장소|저장공간및캐시|저장용량및캐시|Storage|Storage&cache)$"
CLEAR = r"^(캐시삭제|캐시지우기|캐시비우기|Clearcache)$"
CACHE = ("캐시", "Cache")
DATA = ("데이터", "사용자데이터", "Userdata", "Data")
NAMES = {"나무": "나무증권", "엔투": "NH투자증권"}    # 폰 화면에 보이는 앱 이름
_SIZE = re.compile(r"^([\dOo]+(?:[.,]\d+)?)(B|KB|MB|GB|바이트)$", re.I)
_UNIT = {"b": 1, "바이트": 1, "kb": 1e3, "mb": 1e6, "gb": 1e9}


def size(boxes, labels):
    """'캐시'·'데이터' 이름표와 같은 줄 오른쪽의 크기 → (보이는 글자, 바이트). 못 읽으면 (None, None)."""
    lab = next((b for b in boxes if b["n"] in labels), None)
    if not lab:
        return None, None
    row = [b for b in boxes if b is not lab and b["cx"] > lab["cx"] and abs(b["cy"] - lab["cy"]) <= max(30, lab["h"])]
    for b in sorted(row, key=lambda b: b["cx"]):
        m = _SIZE.match(b["n"])
        if m:
            num = float(re.sub(r"[Oo]", "0", m.group(1)).replace(",", "."))
            return b["t"].strip(), num * _UNIT[m.group(2).lower()]
    return None, None


def ios_guide(app):
    name = NAMES.get(app, app)
    return (f"아이폰은 앱 하나의 캐시만 지우는 기능이 없습니다(iOS 제한). 테스트 빌드는 TestFlight로 깔려 맥에서 앱 폴더도 열 수 없습니다.\n"
            f"방법은 둘입니다.\n"
            f"  1) 앱을 지우고 다시 설치: 캐시와 함께 로그인 정보·설정(앱 데이터)도 모두 지워집니다.\n"
            f"     아이폰 설정 › 일반 › iPhone 저장 공간 › {name} › '앱 삭제' → TestFlight에서 {name} '설치'\n"
            f"  2) 그대로 두기: 저장 공간이 모자라면 iOS가 캐시를 알아서 지웁니다.\n"
            f"'앱 정리하기'는 앱만 지우고 데이터(캐시 포함)는 남기므로 캐시 지우기가 아닙니다.\n"
            f"지우기로 했으면 `phone cache {app} --iphone --open`으로 저장 공간 화면을 엽니다.")


def clear_android(app, log=print, wait=6.0):
    """캐시만 지우고 확인한다. 돌려주는 값: {before, after, data_before, data_after}(보이는 글자).
    앱을 먼저 끈다(켜 둔 앱이 캐시를 다시 채우면 확인이 흔들린다)."""
    from . import adb, devset, flow, ocr
    pkg = flow.PKG[app]
    adb.sh(f"am force-stop {pkg}")
    adb.sh("am force-stop com.android.settings")   # 설정이 전에 보던 화면(지난 저장공간 숫자)으로 열리지 않게
    devset.open_page(None, "android", app_pkg=pkg)
    time.sleep(1.5)
    w, h = adb.size()
    b = ocr.read()
    hit = None if ocr.find(b, CLEAR) else ocr.find(b, STORAGE)
    for _ in range(3):                       # '저장공간' 줄이 아래에 있으면 내린다
        if hit or ocr.find(b, CLEAR):
            break
        adb.swipe(w // 2, int(h * 0.7), w // 2, int(h * 0.35), 300)
        time.sleep(0.8)
        b = ocr.read()
        hit = ocr.find(b, STORAGE)
    if hit:
        adb.tap(hit["cx"], hit["cy"])
        time.sleep(1.5)
        b = ocr.read()
    elif not ocr.find(b, CLEAR):
        raise SystemExit(f"{app} 앱 정보 화면에서 '저장공간'을 찾지 못했습니다. {ocr.screen(b)}")
    btn = ocr.find(b, CLEAR)
    if not btn:
        raise SystemExit(f"저장공간 화면에서 '캐시 삭제' 단추를 찾지 못했습니다. {ocr.screen(b)}")
    before, nb = size(b, CACHE)
    data0, _ = size(b, DATA)
    if nb == 0:
        log(f"{app} 캐시가 이미 비어 있습니다(0B). 데이터 {data0 or '?'} 그대로")
        return {"before": before, "after": before, "data_before": data0, "data_after": data0}
    adb.tap(btn["cx"], btn["cy"])
    after, na, data1 = None, None, None
    end = time.time() + wait
    while time.time() < end:
        time.sleep(0.8)
        b = ocr.read()
        after, na = size(b, CACHE)
        data1, _ = size(b, DATA)
        if na is not None and (na == 0 or (nb is not None and na < nb)):
            break
    if na is None:
        raise SystemExit(f"'캐시 삭제'를 눌렀지만 캐시 크기를 다시 읽지 못했습니다. `phone shot`으로 보세요. {ocr.screen(b)}")
    if nb is not None and na >= nb:
        raise SystemExit(f"'캐시 삭제'를 눌렀지만 캐시가 줄지 않았습니다({before} → {after}). `phone shot`으로 보세요")
    log(f"{app} 캐시를 지웠습니다: {before or '?'} → {after} · 데이터(로그인·설정) {data0 or '?'} → {data1 or '?'} 그대로")
    log(f"앱은 꺼 두었습니다. 새로 켜려면 `phone launch {app}`")
    return {"before": before, "after": after, "data_before": data0, "data_after": data1}

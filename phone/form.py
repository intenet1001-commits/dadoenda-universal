"""phone do --fill: 글자 칸은 엔진이 아니라 프로그램이 채운다(Claude·Jev 비교에서 둘 다 같은 방식).

엔진은 글자를 넣지 않는다(안전 규칙 그대로). 계좌개설 같은 시험에서 이름·주민번호·통신사·휴대폰·인증번호·직장명
칸이 보이면 명령줄로 받은 값을 넣는다. 인증번호는 맥 화면에 뜬 문자 알림(아이폰 문자 연동)을 읽어 넣는다.
값은 저장하거나 기록에 남기지 않는다(로그에는 어떤 칸을 채웠는지만).

안드로이드 전용. 한글은 adb로 못 넣어서 삼성 키보드 두벌식 자판을 눌러 넣고, 넣은 뒤 화면 글자로 확인한다
(기준: SM-S947N 1080×2340, 2026-11-19 실기). 주민번호 뒷자리 보안 키패드는 배열이 매번 바뀌므로
그때그때 화면 글자로 숫자 자리를 찾는다(좌표를 다시 쓰지 않는다).
"""
import os, re, subprocess, tempfile, threading, time

from . import ocr

KEYS = "name rrn carrier phone workplace pin".split()

# 삼성 키보드 두벌식(1080×2340 기준 좌표). 위 줄 · 가운데 줄 · 아래 줄
_ROWS = [(1670, "ㅂㅈㄷㄱㅅㅛㅕㅑㅐㅔ", [68, 172, 276, 380, 486, 590, 696, 800, 906, 1010]),
         (1816, "ㅁㄴㅇㄹㅎㅗㅓㅏㅣ", [120, 226, 330, 436, 540, 646, 750, 856, 960]),
         (1964, "ㅋㅌㅊㅍㅠㅜㅡ", [226, 330, 436, 540, 646, 750, 856])]
KEYPOS = {ch: (x, y) for y, chars, xs in _ROWS for ch, x in zip(chars, xs)}
SHIFT_POS, DONE_POS = (84, 1964), (984, 2114)
SHIFTED = {"ㅃ": "ㅂ", "ㅉ": "ㅈ", "ㄸ": "ㄷ", "ㄲ": "ㄱ", "ㅆ": "ㅅ", "ㅒ": "ㅐ", "ㅖ": "ㅔ"}

CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
JONG = ["", "ㄱ", "ㄲ", "ㄳ", "ㄴ", "ㄵ", "ㄶ", "ㄷ", "ㄹ", "ㄺ", "ㄻ", "ㄼ", "ㄽ", "ㄾ", "ㄿ", "ㅀ", "ㅁ", "ㅂ", "ㅄ",
        "ㅅ", "ㅆ", "ㅇ", "ㅈ", "ㅊ", "ㅋ", "ㅌ", "ㅍ", "ㅎ"]
SPLIT = {"ㅘ": "ㅗㅏ", "ㅙ": "ㅗㅐ", "ㅚ": "ㅗㅣ", "ㅝ": "ㅜㅓ", "ㅞ": "ㅜㅔ", "ㅟ": "ㅜㅣ", "ㅢ": "ㅡㅣ",
         "ㄳ": "ㄱㅅ", "ㄵ": "ㄴㅈ", "ㄶ": "ㄴㅎ", "ㄺ": "ㄹㄱ", "ㄻ": "ㄹㅁ", "ㄼ": "ㄹㅂ", "ㄽ": "ㄹㅅ", "ㄾ": "ㄹㅌ",
         "ㄿ": "ㄹㅍ", "ㅀ": "ㄹㅎ", "ㅄ": "ㅂㅅ"}

CODE_RX = re.compile(r"인증\s*번호[^\d]{0,20}(\d{6})(?!\d)")


def jamo(text):
    """'최영희' → 누를 자판 글자 차례 'ㅊㅗㅣㅇㅕㅇㅎㅡㅣ'(겹모음·겹받침은 둘로 나눈다)."""
    out = []
    for ch in text:
        c = ord(ch) - 0xAC00
        if not 0 <= c < 11172:
            raise ValueError(f"한글 음절만 자판으로 넣습니다: '{ch}'")
        for j in (CHO[c // 588], JUNG[c % 588 // 28], JONG[c % 28]):
            out.append(SPLIT.get(j, j))
    return "".join(out)


def parse(pairs):
    """['name=홍길동', 'rrn=900101-1000001', ...] → dict. 모르는 칸 이름은 거절한다."""
    vals = {}
    for p in pairs or []:
        k, _, v = p.partition("=")
        if k not in KEYS or not v:
            raise SystemExit(f"--fill은 {'·'.join(KEYS)} 중 하나=값 입니다: '{k}'")
        vals[k] = v.strip()
    if "rrn" in vals and not re.fullmatch(r"\d{6}-?\d{7}", vals["rrn"]):
        raise SystemExit("--fill rrn=앞6자리-뒤7자리 형식입니다")
    if "phone" in vals:
        vals["phone"] = re.sub(r"\D", "", vals["phone"])
    if "pin" not in vals and os.environ.get("PHONE_FILL_PIN"):     # 명령줄(ps)에 안 보이게 환경 변수로도 받는다
        vals["pin"] = os.environ["PHONE_FILL_PIN"]
    if "pin" in vals and not re.fullmatch(r"\d{4}", vals["pin"]):
        raise SystemExit("--fill pin=숫자 4자리(계좌 비밀번호)입니다")
    return vals


class MacSms:
    """맥 화면(오른쪽 위 알림 자리)을 1초쯤마다 읽어 '인증번호 [123456]' 문자 알림을 잡는다.
    시작할 때 이미 보이던 번호는 쓰지 않는다. 알림 배너는 몇 초 만에 사라져서 실행 처음부터 지켜본다."""

    def __init__(self, log=print):
        self.log, self.codes, self.seen0, self._stop, self.used = log, [], None, False, set()
        self.t = threading.Thread(target=self._loop, daemon=True)

    def start(self):
        self.t.start()
        return self

    def stop(self):
        self._stop = True

    def _frame(self):
        from PIL import Image
        with tempfile.NamedTemporaryFile(suffix=".png") as f:
            subprocess.run(["screencapture", "-x", f.name], check=False, timeout=10)
            im = Image.open(f.name)
            im.load()
        w, h = im.size
        return " ".join(b["t"] for b in ocr.read(im.crop((int(w * 0.55), 0, w, int(h * 0.5)))))

    def _loop(self):
        while not self._stop:
            try:
                found = CODE_RX.findall(self._frame())
            except Exception:  # noqa: BLE001  (한 장 못 읽어도 다음 장)
                found = []
            if self.seen0 is None:
                self.seen0 = set(found)
            for c in found:
                if c not in self.seen0 and c not in [x for _, x in self.codes]:
                    self.codes.append((time.time(), c))
            time.sleep(0.7)

    def wait(self, timeout=90):
        end = time.time() + timeout
        while time.time() < end:
            fresh = [c for _, c in self.codes if c not in self.used]
            if fresh:
                self.used.add(fresh[-1])
                return fresh[-1]
            time.sleep(0.5)
        raise RuntimeError(f"{timeout}초 안에 맥 화면에서 인증번호 문자 알림을 찾지 못했습니다(아이폰 문자 연동·알림 표시를 확인하세요)")


class Filler:
    """한 화면을 보고 채울 칸이 있으면 채운다(AI 호출 없음). step()은 한 일을 말로 돌려주고, 없으면 None."""

    def __init__(self, values, scr, sms=None, log=print, idcard=False):
        self.v, self.scr, self.sms, self.log, self.idcard = values, scr, sms, log, idcard
        self.done = set()

    # ---------- 도구 ----------
    @staticmethod
    def _find(boxes, rx, y_min=0):
        r = re.compile(rx)
        return next((b for b in boxes if b["cy"] >= y_min and r.search(b["n"])), None)

    def _tap(self, x, y, wait=0.25):
        from . import adb
        adb.tap(x, y)
        time.sleep(wait)

    def _read(self):
        return ocr.read(self.scr.capture())

    def _kor_keyboard(self, boxes, img_h):
        """삼성 키보드(한글, 완료 단추가 오른쪽 아래)가 떠 있나."""
        return any(b["n"] == "완료" and abs(b["cx"] - DONE_POS[0]) < 90 and abs(b["cy"] - DONE_POS[1]) < 70 for b in boxes) \
            and img_h == 2340

    def _type_korean(self, field, text, img_h):
        boxes = self._read()
        if not self._kor_keyboard(boxes, img_h):
            self._tap(field["cx"], field["cy"], 0.8)
            boxes = self._read()
            if not self._kor_keyboard(boxes, img_h):
                raise RuntimeError("한글 키보드(삼성 두벌식)가 뜨지 않아 글자를 넣지 못했습니다")
        for j in jamo(text):
            if j in SHIFTED:
                self._tap(*SHIFT_POS, 0.12)
                j = SHIFTED[j]
            self._tap(*KEYPOS[j], 0.12)
        time.sleep(0.4)
        if not any(b["n"] == text for b in self._read()):
            raise RuntimeError(f"자판으로 넣은 글자가 화면에서 확인되지 않습니다({len(text)}자 칸) — 키보드 배열이 다를 수 있습니다")
        self._tap(*DONE_POS, 0.8)

    def _number_done(self):
        """숫자 키보드의 '완료'(있으면)를 누른다."""
        b = self._find(self._read(), r"^완료$", y_min=1300)
        if b:
            self._tap(b["cx"], b["cy"], 0.6)

    # ---------- 칸별 규칙 ----------
    def step(self, boxes, img):
        H = img.height
        v, done = self.v, self.done
        if "name" in v and "name" not in done and (f := self._find(boxes, r"이름을입력해주세요")):
            self._type_korean(f, v["name"], H)
            done.add("name")
            return "이름 칸 채움"
        if "rrn" in v:
            front, back = v["rrn"].replace("-", "")[:6], v["rrn"].replace("-", "")[6:]
            if "rrn1" not in done and (f := self._find(boxes, r"앞6자리")):
                from . import adb
                self._tap(f["cx"], f["cy"], 0.5)
                adb.text(front)
                time.sleep(1.0)
                done.add("rrn1")
                return "주민번호 앞자리 채움"
            if "rrn1" in done and "rrn2" not in done and self._find(boxes, r"주민등록번호"):
                pad = self._secure_digits(boxes, H)
                if not pad and (f := self._find(boxes, r"뒤7자리")):
                    self._tap(f["cx"], f["cy"], 1.0)
                    boxes = self._read()
                    pad = self._secure_digits(boxes, H)
                if pad:
                    for d in back:
                        self._tap(*pad[d], 0.3)
                    ok = self._find(boxes, r"^확인$", y_min=int(H * 0.8))
                    if not ok:
                        raise RuntimeError("보안 키패드의 '확인'을 찾지 못했습니다")
                    self._tap(ok["cx"], ok["cy"], 1.2)
                    done.add("rrn2")
                    return "주민번호 뒷자리 채움(보안 키패드, 화면에서 숫자 자리 찾음)"
        if "carrier" in v and "carrier" not in done and self._find(boxes, r"통신사선택"):
            want = re.sub(r"\s+", "", v["carrier"]).upper()
            b = next((b for b in boxes if b["n"].upper() == want), None)
            if not b:
                raise RuntimeError(f"통신사 목록에서 '{v['carrier']}'를 찾지 못했습니다")
            self._tap(b["cx"], b["cy"], 1.0)
            done.add("carrier")
            return "통신사 고름"
        if "phone" in v and "phone" not in done and self._find(boxes, r"휴대폰번호") and (f := self._find(boxes, r"^010$")):
            from . import adb
            self._tap(f["cx"] + 200, f["cy"], 0.5)                # 010 뒤에 커서
            adb.text(v["phone"][3:] if v["phone"].startswith("010") else v["phone"])
            time.sleep(0.6)
            self._number_done()
            done.add("phone")
            return "휴대폰 번호 채움"
        if self.sms and "code" not in done and (f := self._find(boxes, r"인증번호6자리입력")) \
                and not self._find(boxes, r"전송되었습니다|인증번호받기|약관동의"):     # 아직 요청 전(약관 창)·전송 안내 창이면 엔진 차례
            t = time.time()
            code = self.sms.wait()
            from . import adb
            self._tap(f["cx"], f["cy"], 0.5)
            adb.text(code)
            time.sleep(0.6)
            self._number_done()
            done.add("code")
            return f"인증번호 채움(맥 문자 알림에서 읽음, {round(time.time() - t, 1)}초 기다림)"
        if self.idcard and "idcard" not in done and self._find(boxes, r"STEP04") and (f := self._find(boxes, r"^신분증촬영하기$")):
            t = time.time()
            self._idcard(f)
            done.add("idcard")
            return f"신분증 촬영·인식 → test pass({round(time.time() - t, 1)}초, 캡처 막힌 화면이라 UI 트리로 봄)"
        if "pin" in v and self._find(boxes, r"계좌비밀번호설정"):
            key = "pin2" if self._find(boxes, r"한번더입력") else "pin1"
            pad = self._secure_digits(boxes, H)
            if key not in done and pad:
                for d in v["pin"]:
                    self._tap(*pad[d], 0.3)
                time.sleep(1.2)
                done.add(key)
                return f"계좌 비밀번호 {'확인 ' if key == 'pin2' else ''}입력(보안 키패드, 화면에서 숫자 자리 찾음)"
        if "workplace" in v and "workplace" not in done and (f := self._find(boxes, r"직장명을입력")):
            self._type_korean(f, v["workplace"], H)
            done.add("workplace")
            return "직장명 칸 채움"
        return None

    def _idcard(self, button, timeout=90):
        """STEP04: '신분증 촬영하기'를 누르고, 카메라가 실물 신분증을 알아볼 때까지 UI 트리를 본다(화면 캡처는 막혀 까맣다).
        카메라 권한 창·'신분증 인식이 어려워요'(다시 촬영)는 넘기고, 'test pass'가 뜨면 누른다(테스트 빌드의 강제 통과 창으로)."""
        from . import adb
        self._tap(button["cx"], button["cy"], 3)
        end = time.time() + timeout
        while time.time() < end:
            nodes = adb.dump()
            by = lambda rx: next((n for n in nodes if re.search(rx, n[0])), None)
            if (n := by(r"^test pass$")):
                adb.tap_node(n)
                time.sleep(1.5)
                return
            if (n := by(r"앱 사용 중에만 허용")):
                adb.tap_node(n)
            elif by(r"카메라정보에 접근") and (n := by(r"^동의$")):
                adb.tap_node(n)
            elif by(r"신분증 (확인|인식)이 어려워요") and (n := by(r"^확인$")):
                adb.tap_node(n)
            time.sleep(2)
        raise RuntimeError(f"{timeout}초 안에 신분증을 알아보지 못했습니다(카메라 앞 신분증 위치·조명을 확인하세요)")

    @staticmethod
    def _secure_digits(boxes, H):
        """화면 아래쪽 보안 키패드(취소·확인이 있는 숫자판)의 숫자 자리. 0~9가 다 보일 때만."""
        if not (Filler._find(boxes, r"^취소$", int(H * 0.8)) and Filler._find(boxes, r"^확인$", int(H * 0.8))):
            return None
        pad = {}
        for b in boxes:
            if b["cy"] >= H * 0.6 and re.fullmatch(r"\d", b["n"]) and b["n"] not in pad:
                pad[b["n"]] = (b["cx"], b["cy"])
        return pad if len(pad) == 10 else None

"""나무·엔투 앱 조작: 실행(테스트 서버) → 첫 안내 닫기 → 번호 계정으로 로그인 → 전체메뉴 열기.

화면은 OCR로 읽고 라벨을 찾아 누른다(uiautomator가 이 앱에서 동작하지 않음). 글자가 없는 입력칸만 좌표를 쓴다.
로그인 흐름은 nhdesign6-overseas-order 스킬(2026-10-01 검증)을 옮겨 왔다.
"""
import contextlib, re, time
from . import adb as dev, keypad, ocr, runlog, screen, msettings as settings

PKG = {"나무": "com.wooriwm.txsmart", "엔투": "com.wooriwm.mugsmart"}
SETTINGS_APP = {"나무": "txSmart", "엔투": "mugSmart"}
# 1080x2340(SM-S947N) 기준 좌표. 글자가 없는 곳만 쓴다.
TAPS = {"hamburger": (65, 2120), "loginId": (540, 506), "loginPw": (540, 660)}
# ID 로그인까지 가는 길에 누를 글자(공백 뺀 OCR 글자). 엔투는 'NH투자인증서' 로그인 방법 선택 → 더보기 → 아이디.
# '더보기 ∨'의 화살표가 '✓'로 붙어 읽혀서('더보기✓', 2026-11-16) 더보기는 뒤에 붙는 글자를 허용한다.
LOGIN_PICK = r"^취소$|다른로그인방법|^더보기|^아이디[>〉]?$|^ID[>〉]?$"
# 로그인 버튼을 누른 뒤 보이면 로그인 실패(비밀번호 틀림·잠김 등). 다시 시도하지 않는다.
# '확인해주세요'는 아이디·비밀번호 이야기일 때만 오류다(로그인 뒤 '최선집행기준 설명서를 확인해주세요.' 안내는 성공 화면, 실기 2026-11-17).
# 두 줄로 나뉘어 읽혀 '확인해 주세요'만 한 줄인 경우도 오류로 본다.
# 엔투·나무 '알림' 창(실기 2026-11-18, rif01): '로그인을 할 수 없습니다' + '로그인 정보를 확인해주세요. 분실한 경우 재설정…'
LOGIN_ERR = (r"\[\d{5}\]|일치하지않|오류|실패|잠김|잘못입력|올바르지않|틀렸|불일치|(아이디|비밀번호|ID|PW|계정).{0,20}확인해주세요"
             r"|^확인해주세요\.?$|로그인을?할수없|로그인정보를?확인")
# 오류 글자가 아이디·비밀번호 이야기면 사람이 프로필을 고쳐야 한다(다시 돌려도 같은 결과·잠김에 가까워짐)
CRED_ERR = r"일치하지않|잘못입력|올바르지않|틀렸|불일치|(아이디|비밀번호|ID|PW|로그인정보).{0,20}확인|로그인을?할수없"
CRED_HINT = "아이디나 비밀번호가 맞지 않는 것 같습니다 → '에이전트 번호'에서 이 계정의 아이디·비밀번호를 확인해 주세요"
# 앱이 서버에서 정보를 못 받아 띄우는 화면(2026-11-17 실기, 나무·엔투): '다시 접속 후 만나요' + '다시 접속하기'·'앱 종료'
RECONNECT = r"다시접속후만나요"
RECONNECT_BTN = r"^다시접속하기$"
LOADING = r"준비중|데이터다운로드|화면을다운로드"
STATE_KO = {"welcome": "처음 화면", "login": "ID 로그인 화면", "menu": "전체메뉴", "home": "홈",
            "reconnect": "다시 접속 화면", "unknown": "모르는 화면"}
RETRY_OK = "다시 해도 됩니다(비밀번호를 넣기 전)"
UNSURE = "로그인 결과를 확인하지 못했습니다. 다시 시도하지 말고 폰 화면을 확인하세요"


def josa(word, a="을", b="를"):
    """받침이 있으면 a, 없으면 b('엔투를', '계좌개설을'). 한글로 끝나지 않으면 'a(b)'."""
    w = re.sub(r"[^0-9A-Za-z가-힣]+$", "", word or "")
    if not w or not "가" <= w[-1] <= "힣":
        return f"{word}{a}({b})"
    return word + (a if (ord(w[-1]) - 0xAC00) % 28 else b)


class Blocked(RuntimeError):
    """사람이 해결해야 하는 상태(운영 앱 디버깅 감지, 점검 등)."""


class LoginFailed(RuntimeError):
    """비밀번호를 넣고 '로그인'을 누른 뒤의 실패. 다시 시도하면 계정이 잠길 수 있다(종료 코드 5)."""


def login_error(err, boxes, top=100):
    """로그인 뒤 오류 글자로 만든 LoginFailed. 아이디·비밀번호 이야기면 무엇을 고칠지 덧붙이고, 창의 나머지 줄도 보여 준다."""
    rest = [x["t"] for x in ocr.find_all(boxes, LOGIN_ERR) if x is not err]
    msg = f"'{err['t']}'" + (f" ({' / '.join(rest)})" if rest else "")
    if any(re.search(CRED_ERR, x["n"]) for x in ocr.find_all(boxes, LOGIN_ERR)):
        msg += f". {CRED_HINT}"
    return LoginFailed(f"{msg}. {ocr.screen(boxes, top=top)}")


@contextlib.contextmanager
def submitted():
    """비밀번호를 넣고 '로그인'을 누른 뒤의 구간. 여기서 나는 오류는 무엇이든(Ctrl-C만 빼고) LoginFailed(코드 5,
    다시 시도 금지)로 바꾼다. 연결 끊김·위험 문구·두 번째 '다시 접속' 등으로 코드 1·2·3이 나가면
    AI·사람이 다시 돌려 비밀번호를 또 넣게 되기 때문이다(틀린 비밀번호였다면 잠김에 한 번 더 가까워진다)."""
    try:
        yield
    except (LoginFailed, KeyboardInterrupt, GeneratorExit):
        raise
    except SystemExit as e:
        if e.code in (None, 0):
            raise
        raise LoginFailed(f"{UNSURE}. 로그인을 누른 뒤 멈춤: {e.code}") from e
    except BaseException as e:  # noqa: BLE001
        raise LoginFailed(f"{UNSURE}. 로그인을 누른 뒤 멈춤({type(e).__name__}): {e}") from e


class App:
    def __init__(self, app="나무", tpl_dir=None, log=print):
        if app not in PKG:
            raise SystemExit("앱은 나무 또는 엔투")
        self.app, self.pkg, self.log = app, PKG[app], log
        self.kp = tpl_dir
        self.reconnects = 0          # '다시 접속하기'를 누른 횟수(한 명령에 한 번만 누른다)
        self.installed = None        # True면 방금 설치를 확인했다(앱 실행 때 dumpsys package를 다시 읽지 않는다)
        self.last = None             # 마지막으로 정리(settle)를 마친 (화면, 글자). 화면이 그대로면 다시 정리하지 않는다
        self.precheck = None         # 화면을 읽을 때마다 위험 문구보다 먼저 볼 것(로그인 뒤: 새 오류 글자)
        self.after_submit = False    # 비밀번호를 넣고 '로그인'을 누른 뒤면 True('다시 접속하기'를 누르지 않는다)
        self.relaunched = False      # 마지막 전체메뉴 열기에서 앱을 새로 켰나(새로 켜면 로그인이 풀린다)
        self.cold = False            # 꺼져 있던 앱을 이 명령이 처음부터 켰나(그때도 로그인이 풀려 있다)

    # ---------- 화면 읽기 ----------
    def id_entered(self, acct_id, y_min=400, y_max=600):
        """ID 칸에 아이디가 들어갔나. 깜빡이는 커서가 글자 끝에 붙으면 OCR이 잘못 읽어서
        ('pen11|' → 'pen1기', 2026-11-16) 한 번 더 읽고, 그래도 없으면 화면 구조(uiautomator)의 글자로 본다.
        ID 로그인 화면은 네이티브 화면이라 구조 읽기가 된다."""
        for n in range(2):
            if n:
                time.sleep(0.6)
            if ocr.find(self.see("ID 입력"), re.escape(acct_id), y_min, y_max):
                return True
        try:
            nodes = dev.dump()
        except Exception:  # noqa: BLE001
            return False
        return any(t == acct_id and y_min <= (y1 + y2) // 2 <= y_max for t, _, (x1, y1, x2, y2), _ in nodes)

    def see(self, where, img=None, boxes=None):
        """화면 글자를 읽고 멈출 화면(운영 앱 디버깅 감지·점검·위험 문구)이면 멈춘다. boxes: 이미 읽은 글자."""
        b = boxes if boxes is not None else ocr.read(img)
        if self.precheck:
            self.precheck(b)
        if ocr.find(b, r"디버깅모드가감지"):
            raise Blocked("지금 깔린 건 디버깅을 막는 Play스토어(정식) 버전이라 테스트가 멈췄습니다 — 고장이 아닙니다. "
                          f"'테스트 빌드'로 바꾸면 됩니다: `phone install {self.app}`(페이지의 설치 버튼도 같습니다)")
        if ocr.find(b, r"시스템점검|정기점검"):
            raise Blocked("시스템 점검 중입니다(보통 23:30~00:30). 점검이 끝난 뒤 다시 하세요")
        ocr.guard(b, where)
        return b

    def wait(self, cond, where, timeout=10.0):
        """조건(img, boxes)이 참이 될 때까지 화면을 다시 읽는다(캡처+OCR ≈ 0.6초)."""
        end = time.time() + timeout
        while True:
            img = dev.cap()
            b = self.see(where, img)
            v = cond(img, b)
            if v or time.time() > end:
                return v, img, b
            time.sleep(0.2)

    def tap_text(self, pattern, where, wait=1.5, **area):
        b = self.see(where)
        hit = ocr.find(b, pattern, **area)
        if not hit:
            raise RuntimeError(f"{where}: 누를 글자를 화면에서 찾지 못했습니다. {ocr.screen(b)} → `phone shot`으로 화면을 확인하세요")
        dev.tap(hit["cx"], hit["cy"]); time.sleep(wait)
        return hit

    def state(self, b):
        """welcome(첫 화면) / login(ID 로그인) / menu(전체메뉴) / home / reconnect(다시 접속) / unknown"""
        if ocr.find(b, RECONNECT) and ocr.find(b, RECONNECT_BTN):
            return "reconnect"
        if ocr.find(b, r"ID로그인|아이디로그인") and ocr.find(b, r"비밀번호"):
            return "login"
        if ocr.find(b, r"^로그인하기$") and ocr.find(b, r"계좌개설시작하기|고객이신가요"):
            return "welcome"
        # 나무·엔투 9.97 전체메뉴 검색칸은 '주식, 메뉴, 상품을 검색하세요'(2026-11-16)
        if ocr.find(b, r"^전체메뉴$|메뉴를검색|메뉴검색|최근본메뉴|상품을검색"):
            return "menu"
        if ocr.find(b, r"^(홈|발견|내투자|피드|관심|현재가|주문)$", y_min=2000):
            return "home"
        return "unknown"

    # ---------- 첫 안내·팝업 ----------
    def reconnect(self, b, where):
        """'다시 접속 후 만나요' 화면이면 '다시 접속하기'를 한 번 누르고 기다린다(누르면 True).
        한 명령 안에서 두 번째로 뜨면 사람이 볼 일로 멈춘다(코드 2)."""
        if not (ocr.find(b, RECONNECT) and ocr.find(b, RECONNECT_BTN)):
            return False
        if self.after_submit:        # 로그인 결과를 모르는 채 다시 접속하면 로그인이 안 된 채 '완료'로 보일 수 있다
            raise LoginFailed(f"{UNSURE}(로그인을 누른 뒤 '다시 접속 후 만나요'가 떴습니다). {ocr.screen(b)}")
        if self.reconnects:
            raise Blocked("앱이 테스트 서버에서 정보를 받지 못했습니다('다시 접속 후 만나요'가 또 떴습니다). "
                          "잠시 뒤 다시 하세요 → 계속되면 `phone shot`으로 화면을 보고 서버 상태를 확인하세요")
        self.reconnects += 1
        btn = ocr.find(b, RECONNECT_BTN)
        self.log("앱이 다시 접속하라고 해서 '다시 접속하기'를 한 번 누릅니다")
        dev.tap(btn["cx"], btn["cy"]); time.sleep(2.0)
        self.wait(lambda i, bb: not ocr.find(bb, LOADING) and not ocr.find(bb, RECONNECT), where, 30)
        return True

    def settle(self, where, max_steps=8, confirm=True):
        """선택 동의는 거부, 공지·홍보는 닫는다. 키패드가 열렸거나 덮인 창이 없으면 끝.
        confirm=False면 무엇을 확인하는지 모르는 '확인'만 있는 창은 누르지 않고 그대로 돌려준다(로그인 오류 창 보존)."""
        self.last = None
        with runlog.step(f"정리 · {where}"):
            return self._settle(where, max_steps, confirm)

    def resettle(self, where):
        """방금 정리를 마친 화면이 그대로면(캡처 한 장으로 비교) 그 글자를 다시 쓰고, 바뀌었으면 다시 정리한다.
        앱 실행 → 로그인 → 전체메뉴가 같은 화면을 두세 번 정리하던 것(각 1.5~2초)을 줄인다."""
        if self.last:
            import numpy as np
            img0, b0 = self.last
            cur = dev.cap()
            if cur.size == img0.size and dev.diff(np.asarray(cur), np.asarray(img0)) < 0.35:
                runlog.write(f"⏱ 정리 · {where} 같은 화면이라 다시 쓰기")
                return b0
        return self.settle(where)

    def _settle(self, where, max_steps, confirm):
        for _ in range(max_steps):
            img = dev.stable(tries=2)
            b = ocr.read(img)
            if self.reconnect(b, where):
                continue
            if ocr.find(b, LOADING):      # 내려받는 중에 뒤로를 누르면 앱이 닫힌다 → 끝날 때까지 기다린다
                self.log("앱이 데이터를 내려받는 중 → 끝날 때까지 기다림")
                self.wait(lambda i, bb: not ocr.find(bb, LOADING), where, 180)
                continue
            # '다음에 변경' 같은 미루기 버튼이 있는 안내는 guard 전에 넘긴다
            later = ocr.find(b, r"^(다음에변경|다음에하기|나중에하기|다음에|나중에)$")
            if later:
                self.log(f"안내 넘김 → '{later['t']}'"); dev.tap(later["cx"], later["cy"]); time.sleep(1.2)
                continue
            b = self.see(where, img, b)
            if ocr.find(b, r"앱이용을위해|접근권한을허용") and ocr.find(b, r"^확인$", y_min=1900):
                self.log("접근 권한 안내 → 확인"); self.tap_text(r"^확인$", where, 2.0, y_min=1900)
                self._system_permissions()
                continue
            optional = ocr.find(b, r"동의\(선택\)") and ocr.find(b, r"^이용거부$|^동의안함$|^거부$")
            if optional:
                hit = ocr.find(b, r"^이용거부$|^동의안함$|^거부$")
                self.log(f"선택 동의 거부 → '{hit['t']}'"); dev.tap(hit["cx"], hit["cy"]); time.sleep(2.0)
                continue
            promo = ocr.find(b, r"^오늘그만보기$|^오늘하루보지않기$")
            if not promo and (keypad.is_open(img) or not screen.has_overlay(img)):
                if confirm:
                    self.last = (img, b)       # 덮인 창 없이 끝난 화면만 다시 쓴다('확인'만 남긴 화면은 빼고)
                return b
            hit = promo or ocr.find(b, r"^닫기$") or (ocr.find(b, r"^확인$") if confirm else None)
            if not hit and not confirm and ocr.find(b, r"^확인$"):
                return b
            if hit:
                self.log(f"안내 닫기 → '{hit['t']}'")
                dev.tap(hit["cx"], hit["cy"])
                self.wait(lambda i, bb: not ocr.find(bb, "^" + re.escape(hit["n"]) + "$", hit["y"] - 30, hit["y"] + 30),
                          where, 4)
                time.sleep(0.4)
            else:
                self.log("덮인 창 닫기(뒤로)"); dev.back(); time.sleep(1.5)
        return ocr.read()

    def _system_permissions(self):
        for _ in range(6):
            time.sleep(1.0)
            if "permissioncontroller" not in dev.focus():
                return
            nodes = dev.dump()
            btn = next((n for n in nodes if n[1] in ("permission_allow_button", "permission_allow_foreground_only_button",
                                                     "permission_allow_all_button")), None)
            if not btn:
                return
            self.log(f"권한 허용 → {btn[0]}"); dev.tap_node(btn)

    # ---------- 실행 ----------
    def launch(self, server=None, fresh=False, download=None):
        """모바일환경설정에서 앱·서버·화면 다운로드를 고르고 '앱 실행'으로 띄운 뒤 첫 안내를 닫는다."""
        version = None if download is None else ("ver_on" if download else "ver_off")
        cur, nodes = settings.choose(server=server, app=SETTINGS_APP[self.app], version=version)
        if fresh:
            dev.force_stop(self.pkg); time.sleep(0.5)
        self.log("모바일환경설정: " + settings.describe(cur))
        with runlog.step("앱 실행 · 내려받기 기다림"):
            settings.launch(nodes=nodes, check_pkg=not self.installed)   # 방금 읽은 화면을 다시 읽지 않는다
            # 앱이 앞에 뜨고(모바일환경설정 화면이 아니고) 글자가 보이며 내려받기가 끝날 때까지 기다린다.
            # 누른 직후 빈 화면에서 '로딩 글자 없음'으로 통과하면 뒤이은 정리가 내려받기 화면에서 뒤로를 눌러 앱을 닫는다.
            _, img, b = self.wait(lambda i, bb: self.pkg in dev.focus() and len(bb) >= 3 and not ocr.find(bb, LOADING)
                                  and not ocr.find(bb, r"환경파일삭제"), "앱 실행", 180)
        b = self.settle("앱 실행")
        self.log(f"{self.app} 실행됨 ({STATE_KO.get(self.state(b), '모르는 화면')})")
        return b

    def ensure_front(self):
        f = dev.focus()
        if self.pkg not in f:
            other = next((k for k, v in PKG.items() if v in f), None)
            self.log(f"{josa(other, '이', '가')} 앞에 있어 {self.app}로 바꿉니다" if other
                     else f"{josa(self.app)} 앞으로 띄웁니다")
            if not dev.running(self.pkg):
                self.cold = True
                self.log(f"{josa(self.app, '이', '가')} 꺼져 있어 새로 켭니다(로그인이 풀려 있을 수 있습니다)")
            dev.launch(self.pkg); time.sleep(2.5)
            self.last = None

    # ---------- 전체메뉴 ----------
    def menu(self):
        """전체메뉴를 연다(이미 열려 있으면 그대로). 열린 화면 글자를 돌려준다."""
        with runlog.step("전체메뉴 열기"):
            return self._menu()

    BACKS = 3        # 홈이 아닐 때 앱을 새로 켜기 전에 뒤로 가 보는 횟수(새로 켜면 로그인이 풀린다)

    def _menu(self):
        """☰(왼쪽 아래 좌표)는 홈 화면(아래 막대)이 보일 때만 누른다. 모르는 화면에서 좌표를 누르면 그 자리의
        '매수' 같은 버튼을 누를 수 있어서다. 홈도 메뉴도 아니면 먼저 뒤로 가서(최대 BACKS번, 로그인 유지) 홈을 찾고,
        그래도 안 되면 그때만 앱을 한 번 새로 켠다. 새로 켜면 앱이 로그인을 잊으므로 self.relaunched에 남긴다
        (메뉴 이동은 이걸 보고 로그인이 풀렸으면 다시 로그인하지 않고 멈춘다 — 캡처마다 로그인이 반복되지 않게).
        뒤로 뒤에는 '확인'만 있는 창을 누르지 않는다('앱을 종료하시겠습니까?'의 확인일 수 있다 → 다음 뒤로가 닫는다)."""
        drawer = lambda bb: self.state(bb) == "menu"
        b, backs, taps = [], 0, 0
        self.relaunched = False
        for n in range(self.BACKS + 6):
            b = self.resettle("홈") if n == 0 else self.settle("홈", confirm=not backs or self.relaunched)
            st = self.state(b)
            if st == "menu":
                return b
            if st == "welcome":
                raise Blocked("로그인 전 첫 화면이라 전체메뉴가 없습니다. 먼저 `phone login <번호>`"
                              + ("(홈으로 돌아가지 못해 앱을 새로 켰더니 로그인이 풀렸습니다)" if self.relaunched else ""))
            if st != "home":
                if backs < self.BACKS and not self.relaunched:
                    backs += 1
                    if self.pkg not in dev.focus():        # 뒤로 가다 앱 밖으로 나갔다 → 껐다 켜지 않고 앞으로만 띄운다
                        self.ensure_front()
                    else:
                        self.log(f"홈 화면이 아니라서 뒤로 갑니다({backs}/{self.BACKS} · 앱을 새로 켜지 않아 로그인 유지)")
                        dev.back(); time.sleep(1.0)
                    continue
                if self.relaunched:
                    break
                self.log("뒤로 가도 홈이 나오지 않아 앱을 새로 켜고 홈부터 엽니다(로그인이 풀릴 수 있습니다)")
                self.launch(fresh=True)
                self.relaunched = True
                continue
            if taps >= 3:
                break
            ocr.no_tap_near(b, *TAPS["hamburger"], 200, 60, "전체메뉴")
            dev.tap(*TAPS["hamburger"])
            taps += 1
            ok, _, b = self.wait(lambda i, bb: drawer(bb), "전체메뉴", 4)
            if ok:
                time.sleep(0.5)
                return self.see("전체메뉴")
        raise RuntimeError(f"전체메뉴가 열리지 않았습니다. {ocr.screen(b)} → `phone shot`으로 화면을 확인하세요. {RETRY_OK}")

    def logged_out_after_relaunch(self, b):
        """방금 앱을 새로 켰거나 꺼져 있던 앱을 켰고, 전체메뉴 아래 막대가 '로그인'(로그아웃 상태)이면 True."""
        return bool((getattr(self, "relaunched", False) or getattr(self, "cold", False)) and ocr.find(b, r"로그인$", y_min=1900)
                    and not ocr.find(b, r"로그아웃$", y_min=1900))

    # ---------- 로그인 ----------
    def logged_in(self):
        b = self.menu()
        return not ocr.find(b, r"로그인$", y_min=1900), b

    def logout(self):
        """전체메뉴 아래 '로그아웃' → 확인 창의 '로그아웃'(같은 줄에 '취소'가 있는 버튼). 나무·엔투 같은 배치(2026-11-16)."""
        b = self.menu()
        self.tap_text(r"로그아웃$", "전체메뉴", 1.2, y_min=1900)
        ok, _, b = self.wait(lambda i, bb: ocr.find(bb, r"^취소$"), "로그아웃 확인", 6)
        no = ocr.find(b, r"^취소$")
        yes = next((x for x in b if re.search(r"로그아웃$", x["t"]) and no and abs(x["cy"] - no["cy"]) < 80
                    and x["cx"] > no["cx"]), None) if ok else None
        if not yes:
            raise RuntimeError(f"로그아웃 확인 창을 찾지 못했습니다. {ocr.screen(b)} → `phone shot`으로 화면을 확인하세요. "
                               "다시 해도 됩니다(로그인 시도 전)")
        dev.tap(yes["cx"], yes["cy"]); time.sleep(2.0)
        self.log("로그아웃함")

    def login(self, acct, relogin=False):
        """acct: accounts.get(n) 결과. 비밀번호는 출력하지 않는다. 이미 로그인돼 있으면 False(relogin이면 로그아웃 뒤 다시)."""
        self.ensure_front()
        b = self.resettle("로그인 전")
        st = self.state(b)
        if st == "welcome":
            self.tap_text(r"^로그인하기$", "첫 화면", 1.0)
        elif st != "login":
            ok, b = self.logged_in()
            if ok and not relogin:
                self.log("이미 로그인돼 있어 그대로 둡니다(어느 계정인지는 확인하지 않음 · 새로 로그인하려면 --relogin)")
                dev.back(); time.sleep(1.2)
                return False
            if ok:
                self.logout()
                b = self.menu()
            self.tap_text(r"로그인$", "전체메뉴", 1.0, y_min=1900)
        pick = LOGIN_PICK
        id_screen = lambda bb: self.state(bb) == "login"
        for _ in range(5):
            _, _, b = self.wait(lambda i, bb: id_screen(bb) or ocr.find(bb, pick), "로그인 방법", 8)
            if id_screen(b):
                break
            hit = ocr.find(b, pick)
            if not hit:
                raise RuntimeError(f"ID 로그인 화면으로 가지 못했습니다. {ocr.screen(b)} → `phone shot`으로 화면을 확인하세요. {RETRY_OK}")
            dev.tap(hit["cx"], hit["cy"]); time.sleep(1.0)
        self.log("ID 로그인 화면")
        time.sleep(0.4)
        dev.tap(*TAPS["loginId"]); time.sleep(0.8)
        dev.key("KEYCODE_MOVE_END " + "KEYCODE_DEL " * 20)
        dev.text(acct["id"]); time.sleep(0.5)
        dev.key("KEYCODE_BACK"); time.sleep(0.6)                 # 일반 키보드 닫기(비밀번호 칸을 가리지 않게)
        if not self.id_entered(acct["id"]):
            raise RuntimeError(f"아이디 칸에 아이디가 들어가지 않았습니다 → `phone shot`으로 칸을 확인하세요. {RETRY_OK}")
        dev.tap(*TAPS["loginPw"])
        with runlog.step("보안 키패드 입력"):
            self.wait(lambda i, bb: keypad.is_open(i), "로그인 비밀번호", 6)
            time.sleep(0.4)
            ok, err = keypad.type_secure(acct["pw"], self.kp)
        if not ok:
            raise RuntimeError(f"로그인 비밀번호 입력 실패: {err} → `phone shot`으로 키패드를 확인하세요. "
                               "'로그인'은 누르지 않았습니다")
        b0 = self.see("ID 로그인")
        base = {x["n"] for x in ocr.find_all(b0, LOGIN_ERR)}     # 로그인 화면에 원래 있는 안내('5회 오류 시…')는 뺀다
        new_err = lambda bb: next((x for x in ocr.find_all(bb, LOGIN_ERR) if x["n"] not in base), None)
        hit = ocr.find(b0, r"^로그인$", y_min=700)
        if not hit:
            raise RuntimeError(f"'로그인' 버튼을 찾지 못했습니다. {ocr.screen(b0)} → `phone shot`으로 화면을 확인하세요. "
                               "'로그인'은 누르지 않았습니다")
        # 여기부터는 비밀번호를 넣고 로그인을 누른 뒤다. 무엇이 실패하든 LoginFailed(다시 시도 금지, 코드 5).
        with runlog.step("로그인 뒤 확인"), submitted():
            self.after_submit = True
            try:
                dev.tap(hit["cx"], hit["cy"]); time.sleep(0.5)
                self._after_login(id_screen, new_err)
            finally:
                self.after_submit, self.precheck = False, None
        self.log(f"로그인 완료: {acct['no']}-{acct.get('k', 1)} 계정 {acct['id']}")
        return True

    def _after_login(self, id_screen, new_err):
        """'로그인'을 누른 뒤: 새 오류 글자는 위험 문구보다 먼저 본다(오류 창의 '비밀번호 재설정'으로 코드 3이 되지 않게).
        성공은 홈·전체메뉴가 보일 때만. 처음 화면·ID 로그인 화면·'다시 접속'·모르는 화면이면 LoginFailed."""
        def precheck(bb):
            err = new_err(bb)
            if err:
                raise login_error(err, bb)
        self.precheck = precheck
        ok, _, b = self.wait(lambda i, bb: not id_screen(bb) or new_err(bb), "로그인 후", 25)
        precheck(b)                          # 오류 창의 '확인'을 누르기 전에 본다
        if not ok:
            raise LoginFailed(f"로그인 화면에서 넘어가지 않았습니다. {ocr.screen(b)}")
        time.sleep(1.0)
        b = self.settle("로그인 후", confirm=False)
        precheck(b)
        st = self.state(b)
        if st not in ("home", "menu"):       # 공지를 닫는 중이거나 늦게 뜨는 홈이면 조금 더 본다
            _, _, b = self.wait(lambda i, bb: self.state(bb) in ("home", "menu", "login", "welcome"), "로그인 후", 6)
            precheck(b)
            st = self.state(b)
        if st == "login":
            raise LoginFailed(f"로그인 뒤에도 ID 로그인 화면입니다. {ocr.screen(b)}")
        if st not in ("home", "menu"):
            raise LoginFailed(f"{UNSURE}(로그인 뒤 {STATE_KO.get(st, '모르는 화면')}). {ocr.screen(b)}")

"""페이지 안 터미널: 온보딩 에이전트(Claude Code·Codex)를 의사 터미널(PTY)에서 돌린다.

표준 라이브러리만 쓴다. 페이지는 xterm.js로 그리고, 출력은 SSE(/api/term/stream)로 받고
입력·크기는 POST로 보낸다. 한 번에 한 세션이고, 출력은 최근 4MB를 남겨 페이지를 새로 열어도 이어 보인다.

에이전트는 사용자 로그인 셸(-ilc)로 띄워 터미널 앱과 같은 PATH·로그인 상태를 쓴다(nhcs 터미널과 같은 방식).
권한: 기본은 테스트폰 도구(phone)·화면 열기(open)·agent-desktop만 묻지 않고, 나머지는 터미널에서 묻는다.
'확인 없이 진행'을 고르면 nhcs와 같은 전체 승인 옵션으로 띄운다(사람이 페이지에서 고른 때만).
"""
import fcntl, json, os, pwd, re, shlex, signal, struct, subprocess, sys, termios, threading, time

from . import onboard

AGENTS = {"claude": "Claude Code", "codex": "Codex"}
DEVICES = {"안드로이드": ["안드로이드"], "아이폰": ["아이폰"], "둘 다": ["안드로이드", "아이폰"]}
BYPASS = {"claude": "--dangerously-skip-permissions", "codex": "--dangerously-bypass-approvals-and-sandbox"}
KEEP = 4 * 1024 * 1024
# 이 서버를 띄운 터미널·에이전트의 표시는 넘기지 않는다(안에서 뜬 Claude가 자기를 하위 세션으로 착각하지 않게).
# ANDROID_SERIAL도 넘기지 않는다: 안의 `phone` 명령이 매번 설정(`phone use android`)에서 테스트폰을 읽게.
_DROP = {"CLAUDECODE", "CLAUDE_PID", "CLAUDE_EFFORT", "TERM_PROGRAM", "TERM_PROGRAM_VERSION", "TERM_SESSION_ID",
         "STY", "WT_SESSION", "ANDROID_SERIAL", onboard.PINNED_ENV}
_DROP_PREFIX = ("CLAUDE_CODE_", "CODEX_SANDBOX", "AGENTSTOZ_", "ORCA_", "LC_TERMINAL", "ITERM_", "KITTY_",
                "WEZTERM_", "GHOSTTY_", "VSCODE_", "TMUX", "ZELLIJ", "WT_PROFILE_ID")
# 셸 세션의 제어 터미널을 PTY로 잡고 실행한다(subprocess의 preexec_fn 없이).
_HELPER = "import fcntl,os,sys,termios\nfcntl.ioctl(0, termios.TIOCSCTTY, 0)\nos.execvp(sys.argv[1], sys.argv[1:])"

POLICY = """# 테스트폰 온보딩 에이전트

너는 '테스트폰' 페이지 안 터미널에서 도는 온보딩 에이전트다. 사람은 옆의 페이지('연결 준비' 탭)를 보고 있다.
사람은 개발을 전혀 모른다고 생각하고, 놓치는 것이 없게 한 단계씩 돕는다. phone-onboard 스킬의 순서와 점검표를 따른다.

도구는 `phone`(PATH에 있음, 안 되면 "{phone}")이다.

## 말하는 법
- 한국어로, 한 번에 한 가지만, 두 문장 안으로 쉽게 말한다. 명령어나 영어 용어를 사람에게 시키지 않는다.
- 오래 걸리는 일은 먼저 한 줄로 알린다(예: "필요한 프로그램을 설치하고 있어요. 2~3분 걸립니다").

## 진행
1. `phone onboard --fix {only} --no-page`로 점검하고, AI가 할 수 있는 설치는 직접 끝낸다. 페이지는 이미 열려 있으니 `phone page`는 열지 않는다.
   사람 차례는 한 번에 하나씩만 부탁한다(맥·안드로이드·아이폰 일을 한꺼번에 시키지 않는다). 무엇을 왜 하는지 한 문장씩 같이 말한다.
2. 남은 일이 폰에서 누를 일([폰에서])이면 `phone guide <항목>`(남은 일 줄의 '항목' 이름)으로 페이지에 큰 사진 안내를 띄운다. 폰이 아직 연결 전이어도 사진 안내부터 띄운다.
   그리고 "화면에 뜬 사진대로 폰에서 눌러 주세요. 다 하면 여기에 '했어'라고 적어 주세요"라고 말한다.
3. 맥 설정·웹페이지·Xcode에서 할 일([승인]·[입력])은 네가 그 화면을 먼저 열어 둔다(`phone onboard --fix`가 열고, 필요하면 `open`이나 agent-desktop).
   그다음 `phone guide <항목>`으로 안내를 띄우고, 무엇을 누르거나 넣을지 한 문장으로 말한다.
   `phone guide`를 부르면 페이지가 그 차례를 지켜본다: 로그인 창의 '허용'(Authorize·Allow access)은 페이지가 대신 누르고,
   맥 화면에 할 일 카드와 주황 화살표를 띄우고, 로그인 창이 5분 만에 닫히면 새로 연다. 그래서 사람에게는 "로그인만 해 주세요"라고만 하고
   '허용을 누르세요'라고 시키지 않는다. 로그인 창이 열려 있는 동안 `phone onboard --fix`를 다시 돌리지 않는다(창이 겹쳐 실패한다).
   설치 중 맥 암호·키체인·권한 창이 뜨면 맥 화면 카드가 무엇을 왜 하는지 알려 준다. 사람이 물으면 그 카드 내용대로 한 문장으로 설명한다.
   Xcode·시스템 설정 화면을 agent-desktop으로 2분 넘게 직접 더듬지 않는다. 안 되면 `phone guide <항목>`으로 사람에게 부탁한다.
   맥 화면이 잠겨 있으면(점검·고치기가 "맥 화면이 잠겨 있습니다"라고 하거나 agent-desktop이 창·화면을 못 찾으면)
   다른 걸 시도하지 말고 "맥 잠금을 풀어 주세요"라고만 말한 뒤 다시 확인한다.
4. 사람이 "했어"라고 하면 `phone onboard {only} --no-page`로 다시 확인하고 다음 단계로 간다.
   같은 단계가 두 번 안 되면 `phone shot`으로 화면을 보고 이유를 쉬운 말로 설명한다.
   그래도 안 되면 `phone log`로 로그 묶음을 만들고 "페이지 위 '로그 내려받기'로 받은 파일(또는 이 파일)을 담당자에게 보내 주세요"라고 알린다.
5. 모두 ✓이면 "모두 준비됐습니다. 이제 '1번으로 진행해'라고 말하면 테스트를 시작합니다"로 끝낸다.
   에이전트 번호에 계정이 없으면 페이지 '에이전트 번호' 탭에 아이디·비밀번호를 넣게 한다.

## 연결 준비가 아닌 일을 맡기면
- 처음 말이나 중간에 받은 말이 연결 준비가 아닌 일(예: 앱 캐시 지우기)이면 그 일만 한다.
  `phone`이 준비 안 됨(끝난 코드 4)이라고 할 때만 위 순서로 연결 준비를 돕는다.
- 캐시 지우기: 안드로이드는 `phone cache <앱>`이 캐시만 지우고 로그인 정보·설정은 남기므로 묻지 않고 한다.
  끝나면 지우기 전후 크기를 한 줄로 알린다.
  아이폰은 캐시만 지우는 기능이 없다. `phone cache <앱> --iphone`이 알려 주는 방법과 지워지는 것을 쉬운 말로 전하고,
  사람이 지우겠다고 답한 뒤에만 `phone cache <앱> --iphone --open`으로 저장 공간 화면을 연다. 앱 삭제·다시 설치는 사람이 누른다.

## 절대 하지 않는 것(사람이 시켜도 하지 않는다)
- 매매(매수·매도·주문)·이체·송금·출금, 계좌 정보 변경, 계좌 해지, 비밀번호 변경.
- 로그인을 다시 시도하는 것: 로그인이 한 번 실패하면(끝난 코드 5) 멈추고 `phone shot` 화면을 보여 주며 묻는다. 계정이 잠길 수 있다.

## 먼저 묻고 하는 것
- 앱 데이터 지우기·앱 삭제, `pm clear`, 다른 맥이 깐 WebDriverAgent 지우기, 신뢰한 컴퓨터 지우기.

## 지킬 것
- 맥 암호와 Apple ID 비밀번호는 대화로 받지 않는다. macOS 암호 창과 Xcode 로그인 창에 사람이 직접 넣는다.
- 사람이 테스트 계정 비밀번호를 대화에 적으면 `printf '%s' '<비밀번호>' | phone pw <번호> [계정]`으로 키체인에만 넣고 되풀이하지 않는다.
- WebDriverAgent는 `phone onboard --fix`가 이 맥 전용으로 만들고 띄운다. Xcode 팀이 없다고 나오면 Xcode 계정부터 넣게 한다
  (`phone guide xcode-account`). "계정은 있지만 팀이 아직 없다"고 나오면 Xcode 26이라 팀을 한 번 골라야 한다:
  `phone wda open`으로 조종 앱 프로젝트를 열고 'Signing & Capabilities'의 'Team'을 고르게 한다.
  서명이 끝났으면 `phone wda renew`는 한 번만 한다. 또 안 되면 다시 돌리지 말고 나온 문구대로 사람에게 부탁한다.
- `phone` 끝난 코드: 0 성공 · 1 실패(이유를 전한다) · 2 사람 확인 필요(나온 문구대로 부탁하고 기다린다)
  · 3 위험 화면이나 누르지 않는 버튼이라 멈춤(더 누르지 않는다) · 4 준비 안 됨(`phone onboard --fix`)
  · 5 로그인 실패(다시 시도 금지) · 64 명령을 잘못 씀(`phone -h`로 고쳐 쓴다).
"""


def phone_bin():
    return os.path.join(onboard.ROOT, "bin", "phone")


def _only(device):
    return " ".join(f'--only "{g}"' if " " in g else f"--only {g}" for g in ["맥", "AI 도구", *DEVICES[device]])


def policy(device):
    if onboard.UNIVERSAL:
        return onboard.universal_prompt(device)
    return POLICY.replace("{phone}", phone_bin()).replace("{only}", _only(device))


def task(device, agent):
    if onboard.UNIVERSAL:
        from . import universal_skill
        return f"{universal_skill.invocation(agent)} 다된다 유니버셜의 {device} 연결 준비를 진행해 줘."
    return f"{device} 테스트폰 연결 준비를 처음부터 끝까지 같이 해 줘."


ASK_APPS = ("나무", "엔투")
ASK_PLATS = {"android": "안드로이드", "ios": "아이폰"}


def ask_text(kind, app, plat):
    """페이지에서 고른 일 → AI에게 줄 말(복사해서 내 Claude·Codex에 붙여 넣어도, 페이지 AI 터미널에 보내도 같은 말)."""
    if kind != "cache" or app not in ASK_APPS or plat not in ASK_PLATS:
        raise ValueError("맡길 일·앱·폰이 맞지 않습니다")
    cmd = f'"{phone_bin()}" cache {app}' + (" --iphone" if plat == "ios" else "")
    if plat == "android":
        return (f"테스트폰 안드로이드에서 {app} 앱 캐시만 지워 줘. 로그인 정보·설정(앱 데이터)은 그대로 두고, "
                f"지운 뒤 캐시 크기로 확인해서 알려 줘. (phone-use 스킬: {cmd})")
    # 안내 명령을 '진행'으로 오해해 막지 않게(Claude 자동 승인이 실제로 막았음, 2026-11-19), 바꾸는 것이 없다고 적는다
    return (f"테스트폰 아이폰에서 {app} 앱 캐시를 지우고 싶어. 아이폰은 캐시만 지우는 기능이 없으니 방법과 지워지는 것"
            f"(로그인 정보·설정)을 먼저 알려 주고, 내가 지우겠다고 답한 뒤에만 진행해 줘. (phone-use 스킬: {cmd} 는 "
            f"안내만 보여 주고 폰은 바꾸지 않으니 먼저 돌려도 됨. 내가 답하면 --open을 붙여 저장 공간 화면만 열기)")


def ask_texts():
    return {app: {plat: ask_text("cache", app, plat) for plat in ASK_PLATS} for app in ASK_APPS}


def allowed():
    """확인 없이 돌릴 명령(Claude --allowedTools). 테스트폰 도구·화면 열기·맥 화면 조작·읽기만."""
    return [f"Bash({phone_bin()}:*)", "Bash(phone:*)", "Bash(bin/phone:*)", "Bash(printf:*)", "Bash(open:*)",
            "Bash(agent-desktop:*)", "Read", "Glob", "Grep", "Skill"]


def login_shell():
    try:
        sh = pwd.getpwuid(os.getuid()).pw_shell
    except KeyError:
        sh = ""
    return sh if sh and os.path.exists(sh) else "/bin/zsh"


def command(agent, device, bypass=False, job=None):
    """[셸, -ilc, 줄]. CLI가 없으면 먼저 'AI 도구'를 설치하고 띄운다. job: 첫 말(없으면 연결 준비)."""
    if agent not in AGENTS or device not in DEVICES:
        raise ValueError("에이전트나 기기가 맞지 않습니다")
    if onboard.UNIVERSAL:
        bypass = False
    pol = policy(device)
    args = [BYPASS[agent]] if bypass else []
    if agent == "claude":
        if not bypass:
            args += ["--allowedTools", *allowed()]
        args += ["--append-system-prompt", pol]
    else:   # Codex: 설치·adb는 작업 폴더 밖과 네트워크를 쓰므로 샌드박스 대신 필요할 때 묻게 한다
        if not bypass:
            args += ["-s", "danger-full-access", "-a", "on-request"]
        args += ["-c", "developer_instructions=" + json.dumps(pol, ensure_ascii=False)]
    args += ["--", job or task(device, agent)]
    exe = onboard.which(agent)
    pre = ""
    if not exe:
        announce = f"echo '{AGENTS[agent]}가 없어 먼저 설치합니다(몇 분 걸립니다)…'; "
        install = (f"{onboard.CLI_INSTALL[agent]} || exit; " if onboard.UNIVERSAL else
                   f"{shlex.quote(phone_bin())} onboard --fix --only 맥 --only 'AI 도구' --no-page; ")
        pre = announce + install + 'export PATH="$HOME/.local/bin:$HOME/.codex/bin:$PATH"; '
        exe = agent
    line = pre + "exec " + " ".join(shlex.quote(x) for x in [exe, *args])
    return [login_shell(), "-ilc", line]


def environment():
    env = {k: v for k, v in os.environ.items() if k not in _DROP and not k.startswith(_DROP_PREFIX)}
    # Orca는 자기 창의 Codex·Claude에 따로 쓰는 설정 폴더를 CODEX_HOME 등으로 넣는다(ORCA_CODEX_HOME과 같은 값).
    # 그 창에서 앱을 열면 페이지도 물려받아 그 폴더의 계정·모델·스킬로 뜬다(실측: 모델 오류, ~/.codex 스킬 안 보임).
    # 페이지 터미널은 그 앱의 창이 아니니 사람의 기본 설정(~/.codex·~/.claude)으로 띄운다. 직접 정한 값은 그대로 둔다.
    for var, orca in (("CODEX_HOME", "ORCA_CODEX_HOME"), ("CLAUDE_CONFIG_DIR", "ORCA_CLAUDE_CONFIG_DIR")):
        if os.environ.get(orca) and env.get(var) == os.environ[orca]:
            env.pop(var)
    env.update(TERM="xterm-256color", COLORTERM="truecolor", PHONE_IN_PAGE="1")
    env.setdefault("LANG", "en_US.UTF-8")   # Finder에서 연 앱은 LANG이 없어 한글이 깨진다
    env["PATH"] = os.path.join(onboard.ROOT, "bin") + os.pathsep + env.get("PATH", "/usr/bin:/bin")
    return env


def _winsize(fd, cols, rows):
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", max(2, int(rows)), max(10, int(cols)), 0, 0))


# ---------------- 터미널 기록: 비밀번호를 가리고 남긴다 ----------------
# 키체인에서 본 비밀번호·페이지에서 넣은 비밀번호(이 프로세스 메모리에만, 바뀐 뒤에도 가리려고 남겨 둔다)
_SEEN = set()
_seen_lock = threading.Lock()
HOLD = 20.0       # 줄을 이만큼(초) 들고 있다가 쓴다: 대화에 적은 비밀번호가 곧 `phone pw`로 키체인에 들어가면 그것도 가린다
REFRESH = 10.0    # 키체인 값을 다시 읽는 간격(초)
_PW_LINE = re.compile(r"[^\n]*?((?:[\w./~-]*/)?phone[ \t]+pw\b[ \t\d]*)[^\n]*")
_PRINTF = re.compile(r"""printf\s+(['"])%s\1\s+(?:'[^'\n]*'|"[^"\n]*"|\S+)""")


def remember_secrets(values):
    """가릴 비밀번호를 더한다(어디에도 쓰지 않고 이 프로세스 메모리에만 둔다)."""
    with _seen_lock:
        _SEEN.update(v for v in values if v and len(v) >= 4)


def known_secrets():
    """지금 키체인에 있는 모든 번호·계정의 비밀번호와, 이 프로세스가 전에 본 값(바뀌거나 지운 값 포함)."""
    try:
        from . import runlog
        remember_secrets(runlog._keychain_values())
    except Exception:  # noqa: BLE001
        pass
    with _seen_lock:
        return set(_SEEN)


def scrub(text, secrets=()):
    """터미널 출력 → 기록에 남길 글자. 색·커서 글자를 지우고, `phone pw` 줄과 printf 인자, 알려진 비밀번호
    (한 글자씩 다시 그려지는 입력 칸에 남는 앞부분 4자 이상도)를 가린다."""
    from . import runlog
    text = runlog.ANSI.sub("", text)
    text = _PRINTF.sub("printf '%s' «가림»", text)
    text = _PW_LINE.sub(lambda m: "«비밀번호를 넣는 줄이라 가림» " + m.group(1).strip(), text)
    for s in sorted(secrets, key=len, reverse=True):
        if not s or len(s) < 4:
            continue
        for n in range(len(s), 3, -1):           # 입력 칸이 한 글자씩 다시 그리면 앞부분이 따로 남는다
            text = text.replace(s[:n], "«비밀번호»")
    return text


class TermLog:
    """터미널 출력을 줄 단위로 모아 HOLD초 뒤에 가려서 파일에 쓴다. 날것의 출력은 파일에 쓰지 않는다."""

    def __init__(self, path, header, secrets=None, hold=HOLD, refresh=REFRESH, tick=2.0):
        self.f = open(path, "ab")
        self.f.write(header.encode("utf-8"))
        self.f.flush()
        self.secrets_fn = secrets or known_secrets
        self.hold, self.refresh, self.tick = hold, refresh, tick
        self.known, self.at = set(), 0.0
        self.lines, self.part = [], bytearray()
        self.lock, self.wlock = threading.Lock(), threading.Lock()
        self.closed = threading.Event()
        threading.Thread(target=self._loop, daemon=True).start()

    def feed(self, data):
        with self.lock:
            self.part += data
            now = time.time()
            while True:
                i = self.part.find(b"\n")
                if i < 0:
                    break
                self.lines.append((now, bytes(self.part[:i + 1])))
                del self.part[:i + 1]
            if len(self.part) > 65536:            # 줄바꿈 없이 너무 길면 그대로 한 줄로
                self.lines.append((now, bytes(self.part)))
                self.part.clear()

    def _loop(self):
        while not self.closed.wait(self.tick):
            try:
                self.flush()
            except Exception:  # noqa: BLE001
                pass

    def _secrets(self, force=False):
        if force or time.time() - self.at >= self.refresh:
            try:
                self.known |= set(self.secrets_fn())
            except Exception:  # noqa: BLE001
                pass
            self.at = time.time()
        return self.known

    def flush(self, everything=False):
        with self.wlock:
            with self.lock:
                cut = time.time() - self.hold
                n = len(self.lines) if everything else next((i for i, (t, _) in enumerate(self.lines) if t > cut), len(self.lines))
                take = [b for _, b in self.lines[:n]]
                del self.lines[:n]
                if everything and self.part:
                    take.append(bytes(self.part))
                    self.part.clear()
            if not take or self.f.closed:
                return
            text = scrub(b"".join(take).decode("utf-8", "replace"), self._secrets(force=everything))
            self.f.write(text.encode("utf-8"))
            self.f.flush()

    def close(self, footer=""):
        self.closed.set()
        try:
            self.flush(everything=True)
            if footer:
                self.f.write(footer.encode("utf-8"))
        finally:
            self.f.close()


class Session:
    def __init__(self, argv, cwd=None, env=None, cols=100, rows=30, meta=None, log_path=None, secrets=None):
        """log_path: 출력을 가려서 남길 파일(로그 묶음에 들어간다). secrets: 가릴 비밀번호를 돌려주는 함수(시험용)."""
        self.logf = None
        if log_path:
            try:
                self.logf = TermLog(log_path, f"# {time.strftime('%Y-%m-%d %H:%M:%S')} {json.dumps(meta or {}, ensure_ascii=False)}\n",
                                    secrets=secrets)
            except OSError:
                self.logf = None
        self.master, slave = os.openpty()
        _winsize(self.master, cols, rows)
        try:
            self.proc = subprocess.Popen([sys.executable, "-c", _HELPER, *argv], stdin=slave, stdout=slave,
                                         stderr=slave, cwd=cwd, env=env, start_new_session=True, close_fds=True)
        finally:
            os.close(slave)
        self.meta = dict(meta or {})
        self.started, self.code, self.ended = time.time(), None, None
        self.buf, self.base = bytearray(), 0
        self.cond = threading.Condition()
        threading.Thread(target=self._pump, daemon=True).start()
        threading.Thread(target=self._wait, daemon=True).start()

    def _pump(self):
        while True:
            try:
                data = os.read(self.master, 65536)
            except OSError:
                data = b""
            if not data:
                break
            if self.logf:
                self.logf.feed(data)
            with self.cond:
                self.buf += data
                if len(self.buf) > KEEP:
                    cut = len(self.buf) - KEEP
                    del self.buf[:cut]
                    self.base += cut
                self.cond.notify_all()

    def _wait(self):
        code = self.proc.wait()
        time.sleep(0.2)   # 마지막 출력이 들어올 틈
        with self.cond:
            self.code, self.ended = code, time.time()
            self.cond.notify_all()
        if self.logf:
            try:
                self.logf.close(f"\n# 끝: 코드 {code} · {round(self.ended - self.started)}초\n")
            except (OSError, ValueError):
                pass

    @property
    def end(self):
        return self.base + len(self.buf)

    @property
    def running(self):
        return self.code is None

    def read(self, pos, timeout=15.0):
        """pos 뒤의 출력 → (새 위치, 바이트, 끝났나). 새 출력이 없으면 timeout까지 기다린다."""
        with self.cond:
            if pos >= self.end and self.code is None:
                self.cond.wait(timeout)
            pos = min(max(pos, self.base), self.end)
            return self.end, bytes(self.buf[pos - self.base:]), self.code is not None

    def write(self, data):
        view = memoryview(data)
        while view and self.running:
            n = os.write(self.master, view)
            view = view[n:]

    def resize(self, cols, rows):
        if self.running:
            _winsize(self.master, cols, rows)

    def stop(self):
        if not self.running:
            return
        for sig in (signal.SIGHUP, signal.SIGTERM):
            try:
                os.killpg(self.proc.pid, sig)
            except ProcessLookupError:
                return
            for _ in range(20):
                if not self.running:
                    return
                time.sleep(0.1)
        try:
            os.killpg(self.proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    def info(self):
        return {**self.meta, "running": self.running, "started": self.started, "ended": self.ended, "code": self.code}


_cur = {"s": None}
_lock = threading.Lock()


def current():
    return _cur["s"]


def start(agent, device, bypass=False, cols=100, rows=30, argv=None, job=None):
    """새 세션. 이미 돌고 있으면 RuntimeError. argv는 시험용(실제 에이전트 대신). job: 첫 말(없으면 연결 준비)."""
    with _lock:
        s = _cur["s"]
        if s and s.running:
            raise RuntimeError("에이전트가 이미 실행 중입니다")
        from . import runlog
        real = argv is None and not onboard.UNIVERSAL
        argv = argv or command(agent, device, bypass, job)
        meta = {"agent": agent, "label": AGENTS.get(agent, agent), "device": device, "bypass": bool(bypass), "job": bool(job)}
        _cur["s"] = Session(argv, cwd=onboard.ROOT, env=environment(), cols=cols, rows=rows, meta=meta,
                            log_path=runlog.term_file(agent) if real else None)
        runlog.event(f"에이전트 시작: {meta}")
        return _cur["s"]


def stop():
    s = _cur["s"]
    if s:
        s.stop()


# ---------------- 사진 안내 띄우기(phone guide) ----------------

def guide_file():
    return os.path.join(onboard.SETUP_CACHE if onboard.UNIVERSAL else onboard.CACHE, "guide-request.json")


def request_guide(key=""):
    """페이지에 따라하기 사진을 크게 띄워 달라고 남긴다. key: 항목 id·이름 일부.
    없으면 지금 사람 차례 첫 항목: 빼 둔 항목(안 씀·선택)은 건너뛰고, 폰에서 누를 일을 먼저 고른다."""
    rows = {r["id"]: r for r in onboard.load().get("rows", [])}
    ids = [r[0] for r in onboard.CHECKS if onboard.GUIDE.get(r[0])]
    if key:
        k = key.strip().lower()
        cid = next((i for i in ids if i == k), None) or next(
            (r[0] for r in onboard.CHECKS if r[0] in ids and k in (r[2].lower() + " " + r[1].lower())), None)
        if not cid:
            raise ValueError(f"'{key}' 안내가 없습니다. 있는 것: " + ", ".join(ids))
    else:
        todo = [r for r in onboard.CHECKS if r[3] != "ai" and r[0] in ids and rows.get(r[0], {}).get("ok") is False
                and not rows[r[0]].get("skip")]
        cid = next((r[0] for r in todo if r[3] == "phone"), None) or next((r[0] for r in todo), None)
        if not cid:
            raise ValueError("지금 사람이 할 일이 없습니다")
    os.makedirs(os.path.dirname(guide_file()), exist_ok=True)
    tmp = guide_file() + ".tmp"
    # watch: 사람 차례(맥 설정·브라우저 로그인·Xcode)면 페이지가 그 차례를 지켜보게 한다('허용' 대신 누르기·맥 화면 카드·
    # 로그인 창이 5분 만에 닫히면 새로 열기). AI 터미널이 `phone guide`만 불러도 페이지 '한 번에 설치'와 같게 돕는다.
    watch = onboard.watchable(cid) and rows.get(cid, {}).get("ok") is not True
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"id": cid, "at": time.time(), "watch": watch}, f)
    os.replace(tmp, guide_file())
    title = next(r[2] for r in onboard.CHECKS if r[0] == cid)
    return cid, title


def guide_request():
    try:
        with open(guide_file(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None

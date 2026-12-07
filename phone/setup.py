"""이 맥에 설치: 어느 폴더에서 AI를 열어도 테스트폰 스킬을 쓰게 하고, 페이지를 여는 앱 아이콘을 만든다.

표준 라이브러리만 쓴다(파이썬 작업 환경 없이 처음 맥에서도 돈다).
폴더를 통째로 다른 맥에 복사했거나 다른 곳으로 옮겼으면 `phone setup`을 다시 실행하면 된다.

  전역 스킬  ~/.claude/skills/<이름>/SKILL.md (Claude), ~/.codex/skills/<이름>/SKILL.md (Codex)
             프로젝트 스킬을 복사하고 `bin/phone`을 이 맥의 절대 경로로 바꾼다.
             스크립트가 있는 스킬(scripts/)은 복사하지 않고 `<스킬 스크립트 폴더>`를 이 폴더의
             .claude/skills/<이름>/scripts 절대 경로로 바꾼다(원본 하나만 고치면 된다).
             Codex 설치본은 ~/.agents/skills/<이름>에도 링크를 건다(CODEX_HOME을 바꿔 띄우는 앱에서도 보이게).
  앱 아이콘  ~/Applications/테스트폰.app — 누르면 `phone page 프로필`(떠 있으면 그 페이지를 다시 연다)
             배포 앱(DMG)에서 깐 도구(폴더에 BUNDLED 표시)는 그 앱이 아이콘이라 따로 만들지 않는다.

표시(MARK)가 있는 것만 덮어쓴다. 같은 이름의 다른 스킬·앱은 건드리지 않고 알린다.
"""
import os, shutil, subprocess, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = os.path.expanduser("~")
SKILLS = ("phone-use", "phone-onboard", "phone-skill", "new-account-complete-sales")
# (전역 폴더, 프로젝트 원본 폴더)
TARGETS = ((".claude/skills", ".claude/skills"), (".codex/skills", ".agents/skills"))
APP_NAME = "테스트폰.app"
APP_TAB = "profiles"  # 셸 로캘과 상관없게 영문 탭 이름(cli.TABS)
MARK = "phone-setup-root:"
SCRIPTS = "<스킬 스크립트 폴더>"  # 스킬 본문에서 이 폴더의 .claude/skills/<이름>/scripts 로 바뀌는 자리
BUNDLED = "BUNDLED"  # 배포 앱이 도구를 풀어 놓은 폴더 표시(app/build.sh가 넣는다)


# Codex는 CODEX_HOME/skills와 ~/.agents/skills를 함께 읽는다. Orca처럼 CODEX_HOME을 자기 폴더로 바꿔 Codex를 띄우는
# 앱에서는 ~/.codex/skills가 안 보이므로, ~/.agents/skills/<이름>에 ~/.codex/skills/<이름>을 가리키는 링크를 둔다.
# 같은 폴더라 보통 Codex 목록에는 한 번만 실린다(Codex 0.169 실측. 복사본을 두면 두 번 실린다).
AGENTS_LINKS = ".agents/skills"
CODEX_SKILLS = ".codex/skills"


def agents_link(name, home=HOME):
    """(링크 경로, 상태). 'ok' 이미 있음 · 'missing' 없음 · 'other' 같은 이름의 다른 것(건드리지 않는다)."""
    link = os.path.join(home, AGENTS_LINKS, name)
    if os.path.islink(link):
        return link, ("ok" if os.readlink(link) == os.path.join(home, CODEX_SKILLS, name) else "other")
    return link, ("other" if os.path.exists(link) else "missing")


def ensure_agents_link(name, home=HOME):
    """링크를 만든다(없을 때만). 결과 한 줄, 할 일이 없으면 ''."""
    link, state = agents_link(name, home)
    if state == "ok":
        return ""
    if state == "other":
        return f"· ~/{AGENTS_LINKS}/{name}: 같은 이름의 다른 스킬이 있어 그대로 둡니다"
    os.makedirs(os.path.dirname(link), exist_ok=True)
    os.symlink(os.path.join(home, CODEX_SKILLS, name), link)
    return f"· ~/{AGENTS_LINKS}/{name} → ~/{CODEX_SKILLS}/{name} 링크(Codex가 다른 폴더(CODEX_HOME)를 써도 보이게)"


def _codex_installed(name, home=HOME):
    """~/.codex/skills/<이름>이 테스트폰 설치본인가(남의 스킬이면 링크도 걸지 않는다)."""
    return bool(_owner(os.path.join(home, CODEX_SKILLS, name, "SKILL.md")))


def bundled(root=ROOT):
    return os.path.exists(os.path.join(root, BUNDLED))


def phone_bin(root=ROOT):
    return os.path.join(root, "bin", "phone")


def scripts_dir(name, root=ROOT):
    return os.path.join(root, ".claude", "skills", name, "scripts")


def skill_text(src, root=ROOT, name=None):
    """프로젝트 스킬 → 전역 설치본. 앞머리(---) 바로 뒤에 표시와 이 맥의 도구 경로를 넣는다.
    name을 주면 본문의 `<스킬 스크립트 폴더>`를 그 스킬의 scripts 절대 경로로 바꾼다."""
    exe = phone_bin(root)
    body = src.replace("`bin/phone", f"`{exe}")
    if name:
        body = body.replace(SCRIPTS, scripts_dir(name, root))
    head = (f"<!-- {MARK} {root} — `phone setup`이 만든 전역 설치본. 원본은 이 폴더의 스킬이고, "
            f"고치려면 원본을 고친 뒤 `phone setup`을 다시 실행한다. -->\n\n"
            f"> 이 맥의 도구: `{exe}` (경로에 빈칸이 있으면 따옴표로 감싼다). "
            f"아래의 `phone …` 명령은 모두 이 경로로 실행한다. "
            f"맥 화면 조작이 필요하면 `{os.path.join(root, '.claude/skills/agent-desktop/SKILL.md')}`를 읽는다.\n")
    if body.startswith("---\n"):
        end = body.index("\n---\n", 4) + 5
        return body[:end] + "\n" + head + body[end:]
    return head + "\n" + body


def _owner(path):
    """설치본의 표시에 적힌 폴더. 표시가 없으면 None(남의 것), 파일이 없으면 ''."""
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError:
        return ""
    i = text.find(MARK)
    if i < 0:
        return None
    return text[i + len(MARK):].split("—", 1)[0].strip()


def _app_dir(home):
    return os.path.join(home, "Applications", APP_NAME)


def _app_owner(home):
    app = _app_dir(home)
    if not os.path.exists(app):
        return ""
    try:
        with open(os.path.join(app, "Contents", "Resources", "phone-root.txt"), encoding="utf-8") as f:
            return f.read().strip()
    except FileNotFoundError:
        return None


def version(root=ROOT):
    """배포 앱 VERSION의 빌드 번호(날짜.순번)를 비교할 수 있는 튜플로. 개발 폴더(VERSION 없음)는 None.
    예: '1.0.0 (20261117.3 · f14bf62)' → (20261117, 3)"""
    import re
    try:
        with open(os.path.join(root, "VERSION"), encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return None
    m = re.search(r"\((\d+)(?:\.(\d+))?", text)
    return (int(m.group(1)), int(m.group(2) or 0)) if m else None


def yields_to(owner, root=ROOT):
    """전역 스킬이 다른 도구(owner) 것일 때 그대로 둘지. 그 도구가 살아 있고,
    배포 앱이 깐 것인데 이쪽이 개발 사본이거나, 둘 다 앱 것이고 그쪽 VERSION이 같거나 더 새것이면 둔다."""
    if not owner or owner == root or not os.path.exists(phone_bin(owner)):
        return False
    if not bundled(owner):
        return False
    if not bundled(root):
        return True
    mine, theirs = version(root), version(owner)
    return bool(theirs and (not mine or theirs >= mine))


def status(root=ROOT, home=HOME):
    """(모두 됐나, 설명). 다른 폴더를 가리키거나(복사·이동 뒤) 원본 스킬이 바뀌었으면(옛 버전) 안 된 것으로 본다.
    배포 앱이 깐 같은 버전 이상의 전역 스킬은 됐다고 본다(개발 사본이 덮어쓰지 않는다)."""
    bad, yielded = [], False
    for gdir, sdir in TARGETS:
        for name in SKILLS:
            dst = os.path.join(home, gdir, name, "SKILL.md")
            owner = _owner(dst)
            if owner != root:
                if yields_to(owner, root):
                    yielded = True
                    continue
                bad.append(f"~/{gdir}/{name}")
                continue
            try:
                with open(os.path.join(root, sdir, name, "SKILL.md"), encoding="utf-8") as f:
                    want = skill_text(f.read(), root, name)
                with open(dst, encoding="utf-8") as f:
                    if f.read() != want:
                        bad.append(f"~/{gdir}/{name}(옛 버전)")
            except FileNotFoundError:
                pass
    bad += [f"~/{AGENTS_LINKS}/{name}(Codex 링크)" for name in SKILLS
            if _codex_installed(name, home) and agents_link(name, home)[1] == "missing"]
    if not bundled(root) and not yielded and _app_owner(home) != root:
        bad.append(f"~/Applications/{APP_NAME}")
    if not bad:
        return True, ("설치한 '테스트폰' 앱의 전역 스킬을 씁니다" if yielded else
                      f"전역 스킬 {len(SKILLS) * len(TARGETS)}개 · 앱 아이콘 '{APP_NAME[:-4]}'")
    return False, f"이 맥에 설치가 필요합니다({len(bad)}곳) — AI가 1분 안에 합니다 · " + ", ".join(bad)


def app_script(root=ROOT):
    """AppleScript 본문. 로그인 셸(-l)로 실행해 터미널과 같은 PATH(Homebrew 등)에서 점검이 돈다.
    실패하면 이유를 창으로 보여 준다."""
    exe = phone_bin(root).replace("\\", "\\\\").replace('"', '\\"')
    return (f'set cmd to "exec " & quoted form of "{exe}" & " page {APP_TAB}"\n'
            f'try\n  do shell script "/bin/zsh -lc " & quoted form of cmd\n'
            f'on error msg\n  display dialog "테스트폰 페이지를 열지 못했습니다." & return & return & msg '
            f'buttons {{"확인"}} default button 1 with icon caution\nend try\n')


def _write_app(root, home):
    app = _app_dir(home)
    script = app_script(root)
    os.makedirs(os.path.dirname(app), exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "main.applescript")
        with open(src, "w", encoding="utf-8") as f:
            f.write(script)
        new = os.path.join(tmp, APP_NAME)
        p = subprocess.run(["osacompile", "-o", new, src], capture_output=True, text=True)
        if p.returncode != 0:
            raise RuntimeError("앱 아이콘을 만들지 못했습니다: " + (p.stderr or p.stdout).strip()[-200:])
        with open(os.path.join(new, "Contents", "Resources", "phone-root.txt"), "w", encoding="utf-8") as f:
            f.write(root + "\n")
        if os.path.exists(app):
            shutil.rmtree(app)
        shutil.move(new, app)
    # 새로 만든 앱은 Spotlight 색인이 늦을 수 있어 바로 올린다(실패해도 앱은 쓸 수 있다).
    subprocess.run(["mdimport", app], capture_output=True)


def install(root=ROOT, home=HOME, make_app=True, force=True, names=None):
    """설치하고 한 줄씩 결과를 돌려준다. 남의 스킬·앱은 덮어쓰지 않는다.
    force=False(연결 준비·페이지가 저절로 부를 때): 배포 앱이 깐 같은 버전 이상의 전역 스킬은 그대로 둔다.
    `phone setup`을 직접 부르면(force=True) 이 폴더로 바꾼다.
    names: 이 스킬들만 설치한다(나머지 스킬의 설치 폴더는 그대로 둔다)."""
    out, yielded = [], False
    for gdir, sdir in TARGETS:
        for name in SKILLS:
            if names and name not in names:
                continue
            src = os.path.join(root, sdir, name, "SKILL.md")
            dst = os.path.join(home, gdir, name, "SKILL.md")
            if not os.path.exists(src):
                out.append(f"✗ 원본 없음: {os.path.relpath(src, root)}")
                continue
            owner = _owner(dst)
            if owner is None:
                out.append(f"✗ ~/{gdir}/{name}: 같은 이름의 다른 스킬이 있어 그대로 둡니다")
                continue
            if not force and owner != root and yields_to(owner, root):
                yielded = True
                out.append(f"· ~/{gdir}/{name}: 설치한 '테스트폰' 앱의 것을 그대로 씁니다(이 폴더로 바꾸려면 `phone setup`)")
                continue
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(src, encoding="utf-8") as f:
                text = skill_text(f.read(), root, name)
            with open(dst, "w", encoding="utf-8") as f:
                f.write(text)
            out.append(f"✓ ~/{gdir}/{name}")
    for name in SKILLS:   # 앱이 깐 설치본을 그대로 쓸 때도 링크는 건다
        if (not names or name in names) and _codex_installed(name, home):
            line = ensure_agents_link(name, home)
            if line:
                out.append(line)
    if make_app and yielded:
        pass
    elif make_app and bundled(root):
        out.append(f"✓ 앱 아이콘: 설치한 '{APP_NAME[:-4]}' 앱을 씁니다")
    elif make_app:
        if _app_owner(home) is None:
            out.append(f"✗ ~/Applications/{APP_NAME}: 같은 이름의 다른 앱이 있어 그대로 둡니다")
        else:
            _write_app(root, home)
            out.append(f"✓ ~/Applications/{APP_NAME} (Spotlight에서 '{APP_NAME[:-4]}' → 에이전트 번호 페이지)")
    return out

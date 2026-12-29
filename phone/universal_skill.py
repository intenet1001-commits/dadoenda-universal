"""Install the Universal connection skill in each local agent's user directory."""

from pathlib import Path
import shlex
import tempfile


NAME = "dadoenda-universal"
TARGETS = {"claude": ".claude", "codex": ".agents"}
LABELS = {"claude": "Claude Code", "codex": "Codex"}
MARK = "<!-- dadoenda-universal:installed -->"
ROOT = Path(__file__).resolve().parent.parent


def source():
    return ROOT / "phone" / "skills" / NAME / "SKILL.md"


def command():
    return "env PHONE_UNIVERSAL_SETUP=1 " + shlex.quote(str(ROOT / "bin" / "phone"))


def invocation(agent):
    return ("/" if agent == "claude" else "$") + NAME


def _target(agent):
    return Path.home() / TARGETS[agent] / "skills" / NAME / "SKILL.md"


def _render():
    try:
        front, body = source().read_text(encoding="utf-8").split("\n---\n", 1)
    except (OSError, ValueError) as error:
        raise RuntimeError("앱에 포함된 유니버셜 스킬을 읽을 수 없습니다. 앱을 다시 빌드해 주세요.") from error
    return f"{front}\n---\n\n{MARK}\n\n> 이 Mac의 연결 준비 도구는 `{command()}`입니다.\n{body}"


def _read(path):
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None


def status():
    try:
        expected = _render()
        pending = [LABELS[agent] for agent in TARGETS if _read(_target(agent)) != expected]
    except (OSError, UnicodeError, RuntimeError) as error:
        return False, str(error)
    if pending:
        return False, f"{'·'.join(pending)}에 유니버셜 스킬 설치가 필요합니다"
    return True, "Claude Code·Codex 스킬 설치됨"


def install(agent=None):
    expected = _render()
    problems = []
    for key in (agent,) if agent else TARGETS:
        path = _target(key)
        try:
            current = _read(path)
            if current == expected:
                continue
            if path.is_symlink() or path.parent.is_symlink() or (current is not None and MARK not in current.splitlines()):
                problems.append(f"{LABELS[key]}에 같은 이름의 스킬이 있습니다 ({path})")
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=path.parent) as staging:
                staged = Path(staging) / path.name
                staged.write_text(expected, encoding="utf-8")
                staged.replace(path)
        except (OSError, UnicodeError) as error:
            problems.append(f"{LABELS[key]} 스킬 설치 실패 ({error})")
    if problems:
        raise RuntimeError(" · ".join(problems))
    return f"{LABELS[agent]} 스킬 설치됨" if agent else "Claude Code·Codex 스킬 설치됨"

"""Universal 대시보드가 쓰는 연결 준비 서버를 설치나 실기기 없이 확인한다."""
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from phone import cli, ios, onboard, universal_skill


SERVER = """
import os
import sys
from pathlib import Path
from types import SimpleNamespace

if os.name == "nt":
    # This fixture checks the web routes. The terminal itself requires a POSIX PTY.
    sys.modules["phone.term"] = SimpleNamespace(
        current=lambda: None, guide_request=lambda: None, stop=lambda: None,
        DEVICES={"안드로이드": ["안드로이드"]}, AGENTS={"claude": "Claude Code", "codex": "Codex"},
    )

from phone import config, onboard, term, web

directory = Path(os.environ["PHONE_SETUP_READY_FILE"]).parent
onboard.STATUS = str(directory / "onboard.json")
onboard.PREFS = str(directory / "prefs.json")
config.PATH = str(directory / "config.json")
onboard.run_checks = lambda **kw: None
onboard.fix_all = lambda **kw: (directory / "fixed").write_text(",".join(kw["groups"]), encoding="utf-8")
term.start = lambda *args: SimpleNamespace(info=lambda: {"args": args})
phones = [{"id": "first-id", "name": "First"}, {"id": "second-id", "name": "Second"}]
def choices():
    current = reversed(phones) if (directory / "reorder").exists() else phones
    return [(i, "iPhone · iOS 26", phone) for i, phone in enumerate(current, 1)]
onboard.iphone_choices = choices
onboard.save([{"id": "iphone", "group": "아이폰", "ok": False, "pick": "iphone",
               "choices": onboard._choice_list(choices())}])
web.serve(port=0, open_browser=False, tab="setup")
"""


class UniversalOnboardingTest(unittest.TestCase):
    def test_universal_setup_installs_both_skills_and_preserves_an_unmanaged_copy(self):
        with tempfile.TemporaryDirectory() as temporary, \
                mock.patch.object(Path, "home", return_value=Path(temporary)), \
                mock.patch.object(onboard, "UNIVERSAL", True):
            self.assertFalse(onboard.c_setup()[0])
            onboard.f_setup()
            self.assertTrue(onboard.c_setup()[0])
            claude = Path(temporary) / ".claude/skills/dadoenda-universal/SKILL.md"
            codex = Path(temporary) / ".agents/skills/dadoenda-universal/SKILL.md"
            self.assertEqual(claude.read_text(encoding="utf-8"), codex.read_text(encoding="utf-8"))
            self.assertIn("PHONE_UNIVERSAL_SETUP=1", claude.read_text(encoding="utf-8"))

            claude.write_text("다른 스킬", encoding="utf-8")
            codex.unlink()
            with self.assertRaisesRegex(RuntimeError, "같은 이름의 스킬"):
                universal_skill.install()
            self.assertEqual(claude.read_text(encoding="utf-8"), "다른 스킬")
            self.assertTrue(codex.is_file())

    def test_iphone_setup_requires_choice_and_keeps_the_selected_target(self):
        first = {"id": "first", "udid": "udid-1", "name": "second", "model": "iPhone", "transport": "wired"}
        second = {"id": "second", "udid": "udid-2", "name": "Second", "model": "iPhone", "transport": "wired"}
        with mock.patch.dict(os.environ, {"PHONE_UNIVERSAL_SETUP": "1", "PHONE_IOS_DEVICE": ""}), \
                mock.patch.object(ios, "devices", return_value=[first, second]) as devices, \
                mock.patch("phone.config.load", return_value={}) as config:
            with self.assertRaisesRegex(SystemExit, "여러 대"):
                ios.pick()
            config.return_value = {"iphone": "second"}
            self.assertEqual(ios.pick(), second)
            devices.return_value = [first]
            with self.assertRaisesRegex(SystemExit, "연결돼 있지 않습니다"):
                ios.pick()
            config.return_value = {}
            self.assertEqual(ios.pick(), first)

    def test_android_setup_does_not_auto_select_a_different_phone(self):
        with mock.patch.dict(os.environ, {"PHONE_UNIVERSAL_SETUP": "1"}), \
                mock.patch("phone.adb.choose") as choose, \
                mock.patch.object(onboard, "_pin_serial") as pin:
            cli._setup_env()
            choose.assert_not_called()
            pin.assert_called_once_with()

    def test_setup_snapshots_have_distinct_revisions_within_the_same_second(self):
        with tempfile.TemporaryDirectory() as temporary, \
                mock.patch.object(onboard, "STATUS", str(Path(temporary) / "status.json")), \
                mock.patch.object(onboard, "UNIVERSAL", True), \
                mock.patch.object(onboard.time, "strftime", return_value="2026-12-10 12:00:00"), \
                mock.patch.object(onboard.time, "time_ns", side_effect=[1, 2]):
            onboard.save([])
            first = onboard.load()
            onboard.save([])
            second = onboard.load()
        self.assertEqual(first["at"], second["at"])
        self.assertNotEqual(first["revision"], second["revision"])

    def test_android_usb_diagnosis_distinguishes_enumeration_and_authorization(self):
        with mock.patch.object(onboard, "UNIVERSAL", True), \
                mock.patch.object(onboard, "_chosen_serial", return_value=None):
            with mock.patch.object(onboard, "_adb_state", return_value=("none", [])):
                for usb, message in (
                    ([{"idVendor": 0x05AC, "USB Product Name": "iPhone"}], "감지하지 못했습니다"),
                    ([{"idVendor": 0x04E8, "USB Product Name": "Galaxy"}], "ADB 목록에는 없습니다"),
                ):
                    with mock.patch.object(onboard.subprocess, "run", return_value=mock.Mock(stdout=plistlib.dumps(usb))):
                        self.assertIn(message, onboard.c_android()[1])
            with mock.patch.object(onboard, "_adb_state", return_value=("unauthorized", [])):
                with mock.patch.object(onboard, "android_usb_present") as probe:
                    self.assertIn("USB 디버깅 허용", onboard.c_android()[1])
                    probe.assert_not_called()

    def test_embedded_server_shares_setup_without_exposing_profiles(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            ready = directory / "ready"
            proc = subprocess.Popen([sys.executable, "-c", SERVER], stdin=subprocess.PIPE,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    env={**os.environ, "HOME": temporary, "USERPROFILE": temporary,
                                         "PHONE_UNIVERSAL_SETUP": "1",
                                         "PHONE_SETUP_READY_FILE": str(ready), "PHONE_LOG_DIR": temporary,
                                         "PYTHONIOENCODING": "utf-8"})
            try:
                self.wait_for(lambda: ready.exists() and ready.read_text())
                location = urlsplit(ready.read_text())
                base = f"http://127.0.0.1:{location.port}"

                def request(path, body=None, token=True):
                    url = base + path + ("?" + location.query if token else "")
                    data = json.dumps(body).encode() if body is not None else None
                    with urlopen(Request(url, data=data), timeout=3) as response:
                        return response.read()

                self.assertIn(b'universal-setup', request("/"))
                state = json.loads(request("/api/state"))
                self.assertNotIn("profiles", state)
                self.assertIn("둘 다", [p["device"] for p in state["prompts"]])
                first = state["onboard"]["rows"][0]["choices"][0]
                self.assertNotIn("first-id", json.dumps(first))
                selection = {"what": "iphone", **first}
                self.assertFalse(json.loads(request("/api/use", {**selection, "key": ""}))["ok"])
                (directory / "reorder").touch()
                self.assertFalse(json.loads(request("/api/use", selection))["ok"])
                self.assertFalse((directory / "config.json").exists())
                (directory / "reorder").unlink()
                self.assertTrue(json.loads(request("/api/use", selection))["ok"])
                self.assertEqual(json.loads((directory / "config.json").read_text())["iphone"], "first-id")
                for method, body, token, code in [
                    ("/api/state", None, False, 403),
                    ("/api/profiles/export", None, True, 404),
                    ("/api/profile", {}, True, 404),
                    ("/api/fix-all", {}, True, 400),
                    ("/api/setup/prompt", {"agent": "claude", "device": "안드로이드"}, False, 403),
                    ("/api/setup/prompt", {"agent": "claude", "device": "안드로이드"}, True, 400),
                ]:
                    with self.assertRaises(HTTPError) as failure:
                        request(method, body, token)
                    self.assertEqual(failure.exception.code, code)
                    failure.exception.close()

                request("/api/prefs", {"phones": "안드로이드"})
                self.assertTrue(json.loads(request("/api/fix-all", {}))["ok"])
                self.wait_for(lambda: (directory / "fixed").exists() and (directory / "fixed").read_text(encoding="utf-8"))
                self.assertEqual((directory / "fixed").read_text(encoding="utf-8"), "맥,안드로이드")
                self.wait_for(lambda: not json.loads(request("/api/state"))["checking"])
                for agent, invocation, skill_dir in (
                    ("claude", "/dadoenda-universal", ".claude"),
                    ("codex", "$dadoenda-universal", ".agents"),
                ):
                    response = json.loads(request("/api/setup/prompt", {"agent": agent, "device": "안드로이드"}))
                    self.assertTrue(response["ok"])
                    self.assertIn(invocation, response["text"])
                    self.assertIn("dadoenda-universal", response["text"])
                    self.assertIn("SKILL.md", response["text"])
                    self.assertIn("--only '안드로이드'", response["text"])
                    self.assertNotIn("--only '아이폰'", response["text"])
                    installed = directory / skill_dir / "skills/dadoenda-universal/SKILL.md"
                    self.assertTrue(installed.read_text(encoding="utf-8").startswith("---\nname: dadoenda-universal\n"))

                installed.unlink()
                terminal = json.loads(request("/api/term/start", {
                    "agent": "codex", "device": "안드로이드", "bypass": True
                }))
                self.assertEqual(terminal["term"]["args"][:3], ["codex", "안드로이드", False])
                self.assertTrue(installed.is_file())
            finally:
                proc.stdin.close()
                try:
                    proc.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=4)
                    raise
            self.assertEqual(proc.returncode, 0)
            self.assertFalse(ready.exists())

    def wait_for(self, condition):
        end = time.monotonic() + 4
        while time.monotonic() < end:
            if condition():
                return
            time.sleep(0.025)
        self.fail("Timed out waiting for the onboarding server")

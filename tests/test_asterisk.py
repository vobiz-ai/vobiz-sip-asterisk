"""Loads the files into a real Asterisk and makes calls to a fake Vobiz on this computer. Needs Linux with Asterisk."""

import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from fake_sip import SipServer, call

ROOT = Path(__file__).parent.parent
PBX, VOBIZ, PHONE, STRANGER = "127.0.0.1", "127.0.0.2", "127.0.0.3", "127.0.0.4"
SETTINGS = {
    "VOBIZ_TRUNK_ID": "test-trunk",
    "VOBIZ_SIP_USERNAME": "test-user",
    "VOBIZ_SIP_PASSWORD": "aB1~!@#$%^&*()_+",  # Every special character a Vobiz password can have.
    "VOBIZ_NUMBER": "+15550000001",
    "EXTENSION": "1001",
    "PUBLIC_IP": "203.0.113.10",
    "LOCAL_NETWORK": "127.0.0.0/8",
}
needs_asterisk = pytest.mark.skipif(not shutil.which("asterisk"), reason="Asterisk isn't installed")


def configure(folder, **changes):
    for name in ("configure.sh", "templates"):
        source = ROOT / name
        shutil.copytree(source, folder / name) if source.is_dir() else shutil.copy(source, folder / name)
    (folder / ".env").write_text("".join(f"{k}={v}\n" for k, v in {**SETTINGS, **changes}.items()))
    return subprocess.run(["bash", str(folder / "configure.sh")], capture_output=True, text=True)


def test_configure_keeps_the_password_exactly(tmp_path):
    result = configure(tmp_path)
    assert result.returncode == 0, result.stderr
    file = tmp_path / "output" / "pjsip_vobiz.conf"
    assert f"password={SETTINGS['VOBIZ_SIP_PASSWORD']}\n" in file.read_text()
    assert file.stat().st_mode & 0o077 == 0
    assert SETTINGS["VOBIZ_SIP_PASSWORD"] not in result.stdout
    for output in (tmp_path / "output").iterdir():
        assert "{{" not in output.read_text()


@pytest.mark.parametrize("name, value", [
    ("VOBIZ_TRUNK_ID", "YOUR_TRUNK_ID"), ("VOBIZ_TRUNK_ID", "x.sip.vobiz.ai"), ("VOBIZ_SIP_PASSWORD", "YOUR_SIP_PASSWORD"),
    ("VOBIZ_SIP_PASSWORD", ""), ("VOBIZ_NUMBER", "+91XXXXXXXXXX"), ("PUBLIC_IP", "YOUR_PUBLIC_IP"), ("EXTENSION", "1001,30)"),
])
def test_configure_explains_wrong_settings(tmp_path, name, value):
    result = configure(tmp_path, **{name: value})
    assert result.returncode == 1 and name in result.stderr


@pytest.fixture
def asterisk(tmp_path):
    assert configure(tmp_path).returncode == 0
    etc, output = tmp_path / "etc", tmp_path / "output"
    etc.mkdir()
    modules = next(Path("/usr/lib").glob("**/asterisk/modules"))
    dirs = {"astetcdir": etc, "astmoddir": modules, "astvarlibdir": "/var/lib/asterisk", "astdatadir": "/usr/share/asterisk"}
    dirs.update({name: tmp_path for name in ("astdbdir", "astkeydir", "astagidir", "astspooldir", "astrundir", "astlogdir")})
    (etc / "asterisk.conf").write_text("[directories]\n" + "".join(f"{k} => {v}\n" for k, v in dirs.items()))
    (etc / "modules.conf").write_text("[modules]\nautoload=yes\n")
    (etc / "logger.conf").write_text("[logfiles]\nmessages => warning,error\n")
    for file in output.iterdir():
        shutil.copy(file, etc)
    # Point the trunk and the allowed addresses at the fake Vobiz.
    trunk = etc / "pjsip_vobiz.conf"
    text = trunk.read_text().replace("contact=sip:test-trunk.sip.vobiz.ai:5060", f"contact=sip:{VOBIZ}:5060")
    trunk.write_text(text.replace("match=13.203.7.132", f"match={VOBIZ}"))
    # Listen on one address, because the fake Vobiz and the phone use the same port on this computer.
    transport = etc / "pjsip_vobiz_transport.conf"
    transport.write_text(transport.read_text().replace("bind=0.0.0.0:5060", f"bind={PBX}:5060"))
    # What a PBX already has: one phone, and the context it dials from.
    (etc / "pjsip.conf").write_text(
        "#include pjsip_vobiz_transport.conf\n#include pjsip_vobiz.conf\n"
        f"[1001]\ntype=endpoint\ncontext=phones\ndisallow=all\nallow=ulaw\naors=1001\n[1001]\ntype=aor\ncontact=sip:1001@{PHONE}:5060\n"
    )
    (etc / "extensions.conf").write_text("#include extensions_vobiz.conf\n[phones]\ninclude => vobiz-outbound\n")

    process = subprocess.Popen(["asterisk", "-f", "-C", str(etc / "asterisk.conf")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def cli(command):
        return subprocess.run(["asterisk", "-C", str(etc / "asterisk.conf"), "-rx", command], capture_output=True, text=True).stdout

    for _ in range(60):
        if "fully booted" in cli("core waitfullybooted").lower():
            break
        time.sleep(0.5)
    cli.log = tmp_path / "messages"
    yield cli
    process.terminate()
    process.wait(timeout=20)


@pytest.fixture
def vobiz():
    server = SipServer(VOBIZ, SETTINGS["VOBIZ_SIP_USERNAME"], SETTINGS["VOBIZ_SIP_PASSWORD"])
    yield server
    server.close()


@pytest.fixture
def phone():
    server = SipServer(PHONE)
    yield server
    server.close()


@needs_asterisk
def test_asterisk_loads_the_files(asterisk):
    assert "test-trunk.sip.vobiz.ai" in asterisk("pjsip show endpoint vobiz")
    identify = asterisk("pjsip show endpoint vobiz-in")
    assert "65.2.100.211/32" in identify and "35.154.133.28/32" in identify
    assert "vobiz-outbound" in asterisk("dialplan show phones")
    problems = [line for line in asterisk.log.read_text().splitlines() if re.search(r"vobiz|transport-udp|pbx_config", line)]
    assert problems == []


@needs_asterisk
def test_call_out(asterisk, vobiz):
    asterisk("channel originate Local/+15550000002@phones application Wait 3")
    assert vobiz.answered.wait(10), "Asterisk didn't sign in with the right password"
    invites = [r for r in vobiz.requests if r[0].startswith("INVITE")]
    assert len(invites) == 2  # Without credentials, then with them after the 407.
    first, headers, body = invites[-1]
    assert first.startswith(f"INVITE sip:+15550000002@{VOBIZ}")
    assert "sip:+15550000001@test-trunk.sip.vobiz.ai" in headers["from"][0]
    assert "PCMU/8000" in body and "PCMA/8000" in body


@needs_asterisk
def test_wrong_password_is_refused(asterisk, vobiz):
    vobiz.password = "another password"
    asterisk("channel originate Local/+15550000002@phones application Wait 3")
    assert not vobiz.answered.wait(4)
    assert len(vobiz.requests) >= 2  # It tried, and the fake Vobiz said no.


@needs_asterisk
@pytest.mark.parametrize("number", ["+15550000001", "15550000001"])
def test_call_in(asterisk, phone, number):
    assert call(VOBIZ, number)[-1] == 200
    invite = next(r for r in phone.requests if r[0].startswith("INVITE"))
    assert invite[0].startswith("INVITE sip:1001@")
    assert "+15550000009" in invite[1]["from"][0]


@needs_asterisk
def test_calls_from_other_addresses_are_refused(asterisk, phone):
    assert call(STRANGER, "+15550000001")[-1] == 401
    assert phone.requests == []


@needs_asterisk
def test_callers_cannot_dial_out_through_the_pbx(asterisk, phone, vobiz):
    call(VOBIZ, "+15550000002")
    assert not vobiz.answered.is_set()
    assert "vobiz-outbound" not in asterisk("dialplan show from-vobiz")

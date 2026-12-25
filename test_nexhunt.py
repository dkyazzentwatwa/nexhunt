"""Off-device unit tests for nexhunt pure functions.

Run: python3 -m unittest test_nexhunt -v
No device, no third-party deps.
"""

import json
import io
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from unittest import mock

import nexhunt


class TestChanspec(unittest.TestCase):
    def test_channel_1(self):
        self.assertEqual(nexhunt.chanspec(1), 0x1001)

    def test_channel_6(self):
        self.assertEqual(nexhunt.chanspec(6), 0x1006)

    def test_channel_11(self):
        self.assertEqual(nexhunt.chanspec(11), 0x100b)

    def test_rejects_out_of_range_low(self):
        with self.assertRaises(ValueError):
            nexhunt.chanspec(0)

    def test_rejects_out_of_range_high(self):
        with self.assertRaises(ValueError):
            nexhunt.chanspec(15)


class TestEvidenceHelpers(unittest.TestCase):
    def test_write_scan_snapshot_preserves_scan_settings(self):
        with tempfile.TemporaryDirectory() as directory, \
             mock.patch.object(nexhunt, "REPORT_DIR", directory), \
             mock.patch.object(nexhunt, "_device_info", return_value={"model": "Nexus 5"}):
            path = nexhunt.write_scan_snapshot(
                {"ap": {"bssid": "aa", "ssid": "lab", "signal": -40,
                        "channel": 6, "enc": "WPA2"}},
                {"ap": {"bb:bb:bb:bb:bb:bb"}},
                channels=[6], dwell=8,
            )
            with open(path) as handle:
                snapshot = json.load(handle)
        self.assertEqual(snapshot["channels"], [6])
        self.assertEqual(snapshot["dwell_seconds"], 8)
        self.assertEqual(snapshot["aps"][0]["ssid"], "lab")

    def test_management_capture_rejects_invalid_channel_and_duration(self):
        with self.assertRaises(ValueError):
            nexhunt.management_capture(0)
        with self.assertRaises(ValueError):
            nexhunt.management_capture(6, duration=0)


class TestTuiTheme(unittest.TestCase):
    def test_colors_are_off_for_non_tty_output(self):
        self.assertFalse(nexhunt.colors_enabled(io.StringIO()))
        self.assertEqual(nexhunt.ui("menu" , "cyan"), "menu")

    def test_no_color_override_wins(self):
        with mock.patch.dict(os.environ, {"NEXHUNT_COLOR": "1", "NO_COLOR": "1"}, clear=False):
            self.assertFalse(nexhunt.colors_enabled(io.StringIO()))

    def test_force_color_adds_ansi(self):
        with mock.patch.dict(os.environ, {"NEXHUNT_COLOR": "1"}, clear=True):
            rendered = nexhunt.ui("menu", "cyan")
        self.assertIn("\033[36m", rendered)
        self.assertIn("menu", rendered)


class TestDeauthInject(unittest.TestCase):
    def test_cmd_broadcast(self):
        cmd = nexhunt._deauth_cmd("94:6a:77:49:d5:65", bursts=4)
        self.assertEqual(cmd[0], nexhunt.INJECT_AIREPLAY)
        self.assertIn("--deauth", cmd)
        self.assertEqual(cmd[cmd.index("--deauth") + 1], "4")
        self.assertEqual(cmd[cmd.index("-a") + 1], "94:6a:77:49:d5:65")
        self.assertNotIn("-c", cmd)                 # broadcast -> no -c
        self.assertEqual(cmd[-1], "wlan0")

    def test_cmd_targeted_client(self):
        cmd = nexhunt._deauth_cmd("94:6a:77:49:d5:65", "aa:bb:cc:dd:ee:ff", bursts=2)
        self.assertEqual(cmd[cmd.index("-c") + 1], "aa:bb:cc:dd:ee:ff")

    def test_inject_env_has_shim_and_loader_path(self):
        env = nexhunt._inject_env()
        self.assertEqual(env["LD_PRELOAD"], nexhunt.INJECT_SHIM)
        self.assertIn(nexhunt.INJECT_DIR, env["LD_LIBRARY_PATH"])
        self.assertIn("/system/lib", env["LD_LIBRARY_PATH"])
        self.assertEqual(env["ANDROID_ROOT"], "/system")
        self.assertTrue(env["PATH"].startswith(nexhunt.INJECT_DIR))

    def test_deauth_missing_toolchain_raises(self):
        with mock.patch.object(nexhunt.os.path, "exists", return_value=False):
            with self.assertRaises(nexhunt.NexhuntError) as cm:
                nexhunt.deauth("94:6a:77:49:d5:65")
        self.assertEqual(cm.exception.rc, 127)

    def test_deauth_runs_aireplay_with_shim_env(self):
        seen = {}

        def fake_run(cmd, env=None, **kw):
            seen["cmd"] = cmd
            seen["env"] = env
            return mock.Mock(returncode=0)

        with mock.patch.object(nexhunt.os.path, "exists", return_value=True), \
             mock.patch.object(nexhunt.subprocess, "run", side_effect=fake_run):
            bursts = nexhunt.deauth("94:6a:77:49:d5:65", count=64)
        self.assertEqual(bursts, 4)                        # 64 // 16
        self.assertEqual(seen["cmd"][0], nexhunt.INJECT_AIREPLAY)
        self.assertEqual(seen["env"]["LD_PRELOAD"], nexhunt.INJECT_SHIM)

    def test_deauth_timeout_is_swallowed(self):
        def fake_run(cmd, env=None, timeout=None, **kw):
            raise nexhunt.subprocess.TimeoutExpired(cmd, timeout)

        with mock.patch.object(nexhunt.os.path, "exists", return_value=True), \
             mock.patch.object(nexhunt.subprocess, "run", side_effect=fake_run):
            self.assertEqual(nexhunt.deauth("94:6a:77:49:d5:65", count=16), 1)


class TestParsers(unittest.TestCase):
    BEACON_LINES = [
        "94:6a:77:49:d5:65\t7468616e6f73\t1\t-30\t1\t1",
        "94:6a:77:49:d5:65\t7468616e6f73\t1\t-31\t1\t1",   # dup, weaker signal
        "1c:8b:76:1e:39:5e\t\t6\t-79\t1\t",                # hidden, no rsn
    ]

    def test_parse_aps_dedupes_and_decodes(self):
        aps = nexhunt.parse_aps(self.BEACON_LINES)
        self.assertEqual(len(aps), 2)
        thanos = aps["94:6a:77:49:d5:65"]
        self.assertEqual(thanos["ssid"], "thanos")
        self.assertEqual(thanos["channel"], 1)
        self.assertEqual(thanos["signal"], -30)   # strongest kept
        self.assertEqual(thanos["enc"], "WPA2")

    def test_parse_aps_hidden_and_wep_enc(self):
        aps = nexhunt.parse_aps(self.BEACON_LINES)
        hidden = aps["1c:8b:76:1e:39:5e"]
        self.assertEqual(hidden["ssid"], "<hidden>")
        self.assertEqual(hidden["enc"], "WEP")   # privacy set, no rsn

    DATA_LINES = [
        "94:6a:77:49:d5:65\taa:bb:cc:dd:ee:ff\t94:6a:77:49:d5:65",  # client->AP
        "94:6a:77:49:d5:65\t94:6a:77:49:d5:65\taa:bb:cc:dd:ee:ff",  # AP->client
        "94:6a:77:49:d5:65\tff:ff:ff:ff:ff:ff\t94:6a:77:49:d5:65",  # broadcast
    ]

    def test_parse_clients_extracts_unique_stations(self):
        clients = nexhunt.parse_clients(self.DATA_LINES)
        self.assertEqual(clients["94:6a:77:49:d5:65"], {"aa:bb:cc:dd:ee:ff"})


class TestDecodeSsid(unittest.TestCase):
    def test_hex_ssid_decodes(self):
        # newer tshark emits hex
        self.assertEqual(nexhunt.decode_ssid("7468616e6f73"), "thanos")

    def test_plaintext_ssid_passthrough(self):
        # older tshark emits the SSID as a plain string (has non-hex chars)
        self.assertEqual(nexhunt.decode_ssid("hagerHoard"), "hagerHoard")
        self.assertEqual(nexhunt.decode_ssid("Home33"), "Home33")

    def test_empty_is_hidden(self):
        self.assertEqual(nexhunt.decode_ssid(""), "<hidden>")

    def test_all_hex_nonprintable_stays_literal(self):
        # a real SSID that happens to be all hex digits is kept literally when
        # hex-decoding would produce non-printable bytes (0xff 0xfe here)
        self.assertEqual(nexhunt.decode_ssid("fffe"), "fffe")


class TestEapol(unittest.TestCase):
    def test_parse_msgnrs_per_bssid(self):
        lines = [
            "94:6a:77:49:d5:65\t1",
            "94:6a:77:49:d5:65\t2",
            "94:6a:77:49:d5:65\t2",
        ]
        got = nexhunt.parse_eapol_msgnrs(lines)
        self.assertEqual(got["94:6a:77:49:d5:65"], {1, 2})

    def test_complete_requires_m2_plus_anonce(self):
        self.assertTrue(nexhunt.eapol_complete({1, 2}))
        self.assertTrue(nexhunt.eapol_complete({2, 3}))
        self.assertTrue(nexhunt.eapol_complete({1, 2, 3, 4}))

    def test_incomplete(self):
        self.assertFalse(nexhunt.eapol_complete({1}))
        self.assertFalse(nexhunt.eapol_complete({1, 4}))
        self.assertFalse(nexhunt.eapol_complete(set()))


# --------------------------------------------------------------------------
# Item 2: checked execution
# --------------------------------------------------------------------------

class TestRunChecked(unittest.TestCase):
    def test_ok_returns_output(self):
        with mock.patch.object(nexhunt, "run", return_value=(0, "hi")):
            self.assertEqual(nexhunt.run_checked(["x"]), "hi")

    def test_raises_on_nonzero_carries_fields(self):
        with mock.patch.object(nexhunt, "run", return_value=(1, "boom")):
            with self.assertRaises(nexhunt.NexhuntError) as cm:
                nexhunt.run_checked(["x", "y"])
        self.assertEqual(cm.exception.rc, 1)
        self.assertIn("boom", cm.exception.output)
        self.assertEqual(cm.exception.cmd, ["x", "y"])

    def test_raises_on_127_missing_tool(self):
        with mock.patch.object(nexhunt, "run", return_value=(127, "")):
            with self.assertRaises(nexhunt.NexhuntError) as cm:
                nexhunt.run_checked(["missing"])
        self.assertEqual(cm.exception.rc, 127)


class TestTshark(unittest.TestCase):
    def test_raises_on_missing_binary(self):
        with mock.patch.object(nexhunt, "run", return_value=(127, "")):
            with self.assertRaises(nexhunt.NexhuntError):
                nexhunt._tshark("x.pcap", "eapol", ["-e", "wlan.bssid"])

    def test_raises_on_timeout(self):
        with mock.patch.object(nexhunt, "run", return_value=(124, "")):
            with self.assertRaises(nexhunt.NexhuntError):
                nexhunt._tshark("x.pcap", "eapol", ["-e", "wlan.bssid"])

    def test_empty_result_when_ran_no_frames(self):
        with mock.patch.object(nexhunt, "run", return_value=(0, "Running as root\n")):
            self.assertEqual(
                nexhunt._tshark("x.pcap", "eapol", ["-e", "a", "-e", "b"]), [])

    def test_keeps_tab_rows(self):
        out = "warning line\naa\tbb\n"
        with mock.patch.object(nexhunt, "run", return_value=(0, out)):
            self.assertEqual(
                nexhunt._tshark("x.pcap", "eapol", ["-e", "a", "-e", "b"]),
                ["aa\tbb"])


# --------------------------------------------------------------------------
# Item 6: logging
# --------------------------------------------------------------------------

class TestDeviceInfo(unittest.TestCase):
    def setUp(self):
        nexhunt._DEVICE_INFO["model"] = None
        nexhunt._DEVICE_INFO["firmware"] = None

    def tearDown(self):
        nexhunt._DEVICE_INFO["model"] = None
        nexhunt._DEVICE_INFO["firmware"] = None

    def test_probes_once_and_caches(self):
        calls = []

        def fake_run(cmd, timeout=30):
            calls.append(cmd)
            if cmd[0] == nexhunt.GETPROP:
                return (0, "Nexus 5\n")
            return (0, "nexutil version 2.3\n")

        with mock.patch.object(nexhunt, "run", side_effect=fake_run):
            info1 = nexhunt._device_info()
            info2 = nexhunt._device_info()
        self.assertEqual(info1["model"], "Nexus 5")
        self.assertEqual(info1["firmware"], "nexutil version 2.3")
        self.assertIs(info1, info2)
        self.assertEqual(len(calls), 2)   # probed only once

    def test_firmware_parsed_from_real_nexutil_v(self):
        # Real `nexutil -V`: first line is the platform, firmware is its own line.
        out = ("platform Nexus 5\n"
               "firmware 6.37.32.RC23.34.43 (r639704)\n"
               "vendorid 0x14e4\n")

        def fake_run(cmd, timeout=30):
            if cmd[0] == nexhunt.GETPROP:
                return (0, "Nexus 5\n")
            return (0, out)

        with mock.patch.object(nexhunt, "run", side_effect=fake_run):
            info = nexhunt._device_info()
        self.assertEqual(info["firmware"], "6.37.32.RC23.34.43 (r639704)")

    def test_parse_firmware_falls_back_to_first_line(self):
        self.assertEqual(nexhunt._parse_firmware("weird output\n"),
                         "weird output")
        self.assertEqual(nexhunt._parse_firmware(""), "")


class TestPhoneTimezone(unittest.TestCase):
    def setUp(self):
        nexhunt._DEVICE_INFO["tz"] = None
        self._old_tz = os.environ.get("TZ")

    def tearDown(self):
        nexhunt._DEVICE_INFO["tz"] = None
        if self._old_tz is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = self._old_tz
        if hasattr(time, "tzset"):
            time.tzset()

    def test_reads_getprop_and_caches(self):
        calls = []

        def fake_run(cmd, timeout=30):
            calls.append(cmd)
            return (0, "America/New_York\n")

        with mock.patch.object(nexhunt, "run", side_effect=fake_run):
            self.assertEqual(nexhunt._phone_timezone(), "America/New_York")
            self.assertEqual(nexhunt._phone_timezone(), "America/New_York")
        self.assertEqual(len(calls), 1)   # cached after first probe

    def test_blank_timezone_is_safe_noop(self):
        with mock.patch.object(nexhunt, "run", return_value=(0, "\n")):
            self.assertEqual(nexhunt._apply_phone_timezone(), "")  # no raise

    @unittest.skipUnless(hasattr(time, "tzset"), "needs tzset")
    def test_apply_renders_log_line_in_local_time(self):
        # Epoch 0 is 1970-01-01 00:00:00 UTC; in America/New_York (EST, -5) that
        # is 1969-12-31 19:00:00 — a DST-free, deterministic check.
        with mock.patch.object(nexhunt, "run",
                               return_value=(0, "America/New_York\n")):
            nexhunt._apply_phone_timezone()
        self.assertEqual(os.environ.get("TZ"), "America/New_York")
        nexhunt._DEVICE_INFO["model"] = "Nexus 5"
        nexhunt._DEVICE_INFO["firmware"] = "fw1"
        rec = nexhunt._build_log_record("scan", "ok", clock=lambda: 0.0)
        line = nexhunt._human_log_line(rec)   # default localtime honors TZ
        self.assertTrue(line.startswith("1969-12-31 19:00:00"), line)
        nexhunt._DEVICE_INFO["model"] = None
        nexhunt._DEVICE_INFO["firmware"] = None


class TestLogRecord(unittest.TestCase):
    def setUp(self):
        nexhunt._DEVICE_INFO["model"] = "Nexus 5"
        nexhunt._DEVICE_INFO["firmware"] = "fw1"

    def tearDown(self):
        nexhunt._DEVICE_INFO["model"] = None
        nexhunt._DEVICE_INFO["firmware"] = None

    def test_fields_with_injected_clock(self):
        rec = nexhunt._build_log_record("scan", "ok", channel=6,
                                        clock=lambda: 123.0)
        self.assertEqual(rec["timestamp"], 123.0)
        self.assertEqual(rec["device"], "Nexus 5")
        self.assertEqual(rec["firmware"], "fw1")
        self.assertEqual(rec["interface"], "wlan0")
        self.assertEqual(rec["channel"], 6)
        self.assertEqual(rec["action"], "scan")
        self.assertEqual(rec["result"], "ok")
        self.assertEqual(rec["failure_reason"], "")


class TestLogEvent(unittest.TestCase):
    def setUp(self):
        nexhunt._DEVICE_INFO["model"] = "Nexus 5"
        nexhunt._DEVICE_INFO["firmware"] = "fw1"
        self.tmp = tempfile.mkdtemp()
        self.log_dir = os.path.join(self.tmp, "chroot")
        self.log_file = os.path.join(self.log_dir, "nexhunt.log")
        self.pub_dir = os.path.join(self.tmp, "sdcard")
        self.pub_file = os.path.join(self.pub_dir, "nexhunt-log.txt")
        # Patch both the canonical and the Internal-storage (public) targets so
        # tests never touch a real /sdcard path.
        self._patches = [
            mock.patch.object(nexhunt, "LOG_DIR", self.log_dir),
            mock.patch.object(nexhunt, "LOG_FILE", self.log_file),
            mock.patch.object(nexhunt, "PUBLIC_LOG_DIR", self.pub_dir),
            mock.patch.object(nexhunt, "PUBLIC_LOG_FILE", self.pub_file),
        ]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in self._patches:
            p.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)
        nexhunt._DEVICE_INFO["model"] = None
        nexhunt._DEVICE_INFO["firmware"] = None

    def test_appends_json_lines(self):
        nexhunt.log_event("scan", "ok", channel=6)
        nexhunt.log_event("restore", "incomplete", "no ping")
        with open(self.log_file) as f:
            lines = f.read().splitlines()
        self.assertEqual(len(lines), 2)
        rec0 = json.loads(lines[0])
        self.assertEqual(rec0["action"], "scan")
        self.assertEqual(rec0["channel"], 6)
        rec1 = json.loads(lines[1])
        self.assertEqual(rec1["result"], "incomplete")
        self.assertEqual(rec1["failure_reason"], "no ping")

    def test_mirrors_to_public_internal_storage_copy(self):
        nexhunt.log_event("scan", "ok", channel=11)
        # Canonical copy is machine-readable JSON.
        with open(self.log_file) as f:
            canonical = f.read().splitlines()
        self.assertEqual(json.loads(canonical[0])["channel"], 11)
        # Phone-visible copy is a human .txt: a one-time header, then a readable
        # line (no JSON braces) mentioning the action and channel.
        with open(self.pub_file) as f:
            public = f.read().splitlines()
        self.assertTrue(public[0].startswith("#"))          # header
        self.assertIn("scan", public[1])
        self.assertIn("ch11", public[1])
        self.assertNotIn("{", public[1])                    # not JSON
        # Header is written only once, not per event.
        nexhunt.log_event("deauth", "ok", channel=11)
        with open(self.pub_file) as f:
            lines = f.read().splitlines()
        self.assertEqual(sum(1 for ln in lines if ln.startswith("#")), 1)
        self.assertEqual(len([ln for ln in lines if not ln.startswith("#")]), 2)

    def test_human_log_line_is_readable_and_tz_independent(self):
        record = nexhunt._build_log_record("handshake", "saved", channel=6,
                                           path="/root/handshakes/demo.pcap",
                                           clock=lambda: 1785702829.0)
        line = nexhunt._human_log_line(record, localtime=time.gmtime)
        self.assertTrue(line.startswith("2026-08-02 "))     # gmtime → fixed date
        self.assertIn("handshake", line)
        self.assertIn("saved", line)
        self.assertIn("ch6", line)
        self.assertIn("/root/handshakes/demo.pcap", line)
        self.assertTrue(line.endswith("\n"))

    def test_human_log_line_includes_failure_reason(self):
        record = nexhunt._build_log_record("restore", "incomplete",
                                           failure_reason="no ping in 24s",
                                           clock=lambda: 1785702829.0)
        line = nexhunt._human_log_line(record, localtime=time.gmtime)
        self.assertIn("restore", line)
        self.assertIn("- no ping in 24s", line)

    def test_public_mirror_failure_does_not_break_canonical(self):
        # Simulate Internal storage being unwritable (e.g. FUSE blocks it): put
        # a FILE where the public dir should be so makedirs() raises OSError.
        with open(self.pub_dir, "w") as f:
            f.write("not a dir")
        nexhunt.log_event("scan", "ok")   # must not raise
        with open(self.log_file) as f:
            self.assertEqual(len(f.read().splitlines()), 1)  # canonical intact

    def test_logging_never_crashes_on_oserror(self):
        with mock.patch.object(nexhunt.os, "makedirs",
                               side_effect=OSError("read-only")):
            nexhunt.log_event("scan", "ok")   # must not raise


# --------------------------------------------------------------------------
# Item 3: capture helpers
# --------------------------------------------------------------------------

class TestPcapReady(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_header_only_not_ready(self):
        p = os.path.join(self.tmp, "a.pcap")
        with open(p, "wb") as f:
            f.write(b"\x00" * 24)
        self.assertFalse(nexhunt._pcap_ready(p))

    def test_with_record_is_ready(self):
        p = os.path.join(self.tmp, "b.pcap")
        with open(p, "wb") as f:
            f.write(b"\x00" * 100)
        self.assertTrue(nexhunt._pcap_ready(p))

    def test_missing_not_ready(self):
        self.assertFalse(nexhunt._pcap_ready(os.path.join(self.tmp, "none")))


class TestConvert(unittest.TestCase):
    def setUp(self):
        nexhunt._ENCAP["tag"] = "ieee-802-11-radiotap"

    def tearDown(self):
        nexhunt._ENCAP["tag"] = None

    def test_forces_classic_pcap_for_aircrack(self):
        # editcap defaults to pcapng, which aircrack-ng can't read; convert must
        # pass -F pcap so the saved handshake is crackable.
        seen = {}

        def fake_run(cmd, timeout=30):
            seen["cmd"] = cmd
            return (0, "")

        with mock.patch.object(nexhunt, "run", side_effect=fake_run):
            nexhunt.convert("raw.pcap", "out.pcap")
        cmd = seen["cmd"]
        self.assertEqual(cmd[0], "editcap")
        self.assertEqual(cmd[cmd.index("-F") + 1], "pcap")
        self.assertEqual(cmd[cmd.index("-T") + 1], "ieee-802-11-radiotap")
        self.assertEqual(cmd[-2:], ["raw.pcap", "out.pcap"])


class _FakeProc:
    """Stand-in for subprocess.Popen. `wait_timeouts` is how many initial
    wait() calls raise TimeoutExpired before succeeding."""

    def __init__(self, wait_timeouts=0):
        self.wait_timeouts = wait_timeouts
        self.terminated = False
        self.killed = False
        self.wait_calls = 0
        self.returncode = None

    def terminate(self):
        self.terminated = True

    def kill(self):
        self.killed = True
        self.returncode = -9

    def wait(self, timeout=None):
        self.wait_calls += 1
        if self.wait_calls <= self.wait_timeouts:
            raise subprocess.TimeoutExpired("proc", timeout)
        if self.returncode is None:
            self.returncode = 0
        return self.returncode


class TestStopProc(unittest.TestCase):
    def test_graceful_terminate(self):
        p = _FakeProc(wait_timeouts=0)
        nexhunt._stop_proc(p)
        self.assertTrue(p.terminated)
        self.assertFalse(p.killed)

    def test_kill_on_timeout(self):
        p = _FakeProc(wait_timeouts=1)
        nexhunt._stop_proc(p, timeout=1)
        self.assertTrue(p.terminated)
        self.assertTrue(p.killed)

    def test_none_is_noop(self):
        nexhunt._stop_proc(None)   # must not raise


# --------------------------------------------------------------------------
# Item 1: monitor/channel ordering (required regression)
# --------------------------------------------------------------------------

class TestMonitorChannelOrder(unittest.TestCase):
    def setUp(self):
        # These tests exercise the steady-state channel/monitor ordering, i.e.
        # after the one-time per-session disassociate has already happened.
        nexhunt._DISASSOCIATED["done"] = True

    def tearDown(self):
        nexhunt._DISASSOCIATED["done"] = False

    def _recorder(self, monitor_reads):
        """Return (fake_nex, calls). `monitor_reads` supplies the value each
        successive '-m' state read reports ('2'/'0'); default is '2'."""
        calls = []
        state = {"reads": list(monitor_reads)}

        def fake_nex(*args):
            calls.append(args)
            if args == ("-m",):
                val = state["reads"].pop(0) if state["reads"] else "2"
                return (0, "monitor: %s" % val)
            return (0, "")

        return fake_nex, calls

    def test_channel_first_and_no_retoggle_when_up(self):
        fake_nex, calls = self._recorder(["2"])
        with mock.patch.object(nexhunt, "_nex", side_effect=fake_nex):
            nexhunt.ensure_monitor(6)
        kinds = [c[0] for c in calls]
        # channel writes come first
        self.assertEqual(kinds[0], "-s30")
        self.assertEqual(kinds[1], "-s0x1001")
        # a monitor-state read happened
        self.assertIn("-m", kinds)
        # monitor was NOT re-toggled (already 2)
        self.assertNotIn("-m2", kinds)

    def test_reasserts_and_reapplies_channel_when_dropped(self):
        fake_nex, calls = self._recorder(["0"])
        with mock.patch.object(nexhunt, "_nex", side_effect=fake_nex):
            nexhunt.ensure_monitor(6)
        kinds = [c[0] for c in calls]
        self.assertEqual(kinds[0], "-s30")
        self.assertEqual(kinds[1], "-s0x1001")
        m_index = kinds.index("-m2")
        # channel writes precede the monitor re-assert
        self.assertLess(kinds.index("-s0x1001"), m_index)
        # a state read precedes the re-assert
        self.assertIn("-m", kinds[:m_index])
        # channel is re-applied AFTER the monitor re-assert
        self.assertIn("-s30", kinds[m_index + 1:])
        self.assertIn("-s0x1001", kinds[m_index + 1:])

    def test_set_channel_raises_only_when_both_writes_fail(self):
        with mock.patch.object(nexhunt, "_nex", return_value=(1, "err")):
            with self.assertRaises(nexhunt.NexhuntError):
                nexhunt.set_channel(6)
        seq = [(1, "no-op fail"), (0, "")]
        with mock.patch.object(nexhunt, "_nex",
                               side_effect=lambda *a: seq.pop(0)):
            nexhunt.set_channel(6)   # one write ok -> no raise

    def test_monitor_on_raises_when_readback_not_2(self):
        def fake(*args):
            return (0, "monitor: 0") if args == ("-m",) else (0, "")

        with mock.patch.object(nexhunt, "_nex", side_effect=fake):
            with self.assertRaises(nexhunt.NexhuntError):
                nexhunt.monitor_on()

    def test_disassociate_once_then_channel_lock_freed(self):
        # First ensure_monitor drops the association (stop supplicant + bounce the
        # interface) BEFORE any channel set; the second call must not re-do it.
        nexhunt._DISASSOCIATED["done"] = False
        run_cmds = []

        def fake_run(cmd, timeout=30):
            run_cmds.append(cmd)
            return (0, "")

        def fake_nex(*a):
            return (0, "monitor: 2") if a == ("-m",) else (0, "")

        with mock.patch.object(nexhunt, "run", side_effect=fake_run), \
             mock.patch.object(nexhunt, "_nex", side_effect=fake_nex), \
             mock.patch.object(nexhunt.time, "sleep"):
            nexhunt.ensure_monitor(6)
            after_first = list(run_cmds)
            done_after_first = nexhunt._DISASSOCIATED["done"]
            nexhunt.ensure_monitor(11)
            after_second = list(run_cmds)

        joined = [" ".join(c) for c in after_first]
        self.assertTrue(any("ctl.stop" in j for j in joined))          # supplicant stopped
        self.assertTrue(any(j.endswith("wlan0 up") for j in joined))   # interface ensured up
        self.assertFalse(any(j.endswith("wlan0 down") for j in joined))  # NOT hard-downed
        self.assertTrue(done_after_first)
        # second hop added no further disassociate commands
        self.assertEqual(after_second, after_first)

    def test_restore_wifi_resets_disassociate_flag(self):
        nexhunt._DISASSOCIATED["done"] = True
        with mock.patch.object(nexhunt, "run", return_value=(0, "")), \
             mock.patch.object(nexhunt, "_nex", return_value=(0, "")), \
             mock.patch.object(nexhunt, "log_event"), \
             mock.patch.object(nexhunt.time, "sleep"):
            nexhunt.restore_wifi(verbose=False, quick_wait=0)
        self.assertFalse(nexhunt._DISASSOCIATED["done"])

    def test_monitor_on_ok_when_readback_2(self):
        def fake(*args):
            return (0, "monitor: 2") if args == ("-m",) else (0, "")

        with mock.patch.object(nexhunt, "_nex", side_effect=fake):
            nexhunt.monitor_on()   # no raise

    def test_monitor_off_returns_rc(self):
        with mock.patch.object(nexhunt, "_nex", return_value=(3, "")):
            self.assertEqual(nexhunt.monitor_off(), 3)


# --------------------------------------------------------------------------
# Failure paths: grab / scan / handshake
# --------------------------------------------------------------------------

class TestCaptureFailurePaths(unittest.TestCase):
    def setUp(self):
        nexhunt._ENCAP["tag"] = None

    def test_grab_empty_returns_none_no_convert(self):
        scratch = tempfile.mkdtemp()
        raw = os.path.join(scratch, "cap.pcap")

        def fake_run(cmd, timeout=30):
            if "tcpdump" in cmd:
                with open(raw, "wb") as f:
                    f.write(b"\x00" * 24)   # header only -> not ready
            return (0, "")

        try:
            with mock.patch.object(nexhunt, "ensure_monitor"), \
                 mock.patch.object(nexhunt, "run", side_effect=fake_run), \
                 mock.patch.object(nexhunt, "convert") as m_convert:
                self.assertIsNone(nexhunt.grab(6, 1, scratch))
            m_convert.assert_not_called()
        finally:
            shutil.rmtree(scratch, ignore_errors=True)

    def test_scan_tshark_missing_propagates_and_cleans(self):
        d = tempfile.mkdtemp()

        def fake_grab(ch, dwell, scratch):
            return os.path.join(scratch, "rt.pcap")

        def fake_tshark(*a, **k):
            raise nexhunt.NexhuntError(["tshark"], 127, "")

        with mock.patch.object(nexhunt.tempfile, "mkdtemp", return_value=d), \
             mock.patch.object(nexhunt, "grab", side_effect=fake_grab), \
             mock.patch.object(nexhunt, "_tshark", side_effect=fake_tshark):
            with self.assertRaises(nexhunt.NexhuntError):
                nexhunt.scan(channels=[1], dwell=1)
        self.assertFalse(os.path.isdir(d))   # scratch still removed

    def test_scan_single_channel_error_skips_hop(self):
        def fake_grab(ch, dwell, scratch):
            if ch == 1:
                raise nexhunt.NexhuntError(["nexutil"], 1, "chan fail")
            return os.path.join(scratch, "rt.pcap")

        def fake_tshark(pcap, flt, fields):
            if "type_subtype==0x0008" in flt:
                return ["94:6a:77:49:d5:65\t7468616e6f73\t6\t-40\t1\t1"]
            return []

        with mock.patch.object(nexhunt, "grab", side_effect=fake_grab), \
             mock.patch.object(nexhunt, "_tshark", side_effect=fake_tshark), \
             mock.patch.object(nexhunt, "log_event"):
            aps, clients = nexhunt.scan(channels=[1, 6], dwell=1)
        self.assertIn("94:6a:77:49:d5:65", aps)   # ch6 parsed, ch1 skipped

    def test_scan_skips_unsupported_5ghz_channel_without_crashing(self):
        # A 5GHz channel must be skipped, not crash the sweep with ValueError
        # (chanspec() only handles 1-14). grab() must never see channel 157.
        grabbed = []

        def fake_grab(ch, dwell, scratch):
            grabbed.append(ch)
            return os.path.join(scratch, "rt.pcap")

        def fake_tshark(pcap, flt, fields):
            if "type_subtype==0x0008" in flt:
                return ["94:6a:77:49:d5:65\t7468616e6f73\t6\t-40\t1\t1"]
            return []

        with mock.patch.object(nexhunt, "grab", side_effect=fake_grab), \
             mock.patch.object(nexhunt, "_tshark", side_effect=fake_tshark), \
             mock.patch.object(nexhunt, "log_event") as m_log:
            aps, clients = nexhunt.scan(channels=[6, 157], dwell=1)
        self.assertEqual(grabbed, [6])            # 157 skipped before grab
        self.assertIn("94:6a:77:49:d5:65", aps)   # 2.4GHz hop still worked
        self.assertTrue(any(c.args[:2] == ("scan", "skipped")
                            for c in m_log.call_args_list))

    def test_channel_supported(self):
        self.assertTrue(nexhunt.channel_supported(1))
        self.assertTrue(nexhunt.channel_supported(11))
        self.assertTrue(nexhunt.channel_supported(14))
        self.assertFalse(nexhunt.channel_supported(0))
        self.assertFalse(nexhunt.channel_supported(36))
        self.assertFalse(nexhunt.channel_supported(157))
        self.assertFalse(nexhunt.channel_supported(None))

    def test_handshake_missing_tcpdump_returns_none_and_cleans(self):
        hs_dir = tempfile.mkdtemp()
        scratch = tempfile.mkdtemp()
        ap = {"bssid": "94:6a:77:49:d5:65", "channel": 6, "ssid": "thanos"}
        try:
            with mock.patch.object(nexhunt, "HANDSHAKE_DIR", hs_dir), \
                 mock.patch.object(nexhunt.tempfile, "mkdtemp",
                                   return_value=scratch), \
                 mock.patch.object(nexhunt, "ensure_monitor"), \
                 mock.patch.object(nexhunt, "log_event"), \
                 mock.patch.object(nexhunt.subprocess, "Popen",
                                   side_effect=FileNotFoundError), \
                 mock.patch.object(nexhunt.time, "sleep"):
                self.assertIsNone(nexhunt.capture_handshake(ap, timeout_s=1))
            self.assertFalse(os.path.isdir(scratch))   # scratch removed
        finally:
            shutil.rmtree(hs_dir, ignore_errors=True)
            shutil.rmtree(scratch, ignore_errors=True)


# --------------------------------------------------------------------------
# Item 5: preflight
# --------------------------------------------------------------------------

class TestPreflight(unittest.TestCase):
    def setUp(self):
        patchers = {
            "geteuid": mock.patch.object(nexhunt.os, "geteuid",
                                         return_value=0),
            "exists": mock.patch.object(nexhunt.os.path, "exists",
                                        return_value=True),
            "which": mock.patch.object(nexhunt.shutil, "which",
                                       side_effect=lambda t: "/usr/bin/" + t),
            "run": mock.patch.object(nexhunt, "run", return_value=(0, "")),
            "writable": mock.patch.object(nexhunt, "_dir_writable",
                                          return_value=True),
            "free": mock.patch.object(nexhunt, "_free_mb", return_value=500),
            "monitor": mock.patch.object(nexhunt, "_check_monitor_roundtrip",
                                         return_value=True),
        }
        self.mocks = {k: p.start() for k, p in patchers.items()}
        for p in patchers.values():
            self.addCleanup(p.stop)

    def test_all_pass(self):
        self.assertEqual(nexhunt.preflight(check_monitor=True), [])

    def test_missing_iface(self):
        self.mocks["exists"].side_effect = \
            lambda p: p != "/sys/class/net/wlan0"
        probs = nexhunt.preflight(check_monitor=False)
        self.assertTrue(any("wlan0 not present" in x for x in probs))

    def test_nexutil_wont_execute(self):
        def fake_run(cmd, timeout=30):
            return (127, "") if cmd[0] == nexhunt.NEXUTIL else (0, "")

        self.mocks["run"].side_effect = fake_run
        probs = nexhunt.preflight(check_monitor=False)
        self.assertTrue(any("nexutil will not execute" in x for x in probs))

    def test_tool_wont_execute(self):
        def fake_run(cmd, timeout=30):
            return (127, "") if cmd[0] == "editcap" else (0, "")

        self.mocks["run"].side_effect = fake_run
        probs = nexhunt.preflight(check_monitor=False)
        self.assertTrue(any("editcap" in x and "will not execute" in x
                            for x in probs))

    def test_low_disk(self):
        self.mocks["free"].return_value = 10
        probs = nexhunt.preflight(check_monitor=False)
        self.assertTrue(any("low disk" in x for x in probs))

    def test_dir_not_writable(self):
        self.mocks["writable"].return_value = False
        probs = nexhunt.preflight(check_monitor=False)
        self.assertTrue(any("capture dir not writable" in x for x in probs))

    def test_monitor_roundtrip_fail(self):
        self.mocks["monitor"].return_value = False
        probs = nexhunt.preflight(check_monitor=True)
        self.assertTrue(any("round-trip failed" in x for x in probs))

    def test_check_monitor_false_skips_radio(self):
        self.mocks["monitor"].return_value = False
        probs = nexhunt.preflight(check_monitor=False)
        self.assertFalse(any("round-trip" in x for x in probs))
        self.mocks["monitor"].assert_not_called()


# --------------------------------------------------------------------------
# Item 7: restore_wifi states
# --------------------------------------------------------------------------

class TestRestoreWifi(unittest.TestCase):
    def test_success_states(self):
        with mock.patch.object(nexhunt, "monitor_off", return_value=0), \
             mock.patch.object(nexhunt, "run", return_value=(0, "")), \
             mock.patch.object(nexhunt, "log_event") as m_log, \
             mock.patch.object(nexhunt.time, "sleep"):
            result = nexhunt.restore_wifi(verbose=False)
        self.assertTrue(result["ok"])
        self.assertEqual(result["states"],
                         ["monitor_disabled", "interface_up",
                          "supplicant_restarted", "connectivity_verified"])
        self.assertEqual(result["failure_reason"], "")
        self.assertEqual(m_log.call_args[0][0], "restore")
        self.assertEqual(m_log.call_args[0][1], "ok")

    def test_incomplete_states_and_log(self):
        def fake_run(cmd, timeout=30):
            return (1, "") if "ping" in cmd else (0, "")

        with mock.patch.object(nexhunt, "monitor_off", return_value=0), \
             mock.patch.object(nexhunt, "run", side_effect=fake_run), \
             mock.patch.object(nexhunt, "log_event") as m_log, \
             mock.patch.object(nexhunt.time, "sleep"):
            result = nexhunt.restore_wifi(verbose=False, quick_wait=6)
        self.assertFalse(result["ok"])
        self.assertIn("restoration_incomplete", result["states"])
        self.assertTrue(result["failure_reason"])
        self.assertEqual(m_log.call_args[0][1], "incomplete")

    def test_per_step_rc_checked(self):
        with mock.patch.object(nexhunt, "monitor_off", return_value=1), \
             mock.patch.object(nexhunt, "run", return_value=(0, "")), \
             mock.patch.object(nexhunt, "log_event"), \
             mock.patch.object(nexhunt.time, "sleep"):
            result = nexhunt.restore_wifi(verbose=False)
        self.assertNotIn("monitor_disabled", result["states"])
        self.assertIn("monitor_off failed", result["failure_reason"])


# --------------------------------------------------------------------------
# Mocked full-flow integration (zero real commands)
# --------------------------------------------------------------------------

def _make_fake_run(pcap_bytes=b"\x00" * 200):
    def fake_run(cmd, timeout=30):
        c0 = cmd[0]
        if c0 == nexhunt.NEXUTIL:
            return (0, "monitor: 2") if cmd[-1] == "-m" else (0, "")
        if c0 == nexhunt.GETPROP:
            return (0, "Nexus 5\n")
        if "tcpdump" in cmd:
            raw = cmd[cmd.index("-w") + 1]
            with open(raw, "wb") as f:
                f.write(pcap_bytes)
            return (0, "")
        if c0 == "editcap":
            shutil.copyfile(cmd[-2], cmd[-1])
            return (0, "")
        return (0, "")
    return fake_run


def _fake_tshark(pcap, flt, fields):
    if "type_subtype==0x0008" in flt:
        return ["94:6a:77:49:d5:65\t7468616e6f73\t6\t-40\t1\t1"]
    if "type==2" in flt:
        return ["94:6a:77:49:d5:65\taa:bb:cc:dd:ee:ff\t94:6a:77:49:d5:65"]
    if flt == "eapol":
        return ["94:6a:77:49:d5:65\t1", "94:6a:77:49:d5:65\t2"]
    return []


class _FakePopen:
    def __init__(self, cmd, **kwargs):
        self.cmd = cmd
        self.returncode = None
        self.terminated = False
        self.killed = False
        if "-w" in cmd:
            raw = cmd[cmd.index("-w") + 1]
            with open(raw, "wb") as f:
                f.write(b"\x00" * 200)

    def terminate(self):
        self.terminated = True
        self.returncode = 0

    def kill(self):
        self.killed = True
        self.returncode = -9

    def wait(self, timeout=None):
        if self.returncode is None:
            self.returncode = 0
        return self.returncode

    def poll(self):
        return self.returncode


class TestScanIntegration(unittest.TestCase):
    def setUp(self):
        nexhunt._ENCAP["tag"] = None
        nexhunt._DEVICE_INFO["model"] = None
        nexhunt._DEVICE_INFO["firmware"] = None
        nexhunt._DISASSOCIATED["done"] = False

    def tearDown(self):
        nexhunt._DEVICE_INFO["model"] = None
        nexhunt._DEVICE_INFO["firmware"] = None
        nexhunt._DISASSOCIATED["done"] = False

    def test_scan_end_to_end(self):
        d = tempfile.mkdtemp()
        with mock.patch.object(nexhunt.tempfile, "mkdtemp", return_value=d), \
             mock.patch.object(nexhunt, "run", side_effect=_make_fake_run()), \
             mock.patch.object(nexhunt, "_tshark", side_effect=_fake_tshark), \
             mock.patch.object(nexhunt, "log_event"), \
             mock.patch.object(nexhunt.time, "sleep"):
            aps, clients = nexhunt.scan(channels=[6], dwell=1)
        self.assertIn("94:6a:77:49:d5:65", aps)
        self.assertEqual(aps["94:6a:77:49:d5:65"]["ssid"], "thanos")
        self.assertEqual(clients["94:6a:77:49:d5:65"], {"aa:bb:cc:dd:ee:ff"})
        self.assertFalse(os.path.isdir(d))   # scratch cleaned


class TestHandshakeIntegration(unittest.TestCase):
    def setUp(self):
        nexhunt._ENCAP["tag"] = None
        nexhunt._DEVICE_INFO["model"] = None
        nexhunt._DEVICE_INFO["firmware"] = None
        nexhunt._DISASSOCIATED["done"] = False

    def tearDown(self):
        nexhunt._DEVICE_INFO["model"] = None
        nexhunt._DEVICE_INFO["firmware"] = None
        nexhunt._DISASSOCIATED["done"] = False

    def test_handshake_end_to_end(self):
        hs_dir = tempfile.mkdtemp()
        scratch = tempfile.mkdtemp()
        ap = {"bssid": "94:6a:77:49:d5:65", "channel": 6, "ssid": "thanos"}
        try:
            with mock.patch.object(nexhunt, "HANDSHAKE_DIR", hs_dir), \
                 mock.patch.object(nexhunt.tempfile, "mkdtemp",
                                   return_value=scratch), \
                 mock.patch.object(nexhunt, "run",
                                   side_effect=_make_fake_run()), \
                 mock.patch.object(nexhunt, "_tshark",
                                   side_effect=_fake_tshark), \
                 mock.patch.object(nexhunt.subprocess, "Popen", _FakePopen), \
                 mock.patch.object(nexhunt, "deauth", return_value=30), \
                 mock.patch.object(nexhunt, "log_event"), \
                 mock.patch.object(nexhunt.time, "sleep"):
                result = nexhunt.capture_handshake(ap, timeout_s=30)
            self.assertIsNotNone(result)
            self.assertTrue(result.startswith(hs_dir))
            self.assertTrue(os.path.exists(result))
            self.assertFalse(os.path.isdir(scratch))   # scratch cleaned
        finally:
            shutil.rmtree(hs_dir, ignore_errors=True)
            shutil.rmtree(scratch, ignore_errors=True)


class TestJsonBridge(unittest.TestCase):
    def _events(self, fn, *args):
        output = io.StringIO()
        with redirect_stdout(output):
            result = fn(*args)
        events = [json.loads(line) for line in output.getvalue().splitlines()
                  if line.strip()]
        return result, events

    def test_parser_exposes_expected_commands(self):
        parser = nexhunt._json_parser()
        args = parser.parse_args(["capture", "--bssid", "aa:bb:cc:dd:ee:ff",
                                  "--channel", "6"])
        self.assertEqual(args.command, "capture")
        self.assertEqual(args.channel, 6)

    def test_scan_emits_progress_and_result(self):
        aps = {"aa:bb:cc:dd:ee:ff": {
            "ssid": "lab", "bssid": "aa:bb:cc:dd:ee:ff",
            "channel": 6, "signal": -40, "enc": "WPA2"}}
        clients = {"aa:bb:cc:dd:ee:ff": {"11:22:33:44:55:66"}}
        with tempfile.TemporaryDirectory() as directory, \
             mock.patch.object(nexhunt, "REPORT_DIR", directory), \
             mock.patch.object(nexhunt, "scan", return_value=(aps, clients)), \
             mock.patch.object(nexhunt, "_device_info", return_value={
                 "model": "Nexus 5", "firmware": "test"}):
            result, events = self._events(nexhunt._json_scan, [6], 1)
            snapshot_exists = os.path.exists(os.path.join(directory, "latest-scan.json"))
        self.assertEqual(result, 0)
        self.assertEqual(events[-1]["event"], "scan_result")
        self.assertEqual(events[-1]["aps"][0]["ssid"], "lab")
        self.assertTrue(snapshot_exists)

    def test_report_requires_scan(self):
        with tempfile.TemporaryDirectory() as directory, \
             mock.patch.object(nexhunt, "REPORT_DIR", directory):
            result, events = self._events(nexhunt._json_report, "markdown")
        self.assertEqual(result, 1)
        self.assertEqual(events[0]["code"], "no_scan")

    def test_report_writes_markdown(self):
        with tempfile.TemporaryDirectory() as directory, \
             mock.patch.object(nexhunt, "REPORT_DIR", directory):
            with open(os.path.join(directory, "latest-scan.json"), "w") as handle:
                json.dump({"generated_at": 0,
                           "device": {"model": "Nexus 5", "firmware": "x"},
                           "aps": [], "clients": {}}, handle)
            result, events = self._events(nexhunt._json_report, "markdown")
            path = os.path.join(directory, "nexhunt-report.md")
            self.assertEqual(result, 0)
            self.assertTrue(os.path.exists(path))
            self.assertEqual(events[-1]["event"], "report_complete")

    def test_json_cleanup_emits_only_structured_restore_event(self):
        with mock.patch.object(nexhunt, "restore_wifi", return_value={
                "ok": True, "states": ["monitor_disabled"],
                "failure_reason": ""}):
            result, events = self._events(nexhunt._json_cleanup)
        self.assertIsNone(result)
        self.assertEqual(events[0]["event"], "restore_complete")
        self.assertTrue(events[0]["connected"])

    def test_scan_command_honors_channels_and_dwell(self):
        # --channels/--dwell were parsed but ignored before; the bridge must pass
        # them through so the app can drive a targeted sweep.
        seen = {}

        def fake_scan(channels, dwell, event_sink=None):
            seen["channels"], seen["dwell"] = channels, dwell
            return ({}, {})

        with tempfile.TemporaryDirectory() as directory, \
             mock.patch.object(nexhunt, "REPORT_DIR", directory), \
             mock.patch.object(nexhunt.atexit, "register"), \
             mock.patch.object(nexhunt, "scan", side_effect=fake_scan), \
             mock.patch.object(nexhunt, "_device_info", return_value={
                 "model": "Nexus 5", "firmware": "t"}), \
             redirect_stdout(io.StringIO()):
            rc = nexhunt.json_mode(["scan", "--channels", "1", "6", "--dwell", "5"])
        self.assertEqual(rc, 0)
        self.assertEqual(seen["channels"], [1, 6])
        self.assertEqual(seen["dwell"], 5)

    def test_targets_and_clients_register_wifi_restore(self):
        # Both aliases put the radio in monitor mode via ensure_monitor, so both
        # must register the atexit restore (they didn't before).
        registered = []
        with mock.patch.object(nexhunt.atexit, "register",
                               side_effect=lambda fn: registered.append(fn)), \
             mock.patch.object(nexhunt, "_json_scan", return_value=0):
            nexhunt.json_mode(["targets"])
            nexhunt.json_mode(["clients"])
        self.assertEqual(registered.count(nexhunt._json_cleanup), 2)


class TestJsonPassive(unittest.TestCase):
    """The streaming `--json passive` path the Android app drives."""

    def _run(self, argv, fake_passive):
        output = io.StringIO()
        calls = []
        with mock.patch.object(nexhunt, "passive_capture",
                               side_effect=fake_passive), \
             mock.patch.object(nexhunt, "restore_wifi", return_value={
                 "ok": True, "states": ["monitor_disabled"],
                 "failure_reason": ""}), \
             mock.patch.object(nexhunt.atexit, "register"), \
             mock.patch.object(nexhunt.signal, "signal",
                               side_effect=lambda *a: calls.append(a)), \
             redirect_stdout(output):
            rc = nexhunt.json_mode(argv)
        events = [json.loads(line) for line in output.getvalue().splitlines()
                  if line.strip()]
        return rc, events, calls

    def test_streams_started_ticks_handshakes_then_complete_and_restore(self):
        def fake_passive(channel, poll=4, on_event=None):
            on_event({"event": "passive_tick", "channel": channel,
                      "elapsed": 0, "handshakes": 0, "aps_seen": 3})
            on_event({"event": "handshake", "bssid": "aa:bb:cc:dd:ee:01",
                      "ssid": "lab", "path": "/root/handshakes/lab.pcap"})
            return {"aa:bb:cc:dd:ee:01": "/root/handshakes/lab.pcap"}

        rc, events, _ = self._run(["passive", "--channel", "6"], fake_passive)
        kinds = [e["event"] for e in events]
        self.assertEqual(rc, 0)
        self.assertEqual(kinds[0], "passive_started")
        self.assertEqual(events[0]["channel"], 6)
        self.assertIn("passive_tick", kinds)
        self.assertIn("handshake", kinds)
        # restore is streamed before exit; passive_complete precedes it; and it
        # happens exactly once (passive is NOT in the atexit tuple -> no double).
        self.assertEqual(kinds[-2], "passive_complete")
        self.assertEqual(kinds[-1], "restore_complete")
        self.assertEqual(kinds.count("restore_complete"), 1)
        complete = next(e for e in events if e["event"] == "passive_complete")
        self.assertEqual(complete["handshakes"], 1)

    def test_installs_sigterm_stop_then_resets_it_in_finally(self):
        # SIGTERM must map to a clean stop while parked, and be reset afterward so
        # a later signal can't abort the Wi-Fi restore.
        rc, _, calls = self._run(["passive", "--channel", "6"],
                                 lambda channel, poll=4, on_event=None: {})
        self.assertEqual(rc, 0)
        self.assertEqual(calls[0],
                         (nexhunt.signal.SIGTERM, nexhunt._sigterm_stops_passive))
        self.assertEqual(calls[-1],
                         (nexhunt.signal.SIGTERM, nexhunt.signal.SIG_DFL))

    def test_restore_runs_even_if_capture_raises(self):
        # If the radio dies mid-capture, the finally must still restore Wi-Fi and
        # reset the SIGTERM handler before json_mode reports the failure.
        def boom(channel, poll=4, on_event=None):
            raise nexhunt.NexhuntError("nexutil -m2", 1, "monitor died")

        rc, events, calls = self._run(["passive", "--channel", "6"], boom)
        kinds = [e["event"] for e in events]
        self.assertEqual(rc, 1)
        self.assertIn("restore_complete", kinds)     # restored despite the crash
        self.assertIn("error", kinds)
        self.assertEqual(calls[-1],
                         (nexhunt.signal.SIGTERM, nexhunt.signal.SIG_DFL))

    def test_sigterm_handler_raises_keyboard_interrupt(self):
        with self.assertRaises(KeyboardInterrupt):
            nexhunt._sigterm_stops_passive(15, None)


class TestCompleteBssids(unittest.TestCase):
    def test_returns_only_bssids_with_full_4way(self):
        lines = [
            "94:6a:77:49:d5:65\t1", "94:6a:77:49:d5:65\t2",   # complete (1+2)
            "aa:bb:cc:dd:ee:01\t2", "aa:bb:cc:dd:ee:01\t3",   # complete (2+3)
            "de:ad:be:ef:00:01\t1",                            # incomplete (1 only)
        ]
        self.assertEqual(
            nexhunt.complete_bssids(lines),
            ["94:6a:77:49:d5:65", "aa:bb:cc:dd:ee:01"])

    def test_empty(self):
        self.assertEqual(nexhunt.complete_bssids([]), [])


class TestPassiveCapture(unittest.TestCase):
    def setUp(self):
        nexhunt._ENCAP["tag"] = "ieee-802-11-radiotap"
        nexhunt._DEVICE_INFO["model"] = "Nexus 5"
        nexhunt._DEVICE_INFO["firmware"] = "fw1"
        self.hs = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.hs, ignore_errors=True)
        nexhunt._ENCAP["tag"] = None
        nexhunt._DEVICE_INFO["model"] = None
        nexhunt._DEVICE_INFO["firmware"] = None

    def test_saves_each_networks_handshake_then_stops_on_ctrl_c(self):
        # sleep raises KeyboardInterrupt on the 3rd poll to end the loop
        n = {"sleeps": 0}

        def fake_sleep(_s):
            n["sleeps"] += 1
            if n["sleeps"] >= 3:
                raise KeyboardInterrupt

        def fake_tshark(pcap, flt, fields):
            if "0x0008" in flt:                              # beacons
                return ["94:6a:77:49:d5:65\t7468616e6f73\t6\t-40\t1\t1",
                        "aa:bb:cc:dd:ee:01\t6379706865\t6\t-50\t1\t1"]
            if flt == "eapol":
                return ["94:6a:77:49:d5:65\t1", "94:6a:77:49:d5:65\t2",
                        "aa:bb:cc:dd:ee:01\t2", "aa:bb:cc:dd:ee:01\t3"]
            return []

        extracted = []

        def fake_extract(conv, bssid, out):
            with open(out, "w") as f:
                f.write("hs")
            extracted.append(bssid)
            return out

        def fake_convert(raw, out):
            with open(out, "wb") as f:
                f.write(b"\x00" * 200)
            return out

        with mock.patch.object(nexhunt, "HANDSHAKE_DIR", self.hs), \
             mock.patch.object(nexhunt, "ensure_monitor"), \
             mock.patch.object(nexhunt.subprocess, "Popen", _FakePopen), \
             mock.patch.object(nexhunt, "_pcap_ready", return_value=True), \
             mock.patch.object(nexhunt, "convert", side_effect=fake_convert), \
             mock.patch.object(nexhunt, "_tshark", side_effect=fake_tshark), \
             mock.patch.object(nexhunt, "_extract_handshake", side_effect=fake_extract), \
             mock.patch.object(nexhunt, "log_event"), \
             mock.patch.object(nexhunt.time, "sleep", side_effect=fake_sleep):
            saved = nexhunt.passive_capture(6, poll=0)

        self.assertEqual(set(saved), {"94:6a:77:49:d5:65", "aa:bb:cc:dd:ee:01"})
        self.assertEqual(sorted(extracted), sorted(saved))   # each saved exactly once
        for path in saved.values():
            self.assertTrue(os.path.exists(path) and path.startswith(self.hs))

    def test_parks_on_the_requested_channel(self):
        seen = {}

        def fake_ensure(ch):
            seen["ch"] = ch

        def stop_sleep(_s):
            raise KeyboardInterrupt

        with mock.patch.object(nexhunt, "HANDSHAKE_DIR", self.hs), \
             mock.patch.object(nexhunt, "ensure_monitor", side_effect=fake_ensure), \
             mock.patch.object(nexhunt.subprocess, "Popen", _FakePopen), \
             mock.patch.object(nexhunt, "log_event"), \
             mock.patch.object(nexhunt.time, "sleep", side_effect=stop_sleep):
            nexhunt.passive_capture(11, poll=0)
        self.assertEqual(seen["ch"], 11)   # parked, no hopping

    def test_on_event_streams_a_tick_each_poll_and_a_handshake_per_network(self):
        # The JSON bridge relies on these two event kinds: a heartbeat tick every
        # poll (so the app's tally advances even on an idle channel) and exactly
        # one handshake event the first time a network's 4-way completes.
        events = []
        n = {"sleeps": 0}

        def fake_sleep(_s):
            n["sleeps"] += 1
            if n["sleeps"] >= 3:                              # stop after 2 polls
                raise KeyboardInterrupt

        def fake_tshark(pcap, flt, fields):
            if "0x0008" in flt:                              # beacons
                return ["94:6a:77:49:d5:65\t7468616e6f73\t6\t-40\t1\t1"]
            if flt == "eapol":
                return ["94:6a:77:49:d5:65\t1", "94:6a:77:49:d5:65\t2"]
            return []

        def fake_extract(conv, bssid, out):
            with open(out, "w") as f:
                f.write("hs")
            return out

        def fake_convert(raw, out):
            with open(out, "wb") as f:
                f.write(b"\x00" * 200)
            return out

        with mock.patch.object(nexhunt, "HANDSHAKE_DIR", self.hs), \
             mock.patch.object(nexhunt, "ensure_monitor"), \
             mock.patch.object(nexhunt.subprocess, "Popen", _FakePopen), \
             mock.patch.object(nexhunt, "_pcap_ready", return_value=True), \
             mock.patch.object(nexhunt, "convert", side_effect=fake_convert), \
             mock.patch.object(nexhunt, "_tshark", side_effect=fake_tshark), \
             mock.patch.object(nexhunt, "_extract_handshake", side_effect=fake_extract), \
             mock.patch.object(nexhunt, "log_event"), \
             mock.patch.object(nexhunt.time, "sleep", side_effect=fake_sleep):
            nexhunt.passive_capture(6, poll=0, on_event=events.append)

        ticks = [e for e in events if e["event"] == "passive_tick"]
        shakes = [e for e in events if e["event"] == "handshake"]
        self.assertEqual(len(ticks), 2)                      # one per poll, pre-stop
        self.assertEqual(ticks[0]["channel"], 6)
        self.assertEqual([h["bssid"] for h in shakes],       # emitted once, not per poll
                         ["94:6a:77:49:d5:65"])
        self.assertEqual(shakes[0]["ssid"], "thanos")
        self.assertTrue(shakes[0]["path"].startswith(self.hs))

    def test_on_event_stream_stays_valid_json_when_backend_prints_too(self):
        # Regression: passive_capture's human progress line (print(..., end="",
        # flush=True), meant for the interactive menu) and _json_emit's own
        # print() share one stdout. on_event=events.append (used above) never
        # touches stdout, so it can't catch this. Route on_event through the
        # real _json_emit here so a no-newline print from one poll gets
        # concatenated onto the *next* poll's JSON line exactly as it would for
        # the Android bridge, which reads line-by-line and silently drops any
        # line not starting with "{" (BackendEventParser.parse). That's what
        # froze the app's elapsed counter after the first tick on channel 3.
        n = {"sleeps": 0}

        def fake_sleep(_s):
            n["sleeps"] += 1
            if n["sleeps"] >= 4:                              # stop after 3 polls
                raise KeyboardInterrupt

        def fake_tshark(pcap, flt, fields):
            return []                                         # idle channel

        def fake_convert(raw, out):
            with open(out, "wb") as f:
                f.write(b"\x00" * 200)
            return out

        buf = io.StringIO()
        with mock.patch.object(nexhunt, "HANDSHAKE_DIR", self.hs), \
             mock.patch.object(nexhunt, "ensure_monitor"), \
             mock.patch.object(nexhunt.subprocess, "Popen", _FakePopen), \
             mock.patch.object(nexhunt, "_pcap_ready", return_value=True), \
             mock.patch.object(nexhunt, "convert", side_effect=fake_convert), \
             mock.patch.object(nexhunt, "_tshark", side_effect=fake_tshark), \
             mock.patch.object(nexhunt, "log_event"), \
             mock.patch.object(nexhunt.time, "sleep", side_effect=fake_sleep), \
             redirect_stdout(buf):
            nexhunt.passive_capture(3, poll=0, on_event=nexhunt._json_emit)

        lines = [ln for ln in buf.getvalue().split("\n") if ln.strip()]
        ticks = []
        for line in lines:
            parsed = json.loads(line)                         # must not raise
            if parsed["event"] == "passive_tick":
                ticks.append(parsed["elapsed"])
        self.assertEqual(len(ticks), 3)                        # one per poll
        self.assertEqual(ticks, sorted(ticks))                 # strictly advancing


class TestEnsureKaliPath(unittest.TestCase):
    def test_prepends_missing_kali_dirs(self):
        with mock.patch.dict(nexhunt.os.environ,
                             {"PATH": "/sbin:/system/bin:/system/xbin"}):
            nexhunt._ensure_kali_path()
            parts = nexhunt.os.environ["PATH"].split(":")
        self.assertIn("/usr/bin", parts)          # tshark/tcpdump live here
        self.assertIn("/usr/sbin", parts)
        self.assertLess(parts.index("/usr/bin"), parts.index("/system/bin"))
        self.assertIn("/system/bin", parts)        # original entries preserved

    def test_idempotent_when_already_present(self):
        full = ":".join(nexhunt.KALI_PATH_DIRS + ["/system/bin"])
        with mock.patch.dict(nexhunt.os.environ, {"PATH": full}):
            nexhunt._ensure_kali_path()
            self.assertEqual(nexhunt.os.environ["PATH"], full)


class TestCliDispatch(unittest.TestCase):
    def test_cli_channel_valid_and_invalid(self):
        self.assertEqual(nexhunt._cli_channel(["6"]), 6)
        self.assertIsNone(nexhunt._cli_channel(["157"]))   # 5GHz rejected
        self.assertIsNone(nexhunt._cli_channel(["nope"]))

    def test_cli_passive_parks_channel(self):
        with mock.patch.object(nexhunt, "_apply_phone_timezone"), \
             mock.patch.object(nexhunt.atexit, "register"), \
             mock.patch.object(nexhunt, "passive_capture") as m:
            rc = nexhunt.cli_passive(["6"])
        self.assertEqual(rc, 0)
        m.assert_called_once_with(6)

    def test_cli_passive_bad_channel_returns_2(self):
        with mock.patch.object(nexhunt, "_apply_phone_timezone"), \
             mock.patch.object(nexhunt, "passive_capture") as m:
            self.assertEqual(nexhunt.cli_passive(["157"]), 2)
        m.assert_not_called()

    def test_cli_active_requires_bssid(self):
        with mock.patch.object(nexhunt, "_apply_phone_timezone"), \
             mock.patch.object(nexhunt, "capture_handshake") as m:
            self.assertEqual(nexhunt.cli_active(["6"]), 2)   # missing bssid
        m.assert_not_called()

    def test_cli_active_builds_ap_and_captures(self):
        with mock.patch.object(nexhunt, "_apply_phone_timezone"), \
             mock.patch.object(nexhunt.atexit, "register"), \
             mock.patch.object(nexhunt, "capture_handshake",
                               return_value="/root/handshakes/x.pcap") as m:
            rc = nexhunt.cli_active(["6", "94:6a:77:49:d5:65"])
        self.assertEqual(rc, 0)
        ap = m.call_args.args[0]
        self.assertEqual(ap["bssid"], "94:6a:77:49:d5:65")
        self.assertEqual(ap["channel"], 6)

    def test_cli_crack_usage_when_no_args(self):
        with mock.patch.object(nexhunt, "crack") as m:
            self.assertEqual(nexhunt.cli_crack([]), 2)
        m.assert_not_called()


if __name__ == "__main__":
    unittest.main()

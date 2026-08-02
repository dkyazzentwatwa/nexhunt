import tempfile, shutil
from importlib.machinery import SourceFileLoader
nx = SourceFileLoader("nexhunt", "/usr/local/bin/nexhunt").load_module()

CYPHER = "62:10:d2:93:fc:37"
nx.monitor_on(); nx.ensure_monitor(6)
scratch = tempfile.mkdtemp(prefix="nexhunt_pmf_")
rt = nx.grab(6, 5, scratch)
if not rt:
    print("no capture"); shutil.rmtree(scratch, ignore_errors=True); raise SystemExit
lines = nx._tshark(rt,
    "wlan.fc.type_subtype==0x0008 && wlan.bssid==%s" % CYPHER,
    ["-e", "wlan.ssid", "-e", "wlan.rsn.capabilities.mfpc",
     "-e", "wlan.rsn.capabilities.mfpr"])
print("cypher beacons: %d" % len(lines))
for ln in lines[:3]:
    parts = ln.split("\t")
    print("   ssid=%s  mfpc(capable)=%s  mfpr(required)=%s" % (
        parts[0] if parts else "?",
        parts[1] if len(parts) > 1 else "",
        parts[2] if len(parts) > 2 else ""))
shutil.rmtree(scratch, ignore_errors=True)
print("mfpr=1 => PMF REQUIRED (deauth immune); mfpc=1 only => optional; blank => no PMF")

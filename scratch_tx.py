from importlib.machinery import SourceFileLoader
nx = SourceFileLoader("nexhunt", "/usr/local/bin/nexhunt").load_module()
nx.monitor_on(); nx.ensure_monitor(6)

def tx():
    return int(open("/sys/class/net/wlan0/statistics/tx_packets").read())

a = tx()
n = nx.deauth("62:10:d2:93:fc:37", nx.BROADCAST, count=100)
b = tx()
print("deauth() returned sent:", n)
print("tx_packets before/after:", a, b, "delta:", b - a)
print("=> delta ~100 means frames left the interface; ~0 means AF_PACKET not transmitting")

# nexwatch — Blue-team suite (all-in-one passive defensive monitor)

**Pitch:** An always-on, RX-only Wi-Fi/LAN threat monitor for the Nexus 5 fleet —
it watches YOUR airspace for deauth floods, evil-twins, and impersonation of your
own APs, and **transmits nothing**. The defensive counterpart to `nexhunt`
(offense); same phones, same chroot, opposite direction.

Codename `nexwatch` (offense = hunt, defense = watch). Backend `nexwatch.py`,
app package `com.cypher.nexwatch` — a sibling of the shipped `nexhunt` app,
reusing its theme, bridge, reducer, and component kit.

---

## 1. Why it fits THIS fleet (and the honest limits)

- **RX-only → runs on the WHOLE fleet.** Monitor/RX works on all 3 hammerhead
  units (injection is the only per-unit-flaky path, and this app never injects).
  No known-good-injector gating, no shim staging — every phone is a sensor.
- **Transmits nothing, by design.** All detection is passive observation of
  frames already in the air (WIDS) or of a LAN we've joined (bettercap
  `net.recon`). No deauth, no probing, no active KARMA test. This is the whole
  point — a blue-team box you can leave running in a space you own.
- **Honest limit — 2.4GHz only.** The BCM4339 can't see 5GHz. A 5GHz AP, a 5GHz
  evil-twin cloning your SSID, or a 5GHz-only client are **invisible**. Surfaced
  as a persistent UI caveat, never hidden.
- **Honest limit — monitor and on-LAN are mutually exclusive.** Monitor mode
  disassociates Wi-Fi (per the nethunter skill). So **WIDS mode** (radio in
  monitor, watching mgmt/EAPOL frames) and **On-LAN mode** (joined to your
  network, bettercap watching ARP/DHCP) can never run at the same instant. The
  app makes this an explicit, single mode switch, not a hidden race.
- **Honest limit — one channel at a time.** Parked = full coverage of one 2.4GHz
  channel; hopping = partial coverage of all (a flood on ch11 is unseen while we
  dwell ch1). MVP parks on the watchlisted AP's channel; hop is a later phase.

---

## 2. Primary users & top use-cases

Blue-teamers, home/SOHO defenders, and event/physical-space security running
their **own** space. Top 3:

1. **Home / SOHO defense.** Park nexwatch on your router's channel; get a phone
   notification when someone deauths your AP or stands up an evil-twin of your
   SSID. Register your APs once; it watches them.
2. **Event / physical-space monitoring.** Drop a phone in a room/booth as a
   passive sensor for the duration of an event — catch deauth/beacon floods and
   rogue APs impersonating the venue Wi-Fi, with a severity-ranked incident log
   to hand off.
3. **A fleet of always-on sensors.** Three phones parked on ch 1 / 6 / 11 blanket
   2.4GHz; each runs headless as a foreground service, exports incident reports,
   and (later phase) feeds a fleet aggregator.

---

## 3. Screen-by-screen IA (Compose + Material 3)

Same design language as `nexus5-security-app`: deep near-black slate surfaces,
monospace **only** for machine data (BSSID/MAC/channel/OUI). Swap the offensive
amber signature for a **calm defensive accent** (teal/blue `#4FB0C6`-ish), and
lean hard on the existing semantic ramp — `Ok` green / `Warn` amber / `Danger`
red — extended to a 5-step **severity** scale (info · low · medium · high ·
critical). Reuse `SectionCard`, `StatusChip(tone)`, `SignalMeter`,
`EncryptionBadge`, `EmptyState`, `ErrorBanner`, `AuthorizedUseBanner`,
`ConfirmDialog`, `LabeledValue`, `MonoText`.

Bottom `NavigationBar`, 5 destinations: **Board · Alerts · Watchlist · Airspace ·
Settings** (Airspace can fold into Board for a 4-tab MVP).

- **Board (HERO — live threat status board).** The always-on glance screen. Top:
  a big **posture banner** — calm green "All clear · watching ch6 · 0 active
  threats" vs a severity-tinted "2 active threats" when live. A **mode row**
  (WIDS ch6 / On-LAN / Idle) with the running-service indicator (the cyan "live"
  accent). Live counters (frames seen, APs seen, alerts, uptime) via `wids_tick`.
  Below: the top active `detection` cards, newest/worst first, each a
  severity-toned `SectionCard` with type, BSSID (mono), and a one-line evidence
  summary. Start/stop the monitor here.
- **Alerts (incident timeline).** Severity-ranked, filterable list of every
  detection (de-duped — see §4). Each card: severity chip, type, SSID/BSSID,
  count ("×37 in 12s"), first/last-seen. Tap → **incident detail**: the evidence
  frames (reason codes, client MAC, beacon deltas), the AP's PMF badge, a
  rogue/evil-twin badge, acknowledge + note, and **export this incident**.
- **Watchlist ("My networks").** The user's registered owned APs. Each entry:
  label, SSID, expected BSSID(s) (mono), expected channel/enc, a **PMF badge**
  (802.11w required/capable/disabled), and current status chip — `ok` /
  `impersonated` / `absent` / `clients-deauthed`. "Add current AP" pulls a seen
  AP straight from Airspace. Runs `watchlist-check`.
- **Airspace (passive inventory).** Every AP seen on monitor: SSID, BSSID,
  channel, `SignalMeter`, `EncryptionBadge`, OUI vendor, and **per-AP badges**
  (PMF status, rogue/evil-twin, on-watchlist). In On-LAN mode this tab shows the
  **device list** instead (MAC, IP, vendor, new/known). The "what's out there"
  browser that feeds watchlist and rogue checks.
- **Settings / Mode.** The **WIDS ⇄ On-LAN mode switch** (with the "this drops /
  restores your Wi-Fi, ~1–2 min" caveat), channel park/hop config, notification
  thresholds, the **2.4GHz-only** caveat, authorized-use text, foreground-service
  / battery (duty-cycle) controls, and export/report destination.

---

## 4. Backend `--json` contract

Same bridge as `nexhunt`: `su -c "chroot <chroot> /usr/bin/python3
/usr/local/bin/nexwatch --json <cmd>"`, one `_json_emit({"event": …})` object per
line, `sort_keys=True, default=str`. Streaming shape mirrors `passive_capture`:
`*_started` → periodic `*_tick` heartbeat → per-result events → `*_complete` →
`restore_complete`; SIGTERM→`KeyboardInterrupt`→restore in `finally`; the app
stops a stream with `pkill -TERM -f 'nexwatch --json <cmd>'`. **Everything below
is RX-only** except where noted. Reuses `ensure_monitor`, the `passive_capture`
tcpdump loop, `_tshark`, `parse_aps`, `TSHARK_AP_FIELDS` (+ 2 new PMF fields).

**`wids-monitor --channel N [--hop 1,6,11] [--poll S] [--watchlist FILE]`**
(streaming; the hero). Drives a **custom tshark/tcpdump monitor loop** (NOT
aircrack — same reason `nexhunt` bypasses osdep). Parks (or hops) and classifies
mgmt/EAPOL frames. Events:
- `wids_started {channels, mode:"park"|"hop", poll_seconds}`
- `wids_tick {elapsed, frames, aps_seen, alerts}` — heartbeat so the Board ticks when idle
- `ap_observed {bssid, ssid, channel, signal, enc, oui_vendor, pmf:"required"|"capable"|"disabled"|"none", first_seen, last_seen}` — passive AP inventory
- `detection {type, severity, bssid, ssid, channel, detail, evidence{…}, first_seen, last_seen, count, dedup_key}` where **type** ∈
  `deauth_flood` · `disassoc_flood` (mgmt subtype 0x0c/0x0a rate over threshold; evidence carries `reason_code`, target `client`, per-window count),
  `beacon_flood` (many distinct BSSIDs/SSIDs per window — mdk3-style),
  `eapol_anomaly` (repeated M1 w/o M3, handshake burst after a deauth — reuses the EAPOL msgnr parse),
  `evil_twin` / `rogue_bssid` (a watchlisted or previously-baselined SSID now on an **unexpected BSSID / OUI / channel / encryption**; evidence names the mismatch),
  `karma_probe_response` (one source BSSID answering probe-responses for many distinct SSIDs),
  `pmf_downgrade` (a watchlisted AP that was PMF-required now advertising it disabled)
- `wids_complete {alerts, aps_seen}` → `restore_complete {ok, connected}`

**`lan-recon [--iface wlan0] [--poll S]`** (streaming; **On-LAN mode only** —
requires being joined to the network, radio NOT in monitor). Drives **bettercap**
`net.recon` (passive; `net.probe`, which ARPs, stays OFF — it would transmit).
Events: `lan_started {iface, gateway, subnet}`, `lan_tick {elapsed, hosts}`,
`device {mac, ip, oui_vendor, hostname?, first_seen, state:"new"|"known"}`,
`detection {type: arp_spoof|gateway_mac_change|rogue_dhcp|new_device, severity,
mac, ip, evidence{…}}`, `lan_complete {hosts}`.

**`watchlist-check --watchlist FILE`** (one-shot audit). Does a short multi-channel
2.4GHz sweep (reuses `scan`) and compares each registered entry against what's on
air. Events: `watchlist_started`, then per entry `watchlist_result {label, ssid,
expected_bssids, seen_bssids, status:"ok"|"impersonated"|"absent", rogues:[{bssid,
oui_vendor, channel, enc}], pmf}`.

**`oui-lookup --mac <mac>`** (one-shot; **no radio**). Offline lookup against a
**bundled OUI DB** (IEEE OUI list staged at `/usr/local/share/nexwatch/oui.txt`).
Event: `oui_result {mac, oui, vendor}`. The backend also resolves `oui_vendor` on
every `ap_observed`/`device` so evidence carries the vendor inline.

*(New tshark fields for PMF: `-e wlan.rsn.capabilities.mfpc -e
wlan.rsn.capabilities.mfpr` appended to `TSHARK_AP_FIELDS`; map MFPR=1→required,
MFPC=1→capable, RSN-but-neither→disabled, no-RSN→none. Kismet is a candidate
alternate WIDS engine in a later phase — same event contract.)*

---

## 5. Data model & storage

App-side **Room** DB (survives reboots, queryable for the timeline); backend
writes evidence artifacts to `/sdcard/nexwatch/…` and returns paths (mirrors
`nexhunt`'s REPORT_DIR pattern).

- **`watchlist`** — id, label, ssid, expected_bssids[], expected_channel,
  expected_enc, expected_oui, pmf_expected, owned_clients[] (optional), notes.
- **`incidents`** (append-only) — id, first_seen, last_seen, type, severity,
  bssid, ssid, channel, **dedup_key**, count, evidence(JSON: frame summaries,
  reason codes, client, beacon deltas), evidence_pcap_path, acknowledged, note.
- **`known_devices`** (LAN baseline) — mac, oui_vendor, ip_last, hostname,
  first_seen, last_seen, trusted. `new_device` = MAC not in baseline.
- **`ap_baseline`** (airspace) — bssid → {ssid, channel, enc, pmf, oui, signal,
  first/last_seen}. The reference an `evil_twin`/`rogue_bssid` is judged against.

**De-dup / rate-limit** (critical, §8 risk): the backend stamps every detection
with `dedup_key = type:bssid[:client]` and collapses repeats inside a rolling
window into one incident with a `count` + moving `last_seen`. The app raises **one
notification per dedup_key per cool-off** (e.g. 5 min), escalating only when
severity rises. Keeps a busy apartment from a notification storm.

**Export (incident report):** JSON (full, per-incident, bundling the evidence
pcap) + CSV (timeline summary) to `/sdcard/nexwatch/reports/` — reuses the
`report` command shape. "Export all" / "export one" from Alerts.

---

## 6. Safety & framing

- **Authorized / own-space only.** Keep the `AuthorizedUseBanner`: "Monitor the
  networks and space you OWN or are authorized to defend." Reworded for defense.
- **Transmits nothing — stated plainly in-UI.** No injection, no deauth, no
  probing. RX-only WIDS + passive bettercap `net.recon`. (Because it never
  transmits, there is **no** Advanced/transmit gating — the whole app is the safe
  path.) The one control that *could* radiate, bettercap `net.probe`, is off and
  labeled.
- **Mode-exclusivity surfaced.** The WIDS⇄On-LAN switch spells out the
  side-effect: entering WIDS **drops your Wi-Fi** (monitor disassociates);
  leaving it **restores** Wi-Fi (~1–2 min, per the restore path). No silent
  disconnects.
- **2.4GHz-only caveat surfaced.** A persistent footer/chip: "2.4GHz only — 5GHz
  APs and attacks are not visible." Repeated on the rogue/evil-twin detail so a
  clean pass is never misread as "nothing there."

---

## 7. MVP vs later phases

**MVP (first slice — the honest high-value core, runs on all 3 phones):**
`wids-monitor` **parked on one channel** (the watchlisted AP's) with
**deauth/disassoc-flood** + **evil-twin/rogue-BSSID** detection, the **Watchlist**
("my networks") with **PMF reporting**, the **Alerts** timeline, Android
**notifications**, and a **foreground service** for always-on. Board + Alerts +
Watchlist + Settings screens; Room store; JSON/CSV export. Reuses the entire
`nexhunt` app scaffold (bridge/reducer/theme/components).

**Later phases:** beacon-flood + KARMA + EAPOL-anomaly detectors → channel-hop
mode → **On-LAN hygiene** (bettercap `lan-recon`: new-device, ARP-spoof,
gateway-MAC-change, rogue-DHCP) → **BLE** monitoring (the phone has BLE) →
**fleet aggregation** (ch 1/6/11 phones → one console) → Kismet as an alternate
WIDS engine.

---

## 8. Rough effort + top risks

**Effort (1 dev, heavy reuse of the shipped `nexhunt` app):** backend
`wids-monitor` detectors + PMF fields + bundled OUI DB ≈ 1.5–2 wk; app shell
(reskin theme, new screens on the existing bridge/reducer) ≈ 1 wk; watchlist +
incident Room store + notifications + foreground service ≈ 1 wk. **≈ 3–4 wk to
MVP.** On-LAN/BLE/fleet are later phases on top.

**Top 3 risks / unknowns:**
1. **False-positive tuning.** Deauth/beacon thresholds are environment-dependent
   — a dense apartment block trips them constantly. Needs per-site baselining,
   tunable thresholds, and the dedup/cool-off (§5) to be right, or the tool cries
   wolf. Biggest risk.
2. **Monitor-vs-LAN mode UX.** The mutual exclusivity ("why did my Wi-Fi drop?")
   plus the ~1–2 min restore is genuinely confusing; the mode switch and its
   side-effects must be unmissable, and a perfect same-channel BSSID-clone
   evil-twin is hard to separate from the real AP passively (fall back to
   signal/sequence-number/beacon-timing tells — accept some uncertainty).
3. **Always-on battery/thermal.** Monitor + `tcpdump` + a foreground service on a
   2013 battery; parked single-channel is cheapest, hop is expensive. Needs
   duty-cycling and honest runtime expectations.
</content>
</invoke>

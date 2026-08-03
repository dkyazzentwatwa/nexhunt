# Wardriver + BLE Mapper — build spec

GPS-tagged wardriving for the rooted-Nexus-5 fleet. Same shape as the `nexhunt`
app: a dark-technical Compose + Material 3 front-end over an NDJSON Python backend,
run as `su -c "chroot /data/local/nhsystem/kali-armhf /usr/bin/python3 <backend>
--json <cmd>"`. New sibling app (`com.cypher.wardriver`) + a new backend script
(`/usr/local/bin/nhwardrive`, `wardrive.py`) that **imports** nexhunt's radio
primitives (`ensure_monitor`, the scan hop-loop, `_tshark`, `restore_wifi`,
`parse_aps`, `TSHARK_AP_FIELDS`) — inherits every Nexmon quirk, reimplements none,
modifies nothing. Two observation sources fold into one DB: (a) the Wi-Fi backend
over the bridge, (b) an **app-native** BLE scanner. GPS is attached **app-side**.

## 1. Pitch + why it fits this fleet

**One line:** park or drive with a Nexus 5 and continuously log every Wi-Fi AP,
its clients, and every BLE device — each stamped with lat/lon/time — to a live map,
searchable log, and WiGLE/KML/GPX/pcap exports.

**Fit:** Wardriving is pure passive RX — monitor + `tcpdump`, transmit nothing — so
it runs on **all three** hammerheads, not just the one injector (this app never
needs TX). The 2.4GHz-only BCM4339 is no handicap: 2.4GHz is exactly what mobile
wardriving harvests. It fills a real gap — **WiGLE and Termux hard-require API 24
and cannot be installed on Android 6 / API 23**, so there is no stock wardriver on
these phones. BLE, GPS, and monitor-mode Wi-Fi are all already on the device;
this app is the missing native front-end that ties them together. Fleet mode turns
the 3-phone limitation (one radio, one channel at a time) into an advantage:
park units on 1/6/11 and blanket 2.4GHz in parallel.

## 2. Primary users & top 3 use-cases

**Users:** the fleet operator doing authorized RF surveys / coverage mapping; a
red-team recon walk of an owned campus; BLE asset/beacon inventory.

1. **Drive/walk survey** — start a session, drive, watch APs + BLE accumulate on
   the live map, stop, export WiGLE CSV to upload from a laptop.
2. **Fleet sweep** — 3 phones parked (or slow-rolled) on channels 1/6/11 over one
   area; merge their sessions into one deduped map + export.
3. **BLE inventory** — enumerate BLE beacons/tags in a building, geolocate each by
   strongest-RSSI fix, flag unknown/new devices vs a prior session.

## 3. Screen-by-screen IA (Compose + Material 3, nexus5-security-app language)

One dark scheme (dynamic color off): Amber signature accent, Cyan "live"/streaming
accent, near-black slate surfaces, semantic `Ok/Warn/Danger`. `DataStyle`
monospace is used **only** for BSSID/MAC/channel/lat-lon/paths. Stateless screens
take `UiState` + callbacks; `WardriverApp` wires them to the ViewModel and holds
nav in `rememberSaveable`. Bottom `NavigationBar`, 5 destinations. Reuse the
nexhunt kit verbatim: `SectionCard/SectionHeader`, `StatusChip(Tone)`,
`SignalMeter`, `EncryptionBadge`, `NetworkCard`, `EmptyState`, `ErrorBanner`,
`AuthorizedUseBanner`, `ConfirmDialog`, `MonoText`, `LabeledValue`.

- **Live** *(hero — `Destination.LIVE`, `Icons.Sensors`)*. Idle: a preflight
  summary (`StatusChip` row: root / iface / nexutil / GPS-fix / BLE) and a big
  **Start session** button; a channel-plan control (Hop 1–11 vs Park <ch> for
  fleet). Running: a Cyan live header with elapsed, current channel, **GPS fix**
  (`MonoText` lat/lon + accuracy, or a Warn chip "no fix"), and running counters
  (APs / clients / BLE / distance). Below, a live-scrolling `LazyColumn` of the
  newest observations as compact `NetworkCard`s (SSID/BSSID + `SignalMeter` +
  `EncryptionBadge`; BLE rows show name/addr + RSSI). Stop button → clean restore.
  A TopAppBar gear opens a **Settings sheet** (preflight re-run, Advanced-mode
  toggle, privacy toggles, restore Wi-Fi).
- **Map** *(`Icons.Map`)*. Offline **Compose `Canvas` plot** auto-fit to session
  bounds (equirectangular around the centroid — no tiles, always works). Markers
  colored by signal (`Ok/Amber/Danger`) / type; optional drive-track polyline;
  **Heatmap** toggle (alpha-blended signal density on the same projection).
  Pinch-zoom/pan; tap a marker → detail sheet (reuses `NetworkDetailScreen`
  fields). Phase 2 swaps in osmdroid + cached MBTiles when tiles are sideloaded.
- **Log** *(`Icons.List`)*. Searchable/filterable `LazyColumn` of all observations
  in the session/DB — `NetworkCard` per AP, a BLE variant per device. Search box
  (SSID/BSSID/name/addr) + filter chips (WPA2/WPA3/open, has-clients, BLE-only,
  named-only, this-session vs all). Sort by signal / last-seen / times-seen.
- **Sessions** *(`Icons.Folder`)*. Past sessions with stats (APs/BLE/duration/
  distance, device role). Open one → view on Map/Log, export, delete. **Fleet
  import:** pull a sibling phone's session (adb-pushed DB or WiGLE CSV) and merge
  with best-fix dedupe.
- **Export** *(`Icons.IosShare`)*. Per session: **WiGLE CSV**, **KML**, **GPX**,
  **raw pcap**, each with an Android share sheet. `MonoText` output paths;
  `StatusChip` on completion.

## 4. Backend `--json` contract

NDJSON in nexhunt's exact style: `_json_emit` = `print(json.dumps(payload,
sort_keys=True, default=str), flush=True)`, one `{"event": …}` per line. Streaming
commands emit `*_started` → per-result `observation` events + periodic `*_tick`
heartbeats → `*_complete`, then `restore_complete` in a `finally`. `SIGTERM →
KeyboardInterrupt` for a clean stop; the app stops with `pkill -TERM -f
'nhwardrive --json wardrive'`. All commands drive a **custom `tcpdump`/`tshark`
loop** (the proven Nexmon path — airodump/kismet-osdep fail on this card;
`editcap -F pcap` for aircrack-readable output), **not** kismet. **The backend is
Wi-Fi-only and emits no location** — the app attaches lat/lon on receipt.

- **`preflight`** — reuse nexhunt: `preflight_started`, `check{name,status,detail}`
  ×(root, interface, nexutil, tcpdump/editcap/tshark, storage),
  `device_info{model,firmware,interface,supported_chipset}`, `preflight_complete{ok}`.
- **`wardrive --channels 1..11 --dwell-ms 400 [--handshakes]`** — **hero**, hopping.
  Gentle-disassociate → monitor → cycle channels with short dwell; drives a
  continuous `tcpdump` to a rolling session pcap parsed by `_tshark`.
  Streams: `wardrive_started{channels,dwell_ms}`; per beacon/probe/data frame an
  `observation{kind:"ap",bssid,ssid,channel,signal,enc,seen_at}` and per station an
  `observation{kind:"client",bssid,station,channel,signal,seen_at}`;
  `wardrive_tick{elapsed,channel,aps_seen,clients_seen,frames,pcap_bytes}` each
  poll; on stop `wardrive_complete{aps,clients,pcap}` + `restore_complete{connected}`.
  Optional `--handshakes` opportunistically saves any 4-way it passively hears
  (reuses nexhunt's EAPOL extract) and emits `handshake{bssid,ssid,path}`.
- **`park --channel 6 --poll 4`** — fleet / stationary. Parks one 2.4GHz channel
  (transmit nothing), emits the same `observation` events for everything heard on
  it, plus `park_started` / `park_tick` / `park_complete` / `restore_complete`.
  This is the fleet primitive: run `park 1` / `park 6` / `park 11` across 3 units.
- **`restore`** — reuse nexhunt `restore_wifi` → `restore_complete{ok,connected}`.

**Channel: hop vs park.** Mobile surveys **hop** 1–11 (fast, short dwell) to see
every AP; stationary/fleet units **park** one channel for depth. **Monitor-lock
caveat (encode it):** the firmware pins monitor to the *association* channel, so
both commands **gently disassociate first** (`ensure_monitor` does this) — Wi-Fi
data is therefore down for the whole session, exactly as scan/passive already are,
and is restored on stop. Monitor persists across channel writes; don't bounce
`wlan0`. `error{code,message}` on any failure. BLE and GPS are **not** backend
commands.

## 5. Data model & storage + exports

**GPS (app-side).** `FusedLocationProviderClient` streams fixes (high-accuracy,
~1 s). The ViewModel keeps the freshest fix; when a backend `observation` (or a
BLE scan result) arrives, the geotagger stamps it with current lat/lon/alt/
accuracy/speed/time. Fixes below an accuracy floor are dropped (configurable);
observations with no usable fix are queued briefly, else stored fix-less.

**BLE (app-native, no root).** Android `BluetoothLeScanner.startScan` in-process,
independent of the Wi-Fi radio, so **BLE and Wi-Fi monitor run concurrently**.
Each `ScanResult` → device addr/name/RSSI/tx-power/appearance/company-id →
geotagged → DB, same pipeline as Wi-Fi.

**De-dup = strongest-signal fix.** One row per BSSID / per BLE addr, updated in
place: keep the **best (strongest) signal** sighting and its lat/lon as the AP's
location estimate (mirrors `parse_aps`), plus `first_seen`, `last_seen`,
`times_seen`. Every raw geotagged point also lands in `observations` (capped /
optional) for the track, heatmap, and pcap correlation.

**Room / SQLite (4 tables):**
- `sessions(id, started_at, ended_at, mode, channel_plan, device_role, note,
  ap_count, ble_count, distance_m)`
- `access_points(bssid, session_id, ssid, channel, enc, best_signal, best_lat,
  best_lon, best_alt, best_acc, first_seen, last_seen, times_seen, has_clients)`
- `ble_devices(address, session_id, name, addr_type, best_rssi, best_lat,
  best_lon, appearance, company_id, first_seen, last_seen, times_seen)`
- `observations(id, session_id, kind, key, signal, channel, lat, lon, alt, acc,
  speed, ts)` — `kind ∈ {ap, client, ble}`, `key` = bssid/station/addr.

**Exports (app-side from Room; pcap from backend):**
- **WiGLE CSV** — `WigleWifi-1.6` pre-header + `MAC,SSID,AuthMode,FirstSeen,
  Channel,RSSI,CurrentLatitude,CurrentLongitude,AltitudeMeters,AccuracyMeters,Type`
  (`Type` = WIFI / BLE). Upload to WiGLE.net from a desktop — the whole reason this
  app exists on API 23.
- **KML** — a `Placemark` per AP/BLE (Point at best fix, name=SSID/BLE-name,
  description=BSSID/enc/signal), styled by enc; optional drive `gx:Track`.
- **GPX** — a `wpt` per AP/BLE + a `trk` of the geotagged fixes (the drive path).
- **Raw pcap** — the backend session capture (`tcpdump` output), shared as-is.

## 6. Safety & authorized-use

- **Banner** — reuse `AuthorizedUseBanner` (amber, `Icons.Shield`), reworded:
  "Passive receive only — logs publicly-broadcast identifiers of networks/devices
  around you. For authorized surveys; respect local law and privacy. Monitor mode
  interrupts this phone's Wi‑Fi while active." Shown on Live + before the first
  session, acknowledged once per session via `ConfirmDialog`.
- **What transmits: nothing.** `wardrive` and `park` are monitor + `tcpdump` only —
  RX on all three units, no injection, no probing, no deauth (that stays in
  nexhunt). This app is **RX-only by design**.
- **Advanced-mode gate** (persisted toggle, nexhunt pattern) guards the *sensitive
  logging* choices, not TX: logging **client station MACs**, retaining **raw
  pcap**, and low-latency continuous BLE. Default off.
- **Privacy note.** Recording third parties' AP/BLE identifiers + locations is
  sensitive and can be PII-adjacent. Mitigations: storage is **local-only** (no
  network egress from the app), an **anonymize** option (drop SSID/BLE-name, hash
  the last MAC octets), one-tap **purge session**, and a note that BLE/Wi-Fi MAC
  randomization inflates device counts (random addresses ≠ unique devices).

## 7. MVP vs later phases

- **MVP (first vertical slice):** `preflight` + **`wardrive` (hop)** backend with
  unit tests for each event shape; app-side fused-location geotagger; Room
  (`sessions` / `access_points` / `observations`); **Live** hero screen (running
  stats + live `NetworkCard` list); **Map** as the Canvas plot; **WiGLE CSV**
  export; clean Wi-Fi restore. **Wi-Fi APs only, one phone.** Proves the whole
  chain — bridge → geotag → DB → live UI → export — on all three units.
- **Phase 2:** app-native **BLE** (`ble_devices`, merged live list + Log);
  **`park` + fleet mode** (device_role, 1/6/11 split, sibling-session import +
  dedupe); **KML/GPX/pcap** exports; **Log** search/filter; Sessions screen.
- **Phase 3:** offline **osmdroid + cached MBTiles** and a real heatmap;
  opportunistic `--handshakes`; cross-fleet merge/upload workflow; client-MAC and
  distance-traveled polish.

## 8. Effort & top risks

**Rough effort (1 dev):** backend `wardrive`/`park` + tests ~2–3 d (mostly reuse);
geotagger + Room + Live + Canvas map + WiGLE export (MVP) ~1.5–2 wk; BLE ~3–4 d;
fleet mode + KML/GPX/pcap ~1 wk; offline tiles + heatmap ~4–5 d. **MVP ≈ 2 weeks;
full ≈ 5–6 weeks.**

**Top 3 to resolve first:**
1. **Hop timing vs stability.** Can the BCM4339 hop 1–11 at sub-500 ms dwell for a
   30–60 min drive without the iface flapping ("Network is down"), and does
   gentle-disassociate free the channel every session? adb drops mid-monitor
   (per the skill) — the app must run the session self-contained on the phone, not
   depend on the adb tether. Needs an on-device timing/soak test.
2. **GPS quality + time alignment.** Urban-canyon accuracy, and attaching the right
   fix when beacons arrive batched per hop (skew between backend `seen_at` and the
   app's fix). Decide sampling rate, accuracy floor, and interpolation.
3. **Offline map + storage.** Is the Canvas plot "enough," or is osmdroid+MBTiles
   needed (and where do tiles come from with no data)? Plus rolling-pcap size caps
   on `/sdcard` for long drives, and BLE MAC randomization limiting BLE value.

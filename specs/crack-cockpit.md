# Crack Cockpit — spec

**Pitch:** an on-device cracking lab for the Nexus 5 fleet — import the handshakes
`nexhunt` captured, run WPA dictionary/mask/rule jobs on the chroot's aircrack-ng
(and hashcat, if it runs), watch honest live speed/ETA, and one-tap **offload** the
hardened cases to a real rig.

## 1. Why it fits this fleet (and pairs with nexhunt)

`nexhunt` is the **capture** half: it parks in monitor mode and drops complete
4-way handshakes into `/root/handshakes/*.pcap` (classic pcap, single-network,
aircrack-readable — already `editcap -F pcap`'d). It even ships a `--json crack`
that shells `aircrack-ng <pcap> -w <wordlist>`. Crack Cockpit is the **compute**
half that grows that one command into a real lab: targets, wordlists, a job queue,
a results vault, and streamed telemetry.

Honest reality: the SoC is a 2013 quad-core Krait, ARMv7 armhf, **CPU-only**. WPA
is deliberately slow to hash — expect low **hundreds to a few thousand H/s**. A
rockyou run is hours; a real keyspace is effectively never; the chip heat-soaks and
throttles under sustained load. So the app is built around **honest ETAs computed
from rolling recent speed**, a throttle indicator, and a promoted **offload path**
(export `.hc22000`, share to a desktop/hashcat rig). On-device cracking is for
weak/known PSKs and demos; the cockpit's job is to tell you the truth fast and hand
off the rest. It never touches the radio — pure compute over files `nexhunt` made.

## 2. Primary users & top use-cases

Security researchers running the 3× hammerhead fleet on **their own / authorized**
test APs. Top 3:
1. **Verify a lab PSK** — import a `nexhunt` handshake, run a small wordlist on
   aircrack-ng, confirm the key on-device in minutes.
2. **Triage then offload** — convert captures to `.hc22000`, glance at the ETA,
   decide "crack here" vs "export to the rig", export in one tap.
3. **Queue & review** — line up several captures against a wordlist overnight, come
   back to a results vault of recovered PSKs and export a cracked-networks report.

## 3. Screens & IA (Compose + Material 3, `nexus5-security-app` design language)

One dark scheme, amber signature accent, **cyan "live" accent** for running jobs,
near-black slate surfaces, semantic ok/warn/error. `MonoText`/`DataStyle` **only**
for machine data (BSSID, hash, PSK, path, H/s, mask). Stateless screens take
`UiState` + callbacks; `CrackApp` shell holds nav in `rememberSaveable`. Package
`com.cypher.crackcockpit`, sibling to the existing `com.cypher.nexhunt` app.

Bottom `NavigationBar`, 5 destinations (hero centered):

**Captures** — cards from `/root/handshakes` (reuses nexhunt's list): SSID, BSSID
(mono), size, EAPOL message badges (1-4), complete/partial badge, and a "converted"
chip once a `.hc22000` exists. Actions: **Convert** (hcxpcapngtool → WPA + PMKID)
and **Use as target**. Empty state points at `nexhunt passive`.

**Wordlists** — top: a **disk-free meter** (warn/error color at the ~hundreds-of-MB
reality). Rows: name, path (mono), human size, cached line count (or "—"), location
badge (`chroot`/`sdcard`). **Import** registers an `/sdcard` list (track-in-place by
default; copy only with a size guard). Later: rules & masks sub-tabs.

**Run — the hero / live monitor.** When a job runs: engine badge (aircrack-ng /
hashcat), target ESSID + BSSID (mono), mode (dict/mask/rule), a large **live speed
readout in H/s** (mono, cyan), **progress bar + %**, an **honest ETA** ("~14h @ 380
H/s" or "exhausting keyspace — offload"), recovered count, elapsed, and a
**thermal/throttle chip** (°C + throttle warning). A capped mono `crack_output`
console below. Big **STOP** (pkill -TERM → clean checkpoint). Right beside the ETA:
an **Offload** action (export `.hc22000` to share). When idle: a **New job** launch
sheet (target → engine → wordlist / mask / rules → session name).

**Queue & History** — job cards with a status chip (queued / running / cracked /
exhausted / stopped / error), engine, target, mode, final speed, recovered,
timestamps. Reorder/cancel queued; tap a stopped hashcat job → **Resume**
(`--restore`).

**Vault** — one card per recovered network: ESSID, BSSID (mono), **PSK** (mono,
tap-to-reveal + copy), engine, when, source capture. Export bar: **cracked report**
(.md/.csv → `/sdcard`) and per-target **`.hc22000` offload**.

Component kit first: `JobCard`, `SpeedEta`, `ThrottleChip`, `WordlistRow`,
`ResultCard`, `DiskMeter`, `EngineBadge`, plus reused card/badge/empty/error/confirm
from the reference app. `LazyColumn` everywhere; keep it lean (slow CPU, no heavy
animation).

## 4. Backend `--json` contract

New backend `crackcockpit.py` → `/usr/local/bin/crackcockpit` in the chroot,
launched exactly like nexhunt: `su -c "chroot /data/local/nhsystem/kali-armhf
/usr/bin/python3 /usr/local/bin/crackcockpit --json <cmd>"`. Same conventions as
nexhunt: `_ensure_kali_path()` at start (bare-chroot PATH trap), one
`json.dumps(..., sort_keys=True)` object per line via `_json_emit`, streaming cmds
trap `SIGTERM → KeyboardInterrupt` and restore in `finally`, `error{code,message}`
on failure. App stops a stream with `pkill -TERM -f 'crackcockpit --json crack-start'`.

| subcommand | binary | streams (event → key fields) |
|---|---|---|
| `preflight` | probes | `check{name,status,detail}` for root, PATH, aircrack-ng ver, **hashcat ver + `--backend-info`** (does it run on armhf?), hcxpcapngtool ver, disk-free MB → `preflight_complete{ok, engines:[...], disk_free_mb}`. This is where engine availability is decided at runtime; UI disables hashcat if absent. |
| `list-captures` | fs / tshark | **reuses nexhunt's row shape** — read `/root/handshakes/*.pcap`, emit `captures{captures:[{name,path,size,modified,sha256,messages,complete}]}` (may shell `nexhunt --json captures` verbatim). Also lists derived `.hc22000`. |
| `convert --pcap <p> [--type wpa\|pmkid\|both]` | **hcxpcapngtool** | `convert_started{pcap}` → `convert_result{kind, hc22000_path, hash_count, essid}` (per WPA/PMKID) → `convert_complete{outputs:[...], wpa, pmkid}`. |
| `list-wordlists` | fs | `wordlists{wordlists:[{name,path,size,lines,present,location}], disk_free_mb}`. Line count is cached (counting rockyou each call is too slow). |
| `import-wordlist --path <p> [--copy]` | fs | `wordlist_imported{name,path,size,location}` or `error{code:"low_disk"}` (size-guard before any copy). |
| `crack-start --engine <e> --target <p> [--wordlist \| --mask \| --rules] --job-id <id> [--session <s>]` | **aircrack-ng** \| **hashcat** | `crack_started{job_id,engine,mode,target,essid,wordlist/mask,keyspace?}` → periodic `crack_status{job_id,speed_hs,progress_pct,eta_seconds,recovered,temp_c,throttle}` → `crack_cracked{job_id,essid,bssid,psk}` (hashcat may hit several) → `crack_complete{job_id,status,recovered,elapsed_seconds}`. Raw lines pass through as nexhunt's `crack_output{text}`. |
| `crack-stop --job-id <id>` | signal | app sends `pkill -TERM`; backend checkpoints (hashcat quit-after-checkpoint so `--restore` works) → `crack_stopped{job_id,restore_point}` → `crack_complete{status:"stopped"}` in `finally`. |
| `crack-resume --job-id <id>` | hashcat | `--restore` from the saved session → resumes the `crack_status` stream. |
| `jobs [--id <id>]` | fs | `jobs{jobs:[{id,engine,mode,target,status,speed_hs,progress_pct,eta_seconds,started,finished,recovered}]}`. |
| `results` | fs / potfile | `results{results:[{essid,bssid,psk,engine,job_id,cracked_at,capture}]}`. |
| `export --format hc22000\|report\|csv --job <id>` | fs | writes to `/sdcard/crackcockpit/`, emits `export_complete{format,path,size}`. |

**Status mapping.** hashcat runs with `--status --status-json --status-timer N`;
parse each JSON status → one `crack_status` (`progress[]`→%, `devices[].speed`→H/s,
`devices[].temp`→°C, `estimated_stop_time`→ETA). aircrack-ng stdout
(`… keys tested (NNNN k/s)`, `Current passphrase:`) is regex-parsed to the **same**
shape; ETA = remaining_keys / rolling_recent_rate. hcxpcapngtool writes hashcat
**mode 22000** (unified PMKID+EAPOL); if the chroot's build is older (2500/16800),
fall back and note it in `convert_complete`.

## 5. Data model & storage

Base `/root/crackcockpit/` (mirrors nexhunt's `/root/nexhunt`):
- `hashes/*.hc22000` — converted targets.
- `wordlists/` + `wordlists.json` — registry `{name,path,size,line_count,location}`;
  big lists tracked **in place** on `/sdcard`, small ones optionally copied in.
- `jobs/<job_id>.json` — the job record **and** the queue (status `queued` = pending).
  `{id,created,engine,mode,target,wordlist|mask|rules,session,status,speed_hs,
  progress_pct,eta_seconds,recovered:[psk],started,finished}`. Persist on **every**
  transition — an adb drop / SIGHUP during Wi-Fi ops can kill the process mid-job
  (per the nethunter skill), so history must survive it.
- `sessions/<name>.restore` + `.potfile` — hashcat resume state.
- `results.json` (+ mirror hashcat potfile) — the vault.
- `history.log` — append-only NDJSON of job lifecycle.

**Exports** (user-visible, for offload) → `/sdcard/crackcockpit/`: `.hc22000` files
and `cracked-report.md` / `.csv`.

## 6. Safety & authorized-use

- Persistent banner: **"Only crack handshakes you captured from networks you own or
  are explicitly authorized to test."**
- **Nothing transmits.** This app is pure compute over local files — no radio, no
  monitor mode, no network egress. Its only "outbound" is a **user-initiated**
  export to `/sdcard` (a file you then choose to share); the app never uploads.
- It **consumes captures created under authorization** by nexhunt; it inherits, not
  weakens, that boundary.
- Safe-by-default: aircrack-ng **dictionary** is the promoted path. **Advanced mode**
  (persisted toggle) gates mask/rule modes and any future networked-rig submit, each
  behind an authorized-use `ConfirmDialog`. A submit-to-rig endpoint, if ever added,
  is user-supplied only — never taken from file contents or any observed source.

## 7. MVP vs later phases

**MVP (first slice)** — build straight on nexhunt's proven path:
`preflight` (engine + disk probe) · `list-captures` (reuse nexhunt format) ·
**aircrack-ng dictionary** `crack-start`/`crack-stop` streaming · the **Run** hero
with live speed/ETA/throttle + STOP · a minimal **Vault** reading recovered keys ·
one tracked wordlist. Deliberately no hashcat, no convert, no queue yet.

**Phase 2** — hcxpcapngtool `convert` (`.hc22000` + PMKID); **hashcat engine iff
preflight proves it runs**; wordlist registry + import + disk warnings; job queue +
persistence + history.

**Phase 3** — **mask & rule** modes (hashcat); **resumable sessions**
(`--restore`); offload-export polish; thermal telemetry.

**Phase 4 (optional)** — submit `.hc22000` to a networked cracking box (Advanced +
explicit confirm + user-supplied endpoint).

## 8. Effort & top risks

**Effort (rough):** backend ~2-3 days (convert, job model, hashcat status-json
parsing are the meat; aircrack MVP reuses nexhunt's `crack()`), app ~4-6 days (5
screens + reducer + streaming + component kit), device proof ~1-2 days. ~1.5-2 weeks
for MVP + Phase 2. Verification ladder unchanged: `python3 -m unittest` (every event
shape) → `./gradlew testDebugUnitTest assembleDebug lintDebug` → drive on the phone
over adb (real running job, real `crack_status`, real STOP + checkpoint).

**Top 3 risks / unknowns:**
1. **hashcat-on-armhf availability (biggest).** hashcat wants OpenCL; a 2013 Krait
   has no usable compute device, and hashcat may be unpackaged for armhf or fail
   `--backend-info` outright. **nexhunt requires only aircrack-ng and references
   hashcat/hcx nowhere** — treat aircrack-ng as the realistic default and make the
   whole hashcat/hc22000/mask/rule path **degrade gracefully** when `preflight` says
   no. Verify on-device before committing Phase 2/3.
2. **Disk pressure.** rockyou is ~130 MB against ~hundreds of MB free; a copy can
   fill the fs and break dpkg/captures. Track lists in place, size-guard every
   copy/convert, show the disk meter, and refuse work below a threshold. `.hc22000`
   + potfiles also accumulate — surface and prune them.
3. **Thermal throttle & honest ETA.** Sustained WPA hashing heat-soaks the SoC; measured
   H/s drifts down, so ETA must come from a **rolling recent rate**, be shown with a
   throttle warning, and always sit next to the Offload CTA. Unknowns: stable k/s
   parse from the chroot's aircrack build; whether `/sys/class/thermal/*/temp` is
   readable from the chroot; hcxpcapngtool's mode-22000 support.

# Install from a stock phone (complete beginner guide)

This walks you all the way from a **stock, locked Nexus 5** to a phone that can run nexhunt. It's long because it's honest about every step.

> 🛑 **Read this box before anything else.**
>
> - **This wipes your phone.** Unlocking the bootloader erases all data. Back up first.
> - **There is a real risk of bricking** (making the phone unbootable) if you flash the wrong file. It's low if you follow steps carefully, but it's not zero.
> - **It voids your warranty** and can't always be cleanly undone.
> - **We did not test this flashing process** while building nexhunt — the phone we developed on was already set up. The steps below are the standard, well-established Nexus 5 procedure, but **software versions and download links drift over time.** Treat the official project pages (linked throughout) as the source of truth, and stop if something doesn't match.
> - If you're not comfortable with any step, it's completely fine to stop. You can't "half" this.

If you already have a rooted Nexus 5 with Kali NetHunter installed, **skip this whole page** and go to [Installing nexhunt](installing-nexhunt.md).

---

## The map

```
stock phone
   │  unlock bootloader        (wipes device)
   ▼
unlocked
   │  flash a NetHunter-compatible ROM + kernel   (LineageOS 14.1 for hammerhead)
   ▼
custom ROM
   │  flash Magisk             (root)
   ▼
rooted
   │  flash Kali NetHunter     (adds nexutil + Nexmon firmware + tools app)
   ▼
NetHunter
   │  install the Kali chroot  (from the NetHunter app)
   ▼
ready  →  install nexhunt
```

Why a custom ROM? NetHunter needs a **kernel with wireless-injection patches** (the "Re4son" kernel). For the Nexus 5, the current Kali NetHunter image is built for **LineageOS 14.1 (Android 7.1 "Nougat")**, so that's the ROM this guide targets. Yes, it's old software — the Nexus 5 is a 2013 phone. That's expected.

---

## What you need

- A **Nexus 5 (hammerhead)** and its USB cable.
- A **computer** (Windows, macOS, or Linux).
- **~1 hour** and patience.
- Downloads (get these from the official sources below — don't grab random mirrors):
  - **Android platform-tools** (`adb` + `fastboot`) — from [developer.android.com/tools/releases/platform-tools](https://developer.android.com/tools/releases/platform-tools).
  - **TWRP recovery** for `hammerhead` — from [twrp.me](https://twrp.me/Devices/) (search "Nexus 5").
  - **A NetHunter-compatible ROM for hammerhead** — LineageOS 14.1. Official LOS no longer builds for this old device, so it comes from community archives; the [Kali NetHunter device page](https://www.kali.org/get-kali/#kali-mobile) and the NetHunter docs point to the supported image.
  - **Magisk** (root) — from [github.com/topjohnwu/Magisk](https://github.com/topjohnwu/Magisk/releases).
  - **Kali NetHunter for hammerhead** — from the [official NetHunter images](https://www.kali.org/get-kali/#kali-mobile). Match the image to your ROM (the Nexus 5 image is the LineageOS-Nougat build).

> The exact filenames and versions change. The authoritative, always-current instructions are the **[official Kali NetHunter install docs](https://www.kali.org/docs/nethunter/installing-nethunter/)**. This guide explains *what each step does* so those docs make sense; when in doubt, follow Kali's docs.

---

## Step 0 — Back up

Unlocking wipes everything. Copy photos, files, and anything else off the phone now. Note your Google account so you can sign back in.

## Step 1 — Install adb & fastboot on your computer

Unzip platform-tools somewhere and confirm the tools run:

```bash
adb version
fastboot --version
```

If your OS says "command not found," add the platform-tools folder to your `PATH`, or run the tools from inside that folder.

## Step 2 — Turn on Developer Options

On the phone:

1. **Settings → About phone → tap "Build number" 7 times** until it says you're a developer.
2. **Settings → Developer options →** enable **USB debugging** and **OEM unlocking**.
3. Plug the phone into the computer. A prompt appears on the phone — **Allow USB debugging**. Accept it.

Confirm the computer sees the phone:

```bash
adb devices
```

You should see your device's serial and the word `device`. If it says `unauthorized`, re-accept the prompt on the phone.

## Step 3 — Unlock the bootloader (this wipes the phone)

Reboot into the bootloader and unlock:

```bash
adb reboot bootloader
fastboot oem unlock
```

On the phone, use the volume keys to select **Yes** and confirm with power. The phone wipes and unlocks. Then:

```bash
fastboot reboot
```

Let it boot once, then set up Developer Options + USB debugging again (Step 2) since the wipe reset them.

## Step 4 — Flash TWRP recovery

TWRP is a custom recovery that can flash ROMs and zips. With the TWRP image file for hammerhead downloaded:

```bash
adb reboot bootloader
fastboot flash recovery twrp-hammerhead.img      # use the real filename
fastboot reboot recovery
```

Use volume + power to boot into recovery if it doesn't go there automatically. You're now in TWRP. If it asks to "keep system read-only," swiping to **Allow modifications** is fine.

## Step 5 — Flash the ROM (LineageOS 14.1)

1. In TWRP: **Wipe → Format Data** (type `yes`) if this is a fresh start, then **Wipe → Advanced Wipe →** select Dalvik, Cache, System, Data.
2. Copy the ROM zip to the phone (TWRP has an ADB sideload mode, or use `adb push rom.zip /sdcard/`).
3. **Install → select the LineageOS zip → swipe to flash.**
4. Don't reboot yet — continue to Magisk and NetHunter first (flashing them together avoids extra reboots).

> If you want Google apps, this is where you'd normally flash a matching **GApps** package too. It's optional — nexhunt doesn't need it, and skipping GApps keeps the phone lighter.

## Step 6 — Flash Magisk (root)

Rename the Magisk `.apk` to `Magisk.zip` if your TWRP won't flash `.apk` directly, then **Install → Magisk.zip → swipe to flash.** This roots the phone.

## Step 7 — Flash Kali NetHunter

Still in TWRP: **Install → the Kali NetHunter hammerhead zip → swipe to flash.** This installs:

- the injection-capable kernel,
- the **Nexmon** firmware and **`nexutil`** (what lets the internal chip do monitor mode),
- the NetHunter app and store.

Now **Reboot → System.** First boot after all this can take several minutes — be patient.

## Step 8 — Install the Kali chroot

1. Open the **NetHunter** app.
2. Open the **Kali Chroot Manager** and install a chroot (the **full** image has the most tools; **minimal** is smaller). This downloads a few GB — use Wi-Fi and make sure you have space.
3. When it finishes, open **NetHunter Terminal → Kali** to get a root shell inside Kali.

## Step 9 — Verify Nexmon monitor mode works

In the NetHunter Kali terminal:

```bash
# identify the chip (d4335 == BCM4339 on the Nexus 5)
cat /sys/class/net/wlan0/device/modalias

# nexutil should report your card
/system/xbin/nexutil -V

# enable monitor mode, check, disable
/system/xbin/nexutil -m2
/system/xbin/nexutil -m       # should print: monitor: 2
/system/xbin/nexutil -m0
```

If `nexutil -m2` gives `monitor: 2`, your card can do monitor mode. 🎉

If you hit `__nex_driver_io: error` lines — that's normal noise on this card, ignore it as long as `monitor:` reads `2`. If nothing works, see [Troubleshooting](troubleshooting.md).

## Step 10 — Install nexhunt

You now have everything nexhunt needs. Continue to **[Installing nexhunt →](installing-nexhunt.md)**.

---

## If something goes wrong

- **Phone won't boot / bootloop:** boot back into TWRP (hold Volume Down + Power), and re-flash the ROM. Your data may be gone but the phone is usually recoverable.
- **"No OS installed" in TWRP:** you wiped System and haven't flashed a ROM yet — flash the ROM (Step 5).
- **Totally stuck:** the Nexus 5 can be fully restored with Google's stock factory image via fastboot. Search "Nexus 5 factory image hammerhead" on Google's official developer site.
- More: [Troubleshooting](troubleshooting.md) and the [official NetHunter docs](https://www.kali.org/docs/nethunter/installing-nethunter/).

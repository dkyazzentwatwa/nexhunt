# Cracking Passwords

Once you have a handshake (see [capturing-handshakes.md](capturing-handshakes.md)), you test it against a **wordlist** — a big list of candidate passwords. If the network's password is in the list, you find it. If it isn't, you don't. That's the whole idea, and it's exactly how you prove your own password is strong.

> **Only crack handshakes from your own networks.** Cracking someone else's is illegal.

## The honest truth about speed

The Nexus 5's 2013 processor is **slow** at cracking. It's fine for testing a small wordlist or confirming a known password. For anything serious, **copy the capture to a laptop/desktop** and crack there — it'll be 100× faster.

```
cp /root/handshakes/*.pcap /sdcard/     # then pull it off the phone
```

## Wordlists

A wordlist is just a text file of passwords, one per line. The classic is **rockyou** (~14 million common passwords). On Kali it's usually compressed — unzip it once:

```
gunzip /usr/share/wordlists/rockyou.txt.gz
ls -la /usr/share/wordlists/rockyou.txt
```

You can also make a tiny test wordlist that includes your own password to prove the whole chain works:

```
printf 'wrongpass\nMyActualWifiPassword\ntest123\n' > /root/test.txt
```

## Option A — aircrack-ng (simplest)

Feed it the capture and a wordlist:

```
aircrack-ng /root/handshakes/my_home_network_*.pcap -w /usr/share/wordlists/rockyou.txt
```

If it finds the password:

```
KEY FOUND! [ MyActualWifiPassword ]
```

nexhunt's **3) Crack a handshake** menu does exactly this for you — pick the capture, give it a wordlist path.

## Option B — hashcat (faster, modern)

`hashcat` is the serious cracker. It needs the capture converted to its format first (using **hcxtools**):

```
# convert a capture into hashcat's WPA format
hcxpcapngtool -o hash.hc22000 mycapture.pcapng

# crack it with a wordlist (mode 22000 = WPA)
hashcat -m 22000 hash.hc22000 /usr/share/wordlists/rockyou.txt
```

- `-m 22000` tells hashcat it's a modern WPA handshake/PMKID.
- Add `--show` after it finishes to print any found password again.
- On the phone hashcat runs on the CPU (slow). On a computer with a GPU it's dramatically faster — another reason to crack off-device for real work.

## Option C — hydra (for logins, not Wi-Fi)

`hydra` cracks **login services**, not Wi-Fi handshakes. Use it to test the password on a device's admin page, SSH, FTP, etc. — for example, testing your own router's admin login:

```
# test SSH logins from a wordlist (your own device!)
hydra -l admin -P /usr/share/wordlists/rockyou.txt ssh://192.168.1.1
```

- `-l admin` = the username · `-P file` = the password list
- Swap `ssh://` for `ftp://`, `http-get://`, etc.
- This is for auditing your own services' passwords — not Wi-Fi handshakes.

## Reading the result

- **Found:** the tool prints the password. If it's your own network and it was found quickly, your password is weak — change it to something long and random.
- **Exhausted / not found:** the password wasn't in your wordlist. For your own network, that's the *good* result — it means common-password lists won't crack you.

## Realistic expectations

- Cracking only finds passwords that are **in your wordlist**. A random 12+ character password essentially can't be cracked this way.
- WPA3 and enterprise (802.1X) networks aren't targets for this classic handshake method.
- This is a **test of password strength**, not a magic "get any Wi-Fi" button.

Next: **[more-tools.md](more-tools.md)** for network scanning, MITM, and exploitation.

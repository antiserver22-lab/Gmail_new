<h1 align="center">venphish</h1>

<p align="center">
<b>Instagram, Facebook, Gmail, Netflix, Discord and 7 more login pages.</b><br>
Checks stolen logins against the real service, then replays the session to get past 2FA.
</p>

<p align="center">
<img src="https://img.shields.io/badge/templates-12-blue">
<img src="https://img.shields.io/badge/validators-6_live-brightgreen">
<img src="https://img.shields.io/badge/deps-none-success">
<img src="https://img.shields.io/badge/termux%20%7C%20linux%20%7C%20windows-supported-orange">
<img src="https://img.shields.io/github/stars/M4xSec/venphish?style=social">
</p>

---

Most phishing tools stop at saving the password. This one checks it against the real service the second it lands, so you know straight away whether it works, and when it does it keeps the session too. Hit enter and a browser opens already inside the account. No password typed, no 2FA prompt.

```bash
git clone https://github.com/M4xSec/venphish.git
cd venphish
python3 venphish.py
```

No pip install. No requirements file. Pure Python standard library.

---

## Templates

| | | | |
|:--|:--|:--|:--|
| Instagram | Facebook | Google / Gmail | Microsoft 365 |
| Netflix | Discord | GitHub | LinkedIn |
| X / Twitter | Apple iCloud | Yahoo Mail | Amazon |

Every page is rebuilt from the current live site, down to the fonts, spacing and error text.

## Live credential checking

Six of them verify the password against the real service as it arrives:

| Template | How | What you get back |
|:--|:--|:--|
| Microsoft | OAuth2 | access and refresh tokens |
| Instagram | web API | session cookies |
| Discord | web API | auth token |
| GitHub | web form | session cookies |
| Google | IMAP | confirmed working |
| Yahoo | IMAP | confirmed working |

Four verdicts come back: `VALID` works right now, `INVALID` wrong password, `UNVERIFIED` service unreachable or MFA in the way, `UNVALIDATED` no checker for that page.

MFA, captcha and checkpoint responses still count as valid. They prove the password is right.

## Session replay

A working login saves the session, not just the password.

```
inject 4
```

Chrome opens already logged in. Cookies go in over DevTools Protocol so httpOnly works properly, tokens bootstrap into localStorage. No browser on the box? A portable Chromium pulls itself down on first use, 150 MB, once.

Instagram, GitHub, Discord and Microsoft.

## Visitor logging

Everyone who opens the link gets logged before they type anything: IP, city, country, ISP, device, browser, referer. Behind a tunnel the real address is read from the proxy headers, and those are only trusted when the connection comes from the tunnel, so nobody can spoof one.

---

## Install

### Termux

```bash
pkg update && pkg install python openssh git
git clone https://github.com/M4xSec/venphish.git
cd venphish && python venphish.py
```

Capture and tunnelling work fully on Android. Session replay needs a desktop browser.

### Linux

```bash
sudo apt install python3 openssh-client     # debian, ubuntu, kali, parrot
sudo dnf install python3 openssh-clients    # fedora
sudo pacman -S python openssh               # arch

git clone https://github.com/M4xSec/venphish.git
cd venphish && python3 venphish.py
```

### Windows

```powershell
winget install Python.Python.3.12
git clone https://github.com/M4xSec/venphish.git
cd venphish
python venphish.py
```

OpenSSH already ships with Windows 10 and 11. Use Windows Terminal, not the old `cmd.exe`.

Anything missing, type `deps` inside the tool and it prints the exact command for your system.

---

## Run

```bash
python3 venphish.py                 # start
python3 venphish.py --port 8080     # pick a port
python3 venphish.py --doctor        # check the environment, change nothing
```

Pick a page, pick how far it reaches, send the link.

| Mode | Reaches | Use when |
|:--|:--|:--|
| `1` Localhost | this machine | building or testing |
| `2` LAN | everything on your network | same wifi as the target |
| `3` WAN | the whole internet | real engagement, gives an HTTPS link |

WAN builds the tunnel itself. Cloudflare first, then localhost.run, then Serveo, and it proves the link actually reaches your server before handing it over. `cloudflared` downloads itself the first time.

## Commands

Stop a server with `Ctrl+C` and you land in a prompt.

| Command | Does |
|:--|:--|
| `launch` | start another server |
| `list` | show all pages |
| `stats` | visits, captures, hit rate |
| `visits [n]` | visitor IPs, devices, location |
| `sessions` | sessions captured so far |
| `inject <id>` | open a browser logged in as that session |
| `autoinject ask\|always\|never` | what to do when a session lands |
| `deps` | what is installed, what is missing |
| `doctor` | full environment check |
| `clear`, `help`, `quit` | the obvious ones |

## Output

```
captures.log     passwords, IP, device, verdict
sessions.json    cookies and tokens, used by inject
visits.json      everyone who opened the link
stats.json       counters
runtime/         portable browser, if it downloaded one
```

All gitignored. Nothing leaves the box except the credential check itself and the location lookup, and you can switch that off with `GEO_LOOKUP = False` at the top of the file.

## Your own pages

Pages live in `templates/<name>/`, one `index.html` and one `script.js` each. Copy a folder and edit it. Keep the element IDs, the form handler needs them.

---

## Legal

Authorised testing only. Your own systems, or ones you have written permission to test.

Phishing real people without permission is a crime. Unauthorised access to a computer is an offence under the Computer Misuse Act 1990 in the UK, the CFAA in the US, and equivalent law nearly everywhere. What you do with this is on you.

MIT licensed.

<p align="center">
If this saved you time, a star helps other people find it.
</p>

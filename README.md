# Mafia Game

**English** · [Polski](README.pl.md)

Rules: [in English](RULES.md), [po polsku](RULES.pl.md)

A turn-based game of mafia families fighting over New York in the 1930s,
played in the browser (desktop and phone) in the style of a period newspaper.
Python (FastAPI + WebSocket) on the server, one HTML page on the client.

The game runs in Polish and English, see [Language](#language).

## Ready-made Windows program

`MafiaGame.exe` is the whole game in one file. **It is not built yet**; build
instructions are below, and the finished file appears in `dist/`. Players need
to install nothing: copy the file, double-click it and choose "Start game".
On first launch Windows may warn about an unknown publisher: "More info" →
"Run anyway". To stop: "Stop game" or close the window.

After changing the game, rebuild the file (on Windows, in this folder):

```
python -m pip install -r requirements.txt pyinstaller
python build_exe.py
```

## For players running from source (no terminal)

People who join install nothing: they open the host's address in a browser.

**Host on Windows:**

1. Install [Python](https://www.python.org/downloads/) once and tick
   "Add python.exe to PATH" on the first screen.
2. Double-click **MafiaGame.bat**. A small window opens.
3. Click "Create desktop shortcut". From now on the desktop icon is enough.
4. Choose who may play and click **Start game**.

**Stopping:** the **Stop game** button or closing the window. Closing the
browser tab alone does not stop the game.

**macOS:** click `MafiaGame.command` (Python from python.org).
**Linux:** run `python3 gui.py` once, then use the shortcut. You may need
`sudo apt install python3-tk python3-venv`.

If you move the game folder, create the shortcut again.

## Running from a terminal

You need [Python](https://www.python.org/downloads/) 3.9 or newer (on Windows
tick "Add python.exe to PATH" during installation) and internet access on the
first run. Copy the whole game folder (without `.venv` and `.tools`).

| System | Command |
|---|---|
| Windows | `start.bat` |
| Linux, macOS | `./start.sh` |

The script installs the libraries itself and starts the server at
http://localhost:8080.

| Option | Who can play |
|---|---|
| (none) | this computer only |
| `--lan` | devices on the same network (the script prints the address) |
| `--public` | anyone with the address (ngrok, falling back to Cloudflare) |
| `--public cloudflare` | same, but only the chosen tunnel (`cloudflare` or `ngrok`) |
| `--port 9000` | another port, when 8080 is taken |
| `--lang en` | game and messages in English (default `pl`) |

Examples: `./start.sh --public --lang en` or `start.bat --public --lang en`.

Phones and tablets do not run the server, they join through the browser.

## Language

The game is in Polish or English. The host picks the language at launch:
`--lang en` or `--lang pl` (default), and in the small window with the
"Polski / English" switch. Each player can change it on their own device with
the **PL / EN** buttons (title page, family gathering, the name dialog) or by
appending `?lang=en` to the address. The choice is kept on that device and
takes precedence over the host's setting.

Game texts are in `static/lang/pl.js` and `en.js`; console and window messages
are in `messages.py`.

## How to play

1. The host creates a room (with `--public`, they open the public address).
2. They show the QR code ("Show QR code" button) or click "Copy invitation"
   and send the link. After scanning the code, a player only enters a name and
   clicks "Join". The QR code does not appear when the game is opened at
   `localhost` without `--lan` or `--public`.
3. Everyone picks a family. The host sets the timers and starts the game.
   Free families are taken over by bots.

The host can choose "Just watching": they do not take a family. If only bots
are playing, the host starts the next turns with the "Next turn" button, or a
time limit does it.

## Notes on playing over the internet

- `--public` tries ngrok first. If it is missing or does not respond, it falls
  back to Cloudflare; if a new Cloudflare address does not start working in a
  little over a minute, the script exits with a message.
- **ngrok** (recommended): the same address on every launch. Needs a free
  account and its token from
  [dashboard.ngrok.com](https://dashboard.ngrok.com/get-started/your-authtoken).
  Paste the token into the "ngrok token" field of the window (it is saved in
  `~/.mafia-game-ngrok`), or set the `NGROK_AUTHTOKEN` environment variable
  before `start.py`. With a token the game downloads ngrok itself on first
  use (into `.tools/`; for the `.exe`, into `~/.mafia-game/`). An ngrok you
  installed yourself, with its own `ngrok config add-authtoken ...`, is used
  as before; under WSL, ngrok installed on Windows is enough. The free plan is limited to
  [1 GB of data and 20,000 requests per month](https://ngrok.com/docs/pricing-limits/free-plan-limits)
  (a player's first visit is about 3 MB), and shows players a "Visit Site"
  page once, with the host computer's IP address. When the limit runs out, use
  `--public cloudflare`.
- **Cloudflare** (fallback): no account and no limits, but the address is
  different every time and sometimes does not start working at all. On first
  use the script downloads `cloudflared` into `.tools/`.
- Anyone who knows the address can create rooms. Close the script (Ctrl+C)
  after the game.
- The host computer must stay on. Restarting the server deletes games in
  progress.
- Under WSL, `--lan` needs an extra port forward in Windows; `--public` is
  simpler.

## Replacing the photos

Drop a `.jpg`, `.png` or `.webp` file into `resources/` (portraits into
`resources/portraits/`) and refresh the page. The file name matters:

| Name | Where it shows | Aspect ratio |
|---|---|---|
| `manhattan`, `brooklyn`, `queens`, `bronx`, `staten-island` | the turn newspaper | landscape |
| `portraits/bonanno`, `gambino`, `genovese`, `lucchese`, `colombo` | leader portrait when choosing a family | portrait, about 3:4 |
| `title` (optional) | title page; without it `brooklyn` is used | landscape |

When changing the extension, delete the old file with the same name. Photos
are shown in sepia automatically. Leader names and descriptions: `dossiers` in
`static/lang/`.

## Tests

```bash
python3 -m unittest
```

## Files

| File | Contents |
|---|---|
| `game.py` | game rules |
| `bot.py` | random bot |
| `server.py` | rooms and WebSocket |
| `start.py`, `start.sh`, `start.bat` | installation and launching |
| `gui.py`, `MafiaGame.bat`, `MafiaGame.command` | small window, no terminal |
| `messages.py` | console and window texts (PL, EN) |
| `icon.ico`, `icon.png` | shortcut icon |
| `resources/` | photos, see above |
| `static/index.html` | browser interface |
| `static/lang/` | game texts and press headlines (PL, EN) |
| `static/qr.js` | QR code: [qrcode-generator](https://github.com/kazuhikoarase/qrcode-generator) 1.4.4 (MIT) |
| `static/fonts/` | newspaper fonts from Google Fonts (SIL OFL 1.1) |
| `static/map.js` | simplified borough outlines from [click_that_hood](https://github.com/codeforgermany/click_that_hood) |
| `test_game.py` | rules tests |

## License

[MIT](LICENSE). The photos in `resources/` are placeholders and may have their own rights; replace them with your own, see "Replacing the photos".

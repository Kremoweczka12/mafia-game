#!/usr/bin/env python3
"""Installs dependencies and starts the game (Linux, macOS, Windows).

  python3 start.py            this computer only
  python3 start.py --lan      also other devices on the same network
  python3 start.py --public   public internet address (ngrok, falling back
                              to Cloudflare)
  python3 start.py --public cloudflare   only the chosen tunnel (or: ngrok)
  python3 start.py --lang en             game in English (default: pl)

Without a terminal: the gui.py window uses functions from this file.
"""

import argparse
import collections
import io
import json
import os
import platform
import re
import shutil
import signal
import socket
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request
import venv
import zipfile
from pathlib import Path

import messages
from messages import t

ROOT = Path(__file__).resolve().parent
# True in the packaged MafiaGame.exe: Python, libraries and cloudflared are bundled.
FROZEN = getattr(sys, "frozen", False)
VENV = ROOT / ".venv"
TOOLS = ROOT / ".tools"
WINDOWS = os.name == "nt"
PYTHON = VENV / ("Scripts/python.exe" if WINDOWS else "bin/python")
RELEASES = "https://github.com/cloudflare/cloudflared/releases/latest/download/"
TUNNEL_ADDRESS = re.compile(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com")
NGROK_ADDRESS = re.compile(r"url=(https://\S+)")
TUNNELS = ("ngrok", "cloudflare")  # tried in this order
NGROK_RELEASES = "https://bin.equinox.io/c/bNyj1mQVY4c/ngrok-v3-stable-"
NGROK_TOKEN_FILE = Path.home() / ".mafia-game-ngrok"  # written by the window, 0600
ADDRESS_SECONDS = 30  # how long we wait for the tunnel to report an address
DNS_SECONDS = 75  # and for the Cloudflare address to appear in DNS
# On Windows, background programs must not open black console windows.
HIDDEN = {"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {}


def say(text):
    print(text, flush=True)


def works(command):
    try:
        return subprocess.run(command, capture_output=True, **HIDDEN).returncode == 0
    except OSError:
        return False


def install():
    """Creates .venv and installs the libraries if anything is missing."""
    if FROZEN:
        return
    ready = [str(PYTHON), "-c", "import fastapi, uvicorn, websockets"]
    if works(ready):
        return
    if not works([str(PYTHON), "-m", "pip", "--version"]):
        say(t("creating_venv"))
        # clear: removes a broken .venv, e.g. one copied from another computer
        try:
            venv.create(VENV, with_pip=True, clear=VENV.exists())
        except (OSError, subprocess.CalledProcessError):
            sys.exit(t("venv_failed"))
    say(t("installing"))
    command = [str(PYTHON), "-m", "pip", "install", "-q", "-r", str(ROOT / "requirements.txt")]
    # Without a console (the window), there is nowhere to print pip's output.
    quiet = {} if sys.stdout else {"capture_output": True}
    if subprocess.run(command, **quiet, **HIDDEN).returncode or not works(ready):
        sys.exit(t("install_failed"))


def machine_arch():
    return {
        "x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64",
        "armv7l": "arm", "armv6l": "arm", "i386": "386", "i686": "386", "x86": "386",
    }.get(platform.machine().lower())


def cloudflared_asset():
    system = platform.system().lower()
    machine = platform.machine().lower()
    arch = machine_arch()
    if system == "windows" and arch:
        # on Windows ARM the amd64 build runs under emulation
        return f"cloudflared-windows-{'amd64' if arch == 'arm64' else arch}.exe"
    if system == "linux" and arch:
        return f"cloudflared-linux-{arch}"
    if system == "darwin" and arch in ("amd64", "arm64"):
        return f"cloudflared-darwin-{arch}.tgz"
    sys.exit(t("unknown_platform", tool="cloudflared", system=system, machine=machine))


def cloudflared():
    """Returns the path to cloudflared, downloading it into .tools/ if needed."""
    if FROZEN:
        return str(ROOT / "cloudflared.exe")
    found = shutil.which("cloudflared")
    if found:
        return found
    target = TOOLS / ("cloudflared.exe" if WINDOWS else "cloudflared")
    if target.exists() and works([str(target), "--version"]):
        return str(target)
    asset = cloudflared_asset()
    say(t("downloading", tool="cloudflared", asset=asset))
    try:
        with urllib.request.urlopen(RELEASES + asset, timeout=60) as response:
            data = response.read()
    except OSError as error:
        sys.exit(t("download_failed", tool="cloudflared", error=error))
    if asset.endswith(".tgz"):
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            data = archive.extractfile("cloudflared").read()
    TOOLS.mkdir(exist_ok=True)
    partial = target.with_suffix(".part")
    partial.write_bytes(data)
    partial.chmod(0o755)
    partial.replace(target)
    return str(target)


def ngrok_token():
    """The ngrok token: NGROK_AUTHTOKEN, or the one saved by the window."""
    token = os.environ.get("NGROK_AUTHTOKEN", "").strip()
    if token:
        return token
    try:
        return NGROK_TOKEN_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def save_ngrok_token(token):
    """Saves the token for later launches; an empty token deletes it."""
    token = token.strip()
    try:
        if not token:
            NGROK_TOKEN_FILE.unlink(missing_ok=True)
            return
        NGROK_TOKEN_FILE.touch(mode=0o600)
        NGROK_TOKEN_FILE.chmod(0o600)
        NGROK_TOKEN_FILE.write_text(token, encoding="utf-8")
    except OSError:
        pass  # the token then lasts until the window is closed


def ngrok_dir():
    # The packaged .exe unpacks into a temporary folder, so keep the download in the home folder.
    return Path.home() / ".mafia-game" if FROZEN else TOOLS


def ngrok():
    """Path to ngrok: an installed one, or one downloaded into a tools folder.

    Downloads only when a token is known (ngrok does not work without one).
    Returns None when there is no ngrok to use.
    """
    # ngrok.exe: a program installed in Windows is also visible from WSL.
    found = shutil.which("ngrok") or shutil.which("ngrok.exe")
    if found:
        return found
    target = ngrok_dir() / ("ngrok.exe" if WINDOWS else "ngrok")
    if target.exists() and works([str(target), "version"]):
        return str(target)
    if not ngrok_token():
        return None
    system, arch = platform.system().lower(), machine_arch()
    if system not in ("windows", "linux", "darwin") or arch not in ("amd64", "arm64", "386", "arm"):
        return None
    asset = f"{system}-{arch}." + ("tgz" if system == "linux" else "zip")
    say(t("downloading", tool="ngrok", asset=asset))
    try:
        with urllib.request.urlopen(NGROK_RELEASES + asset, timeout=60) as response:
            data = response.read()
        if asset.endswith(".tgz"):
            with tarfile.open(fileobj=io.BytesIO(data)) as archive:
                data = archive.extractfile("ngrok").read()
        else:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                data = archive.read(target.name)
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix(".part")
        partial.write_bytes(data)
        partial.chmod(0o755)
        partial.replace(target)
    except (OSError, KeyError, tarfile.TarError, zipfile.BadZipFile) as error:
        say(t("download_failed", tool="ngrok", error=error))
        return None
    return str(target)


def port_is_free(host, port):
    with socket.socket() as probe:
        if not WINDOWS:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((host, port))
        except OSError:
            return False
    return True


def lan_address():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("10.255.255.255", 1))  # nothing is actually sent
            return probe.getsockname()[0]
        except OSError:
            return None


class ThreadServer:
    """Server in a thread of the same program (the .exe has no separate Python).

    Mimics a process: has poll, terminate, wait and kill.
    """

    def __init__(self, host, port):
        import uvicorn

        import server

        self.rooms = server.rooms
        # log_config=None: the windowed program has no console for logs
        self.server = uvicorn.Server(uvicorn.Config(
            server.app, host=host, port=port, log_config=None,
            timeout_graceful_shutdown=2, ws_max_size=65536,
        ))
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()

    def poll(self):
        return None if self.thread.is_alive() else 0

    def terminate(self):
        self.server.should_exit = True

    def wait(self, timeout=None):
        self.thread.join(timeout)
        if self.thread.is_alive():
            raise subprocess.TimeoutExpired("serwer", timeout)
        self.rooms.clear()

    def kill(self):
        self.server.force_exit = True
        self.thread.join(5)


def start_server(host, port):
    if FROZEN:
        return ThreadServer(host, port)
    return subprocess.Popen(
        [str(PYTHON), "-m", "uvicorn", "server:app", "--host", host,
         "--port", str(port), "--log-level", "warning", "--ws-max-size", "65536"],
        cwd=ROOT, **HIDDEN,
    )


class Tunnel:
    """Tunnel program. A separate thread reads its output, so waiting has a time limit.

    Mimics a process: has poll, terminate, wait and kill.
    """

    def __init__(self, command, pattern, env=None):
        self.process = subprocess.Popen(
            command, stdin=subprocess.DEVNULL, env=env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", **HIDDEN,
        )
        self.address = None
        self.recent = collections.deque(maxlen=30)
        self.settled = threading.Event()  # there is an address or the program has exited
        threading.Thread(target=self._read, args=(pattern,), daemon=True).start()

    def _read(self, pattern):
        # Read to the end so the tunnel does not block on a full buffer.
        for line in self.process.stdout:
            self.recent.append(line)
            match = not self.address and pattern.search(line)
            if match:
                self.address = match.group(match.lastindex or 0)
                self.settled.set()
        self.settled.set()

    def wait_address(self, seconds):
        self.settled.wait(seconds)
        return self.address

    def errors(self):
        lines = list(self.recent)
        wrong = [line for line in lines if re.search(r"ERR|error|fail", line, re.I)]
        return "".join((wrong or lines)[-5:]).strip()

    def poll(self):
        return self.process.poll()

    def terminate(self):
        self.process.terminate()

    def wait(self, timeout=None):
        return self.process.wait(timeout)

    def kill(self):
        self.process.kill()


def has_dns(host, tunnel):
    """Whether the address reached DNS. Cloudflare can hand out an address that never works.

    We ask 1.1.1.1 over HTTPS: asking the system DNS too early
    would cache the missing record.
    """
    request = urllib.request.Request(
        f"https://1.1.1.1/dns-query?name={host}&type=A",
        headers={"accept": "application/dns-json"},
    )
    deadline = time.monotonic() + DNS_SECONDS
    answered = False
    while time.monotonic() < deadline and tunnel.poll() is None:
        time.sleep(5)
        try:
            with urllib.request.urlopen(request, timeout=8) as response:
                answer = json.load(response)
        except (OSError, ValueError):
            continue
        answered = True
        if answer.get("Answer"):
            return True
    # If 1.1.1.1 is unreachable we cannot check, so we trust the tunnel.
    return not answered and tunnel.poll() is None


def check_address(address, seconds=20):
    """None if the address already reaches the game, otherwise a warning for the host.

    Under WSL, Windows notices a new port only after a while, so we retry a few times.
    """
    deadline = time.monotonic() + seconds
    while True:
        try:
            urllib.request.urlopen(address + "/address", timeout=8).close()
            return None
        except OSError as error:
            if time.monotonic() > deadline:
                return t("address_silent", error=error)
        time.sleep(1)


def open_public(port, report=say, keep=lambda tunnel: tunnel, only=None):
    """Opens an internet address. Returns (name, tunnel, address) or None.

    ngrok goes first because it has a fixed address. No attempt waits forever.
    keep() receives each tunnel right after it starts, so it can be shut down.
    """
    for name in (only,) if only else TUNNELS:
        if name == "ngrok":
            program = ngrok()
            if not program:
                report(t("no_ngrok"))
                continue
            title, pattern = "ngrok", NGROK_ADDRESS
            command = [program, "http", f"127.0.0.1:{port}",
                       "--log", "stdout", "--log-format", "logfmt"]
            token = ngrok_token()
            env = dict(os.environ, NGROK_AUTHTOKEN=token) if token else None
        else:
            title, pattern = "Cloudflare", TUNNEL_ADDRESS
            command = [cloudflared(), "tunnel", "--url", f"http://127.0.0.1:{port}"]
            env = None
        report(t("opening_tunnel", tunnel=title))
        tunnel = keep(Tunnel(command, pattern, env))
        address = tunnel.wait_address(ADDRESS_SECONDS)
        if address and name == "cloudflare":
            report(t("checking_address"))
            if not has_dns(address.split("//")[1], tunnel):
                address = None
        if address and tunnel.poll() is None:
            return name, tunnel, address
        say(tunnel.errors())
        report(t("tunnel_failed", tunnel=title))
        end(tunnel)
    return None


def end(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(5)
        except subprocess.TimeoutExpired:
            process.kill()


def wait_for_server(server, port):
    for _ in range(300):  # the first start can be slow
        if server.poll() is not None:
            break
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/settings", timeout=1).close()
            return
        except OSError:
            time.sleep(0.2)
    sys.exit(t("server_failed"))


def stop(*_):
    raise KeyboardInterrupt


def main():
    # A Windows console that cannot show some characters must not crash the program.
    sys.stdout.reconfigure(errors="replace")
    sys.stderr.reconfigure(errors="replace")
    # Language first, so help and errors already use the chosen one.
    first = argparse.ArgumentParser(add_help=False)
    first.add_argument("--lang", choices=messages.LANGUAGES, default=messages.language())
    messages.set_language(first.parse_known_args()[0].lang)
    parser = argparse.ArgumentParser(description=t("description"), add_help=False)
    parser.add_argument("-h", "--help", action="help", help=t("help_help"))
    parser.add_argument("--lang", choices=messages.LANGUAGES, help=t("help_lang"))
    parser.add_argument("--port", type=int, default=8080, help=t("help_port"))
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--lan", action="store_true", help=t("help_lan"))
    group.add_argument(
        "--public", nargs="?", const="auto", choices=("auto", *TUNNELS),
        help=t("help_public"),
    )
    options = parser.parse_args()

    if sys.version_info < (3, 9):
        sys.exit(t("old_python"))
    host = "0.0.0.0" if options.lan else "127.0.0.1"
    if not port_is_free(host, options.port):
        sys.exit(t("port_taken", port=options.port, next=options.port + 1))
    install()

    signal.signal(signal.SIGTERM, stop)
    os.environ.pop("GRA_ADDRESS", None)
    lan = lan_address() if options.lan else None
    if lan:
        os.environ["GRA_ADDRESS"] = f"http://{lan}:{options.port}"
    processes = []

    def keep(process):
        processes.append(process)
        return process

    try:
        tunnel = address = None
        if options.public:
            only = None if options.public == "auto" else options.public
            opened = open_public(options.port, keep=keep, only=only)
            if not opened:
                sys.exit(t("no_address"))
            name, tunnel, address = opened
            # The server inherits this variable and shows this address in the QR code.
            os.environ["GRA_ADDRESS"] = address

        server = start_server(host, options.port)
        processes.append(server)
        wait_for_server(server, options.port)
        say("\n" + t("game_running", address=f"http://localhost:{options.port}"))
        if lan:
            say(t("same_network", address=f"http://{lan}:{options.port}"))
        warning = None
        if tunnel and name == "ngrok":  # Cloudflare was already checked in DNS
            warning = check_address(address)
        if not tunnel:
            say(t("stop_hint"))
            server.wait()
            return

        say("\n  " + t("player_address", address=address) + "\n")
        if warning:
            say(warning)
        say(t("open_hint"))
        if name == "ngrok":
            say(t("visit_site"))
        say(t("share_warning"))
        while tunnel.poll() is None and server.poll() is None:
            time.sleep(1)
        say(tunnel.errors())
        sys.exit(t("ended"))
    except KeyboardInterrupt:
        say("\n" + t("closing"))
    finally:
        for process in reversed(processes):
            end(process)


if __name__ == "__main__":
    main()

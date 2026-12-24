#!/usr/bin/env python3
"""Instaluje zależności i uruchamia grę (Linux, macOS, Windows).

  python3 start.py            tylko ten komputer
  python3 start.py --lan      także inne urządzenia w tej samej sieci
  python3 start.py --public   publiczny adres w internecie (ngrok, a gdy się
                              nie uda, Cloudflare)
  python3 start.py --public cloudflare   tylko wybrany tunel (albo: ngrok)
  python3 start.py --lang en             gra po angielsku (domyślnie: pl)

Bez terminala: okienko z gui.py korzysta z funkcji z tego pliku.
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
from pathlib import Path

import messages
from messages import t

ROOT = Path(__file__).resolve().parent
# True w gotowym MafiaGame.exe: Python, biblioteki i cloudflared są w środku.
FROZEN = getattr(sys, "frozen", False)
VENV = ROOT / ".venv"
TOOLS = ROOT / ".tools"
WINDOWS = os.name == "nt"
PYTHON = VENV / ("Scripts/python.exe" if WINDOWS else "bin/python")
RELEASES = "https://github.com/cloudflare/cloudflared/releases/latest/download/"
TUNNEL_ADDRESS = re.compile(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com")
NGROK_ADDRESS = re.compile(r"url=(https://\S+)")
TUNNELS = ("ngrok", "cloudflare")  # w tej kolejności próbujemy
ADDRESS_SECONDS = 30  # tyle czekamy, aż tunel poda adres
DNS_SECONDS = 75  # i aż adres Cloudflare pojawi się w DNS
# Na Windows programy w tle nie mają otwierać czarnych okien.
HIDDEN = {"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {}


def say(text):
    print(text, flush=True)


def works(command):
    try:
        return subprocess.run(command, capture_output=True, **HIDDEN).returncode == 0
    except OSError:
        return False


def install():
    """Tworzy .venv i instaluje biblioteki, jeśli czegoś brakuje."""
    if FROZEN:
        return
    ready = [str(PYTHON), "-c", "import fastapi, uvicorn, websockets"]
    if works(ready):
        return
    if not works([str(PYTHON), "-m", "pip", "--version"]):
        say(t("creating_venv"))
        # clear: usuwa niedziałające .venv, np. skopiowane z innego komputera
        try:
            venv.create(VENV, with_pip=True, clear=VENV.exists())
        except (OSError, subprocess.CalledProcessError):
            sys.exit(t("venv_failed"))
    say(t("installing"))
    command = [str(PYTHON), "-m", "pip", "install", "-q", "-r", str(ROOT / "requirements.txt")]
    # Bez konsoli (okienko) nie ma gdzie wypisać komunikatów pip.
    quiet = {} if sys.stdout else {"capture_output": True}
    if subprocess.run(command, **quiet, **HIDDEN).returncode or not works(ready):
        sys.exit(t("install_failed"))


def cloudflared_asset():
    system = platform.system().lower()
    machine = platform.machine().lower()
    arch = {
        "x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64",
        "armv7l": "arm", "armv6l": "arm", "i386": "386", "i686": "386", "x86": "386",
    }.get(machine)
    if system == "windows" and arch:
        # na Windows ARM działa wersja amd64 w emulacji
        return f"cloudflared-windows-{'amd64' if arch == 'arm64' else arch}.exe"
    if system == "linux" and arch:
        return f"cloudflared-linux-{arch}"
    if system == "darwin" and arch in ("amd64", "arm64"):
        return f"cloudflared-darwin-{arch}.tgz"
    sys.exit(t("unknown_platform", system=system, machine=machine))


def cloudflared():
    """Zwraca ścieżkę do cloudflared, w razie potrzeby pobiera go do .tools/."""
    if FROZEN:
        return str(ROOT / "cloudflared.exe")
    found = shutil.which("cloudflared")
    if found:
        return found
    target = TOOLS / ("cloudflared.exe" if WINDOWS else "cloudflared")
    if target.exists() and works([str(target), "--version"]):
        return str(target)
    asset = cloudflared_asset()
    say(t("downloading", asset=asset))
    try:
        with urllib.request.urlopen(RELEASES + asset, timeout=60) as response:
            data = response.read()
    except OSError as error:
        sys.exit(t("download_failed", error=error))
    if asset.endswith(".tgz"):
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            data = archive.extractfile("cloudflared").read()
    TOOLS.mkdir(exist_ok=True)
    partial = target.with_suffix(".part")
    partial.write_bytes(data)
    partial.chmod(0o755)
    partial.replace(target)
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
            probe.connect(("10.255.255.255", 1))  # nic nie jest wysyłane
            return probe.getsockname()[0]
        except OSError:
            return None


class ThreadServer:
    """Serwer w wątku tego samego programu (w .exe nie ma osobnego Pythona).

    Udaje proces: ma poll, terminate, wait i kill.
    """

    def __init__(self, host, port):
        import uvicorn

        import server

        self.rooms = server.rooms
        # log_config=None: program okienkowy nie ma konsoli do logów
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
    """Program tunelu. Wyjście czyta osobny wątek, więc czekanie ma limit czasu.

    Udaje proces: ma poll, terminate, wait i kill.
    """

    def __init__(self, command, pattern):
        self.process = subprocess.Popen(
            command, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", **HIDDEN,
        )
        self.address = None
        self.recent = collections.deque(maxlen=30)
        self.settled = threading.Event()  # jest adres albo program się skończył
        threading.Thread(target=self._read, args=(pattern,), daemon=True).start()

    def _read(self, pattern):
        # Czytamy do końca, żeby tunel nie zablokował się na pełnym buforze.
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
    """Czy adres trafił do DNS. Cloudflare potrafi podać adres, który nigdy nie działa.

    Pytamy 1.1.1.1 przez HTTPS: zbyt wczesne pytanie systemowego DNS
    zapamiętałoby brak wpisu.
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
    # Gdy 1.1.1.1 jest niedostępny, nie da się sprawdzić, więc ufamy tunelowi.
    return not answered and tunnel.poll() is None


def check_address(address, seconds=20):
    """None, gdy adres przekazuje już do gry, inaczej ostrzeżenie dla gospodarza.

    Pod WSL Windows zauważa nowy port dopiero po chwili, więc próbujemy kilka razy.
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
    """Otwiera adres w internecie. Zwraca (nazwa, tunel, adres) albo None.

    ngrok idzie pierwszy, bo ma stały adres. Żadna próba nie trwa bez końca.
    keep() dostaje każdy tunel zaraz po uruchomieniu, żeby dało się go wyłączyć.
    """
    for name in (only,) if only else TUNNELS:
        if name == "ngrok":
            # ngrok.exe: program zainstalowany w Windows jest widoczny także z WSL.
            program = shutil.which("ngrok") or shutil.which("ngrok.exe")
            if not program:
                report(t("no_ngrok"))
                continue
            title, pattern = "ngrok", NGROK_ADDRESS
            command = [program, "http", f"127.0.0.1:{port}",
                       "--log", "stdout", "--log-format", "logfmt"]
        else:
            title, pattern = "Cloudflare", TUNNEL_ADDRESS
            command = [cloudflared(), "tunnel", "--url", f"http://127.0.0.1:{port}"]
        report(t("opening_tunnel", tunnel=title))
        tunnel = keep(Tunnel(command, pattern))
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
    for _ in range(300):  # pierwszy start bywa wolny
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
    # Konsola Windows bez polskich znaków nie może przerwać programu.
    sys.stdout.reconfigure(errors="replace")
    sys.stderr.reconfigure(errors="replace")
    # Najpierw sam język, żeby pomoc i błędy były już w wybranym.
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
            # Serwer dziedziczy tę zmienną i pokazuje ten adres w kodzie QR.
            os.environ["GRA_ADDRESS"] = address

        server = start_server(host, options.port)
        processes.append(server)
        wait_for_server(server, options.port)
        say("\n" + t("game_running", address=f"http://localhost:{options.port}"))
        if lan:
            say(t("same_network", address=f"http://{lan}:{options.port}"))
        warning = None
        if tunnel and name == "ngrok":  # Cloudflare sprawdziliśmy już w DNS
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

"""Small window to start and stop the game without a terminal."""

import asyncio
import json
import os
import queue
import subprocess
import sys
import threading
import traceback
import urllib.request
import webbrowser
from pathlib import Path

import tkinter as tk
from tkinter import messagebox, ttk

import messages
import start
from messages import t

# The chosen window and game language persists between launches.
LANGUAGE_FILE = Path.home() / ".mafia-game-language"
LANGUAGE_NAMES = {"pl": "Polski", "en": "English"}
ICON_PNG = start.ROOT / "icon.png"
ICON_ICO = start.ROOT / "icon.ico"
MODES = ("local", "lan", "public")


def load_language():
    try:
        code = LANGUAGE_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return
    if code in messages.LANGUAGES:
        messages.set_language(code)


class Launcher:
    def __init__(self, window):
        self.window = window
        self.processes = []
        self.lock = threading.Lock()
        self.run_id = 0  # changing it invalidates a launch in progress
        self.messages = queue.Queue()

        window.resizable(False, False)
        window.protocol("WM_DELETE_WINDOW", self.close)
        if ICON_PNG.exists():
            self.icon = tk.PhotoImage(file=str(ICON_PNG))
            window.iconphoto(True, self.icon)

        self.mode = tk.StringVar(value="local")
        self.language = tk.StringVar(value=messages.language())
        self.status = tk.StringVar()
        self.address = tk.StringVar()
        self.token = tk.StringVar(value=start.ngrok_token())
        self.token.trace_add("write", lambda *_: start.save_ngrok_token(self.token.get()))
        self.build()
        self.poll()

    def build(self):
        """Lays out the window again in the chosen language."""
        window = self.window
        window.title(t("name"))
        for child in window.winfo_children():
            child.destroy()
        frame = ttk.Frame(window, padding=18)
        frame.grid()
        ttk.Label(frame, text=t("name"), font=("", 18, "bold")).grid(sticky="w")
        languages = ttk.Frame(frame)
        languages.grid(sticky="w", pady=(6, 0))
        self.choices = []
        for code, text in LANGUAGE_NAMES.items():
            choice = ttk.Radiobutton(
                languages, text=text, value=code, variable=self.language,
                command=self.change_language,
            )
            choice.pack(side="left", padx=(0, 12))
            self.choices.append(choice)
        ttk.Label(frame, text=t("who_plays")).grid(sticky="w", pady=(10, 2))
        for value in MODES:
            choice = ttk.Radiobutton(frame, text=t("mode_" + value), value=value, variable=self.mode)
            choice.grid(sticky="w")
            self.choices.append(choice)
        ttk.Label(frame, text=t("ngrok_token"), wraplength=380).grid(sticky="w", pady=(10, 2))
        token = ttk.Entry(frame, textvariable=self.token, show="•", width=52)
        token.grid(sticky="ew")
        self.choices.append(token)

        self.power = ttk.Button(frame, text=t("turn_on"), command=self.toggle)
        self.power.grid(sticky="ew", pady=(14, 8), ipady=6)
        ttk.Label(frame, textvariable=self.status, wraplength=380).grid(sticky="w")

        ttk.Entry(frame, textvariable=self.address, state="readonly", width=52).grid(
            sticky="ew", pady=6
        )
        row = ttk.Frame(frame)
        row.grid(sticky="ew")
        self.open_button = ttk.Button(row, text=t("open_game"), command=self.open_game)
        self.copy_button = ttk.Button(row, text=t("copy_address"), command=self.copy)
        self.open_button.pack(side="left", expand=True, fill="x")
        self.copy_button.pack(side="left", expand=True, fill="x", padx=(6, 0))
        ttk.Separator(frame).grid(sticky="ew", pady=12)
        ttk.Button(frame, text=t("make_shortcut"), command=self.shortcut).grid(sticky="ew")

        self.show_stopped(t("is_off"))

    def change_language(self):
        messages.set_language(self.language.get())
        try:
            LANGUAGE_FILE.write_text(self.language.get(), encoding="utf-8")
        except OSError:
            pass  # the choice lasts until the window is closed
        self.build()

    # --- window state ---

    def show_stopped(self, text):
        self.running = False
        self.status.set(text)
        self.address.set("")
        self.power.config(text=t("turn_on"))
        for button in (self.open_button, self.copy_button):
            button.state(["disabled"])
        for choice in self.choices:
            choice.state(["!disabled"])

    def show_ready(self, address, text):
        self.status.set(text)
        self.address.set(address)
        for button in (self.open_button, self.copy_button):
            button.state(["!disabled"])
        webbrowser.open(address)

    # --- actions ---

    def toggle(self):
        if self.running:
            self.stop()
            self.show_stopped(t("turned_off"))
            return
        self.running = True
        self.power.config(text=t("turn_off"))
        for choice in self.choices:
            choice.state(["disabled"])
        self.status.set(t("starting"))
        threading.Thread(
            target=self.launch, args=(self.run_id, self.mode.get()), daemon=True
        ).start()

    def launch(self, run_id, mode):
        """Runs in a separate thread; talks to the window only through a queue."""

        def report(kind, *data):
            self.messages.put((run_id, kind, data))

        def keep(process):
            with self.lock:
                if run_id != self.run_id:  # "Stop" was clicked in the meantime
                    start.end(process)
                    raise SystemExit
                self.processes.append(process)
            return process

        try:
            host = "0.0.0.0" if mode == "lan" else "127.0.0.1"
            port = next((p for p in range(8080, 8100) if start.port_is_free(host, p)), None)
            if port is None:
                raise SystemExit(t("no_free_port"))
            start.install()
            server = keep(start.start_server(host, port))
            start.wait_for_server(server, port)
            local = f"http://localhost:{port}"
            if mode == "local":
                report("ready", local, t("ready_local"))
            elif mode == "lan":
                ip = start.lan_address()
                if not ip:
                    raise SystemExit(t("no_network"))
                report("ready", f"http://{ip}:{port}", t("ready_lan"))
            else:
                report("status", t("creating_address"))
                opened = start.open_public(port, lambda text: report("status", text), keep)
                if not opened:
                    raise SystemExit(t("no_address"))
                name, _, address = opened
                note = ""
                if name == "ngrok":
                    note = t("note_ngrok")
                    if start.check_address(address):
                        note += t("note_silent")
                report("ready", address, t("ready_public") + note)
        except SystemExit as error:
            if error.code:
                report("error", str(error.code))
        except Exception as error:  # the window must show every error
            report("error", t("error", error=error))

    def poll(self):
        while not self.messages.empty():
            run_id, kind, data = self.messages.get()
            if run_id != self.run_id:
                continue
            if kind == "ready":
                self.show_ready(*data)
            elif kind == "status":
                self.status.set(data[0])
            else:
                self.stop()
                self.show_stopped(data[0])
        if self.running and self.address.get():
            with self.lock:
                dead = any(p.poll() is not None for p in self.processes)
            if dead:
                self.stop()
                self.show_stopped(t("died"))
        self.window.after(300, self.poll)

    def stop(self):
        with self.lock:
            self.run_id += 1
            processes, self.processes = self.processes, []
        for process in reversed(processes):
            start.end(process)

    def close(self):
        if self.running and not messagebox.askokcancel(t("name"), t("close_question")):
            return
        self.stop()
        self.window.destroy()

    def open_game(self):
        webbrowser.open(self.address.get())

    def copy(self):
        self.window.clipboard_clear()
        self.window.clipboard_append(self.address.get())
        self.status.set(t("address_copied"))

    def shortcut(self):
        try:
            where = create_shortcut()
        except (OSError, subprocess.CalledProcessError) as error:
            messagebox.showerror(t("name"), t("shortcut_failed", error=error))
        else:
            messagebox.showinfo(t("name"), t("shortcut_done", where=where))


def create_shortcut():
    """Creates an icon that launches the window; returns its location."""
    script = start.ROOT / "gui.py"
    name = t("name")
    file_name = "Mafia Game"  # file names in English, descriptions in the chosen language
    python = Path(sys.executable)
    folder, icon = start.ROOT, ICON_ICO
    arguments = f'"{script}"'
    if start.FROZEN:  # the shortcut points straight to MafiaGame.exe
        folder, icon, arguments = python.parent, python, ""
    if start.WINDOWS:
        windowless = python.with_name("pythonw.exe")
        if not start.FROZEN and windowless.exists():
            python = windowless
        # Paths go through environment variables, so they need no quoting.
        code = (
            "$desktop = [Environment]::GetFolderPath('Desktop');"
            "$path = Join-Path $desktop 'Mafia Game.lnk';"
            "$link = (New-Object -ComObject WScript.Shell).CreateShortcut($path);"
            "$link.TargetPath = $env:GRA_PYTHON;"
            "$link.Arguments = [string]$env:GRA_ARGUMENTS;"
            "$link.WorkingDirectory = $env:GRA_ROOT;"
            "$link.IconLocation = $env:GRA_ICON;"
            "$link.Save()"
        )
        environment = dict(
            os.environ,
            GRA_PYTHON=str(python),
            GRA_ARGUMENTS=arguments,
            GRA_ROOT=str(folder),
            GRA_ICON=str(icon),
        )
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", code],
            env=environment, check=True, capture_output=True, **start.HIDDEN,
        )
        return t("on_desktop", file=file_name)
    desktop = Path.home() / "Desktop"
    if sys.platform == "darwin":
        target = desktop / f"{file_name}.command"
        target.write_text(f'#!/bin/sh\nexec "{python}" "{script}"\n', encoding="utf-8")
        target.chmod(0o755)
        return str(target)

    def quoted(path):
        # Quoting of arguments in the Exec field of .desktop files
        text = str(path)
        for sign in ("\\", '"', "`", "$"):
            text = text.replace(sign, "\\" + sign)
        return '"' + text.replace("\\", "\\\\").replace("%", "%%") + '"'

    entry = (
        "[Desktop Entry]\nType=Application\n"
        f"Name={name}\nExec={quoted(python)} {quoted(script)}\n"
        f"Icon={ICON_PNG}\nPath={start.ROOT}\nTerminal=false\nCategories=Game;\n"
    )
    menu = Path.home() / ".local/share/applications"
    menu.mkdir(parents=True, exist_ok=True)
    folders = [menu] + ([desktop] if desktop.is_dir() else [])
    for folder in folders:
        target = folder / "mafia-game.desktop"
        target.write_text(entry, encoding="utf-8")
        target.chmod(0o755)
    return t("in_menu", name=name) + (t("and_desktop") if desktop.is_dir() else "")


def selftest(report_path):
    """Checks the built program without clicking and writes the result to a file."""
    lines = []
    try:
        port = next(p for p in range(8080, 8100) if start.port_is_free("127.0.0.1", p))
        base = f"http://127.0.0.1:{port}"
        for attempt in (1, 2):  # second pass: starting again after a stop
            server = start.start_server("127.0.0.1", port)
            start.wait_for_server(server, port)
            for path in ("/", "/map.js", "/qr.js", "/config.js", "/lang/pl.js", "/lang/en.js", "/fonts/fonts.css", "/settings", "/images/Manhattan",
                         "/images/Staten%20Island"):
                with urllib.request.urlopen(base + path, timeout=5) as response:
                    lines.append(f"{attempt} {path} {response.status} {len(response.read())}")
            asyncio.run(check_game(port, lines))
            start.end(server)
            lines.append(f"{attempt} stopped: {start.port_is_free('127.0.0.1', port)}")
        version = subprocess.run(
            [start.cloudflared(), "--version"], capture_output=True, text=True, **start.HIDDEN
        )
        lines.append(f"cloudflared {version.returncode} {version.stdout.strip()}")
        window = tk.Tk()
        Launcher(window)
        window.update()
        lines.append(f"window {window.winfo_reqwidth()}x{window.winfo_reqheight()}")
        window.destroy()
        lines.append("RESULT: OK")
    except BaseException:
        lines.append(traceback.format_exc())
    Path(report_path).write_text("\n".join(lines), encoding="utf-8")


async def check_game(port, lines):
    import websockets

    async with websockets.connect(f"ws://127.0.0.1:{port}/ws") as socket:
        await socket.send(json.dumps({"type": "create", "name": "Test"}))
        await socket.recv()
        await socket.recv()
        await socket.send(json.dumps({"type": "choose", "family": "Bonanno"}))
        await socket.recv()
        await socket.send(json.dumps({"type": "start"}))
        state = json.loads(await socket.recv())
        await socket.send(json.dumps({"type": "orders", "turn": 1, "moves": {"Bronx": 5}}))
        state = json.loads(await socket.recv())
        lines.append(f"game: turn {state['game']['turn']}")


def main():
    if sys.argv[1:2] == ["--selftest"]:
        selftest(sys.argv[2])
        return
    load_language()
    window = tk.Tk()
    launcher = Launcher(window)
    try:
        window.mainloop()
    finally:
        launcher.stop()


if __name__ == "__main__":
    main()

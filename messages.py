"""Host program texts (console and window) in Polish and English.

The game's own browser texts live in static/lang/.
"""

import os

LANGUAGES = ("pl", "en")
# Environment variable through which the choice reaches the server.
VARIABLE = "GRA_LANG"

TEXTS = {
    "pl": {
        # start.py
        "creating_venv": "Tworzę środowisko .venv ...",
        "venv_failed": "Nie udało się utworzyć .venv. Na Ubuntu/Debian zainstaluj: "
                       "sudo apt install python3-venv",
        "installing": "Instaluję biblioteki ...",
        "install_failed": "Instalacja bibliotek nie powiodła się. Sprawdź połączenie z internetem.",
        "unknown_platform": "Nie znam wersji {tool} dla: {system} {machine}. Zainstaluj ją ręcznie.",
        "downloading": "Pobieram {tool} ({asset}) ...",
        "download_failed": "Nie udało się pobrać {tool}: {error}",
        "address_silent": "Uwaga: adres nie odpowiada ({error}). Jeśli tak zostanie, "
                          "uruchom ponownie z opcją: --public cloudflare",
        "no_ngrok": "ngrok pominięty: brak programu i tokena (patrz README).",
        "opening_tunnel": "Otwieram tunel {tunnel} ...",
        "checking_address": "Sprawdzam, czy adres działa (do minuty z kawałkiem) ...",
        "tunnel_failed": "Tunel {tunnel} nie działa.",
        "server_failed": "Serwer gry nie wystartował.",
        "description": "Uruchamia grę mafijną.",
        "help_help": "pokazuje tę pomoc",
        "help_port": "port serwera (domyślnie 8080)",
        "help_lan": "dostęp z tej samej sieci",
        "help_public": "publiczny adres w internecie; można wskazać tunel",
        "help_lang": "język gry: pl (domyślnie) albo en",
        "old_python": "Potrzebny jest Python 3.9 lub nowszy.",
        "port_taken": "Port {port} jest zajęty. Użyj np. --port {next}",
        "no_address": "Nie udało się utworzyć adresu. Sprawdź internet.",
        "game_running": "Gra działa: {address}",
        "same_network": "W tej samej sieci: {address}",
        "stop_hint": "Zakończ: Ctrl+C",
        "player_address": "ADRES DLA GRACZY: {address}",
        "open_hint": "Otwórz go, utwórz pokój i pokaż kod QR albo wyślij zaproszenie.",
        "visit_site": "Gracze przy pierwszym wejściu klikają „Visit Site” na stronie ngrok.",
        "share_warning": "Zna go każdy, komu go wyślesz, więc wysyłaj tylko znajomym. Zakończ: Ctrl+C",
        "ended": "Tunel lub serwer zakończył działanie.",
        "closing": "Zamykam.",
        # gui.py
        "name": "Gra mafijna",
        "who_plays": "Kto ma grać?",
        "ngrok_token": "Token ngrok (opcjonalny, daje stały adres; darmowy: dashboard.ngrok.com):",
        "mode_local": "Tylko ten komputer",
        "mode_lan": "Urządzenia w tej samej sieci Wi-Fi",
        "mode_public": "Znajomi przez internet",
        "turn_on": "Włącz grę",
        "turn_off": "Wyłącz grę",
        "is_off": "Gra jest wyłączona.",
        "open_game": "Otwórz grę",
        "copy_address": "Kopiuj adres",
        "make_shortcut": "Utwórz skrót na pulpicie",
        "turned_off": "Gra została wyłączona.",
        "starting": "Uruchamiam... Za pierwszym razem może to potrwać kilka minut.",
        "no_free_port": "Brak wolnego portu. Uruchom komputer ponownie.",
        "ready_local": "Gra działa na tym komputerze.",
        "no_network": "Nie znaleziono sieci. Sprawdź Wi-Fi.",
        "ready_lan": "Gra działa. Wyślij ten adres osobom w tej samej sieci. "
                     "Jeśli system zapyta o zaporę, zezwól na dostęp.",
        "creating_address": "Tworzę adres internetowy...",
        "ready_public": "Gra działa. Wyślij ten adres tylko znajomym: każdy, kto go zna, może wejść.",
        "note_ngrok": " Gracze przy pierwszym wejściu klikają „Visit Site”.",
        "note_silent": " Uwaga: adres jeszcze nie odpowiada.",
        "error": "Błąd: {error}",
        "died": "Gra nieoczekiwanie się zatrzymała. Włącz ją ponownie.",
        "close_question": "Zamknięcie okna wyłączy grę wszystkim graczom. Wyłączyć?",
        "address_copied": "Adres skopiowany.",
        "shortcut_failed": "Nie udało się utworzyć skrótu: {error}",
        "shortcut_done": "Utworzono skrót: {where}",
        "on_desktop": "„{file}” na pulpicie",
        "in_menu": "„{name}” w menu programów",
        "and_desktop": " i na pulpicie",
    },
    "en": {
        "creating_venv": "Creating the .venv environment ...",
        "venv_failed": "Could not create .venv. On Ubuntu/Debian install: sudo apt install python3-venv",
        "installing": "Installing libraries ...",
        "install_failed": "Installing libraries failed. Check your internet connection.",
        "unknown_platform": "No {tool} build known for: {system} {machine}. Install it manually.",
        "downloading": "Downloading {tool} ({asset}) ...",
        "download_failed": "Could not download {tool}: {error}",
        "address_silent": "Warning: the address does not respond ({error}). If it stays that way, "
                          "restart with: --public cloudflare",
        "no_ngrok": "Skipping ngrok: no program and no token (see README).",
        "opening_tunnel": "Opening a {tunnel} tunnel ...",
        "checking_address": "Checking that the address works (up to a little over a minute) ...",
        "tunnel_failed": "The {tunnel} tunnel does not work.",
        "server_failed": "The game server did not start.",
        "description": "Runs the mafia game.",
        "help_help": "show this help",
        "help_port": "server port (default 8080)",
        "help_lan": "allow devices on the same network",
        "help_public": "public internet address; you may pick the tunnel",
        "help_lang": "game language: pl (default) or en",
        "old_python": "Python 3.9 or newer is required.",
        "port_taken": "Port {port} is taken. Try e.g. --port {next}",
        "no_address": "Could not create an address. Check your internet connection.",
        "game_running": "The game is running: {address}",
        "same_network": "On the same network: {address}",
        "stop_hint": "To stop: Ctrl+C",
        "player_address": "ADDRESS FOR PLAYERS: {address}",
        "open_hint": "Open it, create a room, then show the QR code or send the invitation.",
        "visit_site": "On their first visit players click “Visit Site” on the ngrok page.",
        "share_warning": "Anyone you send it to can get in, so send it to friends only. To stop: Ctrl+C",
        "ended": "The tunnel or the server has stopped.",
        "closing": "Closing.",
        "name": "Mafia Game",
        "who_plays": "Who is going to play?",
        "ngrok_token": "ngrok token (optional, gives a fixed address; free: dashboard.ngrok.com):",
        "mode_local": "This computer only",
        "mode_lan": "Devices on the same Wi-Fi network",
        "mode_public": "Friends over the internet",
        "turn_on": "Start the game",
        "turn_off": "Stop the game",
        "is_off": "The game is off.",
        "open_game": "Open the game",
        "copy_address": "Copy address",
        "make_shortcut": "Create a desktop shortcut",
        "turned_off": "The game has been stopped.",
        "starting": "Starting... The first time may take a few minutes.",
        "no_free_port": "No free port. Restart the computer.",
        "ready_local": "The game is running on this computer.",
        "no_network": "No network found. Check your Wi-Fi.",
        "ready_lan": "The game is running. Send this address to people on the same network. "
                     "If the system asks about the firewall, allow access.",
        "creating_address": "Creating an internet address...",
        "ready_public": "The game is running. Send this address to friends only: anyone who has it can get in.",
        "note_ngrok": " On their first visit players click “Visit Site”.",
        "note_silent": " Warning: the address is not responding yet.",
        "error": "Error: {error}",
        "died": "The game stopped unexpectedly. Start it again.",
        "close_question": "Closing this window stops the game for all players. Stop it?",
        "address_copied": "Address copied.",
        "shortcut_failed": "Could not create the shortcut: {error}",
        "shortcut_done": "Shortcut created: {where}",
        "on_desktop": "“{file}” on the desktop",
        "in_menu": "“{name}” in the applications menu",
        "and_desktop": " and on the desktop",
    },
}


def language():
    code = os.environ.get(VARIABLE)
    return code if code in LANGUAGES else LANGUAGES[0]


def set_language(code):
    """Sets the language of this program and of the server it launches."""
    os.environ[VARIABLE] = code


def t(key, **values):
    return TEXTS[language()][key].format(**values)

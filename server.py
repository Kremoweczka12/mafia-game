"""Serwer: pokoje i WebSocket. Stan gry tylko w pamięci."""

import asyncio
import json
import math
import os
import secrets
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from bot import bot_order
from game import FAMILIES, REGIONS, Game, GameError, parse_settings
from messages import LANGUAGES, language

MAX_ROOMS = 100
MAX_NAME = 20
TIME_LIMITS = (0, 30, 60, 90, 120, 180, 240, 300, 600)  # sekundy na decyzję, 0 = bez limitu
REPORT_LIMITS = (0, 15, 30, 60, 90, 120, 180, 240, 300, 600)  # sekundy na przejrzenie raportu
# Po tylu sekundach bez połączenia za gracza gra bot (zdąży wrócić po wygaszeniu ekranu).
AWAY_SECONDS = 60
# Gdy nikt inny już nie gra, na rozłączonego czekamy najwyżej tyle.
GIVE_UP_SECONDS = 300
# Gra, w której nikt nie jest połączony, stoi, a po tym czasie jest usuwana.
EMPTY_SECONDS = 600
# W poczekalni rozłączony znika po tym czasie (gdy nie ma tam nikogo: po EMPTY_SECONDS).
LOBBY_SECONDS = 120
# Ochrona przed zalewaniem serwera wiadomościami i pokojami.
MAX_ROOMS_PER_ADDRESS = 8
MAX_MESSAGE = 4096  # znaków; prawdziwe wiadomości mają ich kilkaset
BURST = 40  # tyle wiadomości naraz, potem MESSAGES_PER_SECOND
MESSAGES_PER_SECOND = 10
SEND_SECONDS = 10  # dłużej na odbiorcę nie czekamy
MAX_QUEUE = 20
STATIC = Path(__file__).parent / "static"
# Zdjęcia: resources/<nazwa>.<rozszerzenie>, gdzie nazwa to dzielnica (staten-island)
# albo "title" (strona tytułowa). Portrety liderów: resources/portraits/<rodzina>.*
RESOURCES = Path(__file__).parent / "resources"
IMAGE_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}
# Przeglądarka ma zawsze pobierać aktualną stronę, zgodną z serwerem.
NO_CACHE = {"Cache-Control": "no-store"}

app = FastAPI()
app.mount("/fonts", StaticFiles(directory=STATIC / "fonts"), name="fonts")
rooms = {}


def now():
    return asyncio.get_running_loop().time()


class Connection:
    """Połączenie z jedną przeglądarką.

    Wysyłką zajmuje się osobne zadanie, więc ktoś, kto nie odbiera danych,
    nie wstrzymuje pozostałych graczy.
    """

    def __init__(self, socket):
        self.socket = socket
        self.queue = []  # (rodzaj, gotowy tekst)
        self.wake = asyncio.Event()
        self.closing = False
        self.heard = now()  # ostatnia wiadomość od przeglądarki
        self.tokens, self.filled = BURST, now()
        self.task = asyncio.create_task(self.run())

    def send(self, message):
        if self.closing:
            return
        kind = message["type"]
        if kind == "state":  # liczy się tylko najnowszy stan
            self.queue = [item for item in self.queue if item[0] != "state"]
        # Tekst powstaje od razu, bo stan gry może się zmienić przed wysłaniem.
        self.queue.append((kind, json.dumps(message)))
        if len(self.queue) > MAX_QUEUE:
            self.queue.clear()
            self.closing = True
        self.wake.set()

    def close(self):
        """Dosyła to, co czeka, i kończy połączenie."""
        self.closing = True
        self.wake.set()

    def allow(self):
        """Czy ta wiadomość mieści się w limicie."""
        time = now()
        self.heard = time
        self.tokens = min(BURST, self.tokens + (time - self.filled) * MESSAGES_PER_SECOND)
        self.filled = time
        self.tokens -= 1
        return self.tokens >= 0

    async def run(self):
        try:
            while True:
                while self.queue:
                    text = self.queue.pop(0)[1]
                    await asyncio.wait_for(self.socket.send_text(text), SEND_SECONDS)
                if self.closing:
                    break
                await self.wake.wait()
                self.wake.clear()
            await asyncio.wait_for(self.socket.close(), SEND_SECONDS)
        except Exception:  # zerwane albo zapchane połączenie: nie ma do kogo wysyłać
            pass
        finally:
            self.closing = True


def clean_name(raw):
    """Bez znaków sterujących i niepełnych znaków, których nie da się odesłać."""
    name = "".join(c for c in str(raw or "") if c.isprintable()).strip()
    return name[:MAX_NAME].strip() or "Mr. X"


class Room:
    def __init__(self, code, settings=None, address=None):
        self.code = code
        self.address = address  # skąd utworzono pokój
        self.settings = parse_settings(settings)
        self.game = None  # None = poczekalnia
        # token -> {"id", "name", "family", "watching", "socket", "away", "watchdog"}
        # "socket" to obiekt Connection albo None.
        self.members = {}
        self.host = None  # token gospodarza
        self.orders = {}
        self.recruits = {}  # zakupy zatwierdzone w bieżącej turze
        self.reading = set()  # rodziny, które jeszcze czytają raport z tury
        self.time_limit = 0
        self.report_limit = 0
        self.deadline = None
        self.timer = None
        self.cleanup = None  # odliczanie do usunięcia opuszczonej gry

    def add_member(self, name, socket):
        """Wpuszcza do pokoju. Rodzinę wybiera się dopiero w środku."""
        if self.game:
            raise GameError("game_in_progress")
        # Gospodarz może być widzem, więc poza nim mieści się 5 graczy.
        if sum(token != self.host for token in self.members) >= len(FAMILIES):
            raise GameError("room_full")
        token = secrets.token_urlsafe(16)
        self.members[token] = {
            "id": secrets.token_hex(4),  # publiczny, do wskazania gracza
            "name": clean_name(name),
            "family": None,
            "watching": False,
            "socket": socket,
            "away": False,  # True = rozłączony tak długo, że gra za niego bot
            "watchdog": None,
        }
        self.host = self.host or token
        return token

    def choose(self, token, choice):
        """Wybór rodziny albo "widz" (tylko gospodarz)."""
        if self.game:
            raise GameError("game_in_progress")
        member = self.members[token]
        if choice == "widz":
            if token != self.host:
                raise GameError("only_host_watches")
            member["family"], member["watching"] = None, True
            return
        if choice not in FAMILIES:
            raise GameError("no_such_family")
        if choice != member["family"] and choice in self.players():
            raise GameError("family_taken")
        member["family"], member["watching"] = choice, False

    def remove_member(self, token):
        """Wyjście z pokoju zwalnia rodzinę; w trakcie gry przejmuje ją bot."""
        self.come_back(token)  # anuluje czekanie na powrót
        family = self.members.pop(token)["family"]
        if token == self.host:
            connected = (t for t, m in self.members.items() if m["socket"] is not None)
            self.host = next(connected, next(iter(self.members), None))
        if not self.members:
            self.close()
            return
        if family:
            self.recruits.pop(family, None)
            self.hand_to_bot(family)
        self.unstick()
        self.pause_if_empty()

    def kick(self, token, target):
        """Gospodarz usuwa gracza z poczekalni."""
        if self.game:
            raise GameError("game_in_progress")
        if token != self.host:
            raise GameError("only_host_kicks")
        for other, member in self.members.items():
            if member["id"] == target and other != token:
                connection = member["socket"]
                self.remove_member(other)
                if connection:
                    connection.send({"type": "kicked"})
                    connection.close()
                return

    def close(self):
        """Usuwa pokój i wszystkie jego odliczania."""
        for token in self.members:
            self.come_back(token)
        for task in (self.timer, self.cleanup):
            if task and task is not asyncio.current_task():
                task.cancel()
        rooms.pop(self.code, None)

    def hand_to_bot(self, family):
        """Reszta przestaje czekać na rodzinę, którą od teraz gra bot."""
        if not self.game or self.game.over or family not in self.game.alive:
            return
        if not self.connected():  # nikt nie patrzy, więc boty nie grają dalej
            return
        was_reading = bool(self.reading)
        self.reading.discard(family)
        if self.reading:
            return
        if self.waiting_for():
            if was_reading:
                self.start_timer()
        elif self.humans() or not self.absent():
            self.advance()

    def playing(self):
        """Czy ktoś obecny ma jeszcze żywą rodzinę."""
        return any(f in self.game.alive for f in self.humans())

    def can_force(self, token):
        """Nie czekać na innych może gospodarz, dopóki sam nie odpadł."""
        family = self.members[token]["family"]
        return token == self.host and (
            not self.game or not family or family in self.game.alive
        )

    def pass_host(self):
        """Gdy gospodarz odpadł albo go nie ma, prowadzi ktoś, kto gra."""
        if not self.game or self.game.over or self.host not in self.members:
            return
        if self.can_force(self.host) and not self.members[self.host]["away"]:
            return
        for token, m in self.members.items():
            if m["socket"] is not None and m["family"] in self.game.alive:
                self.host = token
                return

    def disconnected(self, token):
        """Zerwane połączenie: po chwili bot albo wyjście, ale można wrócić."""
        self.come_back(token)
        member = self.members[token]
        if not self.game:
            member["watchdog"] = asyncio.create_task(self.leave_lobby_later(token))
        elif not self.game.over and (member["family"] or member["watching"]):
            member["watchdog"] = asyncio.create_task(self.wait_for_return(token))
        self.pause_if_empty()

    async def leave_lobby_later(self, token):
        """Kto zamknął kartę w poczekalni, nie trzyma rodziny bez końca."""
        waited = 0
        while True:
            await asyncio.sleep(LOBBY_SECONDS)
            waited += LOBBY_SECONDS
            member = self.members.get(token)
            if not member or member["socket"] is not None or self.game:
                return
            # Sam w pokoju (np. wysyła zaproszenie z telefonu) ma więcej czasu.
            if self.connected() or waited >= EMPTY_SECONDS:
                self.remove_member(token)
                await self.broadcast()
                return

    def connected(self):
        return any(m["socket"] is not None for m in self.members.values())

    def pause_if_empty(self):
        """Wszyscy wyszli: zegar staje, a porzucona gra po czasie znika."""
        if not self.game or self.connected():
            return
        if self.timer and self.timer is not asyncio.current_task():
            self.timer.cancel()
        self.timer = self.deadline = None
        if self.cleanup:
            self.cleanup.cancel()
        self.cleanup = asyncio.create_task(self.close_later())

    async def close_later(self):
        await asyncio.sleep(EMPTY_SECONDS)
        if not self.connected():
            self.close()

    def rejoined(self, token):
        self.come_back(token)
        if self.cleanup:
            self.cleanup.cancel()
            self.cleanup = None
        if not self.game or self.game.over:
            return
        # Pod nieobecność innych mogło już nie być na kogo czekać.
        self.reading &= set(self.humans())
        # Powrót obserwatora (np. odświeżenie strony) nie może przewijać tur.
        if self.playing() and not self.reading and not self.waiting_for():
            self.advance()
        else:
            self.unstick()
        if not self.timer:
            self.start_timer()

    def come_back(self, token):
        member = self.members[token]
        if member["watchdog"] and member["watchdog"] is not asyncio.current_task():
            member["watchdog"].cancel()
        member["watchdog"] = None
        member["away"] = False

    async def wait_for_return(self, token):
        await asyncio.sleep(AWAY_SECONDS)
        member = self.members.get(token)
        if member and member["socket"] is None:
            member["away"] = True
            if member["family"]:
                self.hand_to_bot(member["family"])
            await self.broadcast()
            await self.give_up(token)

    async def give_up(self, token):
        """Obserwatorzy nie czekają bez końca: nieobecny oddaje rodzinę botowi."""
        await asyncio.sleep(GIVE_UP_SECONDS - AWAY_SECONDS)
        while True:
            member = self.members.get(token)
            if not member or member["socket"] is not None or not self.game:
                return
            if self.game.over:
                return
            if member["family"] and member["family"] not in self.game.alive:
                return
            if self.connected() and not self.playing():
                self.remove_member(token)
                await self.broadcast()
                return
            await asyncio.sleep(AWAY_SECONDS)

    def start(self, time_limit, report_limit=0):
        if self.game:
            raise GameError("game_in_progress")
        if time_limit not in TIME_LIMITS or report_limit not in REPORT_LIMITS:
            raise GameError("bad_time_limit")
        undecided = [
            token
            for token, m in self.members.items()
            if not m["family"] and not m["watching"]
        ]
        # Rozłączeni bez rodziny nie blokują startu.
        blocking = [
            self.members[t]["name"]
            for t in undecided
            if t == self.host or self.members[t]["socket"] is not None
        ]
        if blocking:
            raise GameError("waiting_for_family", names=blocking)
        for token in undecided:
            del self.members[token]
        self.time_limit = time_limit
        self.report_limit = report_limit
        self.game = Game(self.settings)
        for token, member in self.members.items():
            if member["socket"] is None:
                self.disconnected(token)
        self.start_timer()

    def players(self):
        """rodzina -> członek pokoju, który nią gra."""
        return {m["family"]: m for m in self.members.values() if m["family"]}

    def humans(self):
        """Rodziny, którymi naprawdę ktoś teraz gra."""
        return {f: m for f, m in self.players().items() if not m["away"]}

    def absent(self):
        """Żywe rodziny, których gracz rozłączył się i jeszcze może wrócić."""
        return [f for f, m in self.players().items() if m["away"] and f in self.game.alive]

    def watched(self):
        """Czy grę samych botów prowadzi gospodarz-widz."""
        return self.host in self.members and self.members[self.host]["watching"]

    def on_hold(self):
        """Zostali sami obserwatorzy: czekamy, aż nieobecny wróci (patrz give_up)."""
        return bool(self.absent()) and not self.playing() and not self.watched()

    def unstick(self):
        """Gdy nie ma kto popchnąć tury, boty kończą grę."""
        if not self.game or self.game.over or not self.connected() or self.reading:
            return
        if not (self.playing() or self.absent() or self.watched()):
            self.advance()

    def waiting_for(self):
        if not self.game or self.game.over:
            return []
        return [
            f for f in self.humans() if f in self.game.alive and f not in self.orders
        ]

    def resolve(self):
        orders = dict(self.orders)
        humans = self.humans()
        for family in self.game.alive:
            # Zatwierdzony rozkaz zostaje, nawet jeśli gracz zaraz potem wyszedł.
            if family not in humans and family not in orders:
                orders[family] = bot_order(self.game, family)
        self.game.resolve(orders)
        self.orders = {}
        self.recruits = {}

    def buy(self, family, count):
        """Zatwierdza zakup żołnierzy. Do końca tury widzi go tylko kupujący."""
        if type(count) is not int or count < 1:
            raise GameError("how_many")
        self.check_report_closed()
        if family in self.orders:
            raise GameError("already_ordered")
        total = self.recruits.get(family, 0) + count
        self.game.check_order(family, {"recruit": total})
        self.recruits[family] = total

    def check_report_closed(self):
        if self.reading:
            raise GameError("report_open")

    def close_report(self, family):
        """Gracz kliknął „Kontynuuj”. Po ostatnim rusza nowa tura i jej czas."""
        if family not in self.reading:
            return
        self.reading.discard(family)
        if not self.reading:
            self.start_timer()

    def order(self, family, moves):
        """Rozkaz z zatwierdzonym wcześniej zakupem."""
        return self.game.check_order(
            family, {"recruit": self.recruits.get(family, 0), "moves": moves}
        )

    def view(self, family):
        """Stan gry widziany przez daną rodzinę, z jej zakupem z tej tury."""
        if not self.game:
            return None
        state = self.game.state()
        bought = self.recruits.get(family, 0)
        if bought:
            cost = bought * state["soldierCost"]
            for key, change in (("soldiers", bought), ("money", -cost)):
                state[key] = {**state[key], family: state[key][family] + change}
        return state

    def advance(self):
        """Rozlicza turę, gdy wszyscy żywi gracze oddali rozkazy."""
        if not self.game or self.game.over or self.waiting_for():
            return
        if self.on_hold():
            self.start_timer()  # gasi zegar, który zostałby z tej tury
            return
        self.resolve()
        # Gdy odpadli wszyscy ludzie, boty dogrywają partię do końca,
        # chyba że ogląda ją gospodarz-widz (wtedy tura po turze).
        watched = self.watched()
        while not (watched or self.game.over or self.waiting_for() or self.absent()):
            self.resolve()
        if not self.game.over:
            humans = self.humans()
            self.reading = {f for f in self.game.alive if f in humans}
        self.start_timer()

    def start_timer(self):
        """Odlicza czas na raport albo na rozkazy."""
        if self.timer and self.timer is not asyncio.current_task():
            self.timer.cancel()
        self.timer = self.deadline = None
        limit = self.report_limit if self.reading else self.time_limit
        if limit and not self.game.over and self.connected() and not self.on_hold():
            self.deadline = asyncio.get_running_loop().time() + limit
            self.timer = asyncio.create_task(self.expire(limit))

    async def expire(self, delay):
        await asyncio.sleep(delay)
        self.skip_missing()
        await self.broadcast()

    def skip_missing(self):
        """Zamyka raport za spóźnionych, a przy rozkazach liczy ich jako pas."""
        if self.reading:
            self.reading.clear()
            self.start_timer()
            return
        for family in self.waiting_for():
            self.orders[family] = self.order(family, {})
        self.advance()

    def seconds_left(self):
        if self.deadline is None:
            return None
        return max(0, math.ceil(self.deadline - asyncio.get_running_loop().time()))

    async def broadcast(self):
        """Wkłada stan do kolejek graczy; nie czeka, aż go odbiorą."""
        self.pass_host()
        for token, member in self.members.items():
            if member["socket"] is None:
                continue
            message = {
                "type": "state",
                "code": self.code,
                "you": member["family"],
                "watching": member["watching"],
                "isHost": token == self.host,
                "canForce": self.can_force(token),
                "members": [
                    {
                        "id": m["id"],
                        "away": m["socket"] is None,
                        "name": m["name"],
                        "family": m["family"],
                        "watching": m["watching"],
                        "isHost": t == self.host,
                    }
                    for t, m in self.members.items()
                ],
                "players": {
                    f: m["name"]
                    for f, m in (
                        self.players() if not self.game or self.game.over else self.humans()
                    ).items()
                },
                "waitingFor": self.waiting_for(),
                "reading": [f for f in FAMILIES if f in self.reading],
                "timeLimit": self.time_limit,
                "settings": self.settings,
                "secondsLeft": self.seconds_left(),
                # Gracz widzi tylko własny rozkaz.
                "yourOrder": self.orders.get(member["family"]),
                "bought": self.recruits.get(member["family"], 0),
                "game": self.view(member["family"]),
            }
            member["socket"].send(message)


def make_space(address):
    """Pilnuje limitów pokoi. Trwających gier czekających na graczy nie rusza."""

    def abandoned(room):
        return not room.connected() and (not room.game or room.game.over)

    mine = [room for room in rooms.values() if room.address == address]
    if len(mine) >= MAX_ROOMS_PER_ADDRESS:
        for room in filter(abandoned, mine):
            room.close()
        if sum(r.address == address for r in rooms.values()) >= MAX_ROOMS_PER_ADDRESS:
            raise GameError("too_many_rooms_device")
    if len(rooms) >= MAX_ROOMS:
        for room in list(filter(abandoned, rooms.values())):
            room.close()
        if len(rooms) >= MAX_ROOMS:
            raise GameError("too_many_rooms")


async def in_use(message):
    """Czy gracz, pod którego chce wejść nowa karta, ma już otwartą inną."""
    room = rooms.get(str(message.get("code", "")).strip().upper())
    token = message.get("token")
    member = room.members.get(token) if room and isinstance(token, str) else None
    old = member and member["socket"]
    if not old:
        return False
    asked = now()
    old.send({"type": "ping"})
    for _ in range(20):
        await asyncio.sleep(0.1)
        if old.heard > asked:
            return True
    return False


def enter(message, connection, address=None):
    """Tworzy pokój, dołącza lub wraca. Zwraca (pokój, token)."""
    action = message.get("type")
    if action == "create":
        make_space(address)
        code = secrets.token_hex(3).upper()
        room = Room(code, message.get("settings"), address)
        token = room.add_member(message.get("name"), connection)
        rooms[code] = room
        return room, token

    room = rooms.get(str(message.get("code", "")).strip().upper())
    if not room:
        raise GameError("no_such_room")
    if action == "join":
        return room, room.add_member(message.get("name"), connection)
    if action == "rejoin":
        token = message.get("token")
        if isinstance(token, str) and token in room.members:
            old = room.members[token]["socket"]
            if old and old is not connection:  # ta sama osoba w innej karcie
                old.send({"type": "replaced"})
                old.close()
            room.members[token]["socket"] = connection
            room.rejoined(token)
            return room, token
        raise GameError("cannot_return")
    raise GameError("join_first")


def act(message, room, token):
    """Akcje osoby, która jest już w pokoju."""
    action = message.get("type")
    family = room.members[token]["family"]
    if action == "choose":
        room.choose(token, message.get("family"))
    elif action == "kick":
        room.kick(token, message.get("id"))
    elif action == "leave":
        # Po końcu gry nic nie zmieniamy, żeby w wynikach zostały nazwiska.
        if not (room.game and room.game.over):
            room.remove_member(token)
    elif action == "start":
        if token != room.host:
            raise GameError("only_host_starts")
        room.start(message.get("timeLimit", 0), message.get("reportLimit", 0))
    elif action == "continue":
        if not room.game or message.get("turn") != room.game.turn:
            raise GameError("turn_over")
        room.close_report(family)
    elif action in ("buy", "orders"):
        if not room.game:
            raise GameError("not_started")
        if not family:
            raise GameError("watcher_no_orders")
        if message.get("turn") != room.game.turn:
            raise GameError("turn_over")
        if action == "buy":
            room.buy(family, message.get("count"))
        else:
            room.check_report_closed()
            room.orders[family] = room.order(family, message.get("moves", {}))
            room.advance()
    elif action == "force":
        # Gdy ktoś się rozłączył, gospodarz nie musi na niego czekać.
        if not room.can_force(token) or not room.game or room.game.over:
            raise GameError("cannot_force")
        if message.get("turn") != room.game.turn:
            raise GameError("turn_over")
        # Spóźnione kliknięcie z ekranu raportu nie może pominąć rozkazów.
        if message.get("reading", False) != bool(room.reading):
            return
        room.skip_missing()
    else:
        raise GameError("unknown_action")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html", headers=NO_CACHE)


@app.get("/map.js")
def nyc_map():
    return FileResponse(STATIC / "map.js", headers=NO_CACHE)


@app.get("/qr.js")
def qr_library():
    return FileResponse(STATIC / "qr.js", headers=NO_CACHE)


@app.get("/config.js")
def config():
    """Język wybrany przy uruchomieniu; gracz może go u siebie zmienić."""
    code = f'const DEFAULT_LANG = "{language()}";\nconst LANGUAGES = {{}};\n'
    return Response(code, media_type="text/javascript", headers=NO_CACHE)


@app.get("/lang/{code}.js")
def translation(code: str):
    if code not in LANGUAGES:
        raise HTTPException(404)
    return FileResponse(STATIC / "lang" / f"{code}.js", headers=NO_CACHE)


@app.get("/address")
def share_address():
    """Adres dla innych graczy, ustawiany przez start.py (do kodu QR)."""
    return {"address": os.environ.get("GRA_ADDRESS")}


@app.get("/images/{name}")
def image(name: str):
    # Nazwa z adresu służy tylko do porównania, nie trafia do ścieżki pliku.
    folder = RESOURCES / "portraits" if name in FAMILIES else RESOURCES
    if name in (*REGIONS, *FAMILIES, "title") and folder.is_dir():
        wanted = name.lower().replace(" ", "-")
        for path in sorted(folder.iterdir()):
            kind = IMAGE_TYPES.get(path.suffix.lower())
            if kind and path.stem.lower() == wanted:
                return FileResponse(path, media_type=kind)
    raise HTTPException(404)


@app.get("/settings")
def default_settings():
    return parse_settings()


@app.websocket("/ws")
async def websocket(socket: WebSocket):
    await socket.accept()
    # Za tunelem Cloudflare wszyscy łączą się z 127.0.0.1, adres jest w nagłówku.
    address = socket.headers.get("cf-connecting-ip") or (socket.client and socket.client.host)
    connection = Connection(socket)
    room = token = None
    try:
        while True:
            text = await socket.receive_text()
            if len(text) > MAX_MESSAGE or not connection.allow() or connection.closing:
                break
            if room and (
                token not in room.members
                or room.members[token]["socket"] is not connection
            ):
                break
            try:
                message = json.loads(text)
                if not isinstance(message, dict):
                    raise GameError("bad_message")
                if message.get("type") in ("ping", "pong"):  # czy połączenie żyje
                    if message["type"] == "ping":
                        connection.send({"type": "pong"})
                    continue
                if room is None:
                    # "returning": nowa karta wraca do zapamiętanej gry.
                    if message.get("returning") and await in_use(message):
                        connection.send({"type": "busy"})
                        continue
                    room, token = enter(message, connection, address)
                    connection.send({"type": "joined", "code": room.code, "token": token})
                else:
                    act(message, room, token)
            except GameError as error:
                connection.send({"type": "error", "code": error.code, "params": error.params})
                continue
            except (ValueError, RecursionError):  # także niepoprawny JSON
                connection.send({"type": "error", "code": "bad_message", "params": {}})
                continue
            await room.broadcast()
            if token not in room.members:  # wyjście z poczekalni
                break
    except (WebSocketDisconnect, KeyError, RuntimeError):
        pass  # KeyError: ramka binarna; RuntimeError: połączenie już zamknięte
    finally:
        connection.close()
        member = room.members.get(token) if room else None
        if member and member["socket"] in (connection, None):
            member["socket"] = None
            room.disconnected(token)
            await room.broadcast()

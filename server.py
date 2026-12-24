"""Server: rooms and WebSocket. Game state lives in memory only."""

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
TIME_LIMITS = (0, 30, 60, 90, 120, 180, 240, 300, 600)  # seconds per decision, 0 = no limit
REPORT_LIMITS = (0, 15, 30, 60, 90, 120, 180, 240, 300, 600)  # seconds to read the report
# After this many seconds without a connection a bot plays for the player (long enough to return after the screen sleeps).
AWAY_SECONDS = 60
# When nobody else is playing, we wait at most this long for the disconnected player.
GIVE_UP_SECONDS = 300
# A game with nobody connected stands still and is deleted after this time.
EMPTY_SECONDS = 600
# In the lobby a disconnected player disappears after this time (if nobody is there: after EMPTY_SECONDS).
LOBBY_SECONDS = 120
# Protection against flooding the server with messages and rooms.
MAX_ROOMS_PER_ADDRESS = 8
MAX_MESSAGE = 4096  # characters; real messages are a few hundred
BURST = 40  # this many messages at once, then MESSAGES_PER_SECOND
MESSAGES_PER_SECOND = 10
SEND_SECONDS = 10  # we do not wait longer for a recipient
MAX_QUEUE = 20
STATIC = Path(__file__).parent / "static"
# Photos: resources/<name>.<extension>, where name is a borough (staten-island)
# or "title" (title page). Leader portraits: resources/portraits/<family>.*
RESOURCES = Path(__file__).parent / "resources"
IMAGE_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}
# The browser must always fetch the current page, matching the server.
NO_CACHE = {"Cache-Control": "no-store"}

app = FastAPI()
app.mount("/fonts", StaticFiles(directory=STATIC / "fonts"), name="fonts")
rooms = {}


def now():
    return asyncio.get_running_loop().time()


class Connection:
    """Connection to one browser.

    Sending is handled by a separate task, so someone who does not read
    their data does not hold up the other players.
    """

    def __init__(self, socket):
        self.socket = socket
        self.queue = []  # (kind, ready-made text)
        self.wake = asyncio.Event()
        self.closing = False
        self.heard = now()  # last message from the browser
        self.tokens, self.filled = BURST, now()
        self.task = asyncio.create_task(self.run())

    def send(self, message):
        if self.closing:
            return
        kind = message["type"]
        if kind == "state":  # only the latest state matters
            self.queue = [item for item in self.queue if item[0] != "state"]
        # The text is built right away because the game state may change before sending.
        self.queue.append((kind, json.dumps(message)))
        if len(self.queue) > MAX_QUEUE:
            self.queue.clear()
            self.closing = True
        self.wake.set()

    def close(self):
        """Sends what is waiting, then closes the connection."""
        self.closing = True
        self.wake.set()

    def allow(self):
        """Whether this message fits within the limit."""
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
        except Exception:  # broken or clogged connection: nobody to send to
            pass
        finally:
            self.closing = True


def clean_name(raw):
    """Without control characters and incomplete characters that cannot be sent back."""
    name = "".join(c for c in str(raw or "") if c.isprintable()).strip()
    return name[:MAX_NAME].strip() or "Mr. X"


class Room:
    def __init__(self, code, settings=None, address=None):
        self.code = code
        self.address = address  # where the room was created from
        self.settings = parse_settings(settings)
        self.game = None  # None = lobby
        # token -> {"id", "name", "family", "watching", "socket", "away", "watchdog"}
        # "socket" is a Connection object or None.
        self.members = {}
        self.host = None  # host's token
        self.orders = {}
        self.recruits = {}  # purchases confirmed this turn
        self.reading = set()  # families still reading the turn report
        self.time_limit = 0
        self.report_limit = 0
        self.deadline = None
        self.timer = None
        self.cleanup = None  # countdown to deleting an abandoned game

    def add_member(self, name, socket):
        """Lets someone into the room. The family is chosen only once inside."""
        if self.game:
            raise GameError("game_in_progress")
        # The host may be a spectator, so besides the host there is room for 5 players.
        if sum(token != self.host for token in self.members) >= len(FAMILIES):
            raise GameError("room_full")
        token = secrets.token_urlsafe(16)
        self.members[token] = {
            "id": secrets.token_hex(4),  # public, used to point at a player
            "name": clean_name(name),
            "family": None,
            "watching": False,
            "socket": socket,
            "away": False,  # True = disconnected so long that a bot plays for them
            "watchdog": None,
        }
        self.host = self.host or token
        return token

    def choose(self, token, choice):
        """Choice of a family or "watcher" (host only)."""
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
        """Leaving the room frees the family; during a game a bot takes it over."""
        self.come_back(token)  # cancels waiting for the return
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
        """The host removes a player from the lobby."""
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
        """Deletes the room and all its countdowns."""
        for token in self.members:
            self.come_back(token)
        for task in (self.timer, self.cleanup):
            if task and task is not asyncio.current_task():
                task.cancel()
        rooms.pop(self.code, None)

    def hand_to_bot(self, family):
        """The others stop waiting for a family that a bot now plays."""
        if not self.game or self.game.over or family not in self.game.alive:
            return
        if not self.connected():  # nobody is watching, so the bots do not play on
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
        """Whether anyone present still has a living family."""
        return any(f in self.game.alive for f in self.humans())

    def can_force(self, token):
        """The host may skip waiting for the others, as long as they are still in."""
        family = self.members[token]["family"]
        return token == self.host and (
            not self.game or not family or family in self.game.alive
        )

    def pass_host(self):
        """When the host is out or absent, someone who is playing takes over."""
        if not self.game or self.game.over or self.host not in self.members:
            return
        if self.can_force(self.host) and not self.members[self.host]["away"]:
            return
        for token, m in self.members.items():
            if m["socket"] is not None and m["family"] in self.game.alive:
                self.host = token
                return

    def disconnected(self, token):
        """Dropped connection: after a while a bot or exit, but the player can return."""
        self.come_back(token)
        member = self.members[token]
        if not self.game:
            member["watchdog"] = asyncio.create_task(self.leave_lobby_later(token))
        elif not self.game.over and (member["family"] or member["watching"]):
            member["watchdog"] = asyncio.create_task(self.wait_for_return(token))
        self.pause_if_empty()

    async def leave_lobby_later(self, token):
        """Someone who closed the tab in the lobby does not hold a family forever."""
        waited = 0
        while True:
            await asyncio.sleep(LOBBY_SECONDS)
            waited += LOBBY_SECONDS
            member = self.members.get(token)
            if not member or member["socket"] is not None or self.game:
                return
            # Alone in the room (e.g. sending an invitation from a phone) gets more time.
            if self.connected() or waited >= EMPTY_SECONDS:
                self.remove_member(token)
                await self.broadcast()
                return

    def connected(self):
        return any(m["socket"] is not None for m in self.members.values())

    def pause_if_empty(self):
        """Everyone left: the timer stops and the abandoned game disappears after a while."""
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
        # While the others were away there may have been nobody left to wait for.
        self.reading &= set(self.humans())
        # A watcher returning (e.g. refreshing the page) must not advance turns.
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
        """Watchers do not wait forever: an absent one hands the family to a bot."""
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
        # Disconnected players without a family do not block the start.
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
        """family -> room member playing it."""
        return {m["family"]: m for m in self.members.values() if m["family"]}

    def humans(self):
        """Families that someone is really playing right now."""
        return {f: m for f, m in self.players().items() if not m["away"]}

    def absent(self):
        """Living families whose player disconnected and may still return."""
        return [f for f, m in self.players().items() if m["away"] and f in self.game.alive]

    def watched(self):
        """Whether a host-spectator runs a bots-only game."""
        return self.host in self.members and self.members[self.host]["watching"]

    def on_hold(self):
        """Only watchers are left: we wait for the absent one to return (see give_up)."""
        return bool(self.absent()) and not self.playing() and not self.watched()

    def unstick(self):
        """When nobody can push the turn along, the bots finish the game."""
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
            # A confirmed order stays even if the player left right afterwards.
            if family not in humans and family not in orders:
                orders[family] = bot_order(self.game, family)
        self.game.resolve(orders)
        self.orders = {}
        self.recruits = {}

    def buy(self, family, count):
        """Confirms a soldier purchase. Until the turn ends only the buyer sees it."""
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
        """A player clicked "Continue". After the last one a new turn and its timer start."""
        if family not in self.reading:
            return
        self.reading.discard(family)
        if not self.reading:
            self.start_timer()

    def order(self, family, moves):
        """Order with the previously confirmed purchase."""
        return self.game.check_order(
            family, {"recruit": self.recruits.get(family, 0), "moves": moves}
        )

    def view(self, family):
        """Game state as seen by a given family, with its purchase from this turn."""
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
        """Resolves the turn once all living players have submitted orders."""
        if not self.game or self.game.over or self.waiting_for():
            return
        if self.on_hold():
            self.start_timer()  # stops the timer left over from this turn
            return
        self.resolve()
        # When all humans are out, the bots play the game to the end,
        # unless a host-spectator is watching (then turn by turn).
        watched = self.watched()
        while not (watched or self.game.over or self.waiting_for() or self.absent()):
            self.resolve()
        if not self.game.over:
            humans = self.humans()
            self.reading = {f for f in self.game.alive if f in humans}
        self.start_timer()

    def start_timer(self):
        """Counts down the time for the report or for orders."""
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
        """Closes the report for latecomers, and counts missing orders as a pass."""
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
        """Puts the state into the players' queues; does not wait for them to receive it."""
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
                # A player sees only their own order.
                "yourOrder": self.orders.get(member["family"]),
                "bought": self.recruits.get(member["family"], 0),
                "game": self.view(member["family"]),
            }
            member["socket"].send(message)


def make_space(address):
    """Enforces room limits. Games in progress that wait for players are left alone."""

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
    """Whether the player a new tab wants to join as already has another one open."""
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
    """Creates a room, joins or returns. Returns (room, token)."""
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
            if old and old is not connection:  # the same person in another tab
                old.send({"type": "replaced"})
                old.close()
            room.members[token]["socket"] = connection
            room.rejoined(token)
            return room, token
        raise GameError("cannot_return")
    raise GameError("join_first")


def act(message, room, token):
    """Actions of someone who is already in the room."""
    action = message.get("type")
    family = room.members[token]["family"]
    if action == "choose":
        room.choose(token, message.get("family"))
    elif action == "kick":
        room.kick(token, message.get("id"))
    elif action == "leave":
        # After the game ends nothing changes, so the names stay in the results.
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
        # When someone disconnected, the host need not wait for them.
        if not room.can_force(token) or not room.game or room.game.over:
            raise GameError("cannot_force")
        if message.get("turn") != room.game.turn:
            raise GameError("turn_over")
        # A late click from the report screen must not skip the orders.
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
    """Language chosen at launch; a player can change it on their own device."""
    code = f'const DEFAULT_LANG = "{language()}";\nconst LANGUAGES = {{}};\n'
    return Response(code, media_type="text/javascript", headers=NO_CACHE)


@app.get("/lang/{code}.js")
def translation(code: str):
    if code not in LANGUAGES:
        raise HTTPException(404)
    return FileResponse(STATIC / "lang" / f"{code}.js", headers=NO_CACHE)


@app.get("/address")
def share_address():
    """Address for other players, set by start.py (for the QR code)."""
    return {"address": os.environ.get("GRA_ADDRESS")}


@app.get("/images/{name}")
def image(name: str):
    # The name from the URL is only compared, it never reaches a file path.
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
    # Behind a Cloudflare tunnel everyone connects from 127.0.0.1; the address is in a header.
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
                if message.get("type") in ("ping", "pong"):  # is the connection alive
                    if message["type"] == "ping":
                        connection.send({"type": "pong"})
                    continue
                if room is None:
                    # "returning": a new tab returns to the remembered game.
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
            except (ValueError, RecursionError):  # also invalid JSON
                connection.send({"type": "error", "code": "bad_message", "params": {}})
                continue
            await room.broadcast()
            if token not in room.members:  # leaving the lobby
                break
    except (WebSocketDisconnect, KeyError, RuntimeError):
        pass  # KeyError: binary frame; RuntimeError: connection already closed
    finally:
        connection.close()
        member = room.members.get(token) if room else None
        if member and member["socket"] in (connection, None):
            member["socket"] = None
            room.disconnected(token)
            await room.broadcast()

"""Game rules (see RULES.md). Pure Python, no networking."""

FAMILIES = ("Bonanno", "Gambino", "Genovese", "Lucchese", "Colombo")
REGIONS = {
    "Manhattan": 50,
    "Brooklyn": 45,
    "Queens": 40,
    "Bronx": 30,
    "Staten Island": 20,
}
START_SOLDIERS = 30
SOLDIER_COST = 13
PASSIVE_PENALTY = 2
TURN_LIMIT = 10

# Settings the host can change: name -> (default, min, max)
OPTIONS = {
    "soldierCost": (SOLDIER_COST, 1, 1000),
    "startSoldiers": (START_SOLDIERS, 1, 1000),
    "startMoney": (0, 0, 100_000),
    "penalty": (PASSIVE_PENALTY, 0, 100),
    "turnLimit": (TURN_LIMIT, 1, 200),
}
MAX_INCOME = 1000


class GameError(ValueError):
    """Error meant for the player. Carries a code; the browser picks the text (static/lang/)."""

    def __init__(self, code, **params):
        super().__init__(code)
        self.code = code
        self.params = params


def _is_count(value):
    # bool is a subclass of int, so check the exact type
    return type(value) is int and value >= 0


def parse_settings(raw=None):
    """Fills in defaults and checks the ranges."""
    raw = {} if raw is None else raw
    if not isinstance(raw, dict) or set(raw) - {*OPTIONS, "income"}:
        raise GameError("bad_settings")

    def checked(value, low, high, **which):
        if not _is_count(value) or not low <= value <= high:
            raise GameError("out_of_range", low=low, high=high, **which)
        return value

    settings = {
        name: checked(raw.get(name, default), low, high, setting=name)
        for name, (default, low, high) in OPTIONS.items()
    }
    income = raw.get("income", {})
    if not isinstance(income, dict) or set(income) - set(REGIONS):
        raise GameError("bad_settings")
    settings["income"] = {
        region: checked(income.get(region, default), 0, MAX_INCOME, region=region)
        for region, default in REGIONS.items()
    }
    return settings


class Game:
    def __init__(self, settings=None):
        self.settings = parse_settings(settings)
        self.turn = 1
        self.soldiers = {f: self.settings["startSoldiers"] for f in FAMILIES}
        self.money = {f: self.settings["startMoney"] for f in FAMILIES}
        self.owners = {r: None for r in REGIONS}
        self.alive = list(FAMILIES)
        self.over = False
        self.winner = None  # None once the game is over means a draw
        self.log = []  # log of the last turn
        self.history = []  # log of all turns

    def check_order(self, family, order):
        """Returns a valid order or raises GameError."""
        if self.over or family not in self.alive:
            raise GameError("family_cannot_order")
        if not isinstance(order, dict):
            raise GameError("bad_order")
        recruit = order.get("recruit", 0)
        moves = order.get("moves", {})
        if not _is_count(recruit) or not isinstance(moves, dict):
            raise GameError("bad_order")
        if any(r not in REGIONS or not _is_count(n) for r, n in moves.items()):
            raise GameError("bad_deployment")
        if recruit * self.settings["soldierCost"] > self.money[family]:
            raise GameError("not_enough_money")
        if sum(moves.values()) > self.soldiers[family] + recruit:
            raise GameError("too_many_soldiers")
        return {"recruit": recruit, "moves": {r: n for r, n in moves.items() if n}}

    def resolve(self, orders):
        """Resolves a turn. orders: {family: order}; a missing order means pass."""
        if self.over:
            raise GameError("game_over")
        # Check everything first so an error cannot leave the state half-updated.
        checked = {f: self.check_order(f, o) for f, o in orders.items()}
        started = list(self.alive)
        turn = self.turn
        self.log = []
        families = {
            f: {
                "before": self.soldiers[f],
                "recruit": 0,
                "income": 0,
                "penalty": 0,
                "eliminated": False,
            }
            for f in started
        }
        regions = {}

        # 1. Recruitment
        for family, order in checked.items():
            n = order["recruit"]
            self.soldiers[family] += n
            self.money[family] -= n * self.settings["soldierCost"]
            families[family]["recruit"] = n
            if n:
                self._note("recruit", family=family, count=n)

        # 2-3. Battles and takeovers
        for region in REGIONS:
            forces = {
                f: o["moves"][region]
                for f, o in checked.items()
                if region in o["moves"]
            }
            owner = self.owners[region]
            soldiers = dict(self.soldiers)
            if forces:
                self._fight(region, forces)
            if len(forces) > 1:
                top = sorted(forces.values(), reverse=True)
                result = "tie" if top[0] == top[1] else "battle"
            elif forces:
                result = "hold" if owner in forces else "capture"
            else:
                result = "quiet"
            regions[region] = {
                "result": result,
                "before": owner,
                "after": self.owners[region],
                "forces": forces,
                "losses": {f: soldiers[f] - self.soldiers[f] for f in forces},
                "freed": False,
            }

        # 4. Income
        for region, owner in self.owners.items():
            if owner:
                income = self.settings["income"][region]
                self.money[owner] += income
                families[owner]["income"] += income

        # 5. Penalty for holding no region
        for family in self.alive:
            if not self._region_count(family):
                penalty = min(self.settings["penalty"], self.soldiers[family])
                self.soldiers[family] -= penalty
                families[family]["penalty"] = penalty
                if penalty:
                    self._note("penalty", family=family, count=penalty)

        # The ranking is computed before eliminated families' regions are neutralised.
        ranking = {f: self._score(f) for f in started}

        # 6. Elimination
        for family in started:
            if self.soldiers[family] == 0:
                self.alive.remove(family)
                families[family]["eliminated"] = True
                for region, owner in self.owners.items():
                    if owner == family:
                        self.owners[region] = None
                        regions[region].update(after=None, freed=True)
                self._note("out", family=family)

        if len(self.alive) == 1:
            self._finish(self.alive[0])
        elif not self.alive:
            self._finish(self._best(ranking))
        elif self.turn >= self.settings["turnLimit"]:
            self._finish(self._best({f: ranking[f] for f in self.alive}))
        else:
            self.turn += 1
        for family, summary in families.items():
            summary["after"] = self.soldiers[family]
        self.history.append(
            {"turn": turn, "lines": self.log, "regions": regions, "families": families}
        )

    def _fight(self, region, forces):
        ranked = sorted(forces.items(), key=lambda item: item[1], reverse=True)
        leader, strength = ranked[0]
        if len(ranked) == 1:
            if self.owners[region] != leader:
                self._note("take", region=region, family=leader)
            self.owners[region] = leader
            return

        second = ranked[1][1]
        if strength == second:
            for family, n in ranked:
                self.soldiers[family] -= n
            self._note("tie", region=region, forces=ranked)
            return

        self.soldiers[leader] -= second
        for family, n in ranked[1:]:
            self.soldiers[family] -= n
        self.owners[region] = leader
        self._note("battle", region=region, forces=ranked, family=leader, losses=second)

    def _region_count(self, family):
        return sum(owner == family for owner in self.owners.values())

    def _score(self, family):
        return (self._region_count(family), self.money[family], self.soldiers[family])

    @staticmethod
    def _best(ranking):
        top = max(ranking.values())
        leaders = [f for f, score in ranking.items() if score == top]
        return leaders[0] if len(leaders) == 1 else None

    def _finish(self, winner):
        self.over = True
        self.winner = winner
        if winner:
            self._note("won", family=winner)
        else:
            self._note("draw")

    def _note(self, key, **details):
        """Appends an event to the turn log; the browser composes the sentence."""
        self.log.append({"key": key, **details})

    def state(self):
        return {
            "turn": self.turn,
            "turnLimit": self.settings["turnLimit"],
            "soldierCost": self.settings["soldierCost"],
            "regions": self.settings["income"],
            "soldiers": self.soldiers,
            "money": self.money,
            "owners": self.owners,
            "alive": self.alive,
            "over": self.over,
            "winner": self.winner,
            "history": self.history,
        }

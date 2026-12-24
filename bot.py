"""Simple random bot."""

import random

from game import REGIONS


def bot_order(game, family, rng=random):
    recruit = game.money[family] // game.settings["soldierCost"]
    income = game.settings["income"]
    army = game.soldiers[family] + recruit
    # Sends 40-90% of the army to 1-3 regions, favouring the more profitable ones.
    to_send = max(1, int(army * rng.uniform(0.4, 0.9)))
    targets = set(
        rng.choices(
            list(REGIONS),
            weights=[income[r] + 1 for r in REGIONS],  # +1: income can be 0
            k=rng.randint(1, 3),
        )
    )
    moves = {}
    for i, region in enumerate(sorted(targets)):
        share = to_send // (len(targets) - i)
        moves[region] = share
        to_send -= share
    return {"recruit": recruit, "moves": moves}

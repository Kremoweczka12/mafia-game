import random
import unittest

from bot import bot_order
from game import FAMILIES, REGIONS, TURN_LIMIT, Game

A, B, C = FAMILIES[:3]


def order(recruit=0, **moves):
    return {
        "recruit": recruit,
        "moves": {name.replace("_", " "): n for name, n in moves.items()},
    }


class GameTest(unittest.TestCase):
    def test_battle(self):
        game = Game()
        game.resolve({A: order(Manhattan=20), B: order(Manhattan=10), C: order(Manhattan=5)})
        # Battle losses of 10, 10 and 5; B and C additionally -2 for holding no region.
        self.assertEqual([game.soldiers[f] for f in (A, B, C)], [20, 18, 23])
        self.assertEqual(game.owners["Manhattan"], A)
        self.assertEqual(game.money[A], 50)

    def test_tie_keeps_owner(self):
        game = Game()
        game.resolve({A: order(Bronx=1)})
        game.resolve({B: order(Bronx=5), C: order(Bronx=5)})
        self.assertEqual(game.owners["Bronx"], A)

    def test_empty_region_stays_owned_until_taken(self):
        game = Game()
        game.resolve({A: order(Queens=1)})
        game.resolve({})
        self.assertEqual(game.money[A], 80)
        game.resolve({B: order(Queens=1)})
        self.assertEqual(game.owners["Queens"], B)

    def test_penalty_only_without_region(self):
        game = Game()
        game.resolve({A: order(Queens=1)})
        self.assertEqual(game.soldiers[A], 30)
        self.assertEqual(game.soldiers[B], 28)

    def test_recruit_usable_same_turn(self):
        game = Game()
        game.money[A] = 27
        game.resolve({A: order(2, Bronx=32)})
        self.assertEqual(game.soldiers[A], 32)
        self.assertEqual(game.money[A], 1 + 30)

    def test_invalid_orders_change_nothing(self):
        bad = [
            order(1),
            order(Bronx=31),
            order(Bronx=-1),
            order(Bronx=True),
            order(Bronx=1.5),
            order(Boston=1),
            None,
        ]
        for wrong in bad:
            game = Game()
            with self.assertRaises(ValueError):
                game.resolve({B: order(Bronx=1), A: wrong})
            self.assertEqual((game.turn, game.owners["Bronx"]), (1, None))

    def test_elimination_frees_regions(self):
        game = Game()
        game.resolve({A: order(Bronx=1)})
        game.soldiers[B] = 30
        game.resolve({A: order(Queens=30), B: order(Queens=30)})
        self.assertNotIn(A, game.alive)
        self.assertIsNone(game.owners["Bronx"])

    def test_all_die_more_regions_wins(self):
        game = Game()
        game.alive = [A, B]
        game.owners["Bronx"] = B
        game.soldiers.update({A: 5, B: 5})
        game.resolve({A: order(Queens=5), B: order(Queens=5)})
        self.assertTrue(game.over)
        self.assertEqual(game.winner, B)

    def test_all_die_equal_is_draw(self):
        game = Game()
        game.alive = [A, B]
        game.soldiers.update({A: 5, B: 5})
        game.resolve({A: order(Queens=5), B: order(Queens=5)})
        self.assertTrue(game.over)
        self.assertIsNone(game.winner)

    def test_turn_limit(self):
        game = Game()
        game.turn = TURN_LIMIT
        game.resolve({A: order(Manhattan=1), B: order(Bronx=1)})
        self.assertEqual(game.winner, A)

    def test_turn_report(self):
        game = Game()
        game.resolve({A: order(Manhattan=20, Bronx=1), B: order(Manhattan=10)})
        report = game.history[0]
        manhattan = report["regions"]["Manhattan"]
        self.assertEqual((manhattan["result"], manhattan["after"]), ("battle", A))
        self.assertEqual(manhattan["losses"], {A: 10, B: 10})
        self.assertEqual(report["regions"]["Bronx"]["result"], "capture")
        self.assertEqual(report["regions"]["Queens"]["result"], "quiet")
        self.assertEqual(report["families"][A]["income"], 80)
        self.assertEqual(
            (report["families"][B]["penalty"], report["families"][B]["after"]), (2, 18)
        )

    def test_custom_settings(self):
        game = Game(
            {"soldierCost": 5, "startSoldiers": 10, "startMoney": 12, "penalty": 3,
             "turnLimit": 2, "income": {"Bronx": 100}}
        )
        game.resolve({A: order(2, Bronx=12)})
        self.assertEqual((game.soldiers[A], game.money[A]), (12, 102))
        self.assertEqual(game.soldiers[B], 7)
        game.resolve({})
        self.assertTrue(game.over)
        self.assertEqual(game.winner, A)

    def test_invalid_settings(self):
        for wrong in (
            [], {"x": 1}, {"soldierCost": 0}, {"turnLimit": 201}, {"penalty": True},
            {"startMoney": "5"}, {"income": {"Boston": 1}}, {"income": {"Bronx": -1}},
            {"income": None},
        ):
            with self.assertRaises(ValueError, msg=wrong):
                Game(wrong)

    def test_zero_income_bots(self):
        game = Game({"income": {r: 0 for r in REGIONS}, "turnLimit": 5})
        while not game.over:
            game.resolve({f: bot_order(game, f) for f in game.alive})

    def test_bot_games_finish(self):
        for seed in range(500):
            rng = random.Random(seed)
            game = Game()
            while not game.over:
                game.resolve({f: bot_order(game, f, rng) for f in game.alive})
                self.assertTrue(all(n >= 0 for n in game.soldiers.values()))


if __name__ == "__main__":
    unittest.main()

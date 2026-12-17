import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

import nitrotype_leaderboard as leaderboard


class LeaderboardTests(unittest.TestCase):
    def setUp(self):
        self.member = {
            "userID": 42,
            "username": "racer",
            "displayName": "Racer",
            "played": 100,
            "secs": 1000,
            "typed": 5000,
            "errs": 50,
            "carID": 136,
            "carHueAngle": 180
        }

    def test_first_update_baselines_then_accumulates_deltas(self):
        state = leaderboard.empty_state(leaderboard.INITIAL_SEASON)
        leaderboard.update_state(state, [("P1RE", self.member)], {"P1RE"}, False)
        self.assertEqual(state["racers"]["42"]["totals"]["played"], 0)

        updated = {**self.member, "played": 104, "secs": 1300, "typed": 6500, "errs": 80}
        leaderboard.update_state(state, [("P1RE", updated)], {"P1RE"}, True)
        players, teams = leaderboard.build_leaderboards(state)

        self.assertEqual(players[0]["Races"], 4)
        self.assertAlmostEqual(players[0]["Speed"], 60)
        self.assertAlmostEqual(players[0]["Accuracy"], 98)
        self.assertEqual(teams[0]["Races"], 4)

    def test_left_racer_credit_persists_and_returning_racer_is_rebased(self):
        state = leaderboard.empty_state(leaderboard.INITIAL_SEASON)
        leaderboard.update_state(state, [("P1RE", self.member)], {"P1RE"}, False)
        updated = {**self.member, "played": 104, "secs": 1300, "typed": 6500, "errs": 80}
        leaderboard.update_state(state, [("P1RE", updated)], {"P1RE"}, True)
        leaderboard.update_state(state, [], {"P1RE"}, True)
        self.assertEqual(leaderboard.build_leaderboards(state)[1][0]["Races"], 4)

        returned = {**updated, "played": 110, "secs": 1450, "typed": 7250, "errs": 95}
        leaderboard.update_state(state, [("P1RE", returned)], {"P1RE"}, True)
        self.assertEqual(leaderboard.build_leaderboards(state)[1][0]["Races"], 4)

    def test_team_switch_keeps_one_racer_and_moves_new_deltas(self):
        state = leaderboard.empty_state(leaderboard.INITIAL_SEASON)
        leaderboard.update_state(state, [("P1RE", self.member)], {"P1RE"}, False)
        first_update = {**self.member, "played": 104, "secs": 1300, "typed": 6500, "errs": 80}
        leaderboard.update_state(state, [("P1RE", first_update)], {"P1RE"}, True)

        switched = {**first_update, "played": 106, "secs": 1450, "typed": 7250, "errs": 95}
        leaderboard.update_state(state, [("ZH", switched)], {"P1RE", "ZH"}, True)
        players, teams = leaderboard.build_leaderboards(state)
        team_races = {team["Team"]: team["Races"] for team in teams}

        self.assertEqual(len(players), 1)
        self.assertEqual(players[0]["Team"], "ZH")
        self.assertEqual(players[0]["Races"], 6)
        self.assertEqual(team_races, {"P1RE": 4, "ZH": 2})

    def test_car_asset_hue_matches_site_example(self):
        self.assertEqual(
            leaderboard.car_image_url(136, 180),
            "https://nitrotype.info/assets/images/cars/painted/136_small_1_280.png"
        )

    def test_car_asset_hue_one_stops_at_small_1(self):
        self.assertEqual(
            leaderboard.car_image_url(78, 261),
            "https://nitrotype.info/assets/images/cars/painted/78_small_1.png"
        )

    def test_season_cutoff_and_rollover_times(self):
        mountain = ZoneInfo("America/Denver")
        before_start = datetime(2026, 12, 6, 12, 59, tzinfo=mountain)
        at_start = datetime(2026, 12, 6, 13, 0, tzinfo=mountain)
        at_end = datetime(2027, 1, 10, 10, 0, tzinfo=mountain)
        after_end = datetime(2027, 1, 10, 10, 1, tzinfo=mountain)
        rollover = datetime(2027, 1, 10, 13, 0, tzinfo=mountain)

        self.assertFalse(leaderboard.is_tracking_time(before_start, 67))
        self.assertTrue(leaderboard.is_tracking_time(at_start, 67))
        self.assertTrue(leaderboard.is_tracking_time(at_end, 67))
        self.assertFalse(leaderboard.is_tracking_time(after_end, 67))
        self.assertFalse(leaderboard.is_tracking_time(after_end, 68))
        self.assertTrue(leaderboard.is_tracking_time(rollover, 68))


if __name__ == "__main__":
    unittest.main()

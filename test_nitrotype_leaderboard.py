import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from email.message import Message
from io import StringIO
from urllib.error import HTTPError
from unittest.mock import patch
from zoneinfo import ZoneInfo

import nitrotype_leaderboard as leaderboard


class LeaderboardTests(unittest.TestCase):
    def setUp(self):
        self.current_season = leaderboard.load_season_schedule()["current"]["season"]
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
        state = leaderboard.empty_state(self.current_season)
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
        state = leaderboard.empty_state(self.current_season)
        leaderboard.update_state(state, [("P1RE", self.member)], {"P1RE"}, False)
        updated = {**self.member, "played": 104, "secs": 1300, "typed": 6500, "errs": 80}
        leaderboard.update_state(state, [("P1RE", updated)], {"P1RE"}, True)
        leaderboard.update_state(state, [], {"P1RE"}, True)
        self.assertEqual(leaderboard.build_leaderboards(state)[1][0]["Races"], 4)

        returned = {**updated, "played": 110, "secs": 1450, "typed": 7250, "errs": 95}
        leaderboard.update_state(state, [("P1RE", returned)], {"P1RE"}, True)
        self.assertEqual(leaderboard.build_leaderboards(state)[1][0]["Races"], 4)

    def test_implausible_counter_jump_is_ignored_and_rebased(self):
        state = leaderboard.empty_state(self.current_season)
        baseline_time = datetime(2026, 12, 19, 14, tzinfo=timezone.utc)
        leaderboard.update_state(
            state, [("P1RE", self.member)], {"P1RE"}, False, baseline_time
        )
        corrupted = {
            **self.member,
            "played": 18000,
            "secs": 468733,
            "typed": 5061657,
            "errs": 203797
        }
        with patch.object(leaderboard, "log") as log:
            leaderboard.update_state(
                state,
                [("P1RE", corrupted)],
                {"P1RE"},
                True,
                datetime(2026, 12, 20, 2, tzinfo=timezone.utc)
            )
        record = state["racers"]["42"]
        self.assertEqual(record["totals"]["played"], 0)
        self.assertEqual(record["last"]["played"], 18000)
        self.assertEqual(state["history"], [])
        log.assert_called_once()

        reset = {
            **self.member,
            "played": 105,
            "secs": 1300,
            "typed": 6500,
            "errs": 80
        }
        leaderboard.update_state(
            state,
            [("P1RE", reset)],
            {"P1RE"},
            True,
            datetime(2026, 12, 20, 3, tzinfo=timezone.utc)
        )
        self.assertEqual(record["totals"]["played"], 0)

    def test_team_switch_keeps_one_racer_and_baselines_new_team(self):
        state = leaderboard.empty_state(self.current_season)
        baseline_time = datetime(2026, 12, 19, 10, tzinfo=timezone.utc)
        leaderboard.update_state(
            state, [("P1RE", self.member)], {"P1RE"}, False, baseline_time
        )
        first_update = {
            **self.member, "played": 104, "secs": 1300, "typed": 6500, "errs": 80
        }
        leaderboard.update_state(
            state,
            [("P1RE", first_update)],
            {"P1RE"},
            True,
            datetime(2026, 12, 19, 11, tzinfo=timezone.utc)
        )
        joined_team = {
            **first_update, "played": 106, "secs": 1450, "typed": 7250, "errs": 95
        }
        leaderboard.update_state(
            state,
            [("ZH", joined_team)],
            {"P1RE", "ZH"},
            True,
            datetime(2026, 12, 19, 12, tzinfo=timezone.utc)
        )
        players, teams = leaderboard.build_leaderboards(state)
        self.assertEqual(players[0]["Races"], 4)
        self.assertEqual({team["Team"]: team["Races"] for team in teams}, {"P1RE": 4})

        after_join = {
            **joined_team, "played": 109, "secs": 1525, "typed": 7625, "errs": 110
        }
        leaderboard.update_state(
            state,
            [("ZH", after_join)],
            {"P1RE", "ZH"},
            True,
            datetime(2026, 12, 19, 13, tzinfo=timezone.utc)
        )
        players, teams = leaderboard.build_leaderboards(state)
        self.assertEqual(players[0]["Races"], 7)
        self.assertEqual({team["Team"]: team["Races"] for team in teams}, {
            "P1RE": 4, "ZH": 3
        })

    def test_period_leaderboards_use_utc_calendar_and_rolling_windows(self):
        state = leaderboard.empty_state(self.current_season)
        baseline_time = datetime(2026, 12, 9, 23, 50, tzinfo=timezone.utc)
        leaderboard.update_state(
            state, [("P1RE", self.member)], {"P1RE"}, False, baseline_time
        )

        updates = [
            (10, datetime(2026, 12, 10, 0, 10, tzinfo=timezone.utc)),
            (13, datetime(2026, 12, 17, 0, 0, tzinfo=timezone.utc)),
            (18, datetime(2026, 12, 18, 0, 10, tzinfo=timezone.utc))
        ]
        for races, updated_at in updates:
            member = {**self.member, "played": 100 + races}
            leaderboard.update_state(
                state, [("P1RE", member)], {"P1RE"}, True, updated_at
            )

        now = datetime(2026, 12, 18, 0, 15, tzinfo=timezone.utc)
        self.assertEqual(len(state["history"]), 3)
        self.assertEqual(
            leaderboard.build_period_leaderboards(state, "hourly", now)[0][0]["Races"],
            5
        )
        self.assertEqual(
            leaderboard.build_period_leaderboards(state, "daily", now)[0][0]["Races"],
            5
        )
        self.assertEqual(
            leaderboard.build_period_leaderboards(state, "rolling24h", now)[0][0]["Races"],
            5
        )
        self.assertEqual(
            leaderboard.build_period_leaderboards(state, "weekly", now)[0][0]["Races"],
            8
        )
        self.assertEqual(
            leaderboard.build_period_leaderboards(state, "rolling7d", now)[0][0]["Races"],
            8
        )
        monthly_players, monthly_teams = leaderboard.build_period_leaderboards(
            state, "monthly", now
        )
        self.assertEqual(monthly_players[0]["Races"], 18)
        self.assertEqual(monthly_teams[0]["Races"], 18)
        self.assertEqual(monthly_teams[0]["Racers"], 1)

    def test_period_history_keeps_updating_after_season_cutoff(self):
        state = leaderboard.empty_state(self.current_season)
        mountain = ZoneInfo("America/Denver")
        before_end = datetime(2027, 1, 10, 9, 50, tzinfo=mountain)
        after_end = datetime(2027, 1, 10, 10, 10, tzinfo=mountain)
        leaderboard.update_state(
            state, [("P1RE", self.member)], {"P1RE"}, False, before_end
        )
        leaderboard.update_state(
            state,
            [("P1RE", {**self.member, "played": 105})],
            {"P1RE"},
            False,
            after_end,
            collect_history=True
        )
        next_season = leaderboard.load_season_schedule()["next"]["season"]
        rolled_state = leaderboard.seed_next_season(
            [("P1RE", {**self.member, "played": 105})],
            next_season,
            state["history"]
        )

        self.assertEqual(leaderboard.build_leaderboards(state)[0], [])
        self.assertEqual(leaderboard.build_leaderboards(rolled_state)[0], [])
        self.assertEqual(
            leaderboard.build_period_leaderboards(
                rolled_state, "rolling24h", after_end
            )[0][0]["Races"],
            5
        )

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

    def test_fetch_team_members_honors_retry_after(self):
        headers = Message()
        headers["Retry-After"] = "3"
        rate_limited = HTTPError(
            "https://www.nitrotype.com/api/v2/teams/P1RE",
            429,
            "Too Many Requests",
            headers,
            None
        )
        responses = iter([
            rate_limited,
            {"status": "OK", "results": {"members": [self.member]}}
        ])

        def json_getter(url, timeout):
            response = next(responses)
            if isinstance(response, Exception):
                raise response
            return response

        with patch.object(leaderboard.time, "sleep") as sleep:
            members = leaderboard.fetch_team_members(json_getter, "P1RE", retries=2)

        self.assertEqual(members, [self.member])
        sleep.assert_called_once_with(3.0)

    def test_fetch_team_members_logs_request_progress(self):
        output = StringIO()
        payload = {"status": "OK", "results": {"members": [self.member]}}

        with redirect_stdout(output):
            members = leaderboard.fetch_team_members(
                lambda url, timeout: payload, "P1RE", retries=1
            )

        self.assertEqual(members, [self.member])
        self.assertIn("[P1RE] request 1/1 started", output.getvalue())
        self.assertIn("[P1RE] request 1/1 succeeded", output.getvalue())

    def test_season_cutoff_and_rollover_times(self):
        mountain = ZoneInfo("America/Denver")
        before_start = datetime(2026, 12, 6, 12, 59, tzinfo=mountain)
        at_start = datetime(2026, 12, 6, 13, 0, tzinfo=mountain)
        at_end = datetime(2027, 1, 10, 10, 0, tzinfo=mountain)
        after_end = datetime(2027, 1, 10, 10, 1, tzinfo=mountain)
        rollover = datetime(2027, 1, 10, 13, 0, tzinfo=mountain)

        current_season = self.current_season
        next_season = leaderboard.load_season_schedule()["next"]["season"]
        self.assertFalse(leaderboard.is_tracking_time(before_start, current_season))
        self.assertTrue(leaderboard.is_tracking_time(at_start, current_season))
        self.assertFalse(leaderboard.is_tracking_time(at_end, current_season))
        self.assertFalse(leaderboard.is_tracking_time(after_end, current_season))
        self.assertFalse(leaderboard.is_tracking_time(after_end, next_season))
        self.assertTrue(leaderboard.is_tracking_time(rollover, next_season))

    def test_main_processes_all_members_without_external_filter(self):
        state = leaderboard.empty_state(self.current_season)
        schedule = leaderboard.load_season_schedule()
        additional_member = {**self.member, "userID": 43, "username": "additional-racer"}

        with (
            patch.object(leaderboard, "datetime") as mock_datetime,
            patch.object(leaderboard, "TEAM_TAGS", ["P1RE"]),
            patch.object(
                leaderboard, "fetch_team_members",
                return_value=[self.member, additional_member]
            ),
            patch.object(leaderboard, "get_json") as get_json,
            patch.object(leaderboard, "load_state", return_value=state),
            patch.object(leaderboard, "load_season_schedule", return_value=schedule),
            patch.object(leaderboard, "write_current_files"),
            patch.object(leaderboard, "save_state") as save_state,
        ):
            mock_datetime.now.return_value = datetime(2026, 12, 17, 12, tzinfo=ZoneInfo("America/Denver"))
            leaderboard.main()

        get_json.assert_not_called()
        saved_state = save_state.call_args.args[0]
        self.assertEqual(set(saved_state["racers"]), {"42", "43"})

    def test_main_keeps_period_updates_after_season_cutoff(self):
        state = leaderboard.empty_state(self.current_season)
        mountain = ZoneInfo("America/Denver")
        leaderboard.update_state(
            state, [("P1RE", self.member)], {"P1RE"}, False,
            datetime(2027, 1, 10, 9, 0, tzinfo=mountain)
        )
        schedule = leaderboard.load_season_schedule()

        with (
            patch.object(leaderboard, "TEAM_TAGS", ["P1RE"]),
            patch.object(leaderboard, "fetch_team_members", return_value=[
                {**self.member, "played": 105}
            ]),
            patch.object(leaderboard, "datetime") as mock_datetime,
            patch.object(leaderboard, "load_season_schedule", return_value=schedule),
            patch.object(leaderboard, "load_state", return_value=state),
            patch.object(leaderboard, "write_current_files"),
            patch.object(leaderboard, "save_state") as save_state,
        ):
            mock_datetime.now.return_value = datetime(
                2027, 1, 10, 10, 10, tzinfo=mountain
            )
            leaderboard.main()

        saved_state = save_state.call_args.args[0]
        self.assertEqual(saved_state["racers"]["42"]["totals"]["played"], 0)
        self.assertEqual(
            leaderboard.build_period_leaderboards(
                saved_state, "rolling24h", datetime(2027, 1, 10, 10, 10, tzinfo=mountain)
            )[0][0]["Races"],
            5
        )

    def test_main_publishes_successful_teams_when_a_team_fetch_fails(self):
        state = leaderboard.empty_state(self.current_season)
        schedule = leaderboard.load_season_schedule()
        leaderboard.update_state(state, [("KU", self.member)], {"KU"}, False)
        p1re_member = {**self.member, "userID": 43, "username": "another-racer"}

        with (
            patch.object(leaderboard, "TEAM_TAGS", ["P1RE", "KU"]),
            patch.object(
                leaderboard, "fetch_team_members",
                side_effect=[[p1re_member], None]
            ),
            patch.object(leaderboard, "datetime") as mock_datetime,
            patch.object(leaderboard, "load_state", return_value=state),
            patch.object(leaderboard, "load_season_schedule", return_value=schedule),
            patch.object(leaderboard, "write_current_files"),
            patch.object(leaderboard, "save_state") as save_state,
        ):
            mock_datetime.now.return_value = datetime(
                2026, 12, 17, 12, tzinfo=ZoneInfo("America/Denver")
            )
            leaderboard.main()

        saved_state = save_state.call_args.args[0]
        self.assertIn("43", saved_state["racers"])
        self.assertIn("42", saved_state["racers"])
        self.assertTrue(saved_state["racers"]["42"]["active"])

    def test_main_does_not_publish_when_no_team_fetch_succeeds(self):
        with (
            patch.object(leaderboard, "TEAM_TAGS", ["P1RE", "KU"]),
            patch.object(leaderboard, "fetch_team_members", return_value=None),
            patch.object(leaderboard, "load_state") as load_state,
            patch.object(leaderboard, "write_current_files") as write_current_files,
            patch.object(leaderboard, "save_state") as save_state,
        ):
            with self.assertRaisesRegex(RuntimeError, "Failed to fetch any"):
                leaderboard.main()

        load_state.assert_not_called()
        write_current_files.assert_not_called()
        save_state.assert_not_called()


if __name__ == "__main__":
    unittest.main()

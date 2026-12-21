import os
import json
import time
import csv
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

TEAM_TAGS = [
    "NH", "KU", "TBZ", "MAX", "SSH", "PR2W", "P1RE", "RWD", "NTPD1", "CZBZ",
    "NTR", "TFV", "EI", "NTN", "S0RC", "TCHR", "SZM", "BEEHVE", "NOHOPE", "RL",
    "THB0S", "AKP", "RVNT2", "YALE", "BN8", "XW", "S0CCER", "PVPSMP", "NSA", "M1",
    "W4C", "CCTV", "TALE", "CX", "N8TE", "OCE8N", "MTX", "GMOTPR", "LUXRY", "NHS",
    "ELV", "LDR", "HYP3Z", "VLCTY", "LOVGOD", "FLOWW", "NTECHU", "VL", "SUMMA", "EAZYES",
    "IM4GOD", "PR7", "DAWN", "1710", "R1S1NG", "IPX", "CBPT", "KEYCAT", "NU", "ITYPE2",
    "4X", "XI", "ESOUP", "NTCORE", "CR33PY", "SYNCH", "DOG", "NT4R0S", "NTA", "ADRAGO",
    "TALK", "PLOFE", "ZNTH", "IMT", "M3LT", "XNTZ", "FCAL", "NVTX", "GRAF", "JRXC",
    "FBSLCH", "FTINT", "SHERPA", "MED13L", "THISKS", "TESM", "MDTP", "KITTYI", "KZ", "NTM",
    "ESC", "NMV", "YSOEZ", "TTT0", "TOPGOD", "E10", "IBM", "GUEST", "WEALTH", "ZSH", 
    "ENTR"
]

SCHEDULE_FILE = "season_schedule.json"
STATE_FILE = "leaderboard_state.json"
COUNTERS = ("played", "secs", "typed", "errs")
PLAYER_COLUMNS = (
    "UserID", "Username", "ProfileLink", "DisplayName", "Title", "CarID",
    "CarHueAngle", "CarImage", "Speed", "Races", "Points", "Accuracy", "Team"
)
TEAM_COLUMNS = ("Team", "TotalPoints", "Racers", "Races")
PERIODS = {
    "hourly": "hourly",
    "rolling24h": "rolling_24h",
    "daily": "daily",
    "weekly": "weekly",
    "rolling7d": "rolling_7d",
    "monthly": "monthly",
}
HISTORY_RETENTION = timedelta(days=35)
ROLLING_HISTORY_RETENTION = timedelta(days=7)
COUNTER_TIME_TOLERANCE = timedelta(hours=1)


def counter_values(member):
    return {key: max(0, int(member.get(key) or 0)) for key in COUNTERS}


def calculate_wpm(typed, secs):
    return (typed / 5) / (secs / 60) if secs > 0 else 0


def calculate_accuracy(typed, errs):
    return max(0, typed - errs) / typed if typed > 0 else 0


def calculate_points(wpm, accuracy, races):
    return (100 + (wpm / 2)) * accuracy * races


def log(message):
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    print(f"[{timestamp}] {message}", flush=True)


def is_tracking_time(now, season):
    schedule = load_season_schedule()
    season_schedule = next(
        (entry for entry in (schedule["current"], schedule["next"])
         if entry["season"] == season),
        None
    )
    if season_schedule is None:
        raise ValueError(f"Season {season} is not in {SCHEDULE_FILE}")
    return season_schedule["start"] <= now < season_schedule["end"]


def load_season_schedule():
    with open(SCHEDULE_FILE, encoding="utf-8") as schedule_file:
        schedule = json.load(schedule_file)
    if not isinstance(schedule, dict) or not isinstance(schedule.get("timezone"), str):
        raise ValueError(f"{SCHEDULE_FILE} has an invalid structure")

    zone = ZoneInfo(schedule["timezone"])
    for label in ("current", "next"):
        entry = schedule.get(label)
        if not isinstance(entry, dict) or not isinstance(entry.get("season"), int):
            raise ValueError(f"{SCHEDULE_FILE} has an invalid {label} season")
        try:
            entry["start"] = datetime.fromisoformat(entry["start"]).replace(tzinfo=zone)
            entry["end"] = datetime.fromisoformat(entry["end"]).replace(tzinfo=zone)
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(
                f"{SCHEDULE_FILE} has invalid {label} season dates"
            ) from error
        if entry["start"] >= entry["end"]:
            raise ValueError(f"{SCHEDULE_FILE} {label} season must end after it starts")
    if schedule["next"]["season"] != schedule["current"]["season"] + 1:
        raise ValueError(f"{SCHEDULE_FILE} seasons must be consecutive")
    if schedule["next"]["start"] <= schedule["current"]["end"]:
        raise ValueError(f"{SCHEDULE_FILE} next season must start after current season ends")
    return schedule


def car_image_url(car_id, hue_angle):
    asset_hue = (int(hue_angle or 0) + 100) % 360
    if asset_hue == 0:
        asset_hue = 1
    base_url = "https://nitrotype.info/assets/images/cars/painted/"
    filename = f"{int(car_id or 0)}_small_1"
    if asset_hue != 1:
        filename += f"_{asset_hue}"
    return f"{base_url}{filename}.png"


def retry_delay(error, attempt):
    if isinstance(error, HTTPError) and error.headers:
        retry_after = error.headers.get("Retry-After")
        if retry_after:
            try:
                delay = float(retry_after)
            except ValueError:
                try:
                    retry_at = parsedate_to_datetime(retry_after)
                    if retry_at.tzinfo is None:
                        retry_at = retry_at.replace(tzinfo=timezone.utc)
                    delay = (retry_at - datetime.now(timezone.utc)).total_seconds()
                except (TypeError, ValueError, OverflowError):
                    delay = None
            if delay is not None:
                return min(60, max(0, delay))
    return min(60, 2 ** (attempt - 1))


def fetch_team_members(json_getter, team_tag, retries=5):
    url = f"https://www.nitrotype.com/api/v2/teams/{team_tag}"
    for attempt in range(1, retries + 1):
        request_started = time.monotonic()
        log(f"[{team_tag}] request {attempt}/{retries} started")
        try:
            payload = json_getter(url, timeout=15)
            if not isinstance(payload, dict):
                raise ValueError("API response was not a JSON object")
            if payload.get("status") != "OK":
                raise ValueError(f"API status was {payload.get('status')!r}")
            results = payload.get("results")
            if not isinstance(results, dict):
                raise ValueError("API response did not contain results")
            members = results.get("members")
            if not isinstance(members, list):
                raise ValueError("API response did not contain results.members")
            log(
                f"[{team_tag}] request {attempt}/{retries} succeeded in "
                f"{time.monotonic() - request_started:.1f}s "
                f"({len(members)} members)"
            )
            return members
        except (HTTPError, URLError, TimeoutError, UnicodeDecodeError, ValueError) as error:
            log(
                f"[{team_tag}] request {attempt}/{retries} failed after "
                f"{time.monotonic() - request_started:.1f}s: {error}"
            )
            if attempt < retries:
                delay = retry_delay(error, attempt)
                log(f"[{team_tag}] retrying in {delay:g}s")
                time.sleep(delay)
    log(f"[{team_tag}] giving up after {retries} failed requests")
    return None


def get_json(url, timeout):
    request = Request(url, headers={"User-Agent": "NitroTypeLB/1.0"})
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def empty_state(season):
    return {
        "season": season,
        "initialized": False,
        "racers": {},
        "history": []
    }


def load_state():
    if not os.path.exists(STATE_FILE):
        return empty_state(load_season_schedule()["current"]["season"])
    with open(STATE_FILE, encoding="utf-8") as state_file:
        state = json.load(state_file)
    if not isinstance(state.get("racers"), dict) or not isinstance(state.get("season"), int):
        raise ValueError(f"{STATE_FILE} has an invalid structure")
    state.setdefault("history", [])
    if not isinstance(state["history"], list):
        raise ValueError(f"{STATE_FILE} has an invalid history structure")
    return state


def save_state(state):
    temporary_path = f"{STATE_FILE}.tmp"
    with open(temporary_path, "w", encoding="utf-8") as state_file:
        json.dump(state, state_file, separators=(",", ":"))
    os.replace(temporary_path, STATE_FILE)


def new_racer_record(member, team_tag, counters, observed_at=None):
    record = {
        "profile": member,
        "last": counters,
        "active": True,
        "last_team": team_tag,
        "totals": {key: 0 for key in COUNTERS},
        "by_team": {}
    }
    if observed_at is not None:
        record["last_observed_at"] = int(observed_at.timestamp())
    return record


def update_state(
    state, observations, fetched_teams, collect_deltas, now=None,
    collect_history=None
):
    if collect_history is None:
        collect_history = collect_deltas
    observed_at = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    observed_timestamp = int(observed_at.timestamp())
    racers = state["racers"]
    seen_ids = set()
    history_changes = []

    last_history_timestamp = {}
    for timestamp, changes in state.get("history", []):
        for change in changes:
            last_history_timestamp[change[0]] = timestamp

    for team_tag, member in observations:
        user_id = str(member.get("userID") or "")
        if not user_id:
            print(f"[{team_tag}] skipping member without userID")
            continue
        seen_ids.add(user_id)
        counters = counter_values(member)
        record = racers.get(user_id)

        if record is None:
            racers[user_id] = new_racer_record(
                member, team_tag, counters, observed_at
            )
            continue

        if not record.get("active", False):
            record["profile"] = member
            record["last"] = counters
            record["active"] = True
            record["last_team"] = team_tag
            record["last_observed_at"] = observed_timestamp
            continue

        if team_tag != record.get("last_team"):
            log(
                f"[{team_tag}] baselining user {user_id} after team switch "
                f"from {record.get('last_team')}"
            )
            record["profile"] = member
            record["last"] = counters
            record["active"] = True
            record["last_team"] = team_tag
            record["last_observed_at"] = observed_timestamp
            continue

        deltas = {
            key: max(0, counters[key] - int(record["last"].get(key, 0)))
            for key in COUNTERS
        }
        previous_timestamp = record.get("last_observed_at")
        if previous_timestamp is None:
            previous_timestamp = last_history_timestamp.get(user_id)
        if previous_timestamp is None:
            previous_timestamp = observed_timestamp - int(
                timedelta(days=1).total_seconds()
            )
        elapsed = timedelta(seconds=max(0, observed_timestamp - previous_timestamp))
        if (
            now is not None
            and deltas["secs"] > (
                elapsed + COUNTER_TIME_TOLERANCE
            ).total_seconds()
        ):
            log(
                f"[{team_tag}] ignoring implausible counter increase for user "
                f"{user_id}: {deltas['secs']} seconds over "
                f"{elapsed.total_seconds():g}s"
            )
            record["profile"] = member
            record["last"] = counters
            record["active"] = True
            record["last_team"] = team_tag
            record["last_observed_at"] = observed_timestamp
            continue

        if collect_deltas:
            for key in COUNTERS:
                record["totals"][key] += deltas[key]
            team_totals = record["by_team"].setdefault(
                team_tag, {key: 0 for key in COUNTERS}
            )
            for key in COUNTERS:
                team_totals[key] += deltas[key]
        if collect_history and any(deltas.values()):
            history_changes.append([
                user_id,
                team_tag,
                *(deltas[key] for key in COUNTERS)
            ])

        record["profile"] = member
        record["last"] = counters
        record["active"] = True
        record["last_team"] = team_tag
        record["last_observed_at"] = observed_timestamp

    for user_id, record in racers.items():
        if (record.get("active") and record.get("last_team") in fetched_teams
                and user_id not in seen_ids):
            record["active"] = False

    state["initialized"] = True
    if collect_history:
        timestamp = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        retention_cutoff = int((timestamp - HISTORY_RETENTION).timestamp())
        rolling_cutoff = int(
            (timestamp - ROLLING_HISTORY_RETENTION).timestamp()
        )
        recent_history = []
        archived_by_day = {}
        for entry_timestamp, changes in state["history"]:
            if entry_timestamp < retention_cutoff:
                continue
            if entry_timestamp >= rolling_cutoff:
                recent_history.append([entry_timestamp, changes])
                continue
            day_start = int(datetime.fromtimestamp(
                entry_timestamp, timezone.utc
            ).replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
            daily_changes = archived_by_day.setdefault(day_start, {})
            for user_id, team_tag, *values in changes:
                totals = daily_changes.setdefault(
                    (user_id, team_tag), [0] * len(COUNTERS)
                )
                for index, value in enumerate(values):
                    totals[index] += value

        archived_history = [
            [
                day_start,
                [[user_id, team_tag, *totals]
                 for (user_id, team_tag), totals in daily_changes.items()]
            ]
            for day_start, daily_changes in archived_by_day.items()
        ]
        state["history"] = archived_history + recent_history
        if history_changes:
            state["history"].append([
                int(timestamp.timestamp()),
                history_changes
            ])


def build_leaderboards(state):
    player_totals = {}
    team_totals = {}
    team_racers = {}
    for user_id, record in state["racers"].items():
        player_totals[user_id] = record["totals"]
        for team_tag, team_stats in record.get("by_team", {}).items():
            totals_for_team = team_totals.setdefault(
                team_tag, {key: 0 for key in COUNTERS}
            )
            for key in COUNTERS:
                totals_for_team[key] += team_stats[key]
            if team_stats["played"] > 0:
                team_racers.setdefault(team_tag, set()).add(user_id)

    return _build_leaderboards(state, player_totals, team_totals, team_racers)


def _build_leaderboards(state, player_totals, team_totals, team_racers):
    players = []
    for user_id, totals in player_totals.items():
        races = totals["played"]
        if races <= 0 or user_id not in state["racers"]:
            continue
        record = state["racers"][user_id]
        profile = record["profile"]
        wpm = calculate_wpm(totals["typed"], totals["secs"])
        accuracy = calculate_accuracy(totals["typed"], totals["errs"])
        username = profile.get("username", "")
        players.append({
            "UserID": user_id,
            "Username": username,
            "ProfileLink": f"https://www.nitrotype.com/racer/{username}",
            "DisplayName": profile.get("displayName") or "Unknown",
            "Title": profile.get("title") or "No Title",
            "CarID": int(profile.get("carID") or 0),
            "CarHueAngle": int(profile.get("carHueAngle") or 0),
            "CarImage": car_image_url(profile.get("carID"), profile.get("carHueAngle")),
            "Speed": wpm,
            "Races": races,
            "Points": calculate_points(wpm, accuracy, races),
            "Accuracy": accuracy * 100,
            "Team": record.get("last_team", "")
        })

    players.sort(key=lambda player: player["Points"], reverse=True)
    team_rows = []
    for team_tag, totals in team_totals.items():
        wpm = calculate_wpm(totals["typed"], totals["secs"])
        accuracy = calculate_accuracy(totals["typed"], totals["errs"])
        team_rows.append({
            "Team": team_tag,
            "TotalPoints": calculate_points(wpm, accuracy, totals["played"]),
            "Racers": len(team_racers.get(team_tag, set())),
            "Races": totals["played"]
        })
    team_rows.sort(key=lambda team: team["TotalPoints"], reverse=True)
    return players, team_rows


def period_start(period, now):
    now = now.astimezone(timezone.utc)
    if period == "hourly":
        return now.replace(minute=0, second=0, microsecond=0)
    if period == "rolling24h":
        return now - timedelta(hours=24)
    if period == "daily":
        return now.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "weekly":
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        return midnight - timedelta(days=now.weekday())
    if period == "rolling7d":
        return now - timedelta(days=7)
    if period == "monthly":
        return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    raise ValueError(f"Unknown leaderboard period: {period}")


def build_period_leaderboards(state, period, now):
    start = int(period_start(period, now).timestamp())
    end = int(now.astimezone(timezone.utc).timestamp())
    player_totals = {}
    team_totals = {}
    team_racers = {}

    for timestamp, changes in state.get("history", []):
        if timestamp < start or timestamp > end:
            continue
        for user_id, team_tag, *values in changes:
            totals = player_totals.setdefault(
                user_id, {key: 0 for key in COUNTERS}
            )
            team_stats = team_totals.setdefault(
                team_tag, {key: 0 for key in COUNTERS}
            )
            for key, value in zip(COUNTERS, values):
                totals[key] += value
                team_stats[key] += value
            if values[0] > 0:
                team_racers.setdefault(team_tag, set()).add(user_id)

    return _build_leaderboards(state, player_totals, team_totals, team_racers)


def write_csv(path, columns, rows):
    temporary_path = f"{path}.tmp"
    with open(temporary_path, "w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    os.replace(temporary_path, path)


def write_current_files(state, now):
    os.makedirs("csv_archive", exist_ok=True)
    season = state["season"]
    log(f"Building season {season} leaderboard")
    players, teams = build_leaderboards(state)
    log(
        f"Writing season {season} leaderboard CSVs "
        f"({len(players)} players, {len(teams)} teams)"
    )
    player_path = f"csv_archive/nitrotype_season_leaderboard_season_{season}.csv"
    team_path = f"csv_archive/nitrotype_team_leaderboard_season_{season}.csv"
    write_csv(player_path, PLAYER_COLUMNS, players)
    write_csv(team_path, TEAM_COLUMNS, teams)
    leaderboards = {
        "season": {"playersCsv": player_path, "teamsCsv": team_path}
    }
    for period, filename_period in PERIODS.items():
        log(f"Building {period} leaderboard")
        period_players, period_teams = build_period_leaderboards(state, period, now)
        period_player_path = (
            f"csv_archive/nitrotype_season_leaderboard_{filename_period}_season_{season}.csv"
        )
        period_team_path = (
            f"csv_archive/nitrotype_team_leaderboard_{filename_period}_season_{season}.csv"
        )
        write_csv(period_player_path, PLAYER_COLUMNS, period_players)
        write_csv(period_team_path, TEAM_COLUMNS, period_teams)
        leaderboards[period] = {
            "playersCsv": period_player_path,
            "teamsCsv": period_team_path
        }
        log(
            f"Wrote {period} leaderboard CSVs "
            f"({len(period_players)} players, {len(period_teams)} teams)"
        )

    date_stamp = now.astimezone(timezone.utc).strftime("%Y%m%d")
    write_csv(
        f"csv_archive/nitrotype_season_leaderboard_{date_stamp}.csv",
        PLAYER_COLUMNS,
        players
    )
    write_csv(
        f"csv_archive/nitrotype_team_leaderboard_{date_stamp}.csv",
        TEAM_COLUMNS,
        teams
    )
    with open("current_season.json", "w", encoding="utf-8") as metadata_file:
        json.dump({
            "season": season,
            "playersCsv": player_path,
            "teamsCsv": team_path,
            "leaderboards": leaderboards,
            "updatedAt": now.astimezone(timezone.utc).isoformat()
        }, metadata_file)
    with open("timestamp.txt", "w", encoding="utf-8") as timestamp_file:
        timestamp_file.write(
            "Last Updated: " + now.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        )
    log("Wrote daily snapshots, current_season.json, and timestamp.txt")


def seed_next_season(observations, season, history=None, observed_at=None):
    state = empty_state(season)
    state["initialized"] = True
    state["history"] = history or []
    for team_tag, member in observations:
        user_id = str(member.get("userID") or "")
        if user_id:
            state["racers"][user_id] = new_racer_record(
                member, team_tag, counter_values(member), observed_at
            )
    return state


def main():
    run_started = time.monotonic()
    now = datetime.now(ZoneInfo("America/Denver"))
    schedule = load_season_schedule()
    observations = []
    fetched_teams = set()
    log(f"Starting leaderboard update: fetching {len(TEAM_TAGS)} teams")
    for index, tag in enumerate(TEAM_TAGS, start=1):
        log(f"Team {index}/{len(TEAM_TAGS)} ({tag}): starting fetch")
        members = fetch_team_members(get_json, tag)
        if members is None:
            log(f"Team {index}/{len(TEAM_TAGS)} ({tag}): unavailable; skipping")
            continue
        fetched_teams.add(tag)
        for member in members:
            observations.append((tag, member))
        log(
            f"Team {index}/{len(TEAM_TAGS)} ({tag}): collected {len(members)} "
            f"members; {time.monotonic() - run_started:.1f}s elapsed"
        )

    failed_teams = [tag for tag in TEAM_TAGS if tag not in fetched_teams]
    log(
        f"Finished team fetches: {len(fetched_teams)}/{len(TEAM_TAGS)} succeeded; "
        f"{len(observations)} member records collected in "
        f"{time.monotonic() - run_started:.1f}s"
    )
    if not fetched_teams:
        raise RuntimeError(
            f"Failed to fetch any of {len(TEAM_TAGS)} teams; "
            f"leaderboard state was not changed: {', '.join(failed_teams)}"
        )
    if failed_teams:
        log(
            f"Warning: failed to fetch {len(failed_teams)} of {len(TEAM_TAGS)} teams; "
            f"skipping: {', '.join(failed_teams)}"
        )
    if not observations:
        raise RuntimeError("No racer records were found; leaderboard state was not changed.")

    log("Loading saved leaderboard state")
    state = load_state()
    log(
        f"Loaded season {state['season']} state "
        f"({len(state['racers'])} racers, {len(state.get('history', []))} history entries)"
    )
    if (
        state["season"] == schedule["current"]["season"]
        and now >= schedule["next"]["start"]
    ):
        log("Archiving the completed season and preparing the next season")
        write_current_files(state, now)
        state = seed_next_season(
            observations, schedule["next"]["season"], state.get("history"), now
        )
    else:
        collect_deltas = state["initialized"] and is_tracking_time(now, state["season"])
        collect_history = state["initialized"]
        log(
            f"Updating season {state['season']} state "
            f"({len(state['racers'])} existing racers; "
            f"collect_deltas={collect_deltas}, collect_history={collect_history})"
        )
        state_update_started = time.monotonic()
        update_state(
            state, observations, fetched_teams, collect_deltas, now,
            collect_history
        )
        log(
            f"Finished state update in {time.monotonic() - state_update_started:.1f}s "
            f"({len(state['racers'])} racers, {len(state.get('history', []))} history entries)"
        )

    write_current_files(state, now)
    log("Saving leaderboard state")
    save_state(state)
    log("Saved leaderboard_state.json")
    log(
        f"Season {state['season']} updated: "
        f"{len(build_leaderboards(state)[0])} racers from {len(fetched_teams)} teams "
        f"in {time.monotonic() - run_started:.1f}s"
    )


if __name__ == "__main__":
    main()

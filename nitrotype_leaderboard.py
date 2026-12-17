import os
import json
import time
import csv
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

# Your full TEAM_TAGS list here…
TEAM_TAGS = [
    "PR2W", "NTPD1", "SSH", "BEEHVE", "RFTP", "S0RC", "TCHR", "NTO", "P1RE",
    "CAM0", "NCT", "PSR", "N8TE", "FASZ", "SER", "T0WER", "ZH", "LOVGOD", "DLX",
    "RVNT", "RIV4L", "FAM3", "RZ", "EXOTIC", "RI5E", "VFU", "SNTL", "SAIL", "HONT",
    "NTRS34", "NTT", "T3X5", "ST0RM", "DUAL", "AMPX", "TNGN", "ZSH", "VLN",
    "CATPLT", "4CU", "BRAVE", "NS7", "WTRMN", "AL0N3D", "NI1TRO", "LOFH", "DIV1",
    "NTW", "LLJ4R", "UNREST", "NGREEN", "TRUST", "GSGMWO", "LSH", "HZE", "BAYLOR",
    "OVCR", "LTC", "SG1MAS", "XWX", "FERARI", "DCPTCN", "RL1", "RL", "AL3", "HELIUM",
    "NTP444", "SSNAKS", "NHS", "DOGGIS", "2S", "ESTER", "ASPN", "50I", "MED13L",
    "FLAGZ", "W2V", "WPMWPM", "SZM", "4EP", "TGNM", "ZTAGZ", "PIGFLY", "KR0W",
    "TOTUF7", "F0J", "D4RKER", "TALK", "VXL", "LE4GUE", "TWO", "FUZHOU", "SK4P", "VTI",
    "GLZ", "B0MBA", "KAPOK", "ERC", "SPRME", "BMW", "NT20", "NT", "CYCV", "PTB", "XS9",
    "KBSM", "190IQ", "FRLB", "ZER0SE", "PR2WX", "CZBZ", "M1NE", "NTM", "MEYBO",
    "LXW", "ZH", "SPRINT", "EMZ", "BMW", "TVX", "YE1LOW", "B4HL", "LEDIHH", "1BESTW", "ALFJ",
    "GOATOG", "BEES", "A3", "BR34K", "792231", "IQ200", "FOX109", "REB3LS", "LDZ",
    "OER", "1STRED", "EXTRME", "SEDYKO", "BRICS", "P1RE", "LEGNDS", "170MPH",
    "FORKS", "VKS", "YADLRS", "JEDI1", "FG4", "WAMDOO", "201030",
    "HAC33R", "SPDLM", "UNSCF", "CHONT", "VG", "F1ERCE", "TYZ", "EMP1R3", "WP", "TMW",
    "XMVP", "HFE", "TVM", "IR", "AV", "XBTP", "42712", "TDTY",
    "FERAL", "MEYBO", "LZNT", "XIII", "KNTT", "FTHM", "L3JENS", "C0NQUE", "BAR0NS",
    "WERTQY", "TFV", "WP", "QC", "IR", "PIRC", "FTHM", "1STRED", "FFS", "RR", "VIELLE", "VS",
    "SWF", "CAT4", "NTY", "CS", "TMW", "ZL", "SBD2", "TXT", "EMPERR", "LWRK", "NCNT",
    "ECS", "L3JENS", "NTA", "NTA3", "NTA4", "BKYS", "DANCE2", "WPJR", "GLXM", "BPR",
    "USP", "T2V", "J2W", "ENMP", "NXC", "ULZ", "F1F2F3", "CR7LEG", "DANATK", "VRSN", 
    "PAWS", "AGNCY", "100DEV", "M4NTA", "CR0WN5", "DYN", "QX", "P20W", "WD5", "HYP3Z", 
    "SPRIT3", "EL1TE", "SEMI", "DKC", "DASDAE", "HFCASH", "EXCEDE", "OWLS99", "0CE8N", 
    "COMP5", "FZH", "BEGO0D", "MMM0", "DIRTH", "LE9ND", "NTGX", "SNOOPY", "SHIBA", "EG", 
    "CR1", "VTU", "MTC2", "NWH", "PAND96", "EOP", "FTINT", "DSNT", "WUPS", "DOG", "DOGEE", 
    "DTR", "GRZ", "LERS", "M0AN", "I9", "ZEEK", "USAAT", "LR7", "NTWA", "GODM", "GZRS", "DUCCK", 
    "4J", "PALICE", "IBM", "QWST", "DYZ", "DB35T", "TEZLA", "FIAMES", "IMT", "NVSEAL", "NTPTS", 
    "BE3ST1", "NZV", "DDFR", "3X0T15", "XLUVX", "PRETZE", "H0LY", "FS1", "SSME", "GENRAC", 
    "HDIK96", "WBMS12", "UFOUFO", "AURA80", "ON", "FVRSMR", "911000", "DRICE", "DAGRUP", 
    "THEIBD", "R1F", "FAM3", "CZBZ", "TOPGOD", "ENTE", "NBX", "DF4", "PRZ", "DBP", "NVSEAL", 
    "NTBT", "TNN", "DRSQ", "L3JENS",
    "12AMS", "1710", "3PEAT", "3Q", "4X", "A2T", "AC3R", "AC3R5",
    "ADRAGO", "AKP", "APOC", "ARMD", "B2T", "BETRAY", "BFNM", "BLZ",
    "BN8", "BN8OLD", "BXR", "C0", "CBPT", "CCTV", "CLACK", "CNTRL",
    "CR33PY", "CX", "D1RE", "DAWN", "DAWN2", "DG3", "DMP", "DR1FTX",
    "DRPT", "E10", "EAZYES", "EI", "ELV", "ESC", "ESOUP", "EVOQ",
    "FBSLCH", "FCAL", "FL4ME5", "FLOWW", "GMOTPR", "GRAF", "GUEST", "HELIOS",
    "HPD", "HV", "IGL", "IM4GOD", "IMTR", "IPX", "ITYPE2", "JRXC",
    "KEYCAT", "KITTYI", "KU", "KZ", "LDR", "LEROY", "LUXRY", "M0ON",
    "M1", "M3LT", "MAX", "MDTP", "MEL0DY", "ML", "MTX", "NDV",
    "NH", "NMV", "NOHOPE", "NSA", "NT4R0S", "NTC", "NTCORE", "NTECHU",
    "NTHP", "NTN", "NTPD2", "NTR", "NTRO", "NTV3", "NU", "NVTX",
    "OCE8N", "OVRMEN", "P1", "PCHS1", "PLOFE", "PR7", "PRAI5E", "PVPSMP",
    "QXI", "R1S1NG", "REMEDY", "RVNT2", "RWD", "S0CCER", "S4LT", "S4RRSS",
    "SANCTM", "SENZ", "SHERPA", "SMASHO", "SSHR", "SUMMA", "SVC", "SVRN",
    "SWD", "SYNCH", "TALE", "TBZ", "TCHK", "TESM", "THB0S", "THISKS",
    "TMRW", "TTT0", "TWCLUB", "TYPIS", "VL", "VLCTY", "VT", "W4C",
    "WAMZ", "WEALTH", "WIZ17", "WTTC", "WYV", "XI", "XNTZ", "XTM",
    "XW", "YALE", "YSOEZ", "YT", "ZK", "ZNTH"
]
TEAM_TAGS = sorted(list(set(TEAM_TAGS)), key=TEAM_TAGS.index)

SEASON_START = datetime(2026, 12, 6, 13, tzinfo=ZoneInfo("America/Denver"))
SEASON_END = datetime(2027, 1, 10, 10, tzinfo=ZoneInfo("America/Denver"))
SEASON_ARCHIVE_AT = datetime(2027, 1, 10, 13, tzinfo=ZoneInfo("America/Denver"))
INITIAL_SEASON = 67
STATE_FILE = "leaderboard_state.json"
COUNTERS = ("played", "secs", "typed", "errs")
PLAYER_COLUMNS = (
    "UserID", "Username", "ProfileLink", "DisplayName", "Title", "CarID",
    "CarHueAngle", "CarImage", "Speed", "Races", "Points", "Accuracy", "Team"
)
TEAM_COLUMNS = ("Team", "TotalPoints", "Racers", "Races")


def counter_values(member):
    return {key: max(0, int(member.get(key) or 0)) for key in COUNTERS}


def calculate_wpm(typed, secs):
    return (typed / 5) / (secs / 60) if secs > 0 else 0


def calculate_accuracy(typed, errs):
    return max(0, typed - errs) / typed if typed > 0 else 0


def calculate_points(wpm, accuracy, races):
    return (100 + (wpm / 2)) * accuracy * races


def is_tracking_time(now, season):
    if season == INITIAL_SEASON:
        return SEASON_START <= now <= SEASON_END
    return season > INITIAL_SEASON and now >= SEASON_ARCHIVE_AT


def car_image_url(car_id, hue_angle):
    asset_hue = (int(hue_angle or 0) + 100) % 360
    if asset_hue == 0:
        asset_hue = 1
    base_url = "https://nitrotype.info/assets/images/cars/painted/"
    filename = f"{int(car_id or 0)}_small_1"
    if asset_hue != 1:
        filename += f"_{asset_hue}"
    return f"{base_url}{filename}.png"


def fetch_team_members(json_getter, team_tag, retries=3):
    url = f"https://www.nitrotype.com/api/v2/teams/{team_tag}"
    for attempt in range(1, retries + 1):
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
            return members
        except (HTTPError, URLError, TimeoutError, UnicodeDecodeError, ValueError) as error:
            print(f"[{team_tag}] request {attempt}/{retries} failed: {error}")
            if attempt < retries:
                time.sleep(attempt)
    return None


def is_bot(json_getter, username):
    try:
        payload = json_getter(
            f"https://magmal-official.fly.dev/api/bots/search/{quote(username, safe='')}",
            timeout=5
        )
        if not isinstance(payload, dict):
            raise ValueError("bot-check response was not a JSON object")
        return bool(payload.get("is_bot"))
    except (HTTPError, URLError, TimeoutError, UnicodeDecodeError, ValueError) as error:
        print(f"[{username}] bot check failed: {error}; including by default.")
        return False


def get_json(url, timeout):
    request = Request(url, headers={"User-Agent": "NitroTypeLB/1.0"})
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def empty_state(season):
    return {
        "season": season,
        "initialized": False,
        "racers": {}
    }


def load_state():
    if not os.path.exists(STATE_FILE):
        return empty_state(INITIAL_SEASON)
    with open(STATE_FILE, encoding="utf-8") as state_file:
        state = json.load(state_file)
    if not isinstance(state.get("racers"), dict) or not isinstance(state.get("season"), int):
        raise ValueError(f"{STATE_FILE} has an invalid structure")
    return state


def save_state(state):
    temporary_path = f"{STATE_FILE}.tmp"
    with open(temporary_path, "w", encoding="utf-8") as state_file:
        json.dump(state, state_file, separators=(",", ":"))
    os.replace(temporary_path, STATE_FILE)


def new_racer_record(member, team_tag, counters):
    return {
        "profile": member,
        "last": counters,
        "active": True,
        "last_team": team_tag,
        "totals": {key: 0 for key in COUNTERS},
        "by_team": {}
    }


def update_state(state, observations, fetched_teams, collect_deltas):
    racers = state["racers"]
    seen_ids = set()

    for team_tag, member in observations:
        user_id = str(member.get("userID") or "")
        if not user_id:
            print(f"[{team_tag}] skipping member without userID")
            continue
        seen_ids.add(user_id)
        counters = counter_values(member)
        record = racers.get(user_id)

        if record is None:
            racers[user_id] = new_racer_record(member, team_tag, counters)
            continue

        if not record.get("active", False):
            record["profile"] = member
            record["last"] = counters
            record["active"] = True
            record["last_team"] = team_tag
            continue

        deltas = {
            key: max(0, counters[key] - int(record["last"].get(key, 0)))
            for key in COUNTERS
        }
        if collect_deltas:
            for key in COUNTERS:
                record["totals"][key] += deltas[key]
            team_totals = record["by_team"].setdefault(
                team_tag, {key: 0 for key in COUNTERS}
            )
            for key in COUNTERS:
                team_totals[key] += deltas[key]

        record["profile"] = member
        record["last"] = counters
        record["active"] = True
        record["last_team"] = team_tag

    for user_id, record in racers.items():
        if (record.get("active") and record.get("last_team") in fetched_teams
                and user_id not in seen_ids):
            record["active"] = False

    state["initialized"] = True


def build_leaderboards(state):
    players = []
    teams = {}
    for user_id, record in state["racers"].items():
        profile = record["profile"]
        totals = record["totals"]
        races = totals["played"]
        if races > 0:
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

        for team_tag, team_stats in record.get("by_team", {}).items():
            totals_for_team = teams.setdefault(
                team_tag, {key: 0 for key in COUNTERS} | {"Racers": 0}
            )
            for key in COUNTERS:
                totals_for_team[key] += team_stats[key]
            if team_stats["played"] > 0:
                totals_for_team["Racers"] += 1

    players.sort(key=lambda player: player["Points"], reverse=True)
    team_rows = []
    for team_tag, totals in teams.items():
        wpm = calculate_wpm(totals["typed"], totals["secs"])
        accuracy = calculate_accuracy(totals["typed"], totals["errs"])
        team_rows.append({
            "Team": team_tag,
            "TotalPoints": calculate_points(wpm, accuracy, totals["played"]),
            "Racers": totals["Racers"],
            "Races": totals["played"]
        })
    team_rows.sort(key=lambda team: team["TotalPoints"], reverse=True)
    return players, team_rows


def write_csv(path, columns, rows):
    temporary_path = f"{path}.tmp"
    with open(temporary_path, "w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    os.replace(temporary_path, path)


def write_current_files(state, now):
    os.makedirs("csv_archive", exist_ok=True)
    players, teams = build_leaderboards(state)
    season = state["season"]
    player_path = f"csv_archive/nitrotype_season_leaderboard_season_{season}.csv"
    team_path = f"csv_archive/nitrotype_team_leaderboard_season_{season}.csv"
    write_csv(player_path, PLAYER_COLUMNS, players)
    write_csv(team_path, TEAM_COLUMNS, teams)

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
            "teamsCsv": team_path
        }, metadata_file)
    with open("timestamp.txt", "w", encoding="utf-8") as timestamp_file:
        timestamp_file.write(
            "Last Updated: " + now.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        )


def seed_next_season(observations, season):
    state = empty_state(season)
    state["initialized"] = True
    for team_tag, member in observations:
        user_id = str(member.get("userID") or "")
        if user_id:
            state["racers"][user_id] = new_racer_record(
                member, team_tag, counter_values(member)
            )
    return state


def main():
    now = datetime.now(ZoneInfo("America/Denver"))
    observations = []
    fetched_teams = set()
    bot_cache = {}
    for tag in TEAM_TAGS:
        members = fetch_team_members(get_json, tag)
        if members is None:
            continue
        fetched_teams.add(tag)
        for member in members:
            username = member.get("username", "")
            if username not in bot_cache:
                bot_cache[username] = is_bot(get_json, username)
            if bot_cache[username]:
                print(f"[{tag}] skipping bot user: {username}")
                continue
            observations.append((tag, member))

    if not fetched_teams:
        raise RuntimeError("No team data was fetched; leaderboard state was not changed.")
    if not observations:
        raise RuntimeError("No racer records were found; leaderboard state was not changed.")

    state = load_state()
    if now >= SEASON_ARCHIVE_AT and state["season"] == INITIAL_SEASON:
        write_current_files(state, now)
        state = seed_next_season(observations, INITIAL_SEASON + 1)
    else:
        collect_deltas = state["initialized"] and is_tracking_time(now, state["season"])
        update_state(state, observations, fetched_teams, collect_deltas)

    write_current_files(state, now)
    save_state(state)
    print(
        f"Season {state['season']} updated: "
        f"{len(build_leaderboards(state)[0])} racers from {len(fetched_teams)} teams."
    )


if __name__ == "__main__":
    main()

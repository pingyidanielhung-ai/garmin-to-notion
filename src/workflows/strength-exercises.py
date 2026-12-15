import os
import time
from collections import OrderedDict
from dotenv import load_dotenv
from notion_client import Client
from src.helpers import get_garmin_client

load_dotenv()


def pretty(name):
    return (name or "Unknown").replace("_", " ").title()


def already_synced(notion, db_id, activity_id):
    res = notion.databases.query(
        database_id=db_id,
        filter={"property": "Activity ID", "rich_text": {"equals": str(activity_id)}},
    )
    return len(res.get("results", [])) > 0


def main():
    garmin, _ = get_garmin_client()
    notion = Client(auth=os.getenv("NOTION_TOKEN"))
    db_id = os.getenv("NOTION_STRENGTH_DB_ID")
    limit = int(os.getenv("STRENGTH_FETCH_LIMIT", "300"))

    activities = garmin.get_activities(0, limit)
    print("Found types:", set(a.get("activityType", {}).get("typeKey") for a in activities))

    for act in activities:
        if "strength" not in (act.get("activityType", {}).get("typeKey") or ""):
            continue
        act_id = act["activityId"]
        date = act["startTimeLocal"][:10]
        if already_synced(notion, db_id, act_id):
            continue
        try:
            sets = garmin.get_activity_exercise_sets(act_id).get("exerciseSets") or []
        except Exception as e:
            print(f"Skipped {act_id}: {e}")
            continue

        summary = OrderedDict()
        for s in sets:
            if s.get("setType") != "ACTIVE":
                continue
            ex = (s.get("exercises") or [{}])[0]
            name = pretty(ex.get("name") or ex.get("category"))
            reps = s.get("repetitionCount") or 0
            kg = (s.get("weight") or 0) / 1000
            d = summary.setdefault(name, {"sets": 0, "reps": 0, "max": 0, "vol": 0})
            d["sets"] += 1
            d["reps"] += reps
            d["max"] = max(d["max"], kg)
            d["vol"] += reps * kg

        if not summary:
            print(f"No exercise details for {act_id} on {date}")

        for name, d in summary.items():
            notion.pages.create(
                parent={"database_id": db_id},
                icon={"emoji": "🏋️"},
                properties={
                    "Name": {"title": [{"text": {"content": f"{name} – {date}"}}]},
                    "Exercise": {"select": {"name": name}},
                    "Date": {"date": {"start": date}},
                    "Sets": {"number": d["sets"]},
                    "Total Reps": {"number": d["reps"]},
                    "Max Weight (kg)": {"number": round(d["max"], 1)},
                    "Total Volume (kg)": {"number": round(d["vol"], 1)},
                    "Activity ID": {"rich_text": [{"text": {"content": str(act_id)}}]},
                },
            )
            print(f"Added {name} on {date}")
            time.sleep(0.4)


if __name__ == "__main__":
    main()

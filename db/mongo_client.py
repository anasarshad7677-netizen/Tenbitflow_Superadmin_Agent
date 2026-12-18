import os
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("config/.env")


def get_db():
    uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    db_name = os.getenv("MONGO_DB_NAME", "tenbitflow")
    client = MongoClient(uri, serverSelectionTimeoutMS=5000)
    return client[db_name]


def get_pkt_day_range(target_date_str: str | None = None):
    """Return (start_utc, end_utc) for a given YYYY-MM-DD in Asia/Karachi."""
    tz = ZoneInfo(os.getenv("TIMEZONE", "Asia/Karachi"))
    if target_date_str:
        parsed_date = datetime.strptime(target_date_str, "%Y-%m-%d").date()
    else:
        parsed_date = datetime.now(tz).date()

    start_local = datetime.combine(parsed_date, time.min, tzinfo=tz)
    end_local = start_local + timedelta(days=1)
    return start_local.astimezone(ZoneInfo("UTC")), end_local.astimezone(ZoneInfo("UTC"))
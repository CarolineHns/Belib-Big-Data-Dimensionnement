from datetime import datetime, timedelta, timezone
import os
from zoneinfo import ZoneInfo
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.server_api import ServerApi
import requests


def get_creneau(dt_paris: datetime) -> str:
  heure = dt_paris.hour
  if 6 <= heure < 12:
    return "matin"
  elif 12 <= heure < 14:
    return "midi"
  elif 14 <= heure < 18:
    return "après-midi"
  elif 18 <= heure < 22:
    return "soir"
  return "nuit"


def get_creneau_affine(dt_paris: datetime) -> str:
  return f"{dt_paris.hour:02d}h-{(dt_paris.hour + 1) % 24:02d}h"


def parse_t1h_paris(t_1h_str: str | None) -> tuple[str | None, bool | None]:
  if not t_1h_str:
    return None, None
  try:
    dt = datetime.fromisoformat(t_1h_str)
    if dt.tzinfo is None:
      dt = dt.replace(tzinfo=ZoneInfo("Europe/Paris"))
    else:
      dt = dt.astimezone(ZoneInfo("Europe/Paris"))
    return get_creneau_affine(dt), dt.weekday() >= 5
  except ValueError:
    return None, None


def fetch_window(url: str, start_dt: datetime, end_dt: datetime, limit: int = 100) -> list[dict]:
  where_clause = (
      f"t_1h >= '{start_dt.strftime('%Y-%m-%dT%H:%M:%S')}' "
      f"AND t_1h < '{end_dt.strftime('%Y-%m-%dT%H:%M:%S')}'"
  )
  rows = []
  offset = 0
  max_offset = 10000

  while offset < max_offset:
    params = {
        "where": where_clause,
        "limit": limit,
        "offset": offset,
        "lang": "fr",
    }
    resp = requests.get(url, params=params, timeout=30)
    resp.raise_for_status()
    payload = resp.json()

    batch = payload.get("results", [])
    if not batch:
      break

    rows.extend(batch)
    total_count = payload.get("total_count", len(rows))
    offset += limit
    if offset >= total_count:
      break

  return rows


def main():
  load_dotenv()
  uri = os.getenv("MONGO_URI") or os.getenv("URI_CLOUD_MONGODB")
  assert uri, "URI MongoDB introuvable (définir MONGO_URI ou URI_CLOUD_MONGODB)."

  start_global = datetime(2026, 11, 26, 0, 0, 0)
  end_global = datetime(2026, 12, 7, 7, 0, 0)
  step = timedelta(days=1)

  url = (
      "https://opendata.paris.fr/api/explore/v2.1/catalog/datasets/"
      "comptages-routiers-permanents/records"
  )

  all_rows = []
  cur = start_global
  while cur < end_global:
    nxt = min(cur + step, end_global)
    win_rows = fetch_window(url, cur, nxt, limit=100)
    print(f"Fenêtre [{cur.isoformat()} -> {nxt.isoformat()}] : {len(win_rows)} lignes")
    all_rows.extend(win_rows)
    cur = nxt

  ingested_at = datetime.now(timezone.utc)
  docs = []
  for r in all_rows:
    t_1h = r.get("t_1h")
    creneau_affine, est_weekend = parse_t1h_paris(t_1h)
    docs.append({
        "iu_ac": r.get("iu_ac"),
        "libelle": r.get("libelle"),
        "t_1h": t_1h,
        "creneau_affine": creneau_affine,
        "est_weekend": est_weekend,
        "q": r.get("q"),
        "k": r.get("k"),
        "etat_trafic": r.get("etat_trafic"),
        "geo_point_2d": r.get("geo_point_2d"),
        "ingested_at": ingested_at,
    })

  client = MongoClient(uri, server_api=ServerApi("1"))
  client.admin.command("ping")

  db = client["belib_db"]
  if "trafic_routier" not in db.list_collection_names():
    db.create_collection("trafic_routier")

  col_trafic = db["trafic_routier"]

  if docs:
    batch_size = 5000
    inserted_total = 0
    for i in range(0, len(docs), batch_size):
      res = col_trafic.insert_many(docs[i : i + batch_size])
      inserted_total += len(res.inserted_ids)

    col_trafic.create_index("t_1h")
    col_trafic.create_index([("creneau_affine", 1), ("est_weekend", 1)])
    print(f"OK : {inserted_total} documents insérés dans belib_db.trafic_routier.")
  else:
    print("Aucun document à insérer.")

  client.close()


if __name__ == "__main__":
  main()
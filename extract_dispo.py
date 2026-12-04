from datetime import datetime, timezone
import os
from zoneinfo import ZoneInfo
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.server_api import ServerApi
import requests


def get_creneau_horaire(dt_utc: datetime) -> str:
  heure_paris = dt_utc.astimezone(ZoneInfo("Europe/Paris")).hour
  if 6 <= heure_paris < 12:
    return "matin"
  elif 12 <= heure_paris < 14:
    return "midi"
  elif 14 <= heure_paris < 18:
    return "après-midi"
  elif 18 <= heure_paris < 22:
    return "soir"
  else:
    return "nuit"


# 1. Connexion à MongoDB Atlas via .env
load_dotenv()
uri = os.getenv("URI_CLOUD_MONGODB")
assert uri, "Variable URI_CLOUD_MONGODB introuvable dans .env !"

client = MongoClient(uri, server_api=ServerApi("1"))
client.admin.command("ping")
print("Connexion MongoDB réussie")

db = client["belib_db"]
col_snapshots = db["snapshots"]

# 2. Récupération paginée des données temps réel Belib'
url = (
    "https://opendata.paris.fr/api/explore/v2.1/catalog/datasets/"
    "belib-points-de-recharge-pour-vehicules-electriques-disponibilite-temps-reel/records"
)

snapshot_ts = datetime.now(timezone.utc)
creneau = get_creneau_horaire(snapshot_ts)

all_records = []
limit = 100
offset = 0

while True:
  params = {"limit": limit, "offset": offset}
  resp = requests.get(url, params=params, timeout=30)
  resp.raise_for_status()
  payload = resp.json()

  batch = payload.get("results", [])
  if not batch:
    break

  all_records.extend(batch)
  total_count = payload.get("total_count", len(all_records))
  offset += limit
  if offset >= total_count:
    break

# 3. Enrichissement avec snapshot_ts et creneau, puis insertion
documents = [{**row, "snapshot_ts": snapshot_ts, "creneau": creneau} for row in all_records]

if documents:
  res = col_snapshots.insert_many(documents)
  print(
      f"[{snapshot_ts.isoformat()} | {creneau}] {len(res.inserted_ids)}"
      f" documents insérés dans {db.name}.{col_snapshots.name}"
  )
else:
  print("Aucun document récupéré.")

client.close()
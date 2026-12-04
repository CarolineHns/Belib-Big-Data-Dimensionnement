from datetime import datetime, timezone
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
  # Créneau horaire affiné (ex. "14h-15h") ou par demi-heure si besoin
  return f"{dt_paris.hour:02d}h-{dt_paris.hour + 1:02d}h"


def main():
  load_dotenv()
  uri = os.getenv("MONGO_URI") or os.getenv("URI_CLOUD_MONGODB")
  assert (
      uri
  ), "URI MongoDB introuvable (définir MONGO_URI ou URI_CLOUD_MONGODB)."

  client = MongoClient(uri, server_api=ServerApi("1"))
  client.admin.command("ping")

  db = client["belib_db"]
  col_snapshots = db["snapshots"]

  now_utc = datetime.now(timezone.utc)
  now_paris = now_utc.astimezone(ZoneInfo("Europe/Paris"))
  creneau = get_creneau(now_paris)
  creneau_affine = get_creneau_affine(now_paris)
  est_weekend = now_paris.weekday() >= 5  # Samedi (5) et Dimanche (6)

  base_url = (
      "https://opendata.paris.fr/api/explore/v2.1/catalog/datasets/"
      "belib-points-de-recharge-pour-vehicules-electriques-disponibilite-temps-reel/records"
  )

  all_records = []
  limit = 100
  offset = 0

  while True:
    resp = requests.get(
        base_url, params={"limit": limit, "offset": offset}, timeout=30
    )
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

  # Stockage allégé : uniquement identifiant, statut, horodatage et attributs temporels
  docs = []
  for rec in all_records:
    id_pdc = rec.get("id_pdc_local") or rec.get("id_pdc")
    statut = rec.get("statut_pdc")
    if id_pdc is not None:
      docs.append({
          "id_pdc": id_pdc,
          "statut": statut,
          "timestamp": now_utc,
          "creneau": creneau,
          "creneau_affine": creneau_affine,
          "est_weekend": est_weekend,
      })

  if docs:
    res = col_snapshots.insert_many(docs)
    print(
        f"[{now_paris.isoformat()}] {len(res.inserted_ids)} documents allégés insérés dans la collection 'snapshots' de MongoDB Atlas."
        f" insérés (creneau={creneau}, créneau_affine={creneau_affine}, est_weekend={est_weekend})"
    )
  else:
    print("Aucun snapshot à insérer.")

  client.close()


if __name__ == "__main__":
  main()
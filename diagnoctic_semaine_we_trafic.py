import os
from dotenv import load_dotenv
import pandas as pd
from pymongo import MongoClient
from pymongo.server_api import ServerApi
from belib_pipeline import charger_donnees_jointes


def charger_trafic_mongo() -> pd.DataFrame:
  load_dotenv()
  uri = os.getenv("MONGO_URI") or os.getenv("URI_CLOUD_MONGODB")
  assert uri, "URI MongoDB introuvable (MONGO_URI ou URI_CLOUD_MONGODB)."

  client = MongoClient(uri, server_api=ServerApi("1"))
  col_trafic = client["belib_db"]["trafic_routier"]
  rows = list(
      col_trafic.find(
          {},
          {
              "_id": 0,
              "iu_ac": 1,
              "t_1h": 1,
              "creneau_affine": 1,
              "est_weekend": 1,
              "q": 1,
              "k": 1,
              "etat_trafic": 1,
          },
      )
  )
  client.close()

  df_t = pd.DataFrame(rows)
  if df_t.empty:
    return df_t

  if "est_weekend" not in df_t.columns or df_t["est_weekend"].isna().all():
    ts = pd.to_datetime(df_t["t_1h"], errors="coerce")
    df_t["est_weekend"] = ts.dt.weekday >= 5
  else:
    df_t["est_weekend"] = df_t["est_weekend"].astype(bool)

  df_t["type_jour"] = df_t["est_weekend"].map({True: "Week-end", False: "Semaine"})
  df_t["q"] = pd.to_numeric(df_t["q"], errors="coerce")
  df_t["k"] = pd.to_numeric(df_t["k"], errors="coerce")
  etat_str = df_t["etat_trafic"].fillna("").astype(str).str.lower()
  df_t["est_congestion"] = etat_str.str.contains("satur|bloqu", regex=True).astype(float)
  return df_t


def main():
  # 1. Données Belib' jointes + sécurisation Semaine / Week-end
  df_belib = charger_donnees_jointes()

  col_statut_stat = next(
      (c for c in ["statut_pdc_stat", "statut_pdc", "etat_pdc"] if c in df_belib.columns),
      None,
  )
  if col_statut_stat is not None:
    df_belib = df_belib[
        df_belib[col_statut_stat].fillna("").astype(str).str.strip().str.lower() == "en service"
    ].copy()

  if "type_jour" not in df_belib.columns:
    ts_col = "snapshot_ts" if "snapshot_ts" in df_belib.columns else "timestamp"
    ts_paris = pd.to_datetime(df_belib[ts_col], utc=True, errors="coerce").dt.tz_convert("Europe/Paris")
    if "est_weekend" not in df_belib.columns:
      df_belib["est_weekend"] = ts_paris.dt.weekday >= 5
    df_belib["type_jour"] = df_belib["est_weekend"].map({True: "Week-end", False: "Semaine"})

  if "creneau_affine" not in df_belib.columns:
    ts_col = "snapshot_ts" if "snapshot_ts" in df_belib.columns else "timestamp"
    ts_paris = pd.to_datetime(df_belib[ts_col], utc=True, errors="coerce").dt.tz_convert("Europe/Paris")
    df_belib["creneau_affine"] = ts_paris.dt.hour.map(lambda h: f"{h:02d}h-{(h+1)%24:02d}h")

  col_snap = "statut_pdc_snap" if "statut_pdc_snap" in df_belib.columns else "statut"
  statut_snap = df_belib[col_snap].fillna("Inconnu").astype(str).str.strip()
  df_belib["est_occupe"] = statut_snap.str.contains("Occup", case=False, na=False).astype(int)
  df_belib["est_panne"] = statut_snap.isin(["En maintenance", "Hors service", "Inconnu"]).astype(int)

  agg_belib = (
      df_belib.dropna(subset=["type_jour", "creneau_affine"])
      .groupby(["type_jour", "creneau_affine"], as_index=False)
      .agg(
          nb_releves_belib=("id_pdc", "count"),
          taux_occ_moy_pct=("est_occupe", lambda s: round(s.mean() * 100, 2)),
          taux_panne_pct=("est_panne", lambda s: round(s.mean() * 100, 2)),
      )
  )

  # 2. Agrégation trafic routier par (type_jour, creneau_affine)
  df_trafic = charger_trafic_mongo()
  if not df_trafic.empty:
    agg_trafic = (
        df_trafic.dropna(subset=["type_jour", "creneau_affine"])
        .groupby(["type_jour", "creneau_affine"], as_index=False)
        .agg(
            nb_obs_trafic=("t_1h", "count"),
            debit_moy_q=("q", "mean"),
            occ_route_moy_k=("k", "mean"),
            part_congestion_pct=("est_congestion", lambda s: round(s.mean() * 100, 2)),
        )
    )
    diag = pd.merge(
        agg_belib,
        agg_trafic,
        on=["type_jour", "creneau_affine"],
        how="left",
    )
  else:
    diag = agg_belib

  diag = diag.sort_values(["type_jour", "creneau_affine"])
  print(diag.to_string(index=False))
  diag.to_csv("diagnostic_semaine_we_trafic.csv", index=False)
  print("\nExporté : diagnostic_semaine_we_trafic.csv")


if __name__ == "__main__":
  main()
import os
from pathlib import Path
from dotenv import load_dotenv
import numpy as np
import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

load_dotenv(override=True)

# 0. Connexion à la base MySQL (création si nécessaire)
def get_env(*keys: str, default: str = "") -> str:
  for k in keys:
    val = os.getenv(k) or os.getenv(k.upper()) or os.getenv(k.lower())
    if val is not None and str(val).strip() != "":
      return str(val).strip().rstrip(",")
  return default


HOST = get_env("host")
PORT_RAW = get_env("port")
USER = get_env("user")
PASSWORD = get_env("password")
DB = get_env("database", default="belib_big_data")

if not all([HOST, PORT_RAW, USER, DB]):
  raise ValueError(
      "Paramètres MySQL manquants dans .env (vérifiez host, port, user, password, database)."
  )

try:
  PORT = int(PORT_RAW)
except ValueError as exc:
  raise ValueError(f"Valeur de port invalide dans .env : '{PORT_RAW}'") from exc

BASE_DIR = Path(__file__).resolve().parent

url_srv = URL.create(
    "mysql+pymysql",
    username=USER,
    password=PASSWORD,
    host=HOST,
    port=PORT,
    query={"charset": "utf8mb4"},
)
engine_srv = create_engine(url_srv)
with engine_srv.begin() as conn:
  conn.execute(text(f"DROP DATABASE IF EXISTS `{DB}`"))
  conn.execute(
      text(f"CREATE DATABASE `{DB}` CHARACTER SET utf8mb4")
  )

url_db = URL.create(
    "mysql+pymysql",
    username=USER,
    password=PASSWORD,
    host=HOST,
    port=PORT,
    database=DB,
    query={"charset": "utf8mb4"},
)
engine = create_engine(url_db)


def load_csv(name: str) -> pd.DataFrame | None:
  path = BASE_DIR / name
  if not path.exists():
    return None
  df = pd.read_csv(path)
  if "cle_station" not in df.columns:
    if "id_station_local" in df.columns:
      df["cle_station"] = "ST_" + df["id_station_local"].astype(str).str.strip()
    elif "nom_station" in df.columns:
      df["cle_station"] = df["nom_station"].astype(str).str.strip()
  if "cle_station" in df.columns:
    df["cle_station"] = df["cle_station"].astype(str).str.strip()
  print(f"[OK] {name} ({len(df)} lignes)")
  return df


def save_table(df: pd.DataFrame | None, table: str, cols: list[str], conn=None):
  if df is None or df.empty:
    return
  keep = [c for c in cols if c in df.columns]
  if not keep:
    return
  target = conn if conn is not None else engine
  df[keep].replace({np.nan: None}).to_sql(
      table, con=target, if_exists="replace", index=False
  )
  print(f"  -> {table} ({len(df)} lignes)")


# 1. Chargement des CSV à la racine du projet
df_diag = load_csv("belib_diagnostic_stations.csv")
if df_diag is None:
  df_diag = load_csv("belib_diagnostic_station.csv")

df_geo = load_csv("croisement_geo_belib_trafic_500m.csv")
df_poi = load_csv("belib_correlation_commerces_400m.csv")
df_clu = load_csv("belib_diagnostic_clusters.csv")
df_hor = load_csv("belib_trafic_horaire_semaine_we.csv")
df_pred = load_csv("belib_regression_predictions_test.csv")

# 2. Consolidation et import dans MySQL
with engine.begin() as conn:
  st = df_diag.copy() if df_diag is not None else None
  for extra in [df_geo, df_poi, df_clu]:
    if extra is not None and "cle_station" in extra.columns:
      if (
          "nb_commerces_osm_400m" in extra.columns
          and "nb_commerces_400m" not in extra.columns
      ):
        extra = extra.rename(
            columns={"nb_commerces_osm_400m": "nb_commerces_400m"}
        )
      if st is None:
        st = extra.drop_duplicates("cle_station").copy()
      else:
        add_cols = ["cle_station"] + [
            c for c in extra.columns if c not in st.columns
        ]
        st = st.merge(
            extra[add_cols].drop_duplicates("cle_station"),
            on="cle_station",
            how="left",
        )

  if st is not None:
    st = st.drop_duplicates("cle_station").copy()
    save_table(
        st,
        "dim_station",
        [
            "cle_station",
            "nom_station",
            "arrondissement",
            "adresse",
            "lat",
            "lon",
            "nb_pdc",
            "puissance_totale_kw",
            "creneau_pic",
            "nb_voisins_400m",
            "nb_commerces_400m",
            "nb_obs_trafic_rayon",
            "recommandation",
            "cluster_ml",
        ],
        conn=conn,
    )
    save_table(
        st,
        "fait_diagnostic_station",
        [
            "cle_station",
            "taux_occ_moy_pct",
            "taux_occ_pic_pct",
            "taux_panne_pct",
            "ecart_pdc_moyenne",
            "nb_releves",
            "debit_moy_q_rayon",
            "part_congestion_pct_rayon",
        ],
        conn=conn,
    )

  if df_hor is not None and {"type_jour", "creneau_affine"}.issubset(
      df_hor.columns
  ):
    dim_t = (
        df_hor[["type_jour", "creneau_affine"]]
        .dropna()
        .drop_duplicates()
        .copy()
    )
    dim_t["est_weekend"] = (
        dim_t["type_jour"]
        .astype(str)
        .str.lower()
        .str.contains("week|we")
        .astype(int)
    )
    save_table(
        dim_t,
        "dim_temps_creneau",
        ["type_jour", "est_weekend", "creneau_affine"],
        conn=conn,
    )
    save_table(
        df_hor,
        "fait_suivi_horaire_trafic",
        [
            "type_jour",
            "creneau_affine",
            "nb_releves_belib",
            "taux_occ_moy_pct",
            "taux_panne_pct",
            "nb_obs_trafic",
            "debit_moy_q",
            "occ_route_moy_k",
            "part_congestion_pct",
        ],
        conn=conn,
    )

  save_table(
      df_pred,
      "fait_predictions_ml",
      [
          "cle_station",
          "type_jour",
          "creneau_affine",
          "y_reel",
          "y_pred_rf",
          "erreur_abs",
      ],
      conn=conn,
  )

print("Terminé.")
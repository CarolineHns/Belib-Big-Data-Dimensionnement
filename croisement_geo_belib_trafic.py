import os
from dotenv import load_dotenv
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from pymongo import MongoClient
from pymongo.server_api import ServerApi
import seaborn as sns
from belib_pipeline import charger_donnees_jointes

sns.set_theme(style="whitegrid")
plt.rcParams["figure.dpi"] = 150

ORDRE_HEURES = [f"{h:02d}h-{(h + 1) % 24:02d}h" for h in range(24)]


def normaliser_creneau_affine(val) -> str | None:
  if pd.isna(val):
    return None
  s = str(val).strip()
  if s in ORDRE_HEURES:
    return s
  s_clean = s.lower().replace("h", "").strip()
  if s_clean.isdigit():
    h = int(s_clean) % 24
    return f"{h:02d}h-{(h + 1) % 24:02d}h"
  return None


def preparer_belib_en_service() -> pd.DataFrame:
  df = charger_donnees_jointes()

  col_statut_stat = next(
      (c for c in ["statut_pdc_stat", "statut_pdc", "etat_pdc"] if c in df.columns),
      None,
  )
  if col_statut_stat is not None:
    df = df[
        df[col_statut_stat].fillna("").astype(str).str.strip().str.lower() == "en service"
    ].copy()

  ts_col = "snapshot_ts" if "snapshot_ts" in df.columns else "timestamp"
  ts_paris = pd.to_datetime(df[ts_col], utc=True, errors="coerce").dt.tz_convert("Europe/Paris")

  if "est_weekend" not in df.columns:
    df["est_weekend"] = ts_paris.dt.day_of_week >= 5
  else:
    df["est_weekend"] = df["est_weekend"].fillna(ts_paris.dt.day_of_week >= 5).astype(bool)

  if "type_jour" not in df.columns:
    df["type_jour"] = df["est_weekend"].map({True: "Week-end", False: "Semaine"})

  if "creneau_affine" not in df.columns:
    df["creneau_affine"] = ts_paris.dt.hour.map(lambda h: f"{h:02d}h-{(h + 1) % 24:02d}h")
  else:
    df["creneau_affine"] = df["creneau_affine"].map(normaliser_creneau_affine)

  col_snap = "statut_pdc_snap" if "statut_pdc_snap" in df.columns else "statut"
  statut_snap = df[col_snap].fillna("Inconnu").astype(str).str.strip()
  df["est_occupe"] = statut_snap.str.contains("Occup", case=False, na=False).astype(int)
  df["est_panne"] = statut_snap.isin(["En maintenance", "Hors service", "Inconnu"]).astype(int)
  return df


def charger_trafic_brut() -> pd.DataFrame:
  load_dotenv()
  uri = os.getenv("MONGO_URI") or os.getenv("URI_CLOUD_MONGODB")
  assert uri, "URI MongoDB introuvable (MONGO_URI ou URI_CLOUD_MONGODB)."

  client = MongoClient(uri, server_api=ServerApi("1"))
  rows = list(
      client["belib_db"]["trafic_routier"].find(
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
              "geo_point_2d": 1,
          },
      )
  )
  client.close()

  df_t = pd.DataFrame(rows)
  if df_t.empty:
    return df_t

  if "est_weekend" not in df_t.columns or df_t["est_weekend"].isna().all():
    ts = pd.to_datetime(df_t["t_1h"], errors="coerce")
    df_t["est_weekend"] = ts.dt.day_of_week >= 5
  else:
    df_t["est_weekend"] = df_t["est_weekend"].astype(bool)

  df_t["type_jour"] = df_t["est_weekend"].map({True: "Week-end", False: "Semaine"})
  df_t["creneau_affine"] = df_t["creneau_affine"].map(normaliser_creneau_affine)
  df_t["q"] = pd.to_numeric(df_t["q"], errors="coerce")
  df_t["k"] = pd.to_numeric(df_t["k"], errors="coerce")
  etat_str = df_t["etat_trafic"].fillna("").astype(str).str.lower()
  df_t["est_congestion"] = etat_str.str.contains("satur|bloqu", regex=True).astype(float)
  return df_t


def haversine_m(lat1, lon1, lat2, lon2):
  r = 6371000.0
  phi1, phi2 = np.radians(lat1), np.radians(lat2)
  dphi = np.radians(lat2 - lat1)
  dlambda = np.radians(lon2 - lon1)
  a = np.sin(dphi / 2.0) ** 2 + np.cos(phi1) * np.cos(phi2) * np.sin(dlambda / 2.0) ** 2
  return 2 * r * np.arcsin(np.minimum(1.0, np.sqrt(a)))


def exporter_croisement_geo(df_belib: pd.DataFrame, df_trafic: pd.DataFrame, rayon_m: float = 500.0):
  if df_trafic.empty or "geo_point_2d" not in df_trafic.columns:
    return
  if "lat" not in df_belib.columns or "lon" not in df_belib.columns:
    return

  lats, lons = [], []
  for gp in df_trafic["geo_point_2d"]:
    if isinstance(gp, dict):
      lats.append(gp.get("lat"))
      lons.append(gp.get("lon"))
    elif isinstance(gp, (list, tuple)) and len(gp) == 2:
      lats.append(gp[0])
      lons.append(gp[1])
    else:
      lats.append(np.nan)
      lons.append(np.nan)

  df_t_geo = df_trafic.assign(
      lat_trafic=pd.to_numeric(lats, errors="coerce"),
      lon_trafic=pd.to_numeric(lons, errors="coerce"),
  ).dropna(subset=["lat_trafic", "lon_trafic"])

  if df_t_geo.empty:
    return

  df_b_geo = df_belib.copy()
  df_b_geo["lat"] = pd.to_numeric(df_b_geo["lat"], errors="coerce")
  df_b_geo["lon"] = pd.to_numeric(df_b_geo["lon"], errors="coerce")
  df_b_geo = df_b_geo.dropna(subset=["lat", "lon"])

  id_st = df_b_geo.get("id_station_local", pd.Series("", index=df_b_geo.index)).fillna("").astype(str).str.strip()
  nom_st = df_b_geo.get("nom_station", pd.Series("", index=df_b_geo.index)).fillna("").astype(str).str.strip()
  df_b_geo["cle_station"] = np.where(id_st != "", "ST_" + id_st, nom_st)

  stations = (
      df_b_geo.groupby("cle_station", as_index=False)
      .agg(
          nom_station=("nom_station", "first"),
          arrondissement=("arrondissement", "first"),
          lat=("lat", "first"),
          lon=("lon", "first"),
          taux_occ_moy_pct=("est_occupe", lambda s: round(s.mean() * 100, 2)),
      )
  )

  t_lats = df_t_geo["lat_trafic"].to_numpy()
  t_lons = df_t_geo["lon_trafic"].to_numpy()
  t_q = df_t_geo["q"].to_numpy()
  t_cong = df_t_geo["est_congestion"].to_numpy()

  d_lat = (rayon_m / 111000.0) * 1.2
  d_lon = (rayon_m / 74000.0) * 1.2

  out_rows = []
  for _, st in stations.iterrows():
    s_lat, s_lon = float(st["lat"]), float(st["lon"])
    mask = (np.abs(t_lats - s_lat) <= d_lat) & (np.abs(t_lons - s_lon) <= d_lon)
    if not np.any(mask):
      out_rows.append({**st.to_dict(), "nb_obs_trafic_rayon": 0, "debit_moy_q_rayon": np.nan, "part_congestion_pct_rayon": np.nan})
      continue
    dists = haversine_m(s_lat, s_lon, t_lats[mask], t_lons[mask])
    in_r = dists <= rayon_m
    if not np.any(in_r):
      out_rows.append({**st.to_dict(), "nb_obs_trafic_rayon": 0, "debit_moy_q_rayon": np.nan, "part_congestion_pct_rayon": np.nan})
      continue
    q_sub = t_q[mask][in_r]
    c_sub = t_cong[mask][in_r]
    out_rows.append({
        **st.to_dict(),
        "nb_obs_trafic_rayon": int(np.sum(in_r)),
        "debit_moy_q_rayon": round(float(np.nanmean(q_sub)), 2) if np.any(~np.isnan(q_sub)) else np.nan,
        "part_congestion_pct_rayon": round(float(np.nanmean(c_sub)) * 100, 2) if np.any(~np.isnan(c_sub)) else np.nan,
    })

  pd.DataFrame(out_rows).to_csv(f"croisement_geo_belib_trafic_{int(rayon_m)}m.csv", index=False)
  print(f"Exporté : croisement_geo_belib_trafic_{int(rayon_m)}m.csv")


def main():
  df_belib = preparer_belib_en_service()
  df_trafic = charger_trafic_brut()

  # 1. Agrégation Belib' par (type_jour, creneau_affine)
  agg_belib = (
      df_belib.dropna(subset=["type_jour", "creneau_affine"])
      .groupby(["type_jour", "creneau_affine"], as_index=False)
      .agg(
          nb_releves_belib=("id_pdc", "count"),
          taux_occ_moy_pct=("est_occupe", lambda s: round(s.mean() * 100, 2)),
          taux_panne_pct=("est_panne", lambda s: round(s.mean() * 100, 2)),
      )
  )

  # 2. Agrégation Trafic par (type_jour, creneau_affine) et fusion
  if not df_trafic.empty:
    agg_trafic = (
        df_trafic.dropna(subset=["type_jour", "creneau_affine"])
        .groupby(["type_jour", "creneau_affine"], as_index=False)
        .agg(
            nb_obs_trafic=("t_1h", "count"),
            debit_moy_q=("q", lambda s: round(float(s.mean()), 2) if s.notna().any() else np.nan),
            occ_route_moy_k=("k", lambda s: round(float(s.mean()), 2) if s.notna().any() else np.nan),
            part_congestion_pct=("est_congestion", lambda s: round(float(s.mean()) * 100, 2)),
        )
    )
    df_synth = pd.merge(agg_belib, agg_trafic, on=["type_jour", "creneau_affine"], how="left")
  else:
    df_synth = agg_belib.copy()

  cats_presents = [c for c in ORDRE_HEURES if c in set(df_synth["creneau_affine"].dropna())]
  df_synth["creneau_affine"] = pd.Categorical(
      df_synth["creneau_affine"], categories=cats_presents, ordered=True
  )
  df_synth = df_synth.sort_values(["creneau_affine", "type_jour"]).copy()
  df_synth["creneau_str"] = df_synth["creneau_affine"].astype(str)

  # Export CSV principal pour MySQL / Power BI / Colab
  csv_cols = [c for c in df_synth.columns if c != "creneau_str"]
  df_synth[csv_cols].to_csv("belib_trafic_horaire_semaine_we.csv", index=False)
  print("Exporté : belib_trafic_horaire_semaine_we.csv")

  # Export CSV croisement géographique à 500 m
  exporter_croisement_geo(df_belib, df_trafic, rayon_m=500.0)

  # --- GRAPHIQUE 1 : Occupation Belib' Semaine vs Week-end ---
  plt.figure(figsize=(12, 5.5))
  sns.lineplot(
      data=df_synth,
      x="creneau_str",
      y="taux_occ_moy_pct",
      hue="type_jour",
      marker="o",
      linewidth=2.2,
      palette={"Semaine": "#1f77b4", "Week-end": "#ff7f0e"},
  )
  plt.title("Taux d'occupation moyen Belib' (%) : Semaine vs Week-end ('En service')", fontsize=13)
  plt.xlabel("Créneau horaire")
  plt.ylabel("Taux d'occupation moyen (%)")
  plt.xticks(rotation=45, ha="right")
  plt.legend(title="Type de jour")
  plt.tight_layout()
  plt.savefig("1_belib_occ_semaine_vs_weekend.png")
  plt.close()

  # --- GRAPHIQUE 2 : Croisement Occupation Belib' vs Débit Routier ---
  if "debit_moy_q" in df_synth.columns and df_synth["debit_moy_q"].notna().any():
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5), sharex=False)
    for ax, tj, col_trafic in zip(axes, ["Semaine", "Week-end"], ["#2ca02c", "#d62728"]):
      sub = df_synth[df_synth["type_jour"] == tj].dropna(subset=["creneau_str"]).copy()
      if sub.empty:
        ax.set_title(f"{tj} : aucune donnée disponible", fontsize=12)
        continue

      x_labels = sub["creneau_str"].tolist()
      ax2 = ax.twinx()

      l1 = ax.plot(
          x_labels,
          sub["taux_occ_moy_pct"].tolist(),
          color="#1f77b4",
          marker="o",
          linewidth=2,
          label="Occupation Belib' (%)",
      )
      l2 = ax2.plot(
          x_labels,
          sub["debit_moy_q"].tolist(),
          color=col_trafic,
          marker="s",
          linestyle="--",
          linewidth=1.8,
          label="Débit routier moyen (q)",
      )

      ax.set_title(f"{tj} : Occupation Belib' vs Débit routier", fontsize=12)
      ax.set_ylabel("Occupation Belib' (%)", color="#1f77b4")
      ax2.set_ylabel("Débit routier moyen (véh/h)", color=col_trafic)
      ax.tick_params(axis="x", rotation=45)

      lines = l1 + l2
      labels = [l.get_label() for l in lines]
      ax.legend(lines, labels, loc="upper left", fontsize=9)

    plt.suptitle("Dynamique horaire croisée : Recharge Belib' & Trafic routier Paris", fontsize=13.5)
    plt.tight_layout()
    plt.savefig("2_belib_vs_trafic_routier.png")
    plt.close()

  # --- GRAPHIQUE 3 : Heatmap Type de jour x Créneau ---
  pivot_occ = df_synth.pivot_table(
      index="type_jour",
      columns="creneau_str",
      values="taux_occ_moy_pct",
      aggfunc="mean",
  )
  cols_ord = [c for c in cats_presents if c in pivot_occ.columns]
  pivot_occ = pivot_occ[cols_ord]

  plt.figure(figsize=(13, 3.8))
  sns.heatmap(
      pivot_occ,
      annot=True,
      fmt=".1f",
      cmap="YlOrRd",
      cbar_kws={"label": "Occupation (%)"},
  )
  plt.title("Taux d'occupation moyen Belib' (%) : Type de jour × Créneau horaire", fontsize=12.5)
  plt.xlabel("Créneau horaire")
  plt.ylabel("Type de jour")
  plt.tight_layout()
  plt.savefig("3_heatmap_occ_type_jour_creneau.png")
  plt.close()

  print("Graphiques générés : 1_belib_occ_semaine_vs_weekend.png, 2_belib_vs_trafic_routier.png, 3_heatmap_occ_type_jour_creneau.png")


if __name__ == "__main__":
  main()
from pathlib import Path
import time
from zoneinfo import ZoneInfo
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests
import seaborn as sns
from belib_pipeline import charger_donnees_jointes

sns.set_theme(style="whitegrid")
plt.rcParams["figure.dpi"] = 150
PARIS_TZ = ZoneInfo("Europe/Paris")

OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.openstreetmap.fr/api/interpreter",
]

HEADERS = {
    "User-Agent": "ProjetBelibEtudiant/1.0 (belib-analyse@exemple.fr)",
    "Accept": "application/json",
}


def filtrer_en_service(df: pd.DataFrame) -> pd.DataFrame:
    col_statut_stat = next(
        (c for c in ["statut_pdc_stat", "statut_pdc", "etat_pdc"] if c in df.columns),
        None,
    )
    if col_statut_stat is not None:
        nb_avant = len(df)
        out = df[
            df[col_statut_stat].fillna("").astype(str).str.strip().str.lower() == "en service"
        ].copy()
        print(
            f"[Corrélation OSM] Périmètre 'En service' : "
            f"{len(out)} / {nb_avant} lignes conservées."
        )
        return out
    return df.copy()


def preparer_stations_batch(df_raw: pd.DataFrame) -> pd.DataFrame:
    df = filtrer_en_service(df_raw)
    statut = df["statut_pdc_snap"].fillna("Inconnu").astype(str).str.strip()
    df["est_occupe"] = statut.eq("Occupé (en charge)").astype(int)

    nom_clean = df["nom_station"].fillna("").astype(str).str.strip()
    adr_clean = df["adresse_station"].fillna("").astype(str).str.strip()
    arr_clean = df["arrondissement"].fillna("").astype(str).str.strip()
    id_st_clean = df["id_station_local"].fillna("").astype(str).str.strip()
    id_pdc_clean = df["id_pdc"].fillna("").astype(str).str.strip()

    adresse_arr = np.where(
        (adr_clean != "") & (arr_clean != ""),
        adr_clean + " | " + arr_clean,
        np.where(adr_clean != "", adr_clean, ""),
    )
    df["cle_station"] = np.where(
        id_st_clean != "",
        "ST_" + id_st_clean,
        np.where(adresse_arr != "", "ADR_" + adresse_arr, "PDC_" + id_pdc_clean),
    )
    df["nom_station_propre"] = np.where(
        nom_clean != "",
        nom_clean,
        np.where(
            adr_clean != "",
            "Sans nom (" + adr_clean + ")",
            "PDC seul (" + id_pdc_clean + ")",
        ),
    )

    df["lat_num"] = pd.to_numeric(df["lat"], errors="coerce")
    df["lon_num"] = pd.to_numeric(df["lon"], errors="coerce")
    df = df[df["cle_station"].str.len() > 4].dropna(subset=["lat_num", "lon_num"]).copy()

    return (
        df.groupby("cle_station", as_index=False)
        .agg(
            nom_station=("nom_station_propre", "first"),
            arrondissement=("arrondissement", "first"),
            adresse=("adresse_station", "first"),
            lat=("lat_num", "first"),
            lon=("lon_num", "first"),
            nb_pdc=("id_pdc", "nunique"),
            nb_releves=("id_pdc", "count"),
            taux_occ_moy_pct=("est_occupe", lambda s: round(float(s.mean() * 100), 2)),
        )
    )


def _requeter_tuile_overpass(sud: float, ouest: float, nord: float, est: float) -> list[dict]:
    requete = f"""[out:json][timeout:20];
(
  node["shop"]({sud:.5f},{ouest:.5f},{nord:.5f},{est:.5f});
  node["amenity"~"restaurant|cafe|fast_food"]({sud:.5f},{ouest:.5f},{nord:.5f},{est:.5f});
);
out body;"""

    for url in OVERPASS_URLS:
        try:
            resp = requests.post(
                url,
                data={"data": requete},
                headers=HEADERS,
                timeout=30,
            )
            if resp.status_code != 200:
                continue
            texte = resp.text.lstrip()
            if not texte.startswith("{"):
                continue
            data = resp.json()
            return data.get("elements", [])
        except Exception:
            continue
    return []


def enrichir_commerces_osm(df_stations: pd.DataFrame, rayon_m: float = 400.0) -> pd.DataFrame:
    out = df_stations.copy()
    col_nom = f"nb_commerces_osm_{int(rayon_m)}m"
    if out.empty:
        out[col_nom] = []
        return out

    sud_global = float(out["lat"].min()) - 0.004
    nord_global = float(out["lat"].max()) + 0.004
    ouest_global = float(out["lon"].min()) - 0.004
    est_global = float(out["lon"].max()) + 0.004

    # Découpage en grille 3x3 pour éviter les 502 / timeouts Overpass
    lats_edges = np.linspace(sud_global, nord_global, 4)
    lons_edges = np.linspace(ouest_global, est_global, 4)

    poi_vus: dict[tuple[float, float], None] = {}
    tuiles_ok = 0

    for i in range(3):
        for j in range(3):
            elems = _requeter_tuile_overpass(
                lats_edges[i], lons_edges[j], lats_edges[i + 1], lons_edges[j + 1]
            )
            if elems:
                tuiles_ok += 1
            for el in elems:
                lat_el = el.get("lat")
                lon_el = el.get("lon")
                if lat_el is not None and lon_el is not None:
                    poi_vus[(round(float(lat_el), 6), round(float(lon_el), 6))] = None
            time.sleep(1.2)

    print(
        f"[Corrélation OSM] {len(poi_vus)} POI uniques collectés sur {tuiles_ok}/9 tuiles."
    )

    if not poi_vus:
        out[col_nom] = np.nan
        return out

    poi_arr = np.array(list(poi_vus.keys()), dtype=float)
    st_lat = np.radians(out["lat"].astype(float).values)[:, None]
    st_lon = np.radians(out["lon"].astype(float).values)[:, None]
    p_lat = np.radians(poi_arr[:, 0])[None, :]
    p_lon = np.radians(poi_arr[:, 1])[None, :]

    dlat = p_lat - st_lat
    dlon = p_lon - st_lon
    a = np.sin(dlat / 2) ** 2 + np.cos(st_lat) * np.cos(p_lat) * np.sin(dlon / 2) ** 2
    distances_m = 2 * 6371000 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))
    out[col_nom] = (distances_m <= rayon_m).sum(axis=1).astype(int)
    return out


def analyser_et_exporter(rayon_m: float = 400.0) -> pd.DataFrame:
    df_raw = charger_donnees_jointes()
    stations = preparer_stations_batch(df_raw)
    enrichi = enrichir_commerces_osm(stations, rayon_m=rayon_m)

    col_commerces = f"nb_commerces_osm_{int(rayon_m)}m"
    cols_num = ["nb_pdc", "nb_releves", col_commerces, "taux_occ_moy_pct"]
    matrice_corr = enrichi[cols_num].corr(numeric_only=True)
    print("\n--- Matrice de corrélation (Pearson) ---")
    print(matrice_corr.round(3))

    csv_path = Path(f"belib_correlation_commerces_{int(rayon_m)}m.csv")
    enrichi.to_csv(csv_path, index=False)
    print(f"\nExport CSV : {csv_path.resolve()}")

    plt.figure(figsize=(9, 5.5))
    sns.regplot(
        data=enrichi.dropna(subset=[col_commerces, "taux_occ_moy_pct"]),
        x=col_commerces,
        y="taux_occ_moy_pct",
        scatter_kws={"alpha": 0.55, "s": 35, "color": "#2980b9"},
        line_kws={"color": "#e74c3c", "lw": 2},
    )
    corr_val = enrichi[col_commerces].corr(enrichi["taux_occ_moy_pct"])
    corr_txt = f"{corr_val:.2f}" if pd.notna(corr_val) else "N/A"
    plt.title(
        f"Occupation moyenne vs commerces/POI OSM à {int(rayon_m)} m (r = {corr_txt}, 'En service')",
        fontsize=12.5,
    )
    plt.xlabel(f"Nombre de commerces / restauration OSM dans un rayon de {int(rayon_m)} m")
    plt.ylabel("Taux d'occupation moyen (%)")
    plt.tight_layout()
    png_path = Path("8_correlation_commerces_occupation.png")
    plt.savefig(png_path)
    plt.close()
    print(f"Graphique sauvegardé : {png_path.resolve()}")
    return enrichi


if __name__ == "__main__":
    analyser_et_exporter(rayon_m=400.0)
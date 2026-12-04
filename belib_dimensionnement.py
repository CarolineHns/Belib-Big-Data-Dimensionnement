import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from belib_pipeline import charger_donnees_jointes

sns.set_theme(style="whitegrid")
plt.rcParams["figure.dpi"] = 150

# 1. Chargement des données jointes
df = charger_donnees_jointes()

# Filtrage strict sur les PDC "En service" dans la collection statiques
col_statut_stat = next(
    (c for c in ["statut_pdc_stat", "statut_pdc", "etat_pdc"] if c in df.columns),
    None,
)
if col_statut_stat is not None:
    nb_avant = len(df)
    df = df[
        df[col_statut_stat].fillna("").astype(str).str.strip().str.lower() == "en service"
    ].copy()
    print(
        f"Périmètre 'En service' ({col_statut_stat}) : "
        f"{len(df)} / {nb_avant} lignes conservées."
    )
else:
    print(
        "Attention : aucune colonne de statut statique ('statut_pdc_stat') trouvée ; "
        "aucun filtre 'En service' appliqué."
    )

# 2. Préparation des statuts temps réel (snapshots)
statut = df["statut_pdc_snap"].fillna("Inconnu").astype(str).str.strip()
df["est_dispo"] = statut.eq("Disponible").astype(int)
df["est_occupe"] = statut.eq("Occupé (en charge)").astype(int)
df["est_panne"] = statut.isin(["En maintenance", "Inconnu"]).astype(int)

ts_paris = pd.to_datetime(df["snapshot_ts"], utc=True, errors="coerce").dt.tz_convert("Europe/Paris")
df["date_paris"] = ts_paris.dt.date

# Nettoyage des champs texte utiles pour identifier chaque station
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

df = df[df["cle_station"].str.len() > 4].dropna(subset=["lat", "lon"]).copy()

# 3. Occupation moyenne par (station, créneau) puis pic par créneau
occ_station_creneau = (
    df.groupby(["cle_station", "creneau"], dropna=False)["est_occupe"]
    .mean()
    .mul(100)
    .reset_index()
)

pic_station = (
    occ_station_creneau.groupby("cle_station")
    .agg(
        taux_occ_pic_pct=("est_occupe", "max"),
        creneau_pic=(
            "est_occupe",
            lambda s: occ_station_creneau.loc[s.idxmax(), "creneau"],
        ),
    )
    .reset_index()
)

# 4. Synthèse par station (1 ligne = 1 station active)
meta_station = (
    df.groupby("cle_station")
    .agg(
        nom_station=("nom_station_propre", "first"),
        nom_station_brut=("nom_station", "first"),
        adresse=("adresse_station", "first"),
        arrondissement=("arrondissement", "first"),
        lat=("lat", "first"),
        lon=("lon", "first"),
        nb_pdc=("id_pdc", "nunique"),
        nb_releves=("id_pdc", "count"),
        puissance_moy_kw=("puissance_nominale", "mean"),
        taux_occ_moy_pct=("est_occupe", lambda s: s.mean() * 100),
        taux_panne_pct=("est_panne", lambda s: s.mean() * 100),
    )
    .reset_index()
)
meta_station["puissance_totale_kw"] = (
    meta_station["nb_pdc"] * meta_station["puissance_moy_kw"].fillna(0)
)
meta_station["sans_nom_origine"] = meta_station["nom_station_brut"].isna() | (
    meta_station["nom_station_brut"].astype(str).str.strip() == ""
)

df_diag = meta_station.merge(pic_station, on="cle_station", how="left")

nb_pdc_moyen_parc = df_diag["nb_pdc"].mean()
nb_pdc_median_parc = df_diag["nb_pdc"].median()
df_diag["ecart_pdc_moyenne"] = df_diag["nb_pdc"] - nb_pdc_moyen_parc

print(
    f"Stations 'En service' analysées : {len(df_diag)} "
    f"(dont {df_diag['sans_nom_origine'].sum()} sans nom dans 'statiques')"
)
print(
    f"Nb moyen de PDC 'En service' / station : {nb_pdc_moyen_parc:.2f} "
    f"(médiane : {nb_pdc_median_parc:.1f})"
)

# 5. Corrélation dimensionnement vs occupation
cols_corr = [
    "nb_pdc",
    "ecart_pdc_moyenne",
    "puissance_totale_kw",
    "taux_occ_moy_pct",
    "taux_occ_pic_pct",
]
print("\n=== Corrélation (Spearman) : Dimensionnement vs Occupation ===")
print(df_diag[cols_corr].corr(method="spearman").round(3))

# 6. Voisinage spatial dans un rayon de 400 m (Haversine)
RAYON_METRES = 400
lat_rad = np.radians(df_diag["lat"].astype(float).values)
lon_rad = np.radians(df_diag["lon"].astype(float).values)

dlat = lat_rad[:, None] - lat_rad[None, :]
dlon = lon_rad[:, None] - lon_rad[None, :]
a = (
    np.sin(dlat / 2) ** 2
    + np.cos(lat_rad[:, None]) * np.cos(lat_rad[None, :]) * np.sin(dlon / 2) ** 2
)
dist_matrice = 2 * 6371000 * np.arcsin(np.sqrt(a))
np.fill_diagonal(dist_matrice, np.inf)

masque_400m = dist_matrice <= RAYON_METRES
df_diag["dist_voisin_plus_proche_m"] = dist_matrice.min(axis=1).round(0)
df_diag["nb_voisins_400m"] = masque_400m.sum(axis=1)

occ_moy_arr = df_diag["taux_occ_moy_pct"].values
df_diag["occ_moy_voisins_400m"] = [
    round(float(np.mean(occ_moy_arr[masque_400m[i]])), 1)
    if masque_400m[i].any()
    else np.nan
    for i in range(len(df_diag))
]


# 7. Décision pertinente sur le périmètre "En service"
def recommander_action_pertinente(row: pd.Series) -> str:
    panne = row["taux_panne_pct"]
    occ_pic = row["taux_occ_pic_pct"]
    occ_moy = row["taux_occ_moy_pct"]
    nb_pdc = row["nb_pdc"]
    has_voisin_400m = bool(row["nb_voisins_400m"] > 0)
    voisin_occupe_400m = (
        pd.notna(row["occ_moy_voisins_400m"]) and row["occ_moy_voisins_400m"] >= 60
    )

    if panne > 15:
        return "Action de maintenance prioritaire"

    pdc_bas = (nb_pdc < 3) or (nb_pdc <= nb_pdc_moyen_parc and occ_pic > 65)
    if occ_pic > 65 and pdc_bas:
        if has_voisin_400m and not voisin_occupe_400m:
            return "Report vers une station voisine"
        return "Création d'une nouvelle station"

    pdc_eleve = (nb_pdc > 4) or (nb_pdc > nb_pdc_moyen_parc + 1)
    if occ_pic < 30 and pdc_eleve:
        if has_voisin_400m and not voisin_occupe_400m:
            return "Suppression de la station"
        return "Réduction du nb de PDC"

    if occ_pic > 65:
        return "Tension au pic (capacité déjà élevée)"
    if occ_moy < 30:
        return "Sous-sollicitation modérée (à surveiller)"
    return "Dimensionnement équilibré"


df_diag["recommandation"] = df_diag.apply(recommander_action_pertinente, axis=1)

print("\n=== Répartition des recommandations (stations 'En service') ===")
print(df_diag["recommandation"].value_counts())

cols_num = [
    "ecart_pdc_moyenne",
    "puissance_moy_kw",
    "puissance_totale_kw",
    "taux_occ_moy_pct",
    "taux_occ_pic_pct",
    "taux_panne_pct",
]
df_diag[cols_num] = df_diag[cols_num].round(2)

ordre_colonnes = [
    "cle_station",
    "nom_station",
    "arrondissement",
    "adresse",
    "nb_pdc",
    "ecart_pdc_moyenne",
    "puissance_totale_kw",
    "taux_occ_moy_pct",
    "taux_occ_pic_pct",
    "creneau_pic",
    "taux_panne_pct",
    "nb_voisins_400m",
    "dist_voisin_plus_proche_m",
    "occ_moy_voisins_400m",
    "recommandation",
    "sans_nom_origine",
    "nb_releves",
    "lat",
    "lon",
]
df_diag = df_diag[[c for c in ordre_colonnes if c in df_diag.columns]]
df_diag.to_csv("belib_diagnostic_stations.csv", index=False)

# 8. Graphique de synthèse
plt.figure(figsize=(11, 6.5))
rng = np.random.default_rng(42)
x_jitter = df_diag["nb_pdc"] + rng.uniform(-0.15, 0.15, size=len(df_diag))

sns.scatterplot(
    x=x_jitter,
    y=df_diag["taux_occ_pic_pct"],
    hue=df_diag["recommandation"],
    alpha=0.85,
    s=70,
)

plt.axhline(65, color="#e74c3c", linestyle="--", lw=1.2, label="Occupation élevée (> 65 %)")
plt.axhline(30, color="#3498db", linestyle="--", lw=1.2, label="Occupation basse (< 30 %)")
plt.axvline(3, color="#7f8c8d", linestyle=":", lw=1.2, label="Seuil PDC bas (< 3)")
plt.axvline(4, color="#2c3e50", linestyle=":", lw=1.2, label="Seuil PDC élevé (> 4)")
plt.axvline(
    nb_pdc_moyen_parc,
    color="#16a085",
    linestyle="-.",
    lw=1.3,
    label=f"Moyenne parc 'En service' ({nb_pdc_moyen_parc:.2f} PDC)",
)

plt.title("Diagnostic de dimensionnement des stations Belib' ('En service')", fontsize=12)
plt.xlabel("Nombre de PDC 'En service' par station")
plt.ylabel("Taux d'occupation au créneau de pointe (%)")
plt.legend(bbox_to_anchor=(1.02, 1), loc="upper left", fontsize=8.5)
plt.tight_layout()
plt.savefig("5_diagnostic_dimensionnement.png")
plt.close()

print("\nFichiers générés : 'belib_diagnostic_stations.csv' et '5_diagnostic_dimensionnement.png'.")
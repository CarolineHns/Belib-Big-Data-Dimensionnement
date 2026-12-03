import folium
from folium.plugins import MarkerCluster
import numpy as np
import pandas as pd
from belib_pipeline import charger_donnees_jointes


def filtrer_en_service(df: pd.DataFrame) -> pd.DataFrame:
    col_statut_stat = next(
        (c for c in ["statut_pdc_stat", "statut_pdc", "etat_pdc"] if c in df.columns),
        None,
    )
    if col_statut_stat is not None:
        nb_avant = len(df)
        df_filtre = df[
            df[col_statut_stat].fillna("").astype(str).str.strip().str.lower() == "en service"
        ].copy()
        print(
            f"[Folium] Périmètre 'En service' ({col_statut_stat}) : "
            f"{len(df_filtre)} / {nb_avant} lignes conservées."
        )
        return df_filtre
    return df.copy()


def formater_prises(sub_df: pd.DataFrame) -> str:
    mapping_prises = {
        "prise_type_ef": "Prise E/F (Domestique)",
        "prise_type_2": "Type 2",
        "prise_type_combo_ccs": "Combo CCS",
        "prise_type_chademo": "CHAdeMO",
        "prise_type_autre": "Autre",
    }
    prises_presentes = []
    for col, label in mapping_prises.items():
        if col in sub_df.columns:
            valeurs = sub_df[col].astype(str).str.lower().isin(["true", "1", "oui", "yes"])
            if valeurs.any():
                prises_presentes.append(label)
    return ", ".join(prises_presentes) if prises_presentes else "Non renseigné"


# 1. Chargement et filtrage "En service"
df = filtrer_en_service(charger_donnees_jointes())

statut = df["statut_pdc_snap"].fillna("Inconnu").astype(str).str.strip()
df["est_dispo_ou_occupe"] = statut.isin(["Disponible", "Occupé (en charge)"]).astype(int)
df["est_panne_ou_inconnu"] = statut.isin(["En maintenance", "Inconnu"]).astype(int)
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

df_geo = df[df["cle_station"].str.len() > 4].dropna(subset=["lat", "lon"]).copy()

# 2. Agrégation par station
stations = []
for cle, grp in df_geo.groupby("cle_station", dropna=True):
    nb_obs = len(grp)
    taux_dispo = (grp["est_dispo_ou_occupe"].sum() / nb_obs) * 100
    taux_occ = (grp["est_occupe"].sum() / nb_obs) * 100
    taux_panne = (grp["est_panne_ou_inconnu"].sum() / nb_obs) * 100

    lat = float(grp["lat"].dropna().iloc[0])
    lon = float(grp["lon"].dropna().iloc[0])
    adresse = grp["adresse_station"].dropna().iloc[0] if grp["adresse_station"].notna().any() else "Adresse inconnue"
    nom = grp["nom_station_propre"].iloc[0]
    arr = grp["arrondissement"].dropna().iloc[0] if grp["arrondissement"].notna().any() else ""
    nb_pdc = grp["id_pdc"].nunique()

    puissances = grp["puissance_nominale"].dropna().unique()
    puissance_str = ", ".join(f"{p:g} kW" for p in sorted(puissances)) if len(puissances) > 0 else "N/A"

    gmaps_url = f"https://www.google.com/maps/search/?api=1&query={lat},{lon}"

    stations.append({
        "cle_station": cle,
        "nom": nom,
        "adresse": adresse,
        "arrondissement": arr,
        "lat": lat,
        "lon": lon,
        "nb_pdc": nb_pdc,
        "puissance": puissance_str,
        "prises": formater_prises(grp),
        "taux_dispo": round(taux_dispo, 1),
        "taux_occ": round(taux_occ, 1),
        "taux_panne": round(taux_panne, 1),
        "gmaps_url": gmaps_url,
    })

df_stations = pd.DataFrame(stations)

# 3. Enrichissement optionnel avec belib_diagnostic_stations.csv si déjà généré
try:
    df_diag = pd.read_csv("belib_diagnostic_stations.csv")[["cle_station", "recommandation", "taux_occ_pic_pct"]]
    df_stations = df_stations.merge(df_diag, on="cle_station", how="left")
except FileNotFoundError:
    df_stations["recommandation"] = "Non calculée (lancez belib_dimensionnement.py)"
    df_stations["taux_occ_pic_pct"] = np.nan

# 4. Création de la carte Folium
carte = folium.Map(location=[48.8566, 2.3522], zoom_start=12, tiles="Esri.WorldImagery")
cluster = MarkerCluster(name="Stations Belib' ('En service')").add_to(carte)


def couleur_marqueur(taux_occ: float, taux_panne: float) -> str:
    if taux_panne > 15:
        return "gray"
    if taux_occ > 65:
        return "red"
    if taux_occ >= 30:
        return "orange"
    return "green"


for _, st in df_stations.iterrows():
    couleur = couleur_marqueur(st["taux_occ"], st["taux_panne"])
    reco_html = (
        f"<p style='margin: 4px 0;'><b>Diagnostic :</b> {st['recommandation']}</p>"
        if pd.notna(st.get("recommandation"))
        else ""
    )

    html_popup = f"""
    <div style="font-family: Arial, sans-serif; width: 275px; font-size: 13px; line-height: 1.4;">
        <h4 style="margin: 0 0 6px 0; color: #2c3e50;">{st['nom']}</h4>
        <p style="margin: 0 0 8px 0; color: #555;">
            <b>Adresse :</b> {st['adresse']} ({st['arrondissement']})
        </p>
        <hr style="border: 0; border-top: 1px solid #eee; margin: 6px 0;">
        <p style="margin: 4px 0;"><b>PDC 'En service' :</b> {st['nb_pdc']}</p>
        <p style="margin: 4px 0;"><b>Puissance :</b> {st['puissance']}</p>
        <p style="margin: 4px 0;"><b>Prises dispo :</b> {st['prises']}</p>
        <hr style="border: 0; border-top: 1px solid #eee; margin: 6px 0;">
        <p style="margin: 4px 0;">
            <b>Taux d'occupation :</b>
            <span style="color: #d35400; font-weight: bold;">{st['taux_occ']} %</span>
        </p>
        <p style="margin: 4px 0;">
            <b>Taux de disponibilité :</b>
            <span style="color: #27ae60; font-weight: bold;">{st['taux_dispo']} %</span>
        </p>
        <p style="margin: 4px 0; color: #7f8c8d; font-size: 12px;">
            Panne / Inconnu : {st['taux_panne']} %
        </p>
        {reco_html}
        <div style="margin-top: 10px; text-align: center;">
            <a href="{st['gmaps_url']}" target="_blank"
               style="display: inline-block; padding: 6px 12px; background-color: #1a73e8;
                      color: white; text-decoration: none; border-radius: 4px; font-weight: bold;">
                📍 Ouvrir dans Google Maps
            </a>
        </div>
    </div>
    """

    folium.Marker(
        location=[st["lat"], st["lon"]],
        popup=folium.Popup(html_popup, max_width=310),
        tooltip=f"{st['nom']} — Occ: {st['taux_occ']}% | Dispo: {st['taux_dispo']}%",
        icon=folium.Icon(color=couleur, icon="bolt", prefix="fa"),
    ).add_to(cluster)

legende_html = """
<div style="position: fixed; bottom: 30px; left: 30px; z-index: 9999; background: white;
            padding: 10px 14px; border-radius: 6px; box-shadow: 0 2px 6px rgba(0,0,0,0.25);
            font-family: Arial, sans-serif; font-size: 12px;">
    <b>Stations Belib' ('En service')</b><br>
    <span style="color: green;">●</span> Occupation &lt; 30 %<br>
    <span style="color: orange;">●</span> Occupation 30 – 65 %<br>
    <span style="color: red;">●</span> Occupation &gt; 65 %<br>
    <span style="color: gray;">●</span> Panne / Inconnu &gt; 15 %
</div>
"""
carte.get_root().html.add_child(folium.Element(legende_html))

carte.save("belib_carte_utilisateur.html")
print(f"Carte générée avec {len(df_stations)} stations 'En service' : 'belib_carte_utilisateur.html'.")
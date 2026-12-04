import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from belib_pipeline import charger_donnees_jointes

sns.set_theme(style="whitegrid")
plt.rcParams["figure.dpi"] = 150

ORDRE_CRENEAUX = ["nuit", "matin", "midi", "après-midi", "apres-midi", "soir"]


def ordonner_creneaux(serie: pd.Series) -> pd.Categorical:
    valeurs_presentes = [c for c in serie.dropna().astype(str).unique()]
    ordonnes = sorted(
        valeurs_presentes,
        key=lambda x: (
            ORDRE_CRENEAUX.index(x.strip().lower())
            if x.strip().lower() in ORDRE_CRENEAUX
            else len(ORDRE_CRENEAUX),
            x,
        ),
    )
    return pd.Categorical(serie.astype(str), categories=ordonnes, ordered=True)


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
            f"[Charts] Périmètre 'En service' ({col_statut_stat}) : "
            f"{len(df_filtre)} / {nb_avant} lignes conservées."
        )
        return df_filtre
    return df.copy()


# 1. Chargement et filtrage "En service"
df = filtrer_en_service(charger_donnees_jointes())

statut = df["statut_pdc_snap"].fillna("Inconnu").astype(str).str.strip()
df["est_dispo_ou_occupe"] = statut.isin(["Disponible", "Occupé (en charge)"]).astype(int)
df["est_panne_ou_inconnu"] = statut.isin(["En maintenance", "Inconnu"]).astype(int)
df["est_occupe"] = statut.eq("Occupé (en charge)").astype(int)

ts_paris = pd.to_datetime(df["snapshot_ts"], utc=True, errors="coerce").dt.tz_convert("Europe/Paris")
df["date_paris"] = ts_paris.dt.date
df["creneau"] = ordonner_creneaux(df["creneau"])

# 2. Agrégation par (date_paris, creneau) pour équilibrer les journées
df_jour_creneau = (
    df.dropna(subset=["date_paris", "creneau"])
    .groupby(["date_paris", "creneau"], observed=False)
    .agg(
        nb_obs=("id_pdc", "count"),
        nb_dispo_occ=("est_dispo_ou_occupe", "sum"),
        nb_panne_inc=("est_panne_ou_inconnu", "sum"),
        nb_occ=("est_occupe", "sum"),
    )
    .reset_index()
)
df_jour_creneau["taux_dispo_pct"] = np.where(
    df_jour_creneau["nb_obs"] > 0,
    df_jour_creneau["nb_dispo_occ"] / df_jour_creneau["nb_obs"] * 100,
    np.nan,
)
df_jour_creneau["taux_panne_pct"] = np.where(
    df_jour_creneau["nb_obs"] > 0,
    df_jour_creneau["nb_panne_inc"] / df_jour_creneau["nb_obs"] * 100,
    np.nan,
)
df_jour_creneau["taux_occ_pct"] = np.where(
    df_jour_creneau["nb_obs"] > 0,
    df_jour_creneau["nb_occ"] / df_jour_creneau["nb_obs"] * 100,
    np.nan,
)

# --- GRAPHIQUE 1 : Heatmap Arrondissement x Créneau ---
df_arr = df.dropna(subset=["arrondissement", "creneau"]).copy()
df_arr["arrondissement"] = df_arr["arrondissement"].astype(str)

arr_jour_creneau = (
    df_arr.groupby(["arrondissement", "date_paris", "creneau"], observed=False)["est_occupe"]
    .mean()
    .mul(100)
    .reset_index()
)
pivot_creneau = (
    arr_jour_creneau.groupby(["arrondissement", "creneau"], observed=False)["est_occupe"]
    .mean()
    .unstack()
)
pivot_creneau = pivot_creneau.loc[
    pivot_creneau.mean(axis=1).sort_values(ascending=False).index
]

plt.figure(figsize=(10, 8))
sns.heatmap(
    pivot_creneau,
    annot=True,
    fmt=".1f",
    cmap="YlOrRd",
    cbar_kws={"label": "Taux d'occupation moyen (%)"},
)
plt.title("Taux d'occupation moyen (%) par Arrondissement et Créneau ('En service')", fontsize=12.5, pad=12)
plt.xlabel("Créneau")
plt.ylabel("Arrondissement")
plt.tight_layout()
plt.savefig("1_heatmap_arrondissement_creneau.png")
plt.close()

# --- GRAPHIQUE 2 : Évolution globale par Créneau ---
evol_creneau = (
    df_jour_creneau.groupby("creneau", observed=False)
    .agg(
        disponibilite=("taux_dispo_pct", "mean"),
        occupation=("taux_occ_pct", "mean"),
        panne=("taux_panne_pct", "mean"),
    )
    .reset_index()
)

plt.figure(figsize=(10, 5))
plt.plot(
    evol_creneau["creneau"].astype(str),
    evol_creneau["disponibilite"],
    marker="o",
    label="Taux de disponibilité (%)",
    color="#2ecc71",
    lw=2,
)
plt.plot(
    evol_creneau["creneau"].astype(str),
    evol_creneau["occupation"],
    marker="o",
    label="Taux d'occupation (%)",
    color="#e67e22",
    lw=2.5,
)
plt.plot(
    evol_creneau["creneau"].astype(str),
    evol_creneau["panne"],
    marker="o",
    linestyle="--",
    label="Taux de panne (%)",
    color="#e74c3c",
    lw=1.8,
)
plt.title("Évolution moyenne des taux Belib' par créneau ('En service')", fontsize=13)
plt.xlabel("Créneau")
plt.ylabel("Pourcentage (%)")
plt.legend()
plt.tight_layout()
plt.savefig("2_evolution_creneaux_globale.png")
plt.close()

# --- GRAPHIQUE 3 : Comparaison des profils par créneau (Top 5 arrondissements) ---
top5_arr = (
    arr_jour_creneau.groupby("arrondissement")["est_occupe"]
    .mean()
    .nlargest(5)
    .index.tolist()
)
df_top5 = (
    arr_jour_creneau[arr_jour_creneau["arrondissement"].isin(top5_arr)]
    .groupby(["arrondissement", "creneau"], observed=False)["est_occupe"]
    .mean()
    .reset_index()
)

plt.figure(figsize=(10, 5))
sns.lineplot(
    data=df_top5,
    x="creneau",
    y="est_occupe",
    hue="arrondissement",
    marker="o",
    linewidth=2.2,
)
plt.title("Profil par créneau des 5 arrondissements les plus sollicités ('En service')", fontsize=12.5)
plt.xlabel("Créneau")
plt.ylabel("Taux d'occupation moyen (%)")
plt.legend(title="Arrondissement", bbox_to_anchor=(1.02, 1), loc="upper left")
plt.tight_layout()
plt.savefig("3_profils_top5_arrondissements.png")
plt.close()

# --- GRAPHIQUE 4 : Sollicitation et volume d'observations par créneau ---
vol_creneau = (
    df.dropna(subset=["creneau"])
    .groupby("creneau", observed=False)
    .agg(
        nb_obs=("id_pdc", "count"),
        taux_occ=("est_occupe", lambda s: s.mean() * 100),
    )
    .reset_index()
)

fig, ax1 = plt.subplots(figsize=(10, 4.8))
ax1.bar(
    vol_creneau["creneau"].astype(str),
    vol_creneau["nb_obs"],
    color="#bdc3c7",
    alpha=0.65,
    label="Nombre d'observations",
)
ax1.set_xlabel("Créneau")
ax1.set_ylabel("Nombre de relevés (snapshots)", color="#555")
ax1.tick_params(axis="y", labelcolor="#555")

ax2 = ax1.twinx()
ax2.plot(
    vol_creneau["creneau"].astype(str),
    vol_creneau["taux_occ"],
    color="#2980b9",
    marker="o",
    lw=2.5,
    label="Taux d'occupation (%)",
)
ax2.set_ylabel("Taux d'occupation (%)", color="#2980b9")
ax2.tick_params(axis="y", labelcolor="#2980b9")

plt.title("Volume de relevés et taux d'occupation par créneau ('En service')", fontsize=13)
fig.tight_layout()
plt.savefig("4_volume_et_occupation_par_creneau.png")
plt.close()

print("Graphiques générés avec succès sur le périmètre 'En service'.")
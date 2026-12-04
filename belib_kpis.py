import numpy as np
import pandas as pd
from belib_pipeline import charger_donnees_jointes

df = charger_donnees_jointes()

statut = df["statut_pdc_snap"].fillna("Inconnu").astype(str).str.strip()

df["est_dispo_ou_occupe"] = statut.isin(["Disponible", "Occupé (en charge)"]).astype(int)
df["est_panne_ou_inconnu"] = statut.isin(["En maintenance", "Inconnu"]).astype(int)
df["est_occupe_charge"] = statut.eq("Occupé (en charge)").astype(int)


def afficher_taux(data: pd.DataFrame, group_cols: list[str] | None = None) -> pd.DataFrame:
    if group_cols:
        g = data.groupby(group_cols, dropna=False)
    else:
        data = data.copy()
        data["_perimetre"] = "Global"
        g = data.groupby("_perimetre", dropna=False)

    res = g.agg(
        nb_obs=("id_pdc", "count"),
        nb_dispo_ou_occupe=("est_dispo_ou_occupe", "sum"),
        nb_panne_ou_inconnu=("est_panne_ou_inconnu", "sum"),
        nb_occupe_charge=("est_occupe_charge", "sum"),
    ).reset_index()

    res["taux_disponibilite_pct"] = np.where(
        res["nb_obs"] > 0, res["nb_dispo_ou_occupe"] / res["nb_obs"] * 100, np.nan
    )
    res["taux_panne_pct"] = np.where(
        res["nb_obs"] > 0, res["nb_panne_ou_inconnu"] / res["nb_obs"] * 100, np.nan
    )
    res["taux_occupation_pct"] = np.where(
        res["nb_obs"] > 0, res["nb_occupe_charge"] / res["nb_obs"] * 100, np.nan
    )

    return res.round(2)


print("=== Taux au global ===")
print(afficher_taux(df).to_string(index=False))

print("\n=== Taux par arrondissement ===")
kpi_arr = afficher_taux(df, ["arrondissement"]).sort_values(
    "taux_occupation_pct", ascending=False
)
print(kpi_arr.to_string(index=False))

print("\n=== Taux par créneau ===")
kpi_creneau = afficher_taux(df, ["creneau"]).sort_values(
    "taux_occupation_pct", ascending=False
)
print(kpi_creneau.to_string(index=False))

print("\n=== Taux par créneau et arrondissement ===")
kpi_creneau_arr = afficher_taux(df, ["creneau", "arrondissement"]).sort_values(
    ["creneau", "taux_occupation_pct"], ascending=[True, False]
)
print(kpi_creneau_arr.to_string(index=False))


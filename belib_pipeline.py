import os
from zoneinfo import ZoneInfo
from dotenv import load_dotenv
import pandas as pd
from pymongo import MongoClient
from pymongo.server_api import ServerApi


def _get_creneau_paris(dt_paris) -> str:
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


def charger_donnees_jointes() -> pd.DataFrame:
    load_dotenv()
    uri = os.getenv("MONGO_URI") or os.getenv("URI_CLOUD_MONGODB")
    if not uri:
        raise ValueError("Variable MONGO_URI ou URI_CLOUD_MONGODB introuvable dans l'environnement / .env")

    client = MongoClient(uri, server_api=ServerApi("1"))
    db = client["belib_db"]

    db["statiques"].create_index("id_pdc_local")

    pipeline = [
        {
            "$lookup": {
                "from": "statiques",
                "localField": "id_pdc",
                "foreignField": "id_pdc_local",
                "as": "station",
            }
        },
        {
            "$unwind": {
                "path": "$station",
                "preserveNullAndEmptyArrays": True,
            }
        },
    ]

    docs = list(db["snapshots"].aggregate(pipeline))
    client.close()

    paris_tz = ZoneInfo("Europe/Paris")
    lignes = []

    for d in docs:
        st = d.get("station") or {}
        coords_snap = d.get("coordonneesxy") or {}
        coords_stat = st.get("coordonneesxy") or {}

        # Compatibilité anciens exports (snapshot_ts / statut_pdc) et nouveaux allégés (timestamp / statut)
        ts_raw = d.get("timestamp") if d.get("timestamp") is not None else d.get("snapshot_ts")
        statut_snap = d.get("statut") if d.get("statut") is not None else d.get("statut_pdc")

        ts_dt = pd.to_datetime(ts_raw, utc=True, errors="coerce")
        ts_paris = ts_dt.tz_convert(paris_tz) if pd.notna(ts_dt) else pd.NaT

        # est_weekend : priorité au champ stocké, sinon calcul depuis la date locale Paris
        if d.get("est_weekend") is not None:
            est_weekend = bool(d.get("est_weekend"))
        elif pd.notna(ts_paris):
            est_weekend = bool(ts_paris.weekday() >= 5)
        else:
            est_weekend = None

        # creneau : priorité au champ stocké, sinon calcul depuis l'heure Paris
        creneau = d.get("creneau")
        if not creneau and pd.notna(ts_paris):
            creneau = _get_creneau_paris(ts_paris)

        # creneau_affine (ex. "15h-16h") : priorité au champ stocké, sinon calcul depuis l'heure Paris
        creneau_affine = d.get("creneau_affine")
        if not creneau_affine and pd.notna(ts_paris):
            h = ts_paris.hour
            creneau_affine = f"{h:02d}h-{h + 1:02d}h"

        type_jour = (
            "Week-end" if est_weekend is True
            else ("Semaine" if est_weekend is False else None)
        )

        lignes.append({
            "id_pdc": d.get("id_pdc"),
            "statut_pdc_snap": statut_snap,
            "statut_pdc_stat": st.get("statut_pdc"),
            "creneau": creneau,
            "creneau_affine": creneau_affine,
            "est_weekend": est_weekend,
            "type_jour": type_jour,
            "snapshot_ts": ts_raw,
            "last_updated": d.get("last_updated"),
            "arrondissement": st.get("arrondissement") or d.get("arrondissement"),
            "adresse_station": st.get("adresse_station") or d.get("adresse_station"),
            "nom_station": st.get("nom_station"),
            "id_station_local": st.get("id_station_local"),
            "nbre_pdc": st.get("nbre_pdc"),
            "puissance_nominale": st.get("puissance_nominale"),
            "lon": coords_stat.get("lon") if coords_stat.get("lon") is not None else coords_snap.get("lon"),
            "lat": coords_stat.get("lat") if coords_stat.get("lat") is not None else coords_snap.get("lat"),
            "station_trouvee": bool(d.get("station")),
            "prise_type_ef": st.get("prise_type_ef"),
            "prise_type_2": st.get("prise_type_2"),
            "prise_type_combo_ccs": st.get("prise_type_combo_ccs"),
            "prise_type_chademo": st.get("prise_type_chademo"),
            "prise_type_autre": st.get("prise_type_autre"),
        })

    return pd.DataFrame(lignes)


if __name__ == "__main__":
    df_test = charger_donnees_jointes()
    print(f"Lignes chargées : {len(df_test)} | Enrichies : {df_test['station_trouvee'].sum()}")
    if "type_jour" in df_test.columns:
        print(df_test["type_jour"].value_counts(dropna=False))









# import os
# from dotenv import load_dotenv
# import pandas as pd
# from pymongo import MongoClient
# from pymongo.server_api import ServerApi
#
#
# def charger_donnees_jointes() -> pd.DataFrame:
#     load_dotenv()
#     uri = os.getenv("URI_CLOUD_MONGODB")
#     if not uri:
#         raise ValueError("Variable URI_CLOUD_MONGODB introuvable dans le fichier .env")
#
#     client = MongoClient(uri, server_api=ServerApi("1"))
#     db = client["belib_db"]
#
#     db["statiques"].create_index("id_pdc_local")
#
#     pipeline = [
#         {
#             "$lookup": {
#                 "from": "statiques",
#                 "localField": "id_pdc",
#                 "foreignField": "id_pdc_local",
#                 "as": "station",
#             }
#         },
#         {
#             "$unwind": {
#                 "path": "$station",
#                 "preserveNullAndEmptyArrays": True,
#             }
#         },
#     ]
#
#     docs = list(db["snapshots"].aggregate(pipeline))
#     client.close()
#
#     lignes = []
#     for d in docs:
#         st = d.get("station") or {}
#         coords_snap = d.get("coordonneesxy") or {}
#         coords_stat = st.get("coordonneesxy") or {}
#
#         lignes.append({
#             "id_pdc": d.get("id_pdc"),
#             "statut_pdc_snap": d.get("statut_pdc"),
#             "statut_pdc_stat": st.get("statut_pdc"),
#             "creneau": d.get("creneau"),
#             "snapshot_ts": d.get("snapshot_ts"),
#             "last_updated": d.get("last_updated"),
#             "arrondissement": st.get("arrondissement") or d.get("arrondissement"),
#             "adresse_station": st.get("adresse_station") or d.get("adresse_station"),
#             "nom_station": st.get("nom_station"),
#             "id_station_local": st.get("id_station_local"),
#             "nbre_pdc": st.get("nbre_pdc"),
#             "puissance_nominale": st.get("puissance_nominale"),
#             "lon": coords_stat.get("lon") if coords_stat.get("lon") is not None else coords_snap.get("lon"),
#             "lat": coords_stat.get("lat") if coords_stat.get("lat") is not None else coords_snap.get("lat"),
#             "station_trouvee": bool(d.get("station")),
#             "creneau": st.get("creneau") if st.get("creneau") is not None else d.get("creneau"),
#             "prise_type_ef": st.get("prise_type_ef"),
#             "prise_type_2": st.get("prise_type_2"),
#             "prise_type_combo_ccs": st.get("prise_type_combo_ccs"),
#             "prise_type_chademo": st.get("prise_type_chademo"),
#             "prise_type_autre": st.get("prise_type_autre"),
#         })
#
#     return pd.DataFrame(lignes)
#
#
# if __name__ == "__main__":
#     df_test = charger_donnees_jointes()
#     print(f"Lignes chargées : {len(df_test)} | Enrichies : {df_test['station_trouvee'].sum()}")
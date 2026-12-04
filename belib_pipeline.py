import os
from dotenv import load_dotenv
import pandas as pd
from pymongo import MongoClient
from pymongo.server_api import ServerApi


def charger_donnees_jointes() -> pd.DataFrame:
    load_dotenv()
    uri = os.getenv("URI_CLOUD_MONGODB")
    if not uri:
        raise ValueError("Variable URI_CLOUD_MONGODB introuvable dans le fichier .env")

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

    lignes = []
    for d in docs:
        st = d.get("station") or {}
        coords_snap = d.get("coordonneesxy") or {}
        coords_stat = st.get("coordonneesxy") or {}

        lignes.append({
            "id_pdc": d.get("id_pdc"),
            "statut_pdc_snap": d.get("statut_pdc"),
            "statut_pdc_stat": st.get("statut_pdc"),
            "creneau": d.get("creneau"),
            "snapshot_ts": d.get("snapshot_ts"),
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
            "creneau": st.get("creneau") if st.get("creneau") is not None else d.get("creneau"),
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
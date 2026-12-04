import os
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.server_api import ServerApi

load_dotenv()
uri = os.getenv("URI_CLOUD_MONGODB")

client = MongoClient(uri, server_api=ServerApi("1"))
db = client["belib_db"]

# Affichage des champs de la collection "snapshots" et "statiques" avec leurs chemins complets
def get_all_keys(doc, prefix=""):
    keys = []
    for k, v in doc.items():
        full_key = f"{prefix}.{k}" if prefix else k
        keys.append(full_key)
        if isinstance(v, dict):
            keys.extend(get_all_keys(v, full_key))
    return keys


for col_name in ["snapshots", "statiques"]:
    col = db[col_name]
    print(f"\n=== Collection : {col_name} (nb docs : {col.count_documents({})}) ===")
    doc = col.find_one()
    if doc:
        for champ in get_all_keys(doc):
            print(" -", champ)
    else:
        print("Collection vide")

client.close()


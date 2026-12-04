from pymongo import MongoClient
import os
from dotenv import load_dotenv
from pymongo.server_api import ServerApi

# Chargement des variables d'environnement depuis le fichier .env
load_dotenv()

# Récupération de la variable MONGO_URI
uri = os.getenv("URI_CLOUD_MONGODB")

# Connexion au serveur MongoDB Atlas
client = MongoClient(uri, server_api=ServerApi('1'))

# Vérification de la connexion
client.admin.command("ping")
print("Connexion MongoDB réussie")

# Sélection de la base et la collection statique
db = client["belib_db"]
collection = db["statiques"]


client.close()

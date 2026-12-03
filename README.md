
# Belib' — Diagnostic Opérationnel, Graphe Spatial & Aide à la Décision

Analyse diagnostique, relationnelle et prédictive des points de charge (PDC) **Belib'** (« En service ») afin d'éclairer les décisions d'exploitation et d'infrastructure (création, suppression, report vers une station voisine à `< 400 m`, redimensionnement, maintenance prioritaire).

---

## Objectifs du projet

- **Diagnostiquer l'état et l'usage du parc « En service »** : occupation moyenne, occupation au créneau de pointe (`creneau_pic`), taux de panne et écart de capacité (`nb_pdc`).
- **Analyser la proximité spatiale (`< 400 m`)** : identifier les relais voisins possibles, les doublons potentiels et les zones isolées en tension.
- **Modéliser des profils et des tendances** : segmentation par **K-Means** et exploration par **régression** (`Ridge` / `RandomForestRegressor`) sur les métriques d'usage et de voisinage.
- **Restituer les résultats** : cartographie interactive (`Folium`), requêtes de graphe (`Neo4j`) et support de présentation (`Keynote`).

---

## Architecture & Flux Input / Output

[MongoDB DB (Atlas): statiques + snapshots]
                 │
                 ▼
       [PyCharm : pipeline_belib]
                 │
      ┌──────────┼──────────┐
      ▼          ▼          ▼
 [1..5*.png] [carte.html] [belib_diagnostic_stations.csv]
                             │
                             ▼
                      [Google Drive]
                             │
                             ▼
                      [Google Colab]
                    ┌────────┴────────┐
                    ▼                 ▼
          [Neo4j Aura Graphe]  [ML : K-Means & Régression]
                    │                 │
                    └────────┬────────┘
                             ▼
                      [Keynote Soutenance]

Structure du dépôt:

├── pipeline_belib.py              # Extraction et jointure des données (MongoDB Atlas)
├── belib_charts.py                # Graphiques d'analyse par créneau et arrondissement
├── belib_diagnostic_stations.csv  # Table de diagnostic par station « En service »
├── carte_belib_exploitant.html    # Carte interactive Folium (calques, rayons 400 m, pop-ups)
├── colab_neo4j_injection.ipynb    # Chargement Drive, contraintes et relations PROCHE_DE (< 400 m)
├── colab_ml_clustering_reg.ipynb  # K-Means (coude / silhouette), profils et régressions
└── outputs/                       # Graphiques exportés (1_*.png à 7_*.png) et CSV enrichis

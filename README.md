
# Belib' — Diagnostic Opérationnel, Graphe Spatial & Aide à la Décision

Analyse diagnostique, relationnelle et prédictive des points de charge (PDC) **Belib'** (« En service ») afin d'éclairer les décisions d'exploitation et d'infrastructure (création, suppression, report vers une station voisine à `< 400 m`, redimensionnement, maintenance prioritaire).

---

## Objectifs du projet

- **Diagnostiquer l'état et l'usage du parc « En service »** : occupation moyenne, occupation au créneau de pointe (`creneau_pic`), taux de panne et écart de capacité (`nb_pdc`).
- **Analyser la proximité spatiale (`< 400 m`)** : identifier les relais voisins possibles, les doublons potentiels et les zones isolées en tension.
- **Modéliser des profils et des tendances** : segmentation par **K-Means** et exploration par **régression** (`Ridge` / `RandomForestRegressor`) sur les métriques d'usage et de voisinage.
- **Restituer les résultats** : cartographie interactive (`Folium`), requêtes de graphe (`Neo4j`) et support de présentation.

---

Structure du dépôt:

- pipeline_belib.py: Extraction et jointure des données (MongoDB Atlas)
- belib_charts.py: Graphiques d'analyse par créneau et arrondissement
- belib_diagnostic_stations.csv: Table de diagnostic par station « En service »
- carte_belib_utilisateurs.html: Carte interactive Folium (calques, statuts, pop-ups)
- carte_belib_exploitant.html: Carte interactive Folium (calques, rayons 400 m, pop-ups)
- colab_neo4j_injection.ipynb: Chargement Drive, contraintes et relations PROCHE_DE (< 400 m)
- colab_ml_clustering_reg.ipynb: K-Means, profils et régressions
- outputs: Graphiques exportés (1_*.png à 7_*.png) et CSV enrichis

---

Visuels:

<img width="1437" height="713" alt="Cartographie_exploitant" src="https://github.com/user-attachments/assets/7dbb05a8-2ee5-43c2-bb17-20e6d24cb1db" />

<img width="1500" height="1200" alt="1_heatmap_arrondissement_creneau" src="https://github.com/user-attachments/assets/a458c233-b2b5-4d1e-b4f0-1b933dbc3259" />

<img width="1650" height="975" alt="5_diagnostic_dimensionnement" src="https://github.com/user-attachments/assets/807e5f95-778d-45cd-9a1a-224b49122b95" />

<img width="964" height="546" alt="Clusters" src="https://github.com/user-attachments/assets/8b90688c-916a-416e-b8d8-073beab8522b" />

<img width="1321" height="827" alt="belib_estimation_nouvelle station" src="https://github.com/user-attachments/assets/8aa99b95-15cd-4228-9a1d-0b49b414c1f1" />





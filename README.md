
# Belib' — Analyse temporelle, relationnelle et prédictive 

Analyse diagnostique, temporelle, relationnelle et prédictive des points de charge (PDC) **Belib'** (« En service ») à Paris afin d'éclairer les décisions d'exploitation et d'infrastructure (création, suppression, report vers une station voisine à `< 400 m`, redimensionnement, maintenance prioritaire).

---

## Objectifs du projet

- **Automatiser la collecte** : récupération planifiée de snapshots allégés via **GitHub Actions** vers **MongoDB Atlas** (collecte figée après soutenance).
- **Diagnostiquer l'état et l'usage du parc « En service »** : occupation moyenne, occupation au créneau de pointe (`creneau_pic`), taux de panne, écart de capacité (`nb_pdc`) et distinction **Semaine vs Week-end**.
- **Croiser avec le contexte urbain** : intégration du **trafic routier** (flux/congestion par créneau et rayon de 500 m) et de la **densité de commerces OSM** (`< 400 m`).
- **Analyser la proximité spatiale (`< 400 m`)** : modélisation en graphe sous **Neo4j** (réalisée durant la période d'essai) pour identifier les relais voisins possibles, les doublons potentiels et les zones isolées en tension.
- **Modéliser des profils et des tendances** : segmentation par **K-Means** et prédiction par **régression** (`Ridge` / `RandomForestRegressor`) dans **Google Colab**.
- **Restituer les résultats** : cartographie interactive (`Folium`), base relationnelle **MySQL** (`belib_big_data`, schéma en étoile) et tableau de bord **Power BI** en 3 pages, en appui de la présentation de soutenance.

---

## Sources des données utilisées:

https://opendata.paris.fr/explore/assets/belib-points-de-recharge-pour-vehicules-electriques-donnees-statiques/
https://opendata.paris.fr/explore/assets/belib-points-de-recharge-pour-vehicules-electriques-disponibilite-temps-reel/
https://opendata.paris.fr/explore/assets/comptages-routiers-permanents/
https://www.openstreetmap.fr/donnees/

---

## Structure du dépôt

- `.github/workflows/collecte_belib.yml` : Workflow GitHub Actions pour la collecte automatisée des snapshots
- `collecte_snapshot.py` : Script de collecte allégée (statuts, timestamp, `creneau_affine`, `est_weekend`)
- `belib_pipeline.py` : Extraction, nettoyage et jointure des données (MongoDB Atlas)
- `belib_correlation_commerces.py` : Enrichissement OpenStreetMap (commerces/POI dans un rayon de 400 m)
- `belib_charts.py` / scripts d'analyse : Graphiques par créneau, arrondissement, *Semaine vs Week-end* et trafic routier
- `carte_belib_occupation.html` : Carte interactive Folium (état et taux d'occupation)
- `carte_belib_exploitant.html` : Carte interactive Folium (recommandations, rayons 400 m, pop-ups)
- `colab_neo4j_injection.ipynb` : Chargement Drive, contraintes et relations `PROCHE_DE (< 400 m)` (essai Neo4j)
- `colab_ml_clustering_reg.ipynb` : Clustering K-Means, régressions (`RandomForestRegressor`) et prédictions
- `belib_diagnostic_stations.csv` & exports CSV : Tables agrégées prêtes pour Colab, MySQL (`belib_big_data`) et Power BI
- `outputs/` : Graphiques exportés (`*.png`) et résultats intermédiaires
---

Visuels:

<img width="1800" height="825" alt="1_belib_occ_semaine_vs_weekend" src="https://github.com/user-attachments/assets/a7179705-13ff-462c-b184-bebc1bde00a0" />

<img width="2100" height="825" alt="2_belib_vs_trafic_routier" src="https://github.com/user-attachments/assets/7b95aab7-87e7-43d5-a2bb-64b0b0cc7fc9" />

<img width="1350" height="825" alt="4_croisement_geo_belib_trafic_500m" src="https://github.com/user-attachments/assets/9d6720fa-fade-4591-99b5-bcb119b1993b" />

<img width="1350" height="825" alt="8_correlation_commerces_occupation" src="https://github.com/user-attachments/assets/ed6322fc-2168-4fcb-afb1-c4f705d04dbf" />

<img width="1916" height="1057" alt="Capture carto" src="https://github.com/user-attachments/assets/b3d8b3f2-bff2-4225-a5b8-0114db23293d" />

<img width="1360" height="793" alt="Vue d&#39;ensemble" src="https://github.com/user-attachments/assets/dd08ec5b-5de3-4de8-a7cc-1597ee16ab5a" />

<img width="1374" height="794" alt="Correlation trafic routier" src="https://github.com/user-attachments/assets/b0ece781-90e1-4fb5-b2c5-3ee58719a72e" />

<img width="1325" height="785" alt="Correlation commerces 400m" src="https://github.com/user-attachments/assets/e3ef76f2-17db-43a5-a9f7-0c367e0996ae" />

<img width="1358" height="797" alt="Perf ML" src="https://github.com/user-attachments/assets/02ada351-1fdc-467c-9aed-fc6352de0c0f" />











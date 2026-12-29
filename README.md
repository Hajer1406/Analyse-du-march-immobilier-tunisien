# Analyse du Marché Immobilier Tunisien (Tayara.tn)

Projet d'analyse décisionnelle (Business Intelligence) portant sur le marché immobilier en Tunisie à partir d'annonces collectées sur **Tayara.tn**. Le projet couvre la collecte automatisée des données (web scraping), leur nettoyage/structuration, ainsi que leur visualisation interactive sous **Power BI**.

---

## Aperçu du Tableau de Bord

### Page 1 — Vue Globale & Tendances
![Page 1 - Vue Globale](screenshots/Page1.png)

### Page 2 — Analyse Géographique & Structurelle
![Page 2 - Analyse Géographique](screenshots/Page2.png)

---

## Structure du Projet

```text
.
├── tayara_scraper.py        # Script Python de collecte et nettoyage des annonces
├── tayara_immobilier.csv    # Jeu de données nettoyé (720 annonces, séparateur ';')
├── projet_sid.pbix          # Rapport Power BI Desktop
└── screenshots/
    ├── Page1.png            # Capture de la page 1 du tableau de bord
    └── Page2.png            # Capture de la page 2 du tableau de bord
```

---

## Collecte des Données (`tayara_scraper.py`)

Le script `tayara_scraper.py` extrait les annonces immobilières sur 6 sous-catégories de Tayara.tn :
- Appartements à vendre
- Villas à vendre
- Terrains à vendre
- Appartements à louer
- Maisons à louer
- Bureaux & Commerces

### Prérequis
```bash
pip install requests beautifulsoup4 pandas lxml
```

### Exécution
```bash
python tayara_scraper.py
```

---

## Description du Jeu de Données (`tayara_immobilier.csv`)

Le fichier généré contient **720 annonces** structurées autour de **19 colonnes** :

| Colonne | Description |
| :--- | :--- |
| `id_annonce` | Identifiant unique de l'annonce |
| `date_publication` | Date de publication (`YYYY-MM-DD`) |
| `annee`, `mois`, `mois_nom` | Découpage temporel de la publication |
| `titre` | Titre de l'annonce |
| `categorie` | Sous-catégorie Tayara.tn |
| `type_transaction` | `Vente` ou `Location` |
| `type_bien` | Type de bien (`Appartement`, `Villa`, `Terrain`, `Maison`, `Duplex`, `Studio`, `Bureau`, `Local commercial`) |
| `prix_dt` | Prix en Dinars Tunisiens (DT) |
| `tranche_prix` | Tranche de prix catégorisée |
| `surface_m2` | Surface en m² |
| `tranche_surface` | Tranche de surface catégorisée |
| `prix_m2` | Prix au m² (DT/m²) |
| `nb_pieces` | Nombre de pièces |
| `gouvernorat` | Gouvernorat |
| `ville` | Ville / délégation |
| `description` | Description détaillée de l'annonce |
| `lien` | URL de l'annonce |

---

## Utilisation du Rapport Power BI (`projet_sid.pbix`)

1. Ouvrir `projet_sid.pbix` avec **Power BI Desktop**.
2. Si nécessaire, mettre à jour le chemin de la source de données vers `tayara_immobilier.csv` via **Accueil > Transformer les données > Paramètres de la source de données**.
3. Cliquer sur **Actualiser** pour recharger les données.

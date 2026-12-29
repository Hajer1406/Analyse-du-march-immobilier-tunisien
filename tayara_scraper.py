"""
=============================================================
  SCRAPER IMMOBILIER - TAYARA.TN
  Auteur  : Projet PowerBI - Analyse Immobilière Tunisie
  Version : 2.0  |  Cible : 500+ annonces nettoyées
  Dépendances : pip install requests beautifulsoup4 pandas lxml
=============================================================
"""

import requests
from bs4 import BeautifulSoup
import pandas as pd
import time
import random
import json
import re
import logging
from datetime import datetime, date
from pathlib import Path

# ─────────────────────────────────────────────────────────────
# CONFIGURATION
# ─────────────────────────────────────────────────────────────
OUTPUT_CSV   = "tayara_immobilier.csv"
TARGET_ADS   = 550          # objectif lignes après nettoyage
MAX_PAGES    = 35           # pages à parcourir (~20 annonces/page)
DELAY_MIN    = 1.8          # délai min entre requêtes (secondes)
DELAY_MAX    = 3.5          # délai max entre requêtes (secondes)
LOG_FILE     = "scraper.log"

# Sous-catégories immobilières à scrapper
CATEGORIES = {
    "Appartements à vendre"   : "https://www.tayara.tn/ads/c/Immobilier/appartements-vente/",
    "Villas à vendre"         : "https://www.tayara.tn/ads/c/Immobilier/villas-vente/",
    "Terrains à vendre"       : "https://www.tayara.tn/ads/c/Immobilier/terrains/",
    "Appartements à louer"    : "https://www.tayara.tn/ads/c/Immobilier/appartements-location/",
    "Maisons à louer"         : "https://www.tayara.tn/ads/c/Immobilier/maisons-villas-location/",
    "Bureaux & Commerces"     : "https://www.tayara.tn/ads/c/Immobilier/bureaux-commerces/",
}

# ─────────────────────────────────────────────────────────────
# LOGGING
# ─────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    handlers=[logging.FileHandler(LOG_FILE, encoding="utf-8"),
              logging.StreamHandler()]
)
log = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────
# HEADERS HTTP  (rotation pour éviter blocage)
# ─────────────────────────────────────────────────────────────
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/121.0",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36",
]

def get_headers():
    return {
        "User-Agent"      : random.choice(USER_AGENTS),
        "Accept"          : "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language" : "fr-FR,fr;q=0.9,ar-TN;q=0.8,en;q=0.7",
        "Accept-Encoding" : "gzip, deflate, br",
        "Connection"      : "keep-alive",
        "Referer"         : "https://www.tayara.tn/",
        "DNT"             : "1",
    }

# ─────────────────────────────────────────────────────────────
# UTILITAIRES
# ─────────────────────────────────────────────────────────────
def clean_price(raw: str) -> float | None:
    """Extrait le prix numérique depuis une chaîne brute."""
    if not raw:
        return None
    digits = re.sub(r"[^\d]", "", str(raw))
    return float(digits) if digits else None

def clean_surface(raw: str) -> float | None:
    """Extrait la surface en m²."""
    if not raw:
        return None
    m = re.search(r"(\d+[\.,]?\d*)\s*m", str(raw), re.IGNORECASE)
    if m:
        return float(m.group(1).replace(",", "."))
    return None

def clean_rooms(raw: str) -> int | None:
    """Extrait le nombre de pièces."""
    if not raw:
        return None
    m = re.search(r"(\d+)", str(raw))
    return int(m.group(1)) if m else None

def parse_date(raw: str) -> str:
    """Normalise la date de publication au format YYYY-MM-DD."""
    if not raw:
        return str(date.today())
    raw = raw.strip()
    # Tayara affiche parfois "il y a 2 jours", "Aujourd'hui", etc.
    today = date.today()
    if re.search(r"aujourd", raw, re.I):
        return str(today)
    m = re.search(r"il y a (\d+) jour", raw, re.I)
    if m:
        from datetime import timedelta
        return str(today - timedelta(days=int(m.group(1))))
    # Tenter de parser une date explicite
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return str(datetime.strptime(raw, fmt).date())
        except ValueError:
            continue
    return str(today)

# ─────────────────────────────────────────────────────────────
# SCRAPING D'UNE PAGE DE LISTE
# ─────────────────────────────────────────────────────────────
def scrape_listing_page(url: str, categorie: str, session: requests.Session) -> list[dict]:
    """Scrape une page de liste Tayara et retourne les annonces brutes."""
    ads = []
    try:
        resp = session.get(url, headers=get_headers(), timeout=15)
        resp.raise_for_status()
    except requests.RequestException as e:
        log.warning(f"Erreur requête {url}: {e}")
        return ads

    soup = BeautifulSoup(resp.text, "lxml")

    # ── Sélecteurs CSS Tayara (à adapter si le site change de structure) ──
    # Les cartes d'annonces sont dans des <article> ou <div data-testid="ad-card">
    cards = (
        soup.select("article[data-id]") or
        soup.select("div[data-testid='ad-card']") or
        soup.select(".AdCard") or
        soup.select("li.AdCard") or
        soup.select("div.AdCard_adCard__") or
        soup.select("[class*='adCard']")
    )

    if not cards:
        # Fallback : chercher les blocs JSON embarqués (Next.js / React)
        script_tags = soup.find_all("script", {"id": "__NEXT_DATA__"})
        if script_tags:
            try:
                data = json.loads(script_tags[0].string)
                items = (data.get("props", {})
                             .get("pageProps", {})
                             .get("ads", []))
                for item in items:
                    ads.append(_extract_from_json(item, categorie))
            except (json.JSONDecodeError, KeyError):
                pass
        log.warning(f"Aucune carte trouvée sur {url} (structure inconnue)")
        return ads

    for card in cards:
        ad = _extract_from_card(card, categorie)
        if ad:
            ads.append(ad)

    log.info(f"  → {len(ads)} annonces extraites de {url}")
    return ads


def _extract_from_card(card, categorie: str) -> dict | None:
    """Extrait les champs depuis une carte HTML."""
    try:
        titre = (card.select_one("[class*='title']") or
                 card.select_one("h2") or
                 card.select_one("h3"))
        titre_txt = titre.get_text(strip=True) if titre else ""

        prix_el = (card.select_one("[class*='price']") or
                   card.select_one("[class*='Price']"))
        prix_txt = prix_el.get_text(strip=True) if prix_el else ""

        lieu_el = (card.select_one("[class*='location']") or
                   card.select_one("[class*='Location']") or
                   card.select_one("[class*='place']"))
        lieu_txt = lieu_el.get_text(strip=True) if lieu_el else ""

        date_el = (card.select_one("[class*='date']") or
                   card.select_one("time"))
        date_txt = date_el.get_text(strip=True) if date_el else ""

        desc_el = card.select_one("[class*='desc']") or card.select_one("p")
        desc_txt = desc_el.get_text(strip=True)[:300] if desc_el else ""

        # Lien vers l'annonce
        link_el = card.select_one("a[href]")
        lien = ("https://www.tayara.tn" + link_el["href"]
                if link_el and link_el["href"].startswith("/") else "")

        # Attributs spécifiques immobilier (surface, pièces, …)
        surface_txt = ""
        pieces_txt  = ""
        for span in card.select("[class*='attr'], [class*='spec'], [class*='detail']"):
            txt = span.get_text(strip=True)
            if "m²" in txt or "m2" in txt.lower():
                surface_txt = txt
            elif re.search(r"pièce|chambre|room", txt, re.I):
                pieces_txt = txt

        if not titre_txt:
            return None

        return {
            "titre"       : titre_txt,
            "categorie"   : categorie,
            "prix_brut"   : prix_txt,
            "lieu_brut"   : lieu_txt,
            "surface_brut": surface_txt,
            "pieces_brut" : pieces_txt,
            "date_brut"   : date_txt,
            "description" : desc_txt,
            "lien"        : lien,
        }
    except Exception as e:
        log.debug(f"Erreur extraction carte: {e}")
        return None


def _extract_from_json(item: dict, categorie: str) -> dict:
    """Extrait depuis un bloc JSON Next.js."""
    return {
        "titre"       : item.get("title", ""),
        "categorie"   : categorie,
        "prix_brut"   : str(item.get("price", "")),
        "lieu_brut"   : item.get("location", {}).get("name", "") if isinstance(item.get("location"), dict) else str(item.get("location", "")),
        "surface_brut": str(item.get("params", {}).get("surface", "")),
        "pieces_brut" : str(item.get("params", {}).get("rooms", "")),
        "date_brut"   : str(item.get("createdAt", "")),
        "description" : str(item.get("description", ""))[:300],
        "lien"        : "https://www.tayara.tn/item/" + str(item.get("id", "")),
    }

# ─────────────────────────────────────────────────────────────
# BOUCLE PRINCIPALE
# ─────────────────────────────────────────────────────────────
def run_scraper() -> pd.DataFrame:
    session = requests.Session()
    all_raw = []

    for cat_name, base_url in CATEGORIES.items():
        log.info(f"\n{'─'*55}")
        log.info(f"CATÉGORIE : {cat_name}")
        log.info(f"{'─'*55}")

        for page in range(1, MAX_PAGES + 1):
            url = f"{base_url}?page={page}"
            log.info(f"  Page {page:02d} → {url}")
            ads = scrape_listing_page(url, cat_name, session)
            all_raw.extend(ads)

            # Stop si page vide
            if not ads:
                log.info(f"  Page {page} vide → passage à la catégorie suivante")
                break

            # Pause polie
            time.sleep(random.uniform(DELAY_MIN, DELAY_MAX))

            if len(all_raw) >= TARGET_ADS:
                log.info("Objectif atteint, arrêt anticipé.")
                break

        if len(all_raw) >= TARGET_ADS:
            break

    log.info(f"\nTotal brut collecté : {len(all_raw)} annonces")
    return pd.DataFrame(all_raw)


# ─────────────────────────────────────────────────────────────
# NETTOYAGE & ENRICHISSEMENT
# ─────────────────────────────────────────────────────────────
GOUVERNORATS = {
    "tunis": "Tunis", "la marsa": "Tunis", "la soukra": "Tunis",
    "ariana": "Ariana", "raoued": "Ariana", "mnihla": "Ariana",
    "ben arous": "Ben Arous", "rades": "Ben Arous", "hammam lif": "Ben Arous",
    "manouba": "Manouba", "mornaguia": "Manouba",
    "nabeul": "Nabeul", "hammamet": "Nabeul", "kelibia": "Nabeul",
    "sousse": "Sousse", "msaken": "Sousse", "kalaa": "Sousse",
    "monastir": "Monastir", "ksar hellal": "Monastir",
    "mahdia": "Mahdia", "ksour essaf": "Mahdia",
    "sfax": "Sfax", "sakiet ezzit": "Sfax",
    "gabes": "Gabès", "ghannouch": "Gabès",
    "bizerte": "Bizerte", "menzel bourguiba": "Bizerte",
    "beja": "Béja", "nefza": "Béja",
    "jendouba": "Jendouba", "ain draham": "Jendouba",
    "kef": "Le Kef", "dahmani": "Le Kef",
    "siliana": "Siliana",
    "kairouan": "Kairouan", "haffouz": "Kairouan",
    "kasserine": "Kasserine", "sbeitla": "Kasserine",
    "sidi bouzid": "Sidi Bouzid",
    "gafsa": "Gafsa", "moulares": "Gafsa",
    "tozeur": "Tozeur", "nefta": "Tozeur",
    "kebili": "Kébili", "douz": "Kébili",
    "medenine": "Médenine", "zarzis": "Médenine", "djerba": "Médenine",
    "tataouine": "Tataouine",
}

def extract_gouvernorat(lieu: str) -> str:
    if not lieu:
        return "Non précisé"
    lieu_low = lieu.lower()
    for key, gov in GOUVERNORATS.items():
        if key in lieu_low:
            return gov
    return "Non précisé"

def extract_ville(lieu: str) -> str:
    if not lieu:
        return "Non précisée"
    parts = [p.strip() for p in re.split(r"[,\-|/]", lieu) if p.strip()]
    return parts[0].title() if parts else "Non précisée"

def infer_type_transaction(categorie: str, titre: str) -> str:
    txt = (categorie + " " + titre).lower()
    if "louer" in txt or "location" in txt:
        return "Location"
    if "vendre" in txt or "vente" in txt:
        return "Vente"
    return "Non précisé"

def infer_type_bien(categorie: str, titre: str) -> str:
    txt = (categorie + " " + titre).lower()
    mapping = {
        "appartement": "Appartement",
        "villa"       : "Villa",
        "terrain"     : "Terrain",
        "bureau"      : "Bureau",
        "commerce"    : "Local commercial",
        "maison"      : "Maison",
        "studio"      : "Studio",
        "duplex"      : "Duplex",
        "ferme"       : "Ferme",
    }
    for kw, val in mapping.items():
        if kw in txt:
            return val
    return "Autre"

def categorize_prix(prix: float | None, transaction: str) -> str:
    if prix is None:
        return "Non précisé"
    if transaction == "Location":
        if prix < 500:   return "< 500 DT/mois"
        if prix < 1000:  return "500–1 000 DT/mois"
        if prix < 2000:  return "1 000–2 000 DT/mois"
        return "> 2 000 DT/mois"
    else:
        if prix < 100_000:  return "< 100 000 DT"
        if prix < 300_000:  return "100K–300K DT"
        if prix < 600_000:  return "300K–600K DT"
        if prix < 1_000_000: return "600K–1M DT"
        return "> 1M DT"

def categorize_surface(surf: float | None) -> str:
    if surf is None:
        return "Non précisée"
    if surf < 50:   return "< 50 m²"
    if surf < 100:  return "50–100 m²"
    if surf < 200:  return "100–200 m²"
    if surf < 500:  return "200–500 m²"
    return "> 500 m²"

def clean_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df

    # ── Parsing ──────────────────────────────────────────────
    df["prix_dt"]   = df["prix_brut"].apply(clean_price)
    df["surface_m2"]= df["surface_brut"].apply(clean_surface)
    df["nb_pieces"] = df["pieces_brut"].apply(clean_rooms)
    df["date_publication"] = df["date_brut"].apply(parse_date)

    # ── Enrichissement géographique ──────────────────────────
    df["gouvernorat"] = df["lieu_brut"].apply(extract_gouvernorat)
    df["ville"]       = df["lieu_brut"].apply(extract_ville)

    # ── Enrichissement métier ────────────────────────────────
    df["type_transaction"] = df.apply(
        lambda r: infer_type_transaction(r["categorie"], r["titre"]), axis=1)
    df["type_bien"] = df.apply(
        lambda r: infer_type_bien(r["categorie"], r["titre"]), axis=1)

    # ── Tranche prix & surface ───────────────────────────────
    df["tranche_prix"]    = df.apply(
        lambda r: categorize_prix(r["prix_dt"], r["type_transaction"]), axis=1)
    df["tranche_surface"] = df["surface_m2"].apply(categorize_surface)

    # ── Prix / m² (ventes uniquement) ───────────────────────
    mask = (df["type_transaction"] == "Vente") & df["prix_dt"].notna() & df["surface_m2"].notna() & (df["surface_m2"] > 0)
    df["prix_m2"] = None
    df.loc[mask, "prix_m2"] = (df.loc[mask, "prix_dt"] / df.loc[mask, "surface_m2"]).round(0)
    df["prix_m2"] = pd.to_numeric(df["prix_m2"], errors="coerce")

    # ── Colonne annee / mois ─────────────────────────────────
    df["date_publication"] = pd.to_datetime(df["date_publication"], errors="coerce")
    df["annee"]  = df["date_publication"].dt.year
    df["mois"]   = df["date_publication"].dt.month
    df["mois_nom"] = df["date_publication"].dt.strftime("%B")

    # ── Filtres qualité ──────────────────────────────────────
    df = df[df["titre"].str.len() >= 5]           # titre trop court → bruit
    df = df[df["prix_dt"].isna() | (df["prix_dt"] > 0)]  # prix = 0 aberrant

    # ── Suppression doublons ─────────────────────────────────
    df.drop_duplicates(subset=["titre", "prix_dt", "lieu_brut"], inplace=True)

    # ── Colonnes finales ordonnées ───────────────────────────
    cols = [
        "date_publication", "annee", "mois", "mois_nom",
        "titre", "categorie", "type_transaction", "type_bien",
        "prix_dt", "tranche_prix",
        "surface_m2", "tranche_surface", "prix_m2",
        "nb_pieces",
        "gouvernorat", "ville",
        "description", "lien",
    ]
    df = df[[c for c in cols if c in df.columns]]
    df.sort_values("date_publication", ascending=False, inplace=True)
    df.reset_index(drop=True, inplace=True)

    # ── Log qualité ──────────────────────────────────────────
    log.info(f"Lignes après nettoyage   : {len(df)}")
    log.info(f"Prix renseigné           : {df['prix_dt'].notna().sum()}")
    log.info(f"Surface renseignée       : {df['surface_m2'].notna().sum()}")
    log.info(f"Répartition transactions :\n{df['type_transaction'].value_counts().to_string()}")
    log.info(f"Top gouvernorats :\n{df['gouvernorat'].value_counts().head(8).to_string()}")

    return df

# ─────────────────────────────────────────────────────────────
# EXPORT
# ─────────────────────────────────────────────────────────────
def export_csv(df: pd.DataFrame, path: str):
    df.to_csv(path, index=False, encoding="utf-8-sig", sep=";")
    log.info(f"\n✅  CSV exporté → {path}  ({len(df)} lignes)")

# ─────────────────────────────────────────────────────────────
# POINT D'ENTRÉE
# ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    log.info("=" * 55)
    log.info("  SCRAPER IMMOBILIER TAYARA.TN  —  DÉMARRAGE")
    log.info(f"  Date : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    log.info("=" * 55)

    raw_df  = run_scraper()

    if raw_df.empty:
        log.error("Aucune donnée collectée. Vérifiez la connexion ou la structure du site.")
    else:
        clean_df = clean_dataframe(raw_df)
        export_csv(clean_df, OUTPUT_CSV)
        print(f"\n{'═'*55}")
        print(f"  SUCCÈS — {len(clean_df)} annonces exportées dans {OUTPUT_CSV}")
        print(f"{'═'*55}")

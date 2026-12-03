#!/usr/bin/env python3
"""Constitue le palmarès détaillé des archers de la Compagnie d'archers de
Pontoise à partir de relevés faits à la main sur l'espace licencié FFTA.

La FFTA interdit les requêtes automatisées sur son extranet : ce script ne
fait aucune requête réseau. Les palmarès sont consultés à la main dans le
navigateur (« Consulter un palmarès »), puis déposés dans un dossier
d'import sous l'une des deux formes suivantes :

- fichier JSON produit par l'assistant (bookmarklet/palmares_ffta.user.js)
  ou par le bookmarklet ; ils sont aussi repris dans les dossiers de
  téléchargement du navigateur (releves.dossiers_telechargement) ;
- page enregistrée depuis le navigateur (Ctrl+S, fichier .html).

Étapes :
    1. import : chaque relevé du dossier d'import est identifié (licence,
       saison), contrôlé puis fusionné dans l'historique .cache_ffta/ ; le
       fichier traité est déplacé dans <imports>/traites/ ;
    2. exports : detail_pontoise.csv (et, sur demande, sa version YAML) puis
       le site statique site/ (voir generer_site.py) ;
    3. liste de travail : liste_travail.yaml, les archers et saisons à
       consulter à la main, selon la date du dernier relevé.

Usage:
    python3 palmares_pontoise.py --liste                # importe, puis liste à consulter
    python3 palmares_pontoise.py --liste --saison 2027
    python3 palmares_pontoise.py                        # importe, CSV, site et liste
    python3 palmares_pontoise.py --imports ~/Téléchargements
    python3 palmares_pontoise.py --sans-site --out-detail-yaml detail_pontoise.yaml
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import re
import shutil
from collections import Counter
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml
from bs4 import BeautifulSoup, Tag

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(message)s",
)
logger = logging.getLogger("palmares_pontoise")

CACHE_DIR = Path(".cache_ffta")
INDEX_RELEVES = CACHE_DIR / "releves.yaml"
# Format of the files written by the bookmarklet (bookmarklet/extraire_palmares.js)
FORMAT_JSON = "palmares-ffta/1"
CAPTCHA_MARKERS = ("captcha-container", "altcha-widget")
LOGIN_MARKER = "Utilisez vos identifiants"
# Pictogrammes placés par la FFTA devant les championnats et coupes de France.
PICTOS_CHAMPIONNAT_FRANCE = {"France.gif", "Coupe-fr.png"}
RE_LICENCE = re.compile(r"^\d{7}[A-Z]$")
RE_SAISON = re.compile(r"^\d{4}$")
# Name given by the browser to a file downloaded by the bookmarklet or the
# userscript, possibly with a " (1)" suffix added on duplicates
RE_FICHIER_TELECHARGE = re.compile(r"^\d{7}[A-Z]_\d{4}(?: ?\(\d+\))?\.json$")
RE_TITRE = re.compile(r"Palmarès de (?P<nom>.+?) \((?P<licence>\d{7}[A-Z])\)")
CHAMPS_LIGNE = (
    "discipline",
    "sous_categorie",
    "categorie_officielle",
    "date",
    "concours",
    "place",
    "points",
    "resultat_id",
    "championnat_france",
)


class ReleveInvalide(Exception):
    """Un fichier déposé n'est pas un relevé de palmarès exploitable."""


@dataclass
class ArcherRef:
    """Un archer du club licencié une saison donnée."""

    nom: str
    licence: str


@dataclass
class CompetitionResult:
    """Une ligne de performance individuelle à un concours donné."""

    archer_nom: str
    archer_licence: str
    saison: str
    discipline: str
    sous_categorie: str
    categorie_officielle: bool
    date: str
    concours: str
    place: str
    points: str
    resultat_id: str
    championnat_france: bool = False  # pictogramme FFTA (drapeau ou coupe de France)


@dataclass
class Releve:
    """Un relevé (archer, saison) conservé dans l'historique .cache_ffta/."""

    licence: str
    saison: str
    date: datetime
    fichier: str  # nom du fichier dans CACHE_DIR (.html ou .json)

    @property
    def cle(self) -> str:
        return f"{self.licence}_{self.saison}"


@dataclass
class ReleveDepose:
    """Un relevé trouvé dans le dossier d'import, déjà analysé."""

    source: Path
    releve: Releve
    contenu: str  # text written as is into CACHE_DIR
    nb_lignes: int


@dataclass
class ReglesReleve:
    """Règles de la liste de travail (clé ``releves`` de membres.yaml)."""

    frequence_jours: int = 7
    delai_cloture_jours: int = 30
    saison_en_cours: str | None = None
    dossiers_telechargement: tuple[Path, ...] = ()


# --- Configuration ------------------------------------------------------------


def _lire_yaml(chemin: Path) -> dict[str, Any]:
    return yaml.safe_load(chemin.read_text(encoding="utf-8")) or {}


def _archers(liste: Any, origine: str) -> list[ArcherRef]:
    if not isinstance(liste, list):
        raise SystemExit(f"{origine} : liste d'archers (nom, licence) attendue.")
    return [ArcherRef(nom=str(item["nom"]), licence=str(item["licence"]).upper()) for item in liste]


def load_membership(config_path: Path, dossier: Path) -> dict[str, list[ArcherRef]]:
    """Charge les archers de chaque saison.

    Un fichier par saison dans ``dossier`` (``membres/2026.yaml``), qui
    contient la liste des licenciés :

        - nom: "BARRE Guillaume"
          licence: "0693361D"

    L'ancienne clé ``archers_par_saison`` de membres.yaml reste lue, mais une
    saison ne doit être décrite qu'à un seul endroit.
    """
    membership: dict[str, list[ArcherRef]] = {
        str(saison): _archers(archers, f"{config_path} saison {saison}")
        for saison, archers in (_lire_yaml(config_path).get("archers_par_saison") or {}).items()
    }
    fichiers = sorted(dossier.glob("*.yaml")) if dossier.is_dir() else []
    for fichier in fichiers:
        if not RE_SAISON.match(fichier.stem):
            logger.warning("Ignoré : %s (nom attendu : <saison>.yaml)", fichier)
            continue
        if fichier.stem in membership:
            raise SystemExit(f"Saison {fichier.stem} décrite à la fois dans {config_path} et dans {fichier}.")
        membership[fichier.stem] = _archers(yaml.safe_load(fichier.read_text(encoding="utf-8")) or [], str(fichier))
    if not membership:
        raise SystemExit(f"Aucun archer : ni fichier {dossier}/<saison>.yaml, ni clé archers_par_saison.")
    membership = dict(sorted(membership.items()))
    total_combos = sum(len(archers) for archers in membership.values())
    logger.info("%d saisons, %d combinaisons archer/saison", len(membership), total_combos)
    return membership


def lire_regles(config_path: Path) -> ReglesReleve:
    """Lit la clé optionnelle ``releves`` de membres.yaml."""
    bloc = _lire_yaml(config_path).get("releves") or {}
    regles = ReglesReleve(
        frequence_jours=int(bloc.get("frequence_jours", ReglesReleve.frequence_jours)),
        delai_cloture_jours=int(bloc.get("delai_cloture_jours", ReglesReleve.delai_cloture_jours)),
        saison_en_cours=str(bloc["saison_en_cours"]) if bloc.get("saison_en_cours") else None,
        dossiers_telechargement=tuple(Path(str(d)).expanduser() for d in bloc.get("dossiers_telechargement") or []),
    )
    if regles.frequence_jours < 1 or regles.delai_cloture_jours < 0:
        raise SystemExit("membres.yaml : releves.frequence_jours >= 1 et releves.delai_cloture_jours >= 0 attendus.")
    return regles


def saison_ffta(jour: date) -> str:
    """Saison sportive FFTA d'une date : la saison N va du 1er septembre N-1 au 31 août N."""
    return str(jour.year + 1 if jour.month >= 9 else jour.year)


def fin_saison(saison: str) -> date:
    return date(int(saison), 8, 31)


# --- Analyse des pages et des fichiers du bookmarklet ------------------------


def _clean_text(tag: Tag | None) -> str:
    return tag.get_text(strip=True) if tag is not None else ""


def _decoder(brut: bytes) -> str:
    try:
        return brut.decode("utf-8")
    except UnicodeDecodeError:
        return brut.decode("cp1252")


def _est_captcha(page_html: str) -> bool:
    return any(marker in page_html for marker in CAPTCHA_MARKERS)


def identifier_page(page_html: str) -> tuple[str, str]:
    """Retourne ``(licence, saison)`` d'une page « Consulter un palmarès » enregistrée."""
    if _est_captcha(page_html):
        raise ReleveInvalide("page de vérification de sécurité (captcha), pas un palmarès")
    if LOGIN_MARKER in page_html:
        raise ReleveInvalide("page de connexion, pas un palmarès (session expirée ?)")
    soup = BeautifulSoup(page_html, "html.parser")
    titre = RE_TITRE.search(_clean_text(soup.select_one("h5.mxgt")))
    if titre is None:
        raise ReleveInvalide("titre « Palmarès de NOM (licence) » introuvable")
    # The "selected" attribute is the season sent to the server, even if the
    # select was changed afterwards in the browser
    option = soup.select_one("#SaisonAnnee option[selected]")
    saison = str(option.get("value", "")) if option is not None else ""
    if not RE_SAISON.match(saison):
        raise ReleveInvalide("saison consultée introuvable")
    return titre.group("licence"), saison


def parse_palmares(page_html: str, archer: ArcherRef, saison: str) -> Iterator[CompetitionResult]:
    """Parcourt le HTML d'un palmarès et produit une ligne par performance.

    La page peut contenir deux tableaux ``table.crh`` : un pour les
    catégories officielles, un pour les non-officielles. On les traite de
    la même façon, en ne retenant que le drapeau categorie_officielle.
    Le bookmarklet applique la même analyse dans le navigateur.
    """
    soup = BeautifulSoup(page_html, "html.parser")
    for table in soup.select("table.crh"):
        header_text = _clean_text(table.select_one("thead"))
        # "Catégories non-officielles": hyphen in the page, any separator accepted
        categorie_officielle = re.search(r"non.officielle", header_text, re.IGNORECASE) is None

        discipline = ""
        sous_categorie = ""
        for row in table.select("tbody tr"):
            classes = row.get("class") or []

            header_cell = row.find("h3")
            if header_cell is not None:
                discipline = _clean_text(header_cell)
                continue

            if "clmt" in classes:
                link = row.find("a")
                sous_categorie = _clean_text(link)
                continue

            if "epRow" in classes:
                cells = row.find_all("td")
                if len(cells) < 3:
                    continue
                # Certaines lignes (Beursault récent, anciennes saisons) n'ont
                # pas de colonne « place » : date, concours, points.
                date_match = re.search(r"\d{2}/\d{2}/\d{4}", _clean_text(cells[0]))
                date_texte = date_match.group(0) if date_match else _clean_text(cells[0])
                concours = _clean_text(cells[1])
                place = _clean_text(cells[2]) if len(cells) >= 4 else ""
                points_texte = _clean_text(cells[-1] if len(cells) < 4 else cells[3])
                pictos = {img.get("src", "").rsplit("/", 1)[-1] for img in cells[0].find_all("img")}
                points_match = re.search(r"\d+", points_texte)
                points = points_match.group(0) if points_match else points_texte
                resultat_id = row.get("data-rid", "")

                yield CompetitionResult(
                    archer_nom=archer.nom,
                    archer_licence=archer.licence,
                    saison=saison,
                    discipline=discipline,
                    sous_categorie=sous_categorie,
                    categorie_officielle=categorie_officielle,
                    date=date_texte,
                    concours=concours,
                    place=place,
                    points=points,
                    resultat_id=str(resultat_id),
                    championnat_france=bool(pictos & PICTOS_CHAMPIONNAT_FRANCE),
                )


def _date_iso(valeur: Any) -> datetime:
    texte = str(valeur).strip().replace("Z", "+00:00")  # fromisoformat() < 3.11 ignores "Z"
    try:
        moment = datetime.fromisoformat(texte)
    except ValueError as exc:
        raise ReleveInvalide(f"date d'extraction invalide : {valeur!r}") from exc
    return moment.astimezone()


def valider_json(data: Any) -> tuple[str, str, datetime, list[dict[str, Any]]]:
    """Contrôle un relevé du bookmarklet ; retourne ``(licence, saison, extrait_le, lignes)``."""
    if not isinstance(data, dict) or data.get("format") != FORMAT_JSON:
        raise ReleveInvalide(f"format attendu : {FORMAT_JSON}")
    licence = str(data.get("licence", "")).upper()
    saison = str(data.get("saison", ""))
    if not RE_LICENCE.match(licence) or not RE_SAISON.match(saison):
        raise ReleveInvalide(f"licence ou saison invalide : {licence!r} / {saison!r}")
    lignes = data.get("lignes")
    if not isinstance(lignes, list) or not all(isinstance(ligne, dict) for ligne in lignes):
        raise ReleveInvalide("liste « lignes » absente ou invalide")
    for numero, ligne in enumerate(lignes, start=1):
        manquants = [champ for champ in CHAMPS_LIGNE if champ not in ligne]
        if manquants:
            raise ReleveInvalide(f"ligne {numero} : champs manquants {manquants}")
    return licence, saison, _date_iso(data.get("extrait_le", "")), lignes


def lignes_json(lignes: list[dict[str, Any]], archer: ArcherRef, saison: str) -> Iterator[CompetitionResult]:
    for ligne in lignes:
        yield CompetitionResult(
            archer_nom=archer.nom,
            archer_licence=archer.licence,
            saison=saison,
            discipline=str(ligne["discipline"]),
            sous_categorie=str(ligne["sous_categorie"]),
            categorie_officielle=bool(ligne["categorie_officielle"]),
            date=str(ligne["date"]),
            concours=str(ligne["concours"]),
            place=str(ligne["place"]),
            points=str(ligne["points"]),
            resultat_id=str(ligne["resultat_id"]),
            championnat_france=bool(ligne["championnat_france"]),
        )


def lire_contenu(contenu: str, suffixe: str, archer: ArcherRef, saison: str) -> list[CompetitionResult]:
    """Performances d'un relevé, quelle que soit sa forme (page HTML ou JSON du bookmarklet)."""
    if suffixe == ".json":
        _, _, _, lignes = valider_json(json.loads(contenu))
        return list(lignes_json(lignes, archer, saison))
    return list(parse_palmares(contenu, archer, saison))


# --- Historique .cache_ffta/ -------------------------------------------------


def charger_index() -> dict[str, Releve]:
    """Index des relevés : quel fichier de .cache_ffta/ fait foi, et de quand il date."""
    if not INDEX_RELEVES.exists():
        return {}
    index: dict[str, Releve] = {}
    for cle, entree in (_lire_yaml(INDEX_RELEVES).get("releves") or {}).items():
        licence, saison = str(cle).split("_", 1)
        index[str(cle)] = Releve(licence, saison, _date_iso(entree["date"]), str(entree["fichier"]))
    return index


def ecrire_index(index: dict[str, Releve]) -> None:
    contenu = {
        "releves": {
            cle: {"date": releve.date.isoformat(timespec="seconds"), "fichier": releve.fichier}
            for cle, releve in sorted(index.items())
        }
    }
    entete = "# Index des relevés de .cache_ffta/, tenu par palmares_pontoise.py : ne pas modifier à la main.\n---\n"
    INDEX_RELEVES.write_text(
        entete + yaml.safe_dump(contenu, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )


def releve_existant(licence: str, saison: str, index: dict[str, Releve]) -> Releve | None:
    """Relevé faisant foi pour (licence, saison), ou None.

    Les pages téléchargées avant l'import hors ligne n'ont pas d'entrée dans
    l'index : la date de modification du fichier sert alors de date de relevé.
    """
    releve = index.get(f"{licence}_{saison}")
    if releve is not None and (CACHE_DIR / releve.fichier).exists():
        return releve
    ancien = CACHE_DIR / f"{licence}_{saison}.html"
    if ancien.exists() and not _est_captcha(ancien.read_text(encoding="utf-8")):
        moment = datetime.fromtimestamp(ancien.stat().st_mtime).astimezone()
        return Releve(licence, saison, moment, ancien.name)
    return None


def lire_releve(releve: Releve, archer: ArcherRef) -> list[CompetitionResult]:
    chemin = CACHE_DIR / releve.fichier
    return lire_contenu(chemin.read_text(encoding="utf-8"), chemin.suffix, archer, releve.saison)


# --- Import du dossier de dépôt ------------------------------------------------


def analyser_depot(chemin: Path) -> ReleveDepose:
    """Identifie et contrôle un fichier déposé (page HTML ou JSON du bookmarklet)."""
    contenu = _decoder(chemin.read_bytes())
    anonyme = ArcherRef(nom="", licence="")
    if chemin.suffix.lower() == ".json":
        try:
            data = json.loads(contenu)
        except json.JSONDecodeError as exc:
            raise ReleveInvalide(f"JSON illisible : {exc}") from exc
        licence, saison, moment, lignes = valider_json(data)
        suffixe = ".json"
        nb_lignes = len(lignes)
    else:
        licence, saison = identifier_page(contenu)
        # The browser sets the file date when the page is saved
        moment = datetime.fromtimestamp(chemin.stat().st_mtime).astimezone()
        suffixe = ".html"
        nb_lignes = len(list(parse_palmares(contenu, anonyme, saison)))
    releve = Releve(licence, saison, moment, f"{licence}_{saison}{suffixe}")
    return ReleveDepose(source=chemin, releve=releve, contenu=contenu, nb_lignes=nb_lignes)


def _archiver(source: Path, dossier_traites: Path) -> None:
    dossier_traites.mkdir(parents=True, exist_ok=True)
    cible = dossier_traites / source.name
    if cible.exists():
        cible = dossier_traites / f"{source.stem}_{datetime.now():%Y%m%d-%H%M%S}{source.suffix}"
    shutil.move(str(source), str(cible))


def fichiers_a_importer(dossier: Path, telechargements: tuple[Path, ...]) -> list[Path]:
    """Relevés à importer.

    Dans ``dossier`` (imports/), toutes les pages .html et tous les JSON ; dans
    les dossiers de téléchargement du navigateur, seulement les JSON nommés
    ``LICENCE_SAISON.json`` par le bookmarklet ou l'assistant.
    """
    fichiers = []
    if dossier.is_dir():
        fichiers += [
            chemin
            for chemin in dossier.iterdir()
            if chemin.is_file() and chemin.suffix.lower() in {".json", ".html", ".htm"}
        ]
    for telechargement in telechargements:
        if telechargement.is_dir():
            fichiers += [
                chemin
                for chemin in telechargement.iterdir()
                if chemin.is_file() and RE_FICHIER_TELECHARGE.match(chemin.name)
            ]
    return sorted(fichiers)


def importer(
    fichiers: list[Path],
    traites: Path,
    index: dict[str, Releve],
    membership: dict[str, list[ArcherRef]],
    remplacer: bool = False,
) -> Counter[str]:
    """Fusionne les relevés déposés avec l'historique ; les fichiers retenus vont dans ``traites``.

    Pour une même combinaison (licence, saison), le relevé le plus récent
    remplace le précédent : une page de palmarès contient toute la saison.
    Par précaution, un relevé qui contient moins de performances que
    l'historique n'est pas retenu (sauf ``remplacer``) et reste dans le
    dossier d'import.
    """
    bilan: Counter[str] = Counter()
    if not fichiers:
        logger.info("Aucun relevé à importer")
        return bilan
    CACHE_DIR.mkdir(exist_ok=True)
    membres = {(saison, archer.licence) for saison, archers in membership.items() for archer in archers}

    deposes: list[ReleveDepose] = []
    for chemin in fichiers:
        try:
            deposes.append(analyser_depot(chemin))
        except ReleveInvalide as exc:
            logger.warning("Ignoré : %s (%s)", chemin.name, exc)
            bilan["invalides"] += 1

    # Oldest first: when a combination was saved twice, the latest one wins
    for depose in sorted(deposes, key=lambda d: d.releve.date):
        releve = depose.releve
        if (releve.saison, releve.licence) not in membres:
            logger.warning(
                "%s : %s n'est pas inscrit pour la saison %s dans membres/ (relevé conservé, non exporté)",
                depose.source.name,
                releve.licence,
                releve.saison,
            )
        existant = releve_existant(releve.licence, releve.saison, index)
        if existant is not None and existant.date >= releve.date:
            logger.info("%s : plus ancien que l'historique (%s), ignoré", depose.source.name, existant.date.date())
            _archiver(depose.source, traites)
            bilan["anciens"] += 1
            continue
        if existant is not None and not remplacer:
            nb_avant = len(lire_releve(existant, ArcherRef(nom="", licence=releve.licence)))
            if depose.nb_lignes < nb_avant:
                logger.warning(
                    "%s : %d performance(s) contre %d dans l'historique, non importé "
                    "(vérifier la page, puis relancer avec --remplacer si c'est voulu)",
                    depose.source.name,
                    depose.nb_lignes,
                    nb_avant,
                )
                bilan["refuses"] += 1
                continue
        (CACHE_DIR / releve.fichier).write_text(depose.contenu, encoding="utf-8")
        index[releve.cle] = releve
        _archiver(depose.source, traites)
        bilan["importes"] += 1
        logger.info(
            "Importé : %s saison %s (%d performances, relevé du %s)",
            releve.licence,
            releve.saison,
            depose.nb_lignes,
            releve.date.date(),
        )

    if bilan["importes"]:
        ecrire_index(index)
    return bilan


# --- Exports -------------------------------------------------------------------


def construire(membership: dict[str, list[ArcherRef]], index: dict[str, Releve]) -> tuple[list[CompetitionResult], int]:
    """Performances de toutes les combinaisons de membres/ présentes dans l'historique."""
    rows: list[CompetitionResult] = []
    absents = 0
    for saison, archers in membership.items():
        for archer in archers:
            releve = releve_existant(archer.licence, saison, index)
            if releve is None:
                absents += 1
                continue
            rows.extend(lire_releve(releve, archer))
    return rows, absents


def export_csv(rows: list[CompetitionResult], path: Path) -> None:
    if not rows:
        logger.warning("Aucune ligne à exporter dans %s", path)
        return
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(asdict(rows[0]).keys()))
        writer.writeheader()
        for row in rows:
            writer.writerow(asdict(row))
    logger.info("Export : %s (%d lignes)", path, len(rows))


def export_yaml(rows: list[CompetitionResult], path: Path) -> None:
    contenu = {"performances": [asdict(row) for row in rows]}
    path.write_text("---\n" + yaml.safe_dump(contenu, allow_unicode=True, sort_keys=False), encoding="utf-8")
    logger.info("Export : %s (%d lignes)", path, len(rows))


# --- Liste de travail ------------------------------------------------------------


def motif_a_consulter(
    saison: str,
    releve: Releve | None,
    regles: ReglesReleve,
    en_cours: str,
    aujourd_hui: date,
) -> str | None:
    """Raison de consulter (à la main) ce palmarès, ou None s'il est à jour.

    - jamais relevé ;
    - saison en cours, ou saison terminée depuis moins de
      ``delai_cloture_jours`` (résultats encore saisis) : relevé plus vieux
      que ``frequence_jours`` ;
    - saison close : dernier relevé fait avant la clôture, un relevé
      définitif suffit.
    """
    if releve is None:
        return "jamais relevé"
    jour = releve.date.date()
    cloture = fin_saison(saison) + timedelta(days=regles.delai_cloture_jours)
    if saison == en_cours or aujourd_hui <= cloture:
        age = (aujourd_hui - jour).days
        return f"à rafraîchir (relevé il y a {age} jours)" if age >= regles.frequence_jours else None
    if jour <= cloture:
        return "relevé définitif de fin de saison"
    return None


def liste_de_travail(
    membership: dict[str, list[ArcherRef]],
    index: dict[str, Releve],
    regles: ReglesReleve,
    aujourd_hui: date,
) -> tuple[str, list[dict[str, str | None]]]:
    en_cours = regles.saison_en_cours or saison_ffta(aujourd_hui)
    if en_cours not in membership:
        logger.warning("Saison en cours %s absente de membres/ : ses archers ne sont pas listés", en_cours)
    items: list[dict[str, str | None]] = []
    for saison, archers in membership.items():
        if int(saison) > int(en_cours):
            continue
        for archer in archers:
            releve = releve_existant(archer.licence, saison, index)
            motif = motif_a_consulter(saison, releve, regles, en_cours, aujourd_hui)
            if motif is not None:
                items.append(
                    {
                        "saison": saison,
                        "licence": archer.licence,
                        "nom": archer.nom,
                        "motif": motif,
                        "dernier_releve": releve.date.date().isoformat() if releve else None,
                    }
                )
    items.sort(key=lambda item: (-int(str(item["saison"])), str(item["nom"])))
    return en_cours, items


def ecrire_liste(
    chemin: Path,
    items: list[dict[str, str | None]],
    regles: ReglesReleve,
    en_cours: str,
    aujourd_hui: date,
) -> None:
    contenu = {
        "genere_le": aujourd_hui.isoformat(),
        "saison_en_cours": en_cours,
        "regles": {
            "frequence_jours": regles.frequence_jours,
            "delai_cloture_jours": regles.delai_cloture_jours,
        },
        "nombre": len(items),
        "a_consulter": items,
    }
    entete = (
        "# Palmarès à consulter à la main sur l'extranet FFTA (généré par palmares_pontoise.py).\n"
        "# Pour chacun : Consulter un palmarès > licence + saison > bookmarklet, puis\n"
        "# déposer le JSON dans le dossier d'import.\n---\n"
    )
    chemin.write_text(entete + yaml.safe_dump(contenu, allow_unicode=True, sort_keys=False), encoding="utf-8")
    motifs = Counter(str(item["motif"]).split(" (", 1)[0] for item in items)
    logger.info(
        "Liste de travail : %s (%d à consulter%s)",
        chemin,
        len(items),
        "".join(f", {nb} {motif}" for motif, nb in motifs.most_common()),
    )


def afficher_liste(items: list[dict[str, str | None]]) -> None:
    """Affiche la liste de travail dans le terminal, prête à suivre."""
    if not items:
        print("Rien à consulter : tous les palmarès sont à jour.")
        return
    largeur = max(len(str(item["nom"])) for item in items)
    print(f"{'Saison':<7} {'Licence':<9} {'Nom':<{largeur}}  Motif")
    for item in items:
        print(f"{item['saison']:<7} {item['licence']:<9} {item['nom']:<{largeur}}  {item['motif']}")
    print(f"{len(items)} palmarès à consulter.")


# --- Point d'entrée -------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", type=Path, default=Path("membres.yaml"))
    parser.add_argument(
        "--membres",
        type=Path,
        default=Path("membres"),
        help="Dossier des licenciés, un fichier <saison>.yaml par saison.",
    )
    parser.add_argument(
        "--imports",
        type=Path,
        default=Path("imports"),
        help="Dossier des relevés déposés (JSON du bookmarklet, pages .html enregistrées).",
    )
    parser.add_argument(
        "--remplacer",
        action="store_true",
        help="Importe même un relevé qui contient moins de performances que l'historique.",
    )
    parser.add_argument("--out-detail", type=Path, default=Path("detail_pontoise.csv"))
    parser.add_argument(
        "--out-detail-yaml",
        type=Path,
        default=None,
        metavar="CHEMIN",
        help="Écrit aussi le détail des performances en YAML.",
    )
    parser.add_argument("--national", type=Path, default=Path("palmares_national.yaml"))
    parser.add_argument(
        "--out-site",
        type=Path,
        default=Path("site"),
        help="Dossier du site statique (voir generer_site.py).",
    )
    parser.add_argument("--sans-site", action="store_true", help="Ne régénère pas le site.")
    parser.add_argument("--out-liste", type=Path, default=Path("liste_travail.yaml"))
    parser.add_argument(
        "--liste",
        action="store_true",
        help="Importe les relevés déposés puis affiche la liste de travail, sans CSV ni site.",
    )
    parser.add_argument(
        "--saison",
        action="append",
        default=[],
        metavar="ANNEE",
        help="Limite la liste de travail à cette saison. Répétable.",
    )
    args = parser.parse_args()

    membership = load_membership(args.config, args.membres)
    regles = lire_regles(args.config)
    index = charger_index()

    fichiers = fichiers_a_importer(args.imports, regles.dossiers_telechargement)
    bilan = importer(fichiers, args.imports / "traites", index, membership, remplacer=args.remplacer)
    if bilan:
        logger.info("Import : %s", ", ".join(f"{nb} {etat}" for etat, nb in sorted(bilan.items())))

    aujourd_hui = date.today()
    en_cours, items = liste_de_travail(membership, index, regles, aujourd_hui)
    if args.saison:
        items = [item for item in items if item["saison"] in set(args.saison)]
    ecrire_liste(args.out_liste, items, regles, en_cours, aujourd_hui)
    if args.liste:
        afficher_liste(items)
        raise SystemExit(1 if bilan["refuses"] or bilan["invalides"] else 0)

    rows, absents = construire(membership, index)
    if absents:
        logger.info("%d combinaison(s) archer/saison sans relevé (voir la liste de travail)", absents)
    export_csv(rows, args.out_detail)
    if args.out_detail_yaml is not None:
        export_yaml(rows, args.out_detail_yaml)

    if not args.sans_site:
        from generer_site import generer_site, lire_exclusions, lire_mots_cles, lire_palmares_national

        generer_site(
            [asdict(row) for row in rows],
            lire_mots_cles(args.config),
            args.out_site,
            lire_exclusions(args.config),
            lire_palmares_national(args.national),
        )

    if bilan["refuses"] or bilan["invalides"]:
        raise SystemExit(1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit("Interrompu.") from None

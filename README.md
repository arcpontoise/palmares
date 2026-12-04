# Palmarès FFTA – Compagnie d'archers de Pontoise

Site statique sur le palmarès de la Compagnie d'archers de Pontoise (club
FFTA `0895289`), construit à partir de l'espace licencié FFTA
(`https://extranet.ffta.fr/consulter_palmares.html`) et publié sur GitHub
Pages.

Le travail se fait en deux temps :

1. **Collecte** (en local, à la main) : les palmarès sont consultés dans le
   navigateur et enregistrés par un assistant ; `palmares_pontoise.py` les
   importe hors ligne, écrit `detail_pontoise.csv` et la liste des palmarès
   restant à consulter. Aucune requête automatisée vers la FFTA.
2. **Site** (en local ou par GitHub Actions) : `generer_site.py` transforme ce
   CSV en pages HTML dans `site/`, sans accès réseau.

## Le site

- **Accueil** : chiffres clés, podiums et nombre d'archers par saison, accès
  aux saisons.
- **Saisons** : une page par saison (podiums, grands concours, archers).
- **Archers** : annuaire filtrable et une fiche par archer (médailles par
  saison, podiums en grands concours, meilleurs scores avec la distinction
  correspondante, distinctions, parcours).
- **Grands concours** : podiums des championnats et coupes, année par année.
- **Records** : plus médaillés et meilleurs scores par discipline.
- **Distinctions** : badges et écussons fédéraux que les scores permettent de
  demander (barèmes de la page Wikipédia « Distinctions au tir à l'arc »),
  nouvelles distinctions saison par saison et niveau atteint par archer.
  Insignes : planches de Nhhi (Wikimedia Commons, CC BY-SA 4.0) découpées par
  `decouper_insignes.py` dans `assets/distinctions/`.
- **Palmarès national** : podiums et classements aux championnats de France
  depuis 1993, en individuel et par équipe. Ces résultats sont saisis à la
  main dans `palmares_national.yaml` (repris de l'ancien site WordPress,
  vérifiés et complétés avec l'extranet FFTA) et ne dépendent pas de la
  collecte : l'extranet ne donne ni les classements par équipe ni les places
  au Beursault.
- **À propos** : règles de comptage et critères « grand concours ».

Règles de comptage principales : un archer et un concours = une participation
(classements scratch et de catégorie fusionnés, meilleure place retenue) ;
podium = place 1 à 3 ; le tir 3D est scindé avant/après la saison 2017 (40
puis 24 cibles, scores non comparables) via `PREMIERE_SAISON_3D_24_CIBLES`
dans `generer_site.py`.

### Charte graphique

Couleurs, polices, blason et styles communs proviennent de la
[charte de la compagnie](https://github.com/arcpontoise/charte), chargée
directement depuis <https://charte.arcpontoise.fr/> par chaque page : une
modification de la charte s'applique au palmarès sans le régénérer.
`generer_site.py` ne produit que les styles propres au palmarès (`style.css`),
avec les variables de la charte (`--ink`, `--blue`, `--accent`, `--gold`…).

L'en-tête affiche le menu commun à tous les sites de la compagnie
(`<arc-menu actuel="competitions">`, script `js/menu.js` de la charte). Il se
modifie dans `menu.yaml` du dépôt `charte`, sans régénérer le palmarès. La
barre `nav.site` ne contient que les pages du palmarès.

Pour tester avec une copie locale de la charte, la servir en HTTP (le
navigateur refuse les scripts et les polices en `file://` depuis une page
servie en HTTP) :

```bash
(cd ~/git/arcpontoise_charte && python3 -m http.server 8001) &
CHARTE_URL=http://localhost:8001 python3 generer_site.py --out site
(cd site && python3 -m http.server 8003)
```

## Fichiers

| Fichier                       | Rôle                                               |
|-------------------------------|----------------------------------------------------|
| `palmares_pontoise.py`        | Import hors ligne → CSV, site, liste de travail    |
| `bookmarklet/`                | Assistant et bookmarklet (sources JavaScript)      |
| `generer_bookmarklet.py`      | Construit l'assistant et le bookmarklet            |
| `generer_site.py`             | `detail_pontoise.csv` → `site/` (sans réseau)      |
| `membres/<saison>.yaml`       | Licenciés du club, un fichier par saison           |
| `membres.yaml`                | Réglages : relevés, mots-clés « grands concours »  |
| `membres.example.yaml`        | Modèle de `membres.yaml`                           |
| `palmares_national.yaml`      | Palmarès national, saisi à la main                 |
| `detail_pontoise.csv`         | Données collectées (une ligne par performance)     |
| `requirements.txt`            | Dépendances Python de la collecte                  |
| `assets/`                     | Insignes des distinctions                          |
| `decouper_insignes.py`        | Découpe les planches d'insignes Wikimedia (Pillow) |
| `.github/workflows/pages.yml` | Lint, construction et publication sur GitHub Pages |
| `pyproject.toml`, `.yamllint` | Configuration de ruff et yamllint                  |
| `.cache_ffta/`                | Historique des relevés (non versionné)             |
| `imports/`                    | Relevés à importer (non versionné)                 |
| `liste_travail.yaml`          | Palmarès à consulter (généré, non versionné)       |
| `site/`                       | Site généré (non versionné)                        |

## Installation

```bash
python3 -mvenv .venv --upgrade-deps && . .venv/bin/activate
pip install -r requirements.txt --no-cache-dir
```

(`generer_site.py` seul n'a besoin que de `PyYAML`.)

## Configuration : `membres/` et `membres.yaml`

Les licenciés sont dans `membres/`, **un fichier par saison**
(`membres/2027.yaml` pour la saison 2027, du 1er septembre 2026 au 31 août
2027) :

```yaml
---
- nom: "NOM Prénom"
  licence: "0000000X"
```

Le nom sert à l'affichage (le site affiche le nom de la saison la plus
récente). Pour une nouvelle saison, copier le fichier de la précédente puis
l'ajuster avec la liste du capitaine. `membres/2027.yaml` est pour l'instant
une copie de 2026.

`membres.yaml` ne contient que les réglages (modèle :
`membres.example.yaml`) :

- `releves` : règles de la liste de travail (voir plus bas) ;
- `grands_concours_mots_cles` : expressions régulières (insensibles à la
  casse) appliquées au nom du concours pour repérer les championnats de
  France, régionaux, etc. Les championnats et coupes de France signalés par
  la FFTA (pictogramme dans le palmarès, colonne `championnat_france` du CSV)
  sont retenus d'office, même quand leur nom n'est qu'une ville.
- `grands_concours_exclusions` : expressions retirées du nom avant
  d'appliquer les mots-clés (ex. « sélectif au championnat de France »).
  Pour lister les intitulés réels :

  ```bash
  python3 -c "import csv;print(*sorted({r['concours'] for r in csv.DictReader(open('detail_pontoise.csv'))}),sep='\n')"
  ```

## Collecte des données

La FFTA a confirmé par écrit que les requêtes automatisées sur l'extranet
sont interdites. `palmares_pontoise.py` ne fait donc **aucune requête
réseau** : les palmarès sont consultés à la main dans le navigateur, puis
importés hors ligne. Ne pas réintroduire de téléchargement automatique, ni
d'automatisation du navigateur sur l'extranet.

### En bref

```bash
python3 palmares_pontoise.py --liste      # importe, puis écrit et affiche liste_travail.yaml
# extranet : charger liste_travail.yaml dans l'assistant, puis Entrée,
# Entrée, Entrée… (un palmarès par appui), puis :
python3 palmares_pontoise.py              # import, CSV, site, liste
```

`--liste` importe aussi ce qui a déjà été téléchargé : une ligne disparaît de
la liste dès que son palmarès est arrivé. `--saison 2027` limite la liste à
une saison.

### L'assistant (script utilisateur)

Installation, une fois :

1. installer l'extension **Violentmonkey** (ou Tampermonkey) dans le
   navigateur ;
2. `python3 generer_bookmarklet.py`, puis ouvrir
   `bookmarklet/palmares_ffta.user.js` dans le navigateur et accepter
   l'installation (à refaire après une mise à jour des sources) ;
3. régler le navigateur pour enregistrer les téléchargements sans demander,
   dans le dossier indiqué par `releves.dossiers_telechargement` de
   `membres.yaml` (`~/Téléchargements`).

Utilisation :

1. `python3 palmares_pontoise.py --liste` ;
2. sur l'extranet, se connecter et ouvrir *Consulter un palmarès* : un
   panneau « Assistant palmarès FFTA » apparaît en bas à droite ;
3. *Charger la liste…* et choisir `liste_travail.yaml` : la licence et la
   saison du premier archer sont pré-remplies ;
4. appuyer sur **Entrée** (ou *Valider*) dès que le bouton est actif. À
   l'affichage du palmarès, l'assistant l'enregistre en
   `LICENCE_SAISON.json`, le retire de la liste et pré-remplit le suivant ;
   recommencer jusqu'à « Liste terminée » ;
5. `python3 palmares_pontoise.py`.

*Passer* saute l'archer en tête de liste (licence introuvable, par
exemple) ; *Vider* efface la liste. La liste est gardée par le navigateur :
on peut s'arrêter et reprendre plus tard.

Garde-fous, pour rester dans le cadre fixé par la FFTA :

- l'assistant **n'envoie jamais le formulaire** et ne fait aucune
  requête : il lit la page affichée, pré-remplit les champs et construit le
  JSON dans le navigateur. Chaque recherche est un appui sur Entrée ou un
  clic de l'utilisateur ;
- deux recherches sont espacées d'au moins 10 s (`DELAI_MS` dans
  `bookmarklet/assistant.js`) : le bouton reste grisé avec un décompte ;
- si la FFTA affiche une vérification de sécurité, l'assistant le signale :
  la valider, attendre quelques minutes avant de reprendre.

### Bookmarklet (palmarès isolé)

Pour enregistrer un palmarès hors liste : glisser le lien de
`bookmarklet/installer.html` dans la barre de favoris, puis cliquer dessus
sur une page de palmarès affichée.

Sources : `bookmarklet/extraire_palmares.js` (analyse de la page, commune
aux deux outils ; reprend `parse_palmares()`, les deux doivent évoluer
ensemble), `bookmarklet/assistant.js` et `bookmarklet/bookmarklet.js`.
`generer_bookmarklet.py` assemble les fichiers installables.

À défaut, une page enregistrée depuis le navigateur (*Enregistrer sous*,
fichier `.html`) déposée dans `imports/` est aussi acceptée : la licence et
la saison sont lues dans la page, la date du relevé est celle du fichier.

### Import et exports

```bash
python3 palmares_pontoise.py
```

1. **Import** : chaque fichier de `imports/`, et chaque `LICENCE_SAISON.json`
   des dossiers `releves.dossiers_telechargement`, est identifié (licence, saison)
   et contrôlé (page de connexion ou captcha refusées), puis fusionné dans
   l'historique `.cache_ffta/` ; `.cache_ffta/releves.yaml` indique pour
   chaque archer et saison le relevé qui fait foi et sa date. Un relevé plus
   récent remplace le précédent (une page contient toute la saison). Par
   précaution, un relevé qui compte moins de performances que l'historique
   n'est pas importé et reste dans `imports/` : vérifier, puis relancer avec
   `--remplacer` si c'est voulu. Les fichiers importés sont déplacés dans
   `imports/traites/`. Les pages téléchargées avant ce fonctionnement restent
   valables : la date du fichier sert de date de relevé.
2. **Exports** : `detail_pontoise.csv` (et `--out-detail-yaml CHEMIN` pour
   la même chose en YAML), puis le site `site/` avec le palmarès national.
3. **Liste de travail** : `liste_travail.yaml` (non versionnée), les
   archers et saisons à consulter à la main.

Options : `--config` (`membres.yaml`), `--membres` (`membres`),
`--imports` (`imports`), `--liste` (import et liste seulement, affichée
dans le terminal), `--saison ANNEE` (liste limitée à cette saison),
`--remplacer`, `--out-detail` (`detail_pontoise.csv`), `--out-detail-yaml`,
`--national` (`palmares_national.yaml`), `--out-site` (`site`),
`--sans-site`, `--out-liste` (`liste_travail.yaml`). Le script se termine en
erreur si un fichier déposé a été refusé ou n'a pas été reconnu.

### Liste de travail

Un archer inscrit pour une saison dans `membres/` est à consulter :

- s'il n'a **jamais été relevé** ;
- pour la **saison en cours** (et une saison terminée depuis moins de
  `delai_cloture_jours`, le temps que les derniers résultats arrivent) : si le
  dernier relevé date d'au moins `frequence_jours` ;
- pour une **saison close** : une dernière fois si le dernier relevé a été
  fait avant la clôture (31 août + `delai_cloture_jours`).

Les règles se règlent dans la clé `releves` de `membres.yaml` (voir
`membres.example.yaml`) : `frequence_jours` (7), `delai_cloture_jours` (30)
et `saison_en_cours` (déduite de la date du jour : la saison N va du
1er septembre N-1 au 31 août N). La liste est triée par saison puis par nom.
Les archers d'une saison absente de `membres/` ne peuvent pas être
listés : le script le signale pour la saison en cours.

## Publication sur GitHub Pages

Le workflow `.github/workflows/pages.yml` :

- sur chaque pull request : job `lint` (yamllint, ruff), contrôle obligatoire
  de la branche `main`, puis construction du site pour vérifier qu'elle
  aboutit ;
- sur `main` : construction et publication du site quand les données, les
  insignes ou `generer_site.py` changent (ou à la demande : onglet *Actions* >
  *Publier le site* > *Run workflow*).

Mise en place, une seule fois :

1. Créer le dépôt GitHub et y pousser le projet.
2. Dans *Settings > Pages*, choisir **Source : GitHub Actions**.
3. Pousser sur `main` : le site est publié sur
   `https://<utilisateur>.github.io/<dépôt>/`.

Mise à jour des données :

La branche `main` est protégée : la mise à jour passe par une pull request.

```bash
git switch main && git pull
git switch -c donnees/$(date +%F)
python3 palmares_pontoise.py        # importe imports/, regénère detail_pontoise.csv
git add detail_pontoise.csv membres.yaml membres/
git commit -m "Mise à jour du palmarès" && git push -u origin HEAD
```

Ouvrir ensuite la pull request et la fusionner une fois le contrôle `lint`
au vert. Le palmarès national se met à jour de la même façon, en modifiant
`palmares_national.yaml`.

Le site est reconstruit à partir du CSV : GitHub Actions n'accède jamais à la
FFTA.

### Données personnelles

Le site publie des noms d'archers, leurs numéros de licence (dans les fiches)
et leurs résultats, et `detail_pontoise.csv` / `membres/` sont versionnés
pour la construction. Sur un compte GitHub gratuit, GitHub Pages est
**public** même si le dépôt est privé. Avant de publier, s'assurer de
l'accord du club et des archers concernés (RGPD).

### Mesure d'audience

Les pages chargent `stats.js`, copie de `suivi/stats.js` du dépôt
[stats](https://github.com/arcpontoise/stats), placée dans `assets/` : mesure
anonyme par Matomo (site n° 4), réglée pour l'exemption de consentement de la
CNIL, avec le lien « Refuser la mesure d'audience » en pied de page. Les
fiches d'archers sont toutes enregistrées sous le même titre (« Fiche d'un
archer ») et la même adresse (`archers/fiche.html`) : ni nom ni numéro de
licence n'arrive dans les statistiques.

### Recherche

La génération écrit aussi `recherche.json`, lu par la recherche commune du
bandeau (charte). Il ne liste que les pages générales (accueil, annuaire,
grands concours, records, distinctions, palmarès national, saisons, à propos)
avec un résumé écrit dans `PAGES_RECHERCHE` : aucune fiche d'archer, et seule
la page « À propos » y figure avec son texte, les autres pages étant surtout
des listes de noms. L'adresse publique vient de `PALMARES_URL`
(`https://arcpontoise.fr/palmares` par défaut).

## Notes techniques

- Page *Consulter un palmarès* : le titre `h5.mxgt` (« Palmarès de NOM
  (licence) - CLUB ») donne l'archer ; l'option `selected` de
  `#SaisonAnnee` donne la saison consultée.
- Toutes les performances sont présentes dans le HTML (lignes `tr.epRow`),
  masquées par CSS : rien à déplier avant d'enregistrer.
- Le tableau « Catégories non-officielles » (Beursault notamment) donne
  `categorie_officielle = False`.

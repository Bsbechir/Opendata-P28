# Etude des indisponibilités et de la production du parc nucléaire français

## Préambule 
Ce dépôt git est le résultat d'un projet effectué par des étudiants de CentraleSupélec dans le cadre de l'enseignement Pôle Projet de l'école et en partenariat avec l'entreprise EDF. Ce travail s'effectue au sein du pôle 17 " Nouveaux Concepts Énergétiques" et a pour but d'étudier la disponibilité du parc nucléaire français. Ce git constitue la partie données de ce travail :
- au semestre 6 : les indisponibilités des réacteurs (`scripts/outages/`) ;
- au semestre 7 : la production réelle de chaque réacteur (`scripts/production/`), pour comparer ce qu'un réacteur peut produire et ce qu'il produit vraiment.

Nous avons construit ce travail à partir d'un repo Git fourni par l'entreprise EDF:
[cre-dev/pub-data-visualization](https://github.com/cre-dev/pub-data-visualization)

## Objectif

Le but est premièrement de récuperer les données d'indisponibilités du parc nucleaire français en s'appuyant sur les publications de RTE. 
Ensuite, de nettoyer les données puis les fusionner afin de créer un CSV qui répertorie toutes les informations des deux sources.
Dans le cadre de notre projet, ce fichier CSV est publié sur l'Open-Data d'EDF. Il a pu également servir à alimenter un site que nos camarades construisent, qui propose une visualisation de ces données (le travail sur le site constitue la deuxième partie de notre projet).

> **Note sur l'architecture du projet** : Ce script agit comme un consommateur de flux. Nous ne développons pas une nouvelle API publique ; nous requêtons l'API existantes de RTE et lisons des fichiers locaux pour consolider l'ensemble des données dans un fichier plat unique.

## Sources utilisées

Note importante: Ce projet s'appuie sur le cadre réglementaire européen REMIT (Regulation on Wholesale Energy Market Integrity and Transparency), qui impose aux exploitants une transparence totale et immédiate sur les indisponibilités de production afin de garantir l'intégrité des marchés de l'énergie et d'éviter toute asymétrie d'information.

| Source | Méthode | Période | Script | Obligation légale |
|---|---|---|---|---|
| RTE indisponibilités (fichiers xlsx) | Manuel (portail RTE) | 2015 à 2025 | Lu par `generate_csv_final.py` | Code de l'Énergie : Publication historique des données de marché |
| RTE API Unavailability Additional Information | Automatique (API REST) | à partir de 2026 | `download_rte_unavailability.py` | Règlement REMIT : Obligation de transparence immédiate sur les informations privilégiées |
| RTE API Actual Generation (production par groupe) | Automatique (API REST) | 2015 à aujourd'hui | `download_rte_production.py` | Publication de la production réalisée par groupe de production |


### Pourquoi prendre RTE comme source ?

Obligation Miroir : En vertu du règlement REMIT, toute indisponibilité de production doit être publiée simultanément sur la plateforme nationale (RTE).


## Création du fichier CSV final

**Fichier** : `output/indisponibilites_nucleaire_final.csv`

**Ordre de grandeur** : environ 16 000 déclarations (une ligne par déclaration), 59 réacteurs, 2 sources (xlsx pour 2015-2025, API RTE à partir de 2026). Le nombre final change quand on relance les scripts avec de nouvelles données.

Voici la description des colonnes présentes sur le CSV :

| Colonne | Description | Exemple |
|---|---|---|
| `publication_id` | Identifiant unique de l'événement | `-EDF-05470-...` |
| `version` | Numéro de la dernière version publiée | `2` |
| `publication_dt (UTC)` | Date de publication | `2024-01-15 08:30:00+00:00` |
| `outage_begin_dt (UTC)` | Début de l'arrêt | `2024-02-01 00:00:00+00:00` |
| `outage_end_dt (UTC)` | Fin prévue | `2024-05-15 00:00:00+00:00` |
| `unit_name` | Réacteur | `GRAVELINES 1` |
| `available capacity (MW)` | Puissance dispo pendant l'arrêt | `0.0` |
| `nominal capacity (MW)` | Puissance nominale installée | `910.0` |
| `producer_name` | Producteur | `EDF` |
| `map_code` | Zone géographique | `FR` |
| `production_source` | Filière | `nuclear` |
| `creation_dt (UTC)` | Date de création du document | `2024-01-10 ...` |
| `outage_type` | Type d'arrêt | `planned` ou `fortuitous` |
| `outage_cause` | Cause (si dispo) | `Maintenance prévue` |
| `outage_status` | Statut (voir ci-dessous) | `Actif`, `Inactif`, `Annulé`, `DISMISSED` |

**Choix de la version** : RTE publie une nouvelle version à chaque modification d'une déclaration. On garde seulement la dernière : la version la plus haute, puis la publication la plus récente, puis l'API avant les xlsx. Les versions d'une même déclaration sont regroupées avec le numéro placé après le `T` dans `publication_id`, qui est le même dans les xlsx et dans l'API.

**Sens des statuts** :

| Statut | Sens | L'arrêt compte ? |
|---|---|---|
| `Actif` | Arrêt prévu, en cours ou passé | Oui |
| `Inactif` | Arrêt terminé : il a bien eu lieu | Oui |
| `Annulé` | Arrêt annulé | Non |
| `DISMISSED` | Déclaration rejetée (source API) | Non |

Les arrêts annulés ou rejetés restent dans le CSV avec leur statut : il faut les enlever avant de calculer une disponibilité.

### Limites connues de nos sources

- Période : janvier 2015 à aujourd'hui (xlsx jusqu'à fin 2025, puis API)
- Le statut `DISMISSED` (source RTE API) n'est pas traduit en français
- Le CSV ne garde pas l'historique des versions : on ne voit pas comment les dates d'un arrêt ont changé au fil des publications
- Correction de décembre 2026 : les CSV générés avant gardaient souvent la première version d'un arrêt au lieu de la dernière, avec des dates parfois dépassées
- L'API RTE renvoie au plus 1000 déclarations par appel : `download_rte_unavailability.py` découpe donc chaque mois en blocs de 7 jours

## Prérequis techniques

Python : version 3.10 ou supérieure (développé et testé avec Python 3.12)

## Installation

```bash
git clone https://github.com/Bsbechir/Opendata-P28.git
cd Opendata-P28
git checkout groupe-a-data
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```
## Prérequis : Installation des fichiers sources 

### Prérequis : Téléchargement des fichiers historiques RTE (`.xlsx`)

Certaines données historiques ne sont pas disponibles via API et doivent être récupérées manuellement.

Les fichiers `.xlsx` contiennent l'historique des indisponibilités déclarées par les producteurs, de 2015 à fin 2025. À partir de 2026, les données viennent de l'API RTE (`download_rte_unavailability.py`).
L'export de toute la période d'un coup est trop lourd pour le portail : nous avons exporté un fichier par année, de 2015 à 2025. Voici les étapes détaillées de la procédure :

1. **Accéder au portail** : Allez sur le portail IIP de RTE : [https://iip.cloud-rte-france.com/production-unavailability](https://iip.cloud-rte-france.com/production-unavailability)
2. **Inscription / Connexion** : Si vous n'avez pas de compte, cliquez sur "S'inscrire" et créez-en un (*Note : la validation peut prendre quelques jours*).
3. **Navigation** : Une fois connecté, vous arrivez sur la page *Production unavailability*.
> **Attention** : répétez les étapes 4 à 7 pour chaque année, de 2015 à 2025.
4. **Filtrer les données** : Cliquez sur "More filters" puis sélectionnez :
   * **Fuel type** : `Nuclear`
   * **Period** : du 1er janvier au 31 décembre de l'année voulue.
5. **Exporter** : Cliquez sur **Search** puis sur **Export** (bouton en haut à droite du tableau).
6. **Télécharger** : Téléchargez le fichier `.xlsx` généré.
7. **Organiser les fichiers** : Placez le ou les fichiers téléchargés dans le dossier dédié. 

Vous pouvez créer le dossier et y déplacer vos fichiers à l'aide des commandes suivantes :

```bash
# Créer le dossier s'il n'existe pas
mkdir -p ~/_energy_public_data/24_RTE/DonneesIndisponibilitesProduction/

# Déplacer le fichier XLSX spécifique (adaptez le nom si nécessaire)
mv ~/Downloads/nom_du_fichier_rte.xlsx ~/_energy_public_data/24_RTE/DonneesIndisponibilitesProduction/
```

Note : Le script generate_csv_final.py lit automatiquement tous les fichiers .xlsx présents dans ce dossier. Vous pouvez donc y stocker plusieurs fichiers couvrant des périodes différentes. Si vous ajoutez des xlsx pour 2026 ou après, il faut changer `annee_debut` en haut de `download_rte_unavailability.py` pour que l'API reprenne là où les xlsx s'arrêtent.


### Prérequis : Configuration des clés API

Le projet nécessite des clés d'accès à l'API de **RTE**. Ces informations sensibles doivent être configurées via des variables d'environnement.

#### 1. Clés d'API requises
L'accès aux données de RTE est gratuit, mais nécessite la création d'une "Application" sur leur plateforme.

1. **Créer un compte** :
   * Rendez-vous sur le [Portail Data RTE](https://data.rte-france.com/).
   * Cliquez sur **Connexion / Inscription** en haut à droite.
   * Remplissez le formulaire (l'activation du compte par email est instantanée).

2. **Créer une Application** :
   * Une fois connecté, cliquez sur votre prénom en haut à droite, puis sur **Mon Espace**.
   * Dans l'onglet **Mes applications**, cliquez sur le bouton **Créer une application**.
   * Donnez-lui un nom (par exemple : `Analyse-Indisponibilites`) et une description rapide, puis validez.

3. **S'abonner aux 2 API** (la même application sert pour les indisponibilités et pour la production) :
   * Allez dans le **Catalogue d'APIs** (accessible depuis le menu du haut).
   * Recherchez l'API **Unavailability Additional Information** (catégorie *Production* ou *Génération*).
   * *Lien direct vers le catalogue : [API Unavailability v7.0](https://data.rte-france.com/catalog/-/api/generation/Unavailability-Additional-Information/v7.0).*
   * Cliquez sur le bouton **S'abonner** (ou *Subscribe*).
   * Dans la liste déroulante, sélectionnez l'application que vous venez de créer (`Analyse-Indisponibilites`) et validez. L'accès est validé immédiatement.
   * Faites de même pour l'API **Actual Generation** (production réalisée par groupe de production), avec la même application.

4. **Récupérer vos identifiants** :
   * Retournez dans **Mon Espace** > **Mes applications**.
   * Cliquez sur le nom de votre application.
   * Vous y trouverez deux clés indispensables :
     * **ID Client** (qui correspondra à `RTE_CLIENT_ID`)
     * **Secret Client** (qui correspondra à `RTE_CLIENT_SECRET`)

#### 2. Mise en place des variables
Un fichier `.env.example` est fourni à la racine du projet pour servir de modèle. 
Pour des raisons de **sécurité** et de **collaboration**, les identifiants ne doivent jamais être écrits directement dans le code ou dans le fichier exemple (qui est partagé sur Git). Vous devez créer votre propre fichier local `.env` pour stocker vos identifiants en toute sécurité.

**Étape 1 :** Dupliquez le modèle vierge pour créer votre fichier de configuration personnel :
```bash
cp .env.example .env
```

**Étape 2 :** Ouvrez le fichier `.env` avec l'éditeur de votre choix pour le modifier :

```bash
# Option A : Directement dans le terminal (Recommandé / Universel)
nano .env   # (Faites Ctrl+O puis Entrée pour sauvegarder, Ctrl+X pour quitter)

# Option B : Si vous utilisez Visual Studio Code
code .env

# Option C : Sur Mac (avec l'application TextEdit par défaut)
open .env

# Option D : Sur Windows / Git Bash (avec le Bloc-notes)
notepad .env
```

**Étape 3 :** Dans l'éditeur, remplacez les valeurs fictives par vos vraies clés RTE :
```env
RTE_CLIENT_ID=votre_client_id_ici
RTE_CLIENT_SECRET=votre_client_secret_ici
```

> **Attention aux fichiers cachés** : Le fichier s'appelant `.env`, il est considéré comme un fichier caché par votre système d'exploitation. Il n'apparaîtra probablement pas dans votre explorateur de fichiers graphique (Finder, Explorateur Windows). Privilégiez les commandes du terminal ci-dessus pour le manipuler.
>
> **Information** : Le fichier `.env` est lu automatiquement par les scripts Python dès leur lancement.
 


## Utilisation

*Note importante*: Selon la configuration de votre système et si vous n'utilisez pas d'environnement virtuel, il se peut que vous deviez remplacer la commande python3 par python (notamment sous Windows).

```bash
# Pour obtenir le CSV des indisponibilités vous pouvez lancer:
python3 scripts/outages/update.py

# Sinon on peut toujours relancer les étapes une par une:
python3 scripts/outages/download_rte_unavailability.py
python3 scripts/outages/generate_csv_final.py

# Pour obtenir les CSV de production réelle (environ 35 min, voir la section Production réelle des réacteurs):
python3 scripts/production/update_production.py

# Ou étape par étape:
python3 scripts/production/download_rte_production.py
python3 scripts/production/generate_csv_production.py

# Contrôle de cohérence production / indisponibilités (après les deux mises à jour):
python3 scripts/production/controle_coherence.py

# Nous avons de plus gardé et reconfiguré une visualisation présente sur le Git de La CRE vous devez exécuter ces fichiers après avoir obtenu le CSV.

python3 scripts/outages/main_incremental_programs.py --list
python3 scripts/outages/main_incremental_programs.py --centrale "GRAVELINES 1"
python3 scripts/outages/main_incremental_programs.py --site GRAVELINES --annee-min 2020
python3 scripts/outages/main_incremental_programs.py --all
```

## Production réelle des réacteurs

**Source** : API RTE **Actual Generation**, ressource `actual_generations_per_unit` (production nette injectée, au pas horaire, par groupe de production). On garde uniquement les groupes nucléaires.

**Méthode** : on reprend la démarche des indisponibilités, avec trois scripts dans `scripts/production/` :
1. `download_rte_production.py` télécharge la production mois par mois, en blocs de 7 jours (RTE refuse plus de 7 jours par appel), et écrit le CSV brut `scripts/production/production_nucleaire_rte.csv` (environ 6 millions de lignes, 500 Mo, non versionné). Il écrit d'abord dans un fichier `.tmp`, pour garder l'ancien CSV si le téléchargement est coupé.
2. `generate_csv_production.py` nettoie ce CSV : dates en UTC au pas horaire, noms RTE rapprochés des 59 noms du CSV des indisponibilités, valeurs aberrantes retirées, une valeur par réacteur et par heure.
3. `update_production.py` vérifie les prérequis et lance les deux scripts dans l'ordre.

**Fichiers produits** (dans `output/`) :

| Fichier | Colonnes | Contenu |
|---|---|---|
| `production_nucleaire.csv` | `unit_name`, `datetime_utc`, `production_mw` | Production horaire de chaque réacteur depuis 2015 (environ 6 millions de lignes, 220 Mo) |
| `production_annuelle.csv` | `unit_name`, `annee`, `production_gwh` | Production de chaque réacteur par année (année en heure de Paris) |
| `correspondance_production.csv` | `unit_name`, `nom_rte_production`, `eic_code_rte` | Lien entre nos noms de réacteurs et les noms / codes EIC de RTE |
| `controle_production_ecarts.csv` | `unit_name`, `type_ecart`, `debut_utc`, `fin_utc`, `nb_heures`, ... | Ecarts entre production et indisponibilités déclarées (voir plus bas) |

> **Attention** : `production_nucleaire.csv` dépasse la taille autorisée par GitHub (100 Mo). Il n'est pas versionné : il faut le régénérer avec `update_production.py`.

**Contrôle de cohérence** : `controle_coherence.py` calcule pour chaque réacteur et chaque heure la puissance disponible déclarée (minimum des arrêts en cours, sinon la puissance nominale) et repère trois types d'écarts d'au moins 3 h de suite :
- `arret_complet_mais_production` : arrêt complet déclaré mais production supérieure à 50 MW ;
- `production_au_dessus_dispo` : baisse de puissance déclarée mais production supérieure à la dispo + 30 MW ;
- `production_au_dessus_nominal` : aucune baisse déclarée et production supérieure à la puissance nominale + 30 MW. Ce n'est pas une erreur de déclaration, un réacteur peut dépasser un peu sa puissance nominale.

### Limites connues de la production

- La production peut être un peu négative quand un réacteur est arrêté (il consomme de l'électricité) : ces valeurs sont gardées.
- RTE publie quelques pics isolés impossibles (jusqu'à 32 000 MW sur une heure) : on retire les valeurs en dehors de -200 / 1700 MW (environ 300 valeurs sur 6 millions).
- Il manque quelques heures chez RTE (au plus 2 % pour un réacteur), par exemple l'heure en double du changement d'heure d'octobre.
- Fessenheim 1 et 2 n'ont de la production que jusqu'en 2020 (arrêt définitif), Flamanville 3 qu'à partir de 2024.

## Structure du repo git 
Vous trouverez en haut de chaque script une description précise de ce qu'il fait. 
```
Opendata-P28/
├── scripts/outages/ 
│   ├── download_rte_unavailability.py      # Récupère les indisponibilités via l'API RTE (à partir de 2026)
│   ├── generate_csv_final.py               # Fusionne les xlsx et l'API et génère le CSV
│   ├── update.py                           # Lance les scripts dans l'ordre avec les dernières modifications
│   └── main_incremental_programs.py        # Quelques simulations et graphiques sur des données specifiques à un réacteur ou un site de production
├── scripts/production/
│   ├── download_rte_production.py          # Récupère la production de chaque réacteur via l'API RTE
│   ├── generate_csv_production.py          # Nettoie la production et génère les CSV
│   ├── update_production.py                # Lance les deux scripts dans l'ordre
│   └── controle_coherence.py               # Compare la production et les indisponibilités déclarées
├── output/
│   └── (CSV générés par les scripts)
├── .env.example
├── requirements.txt
└── README.md
```


## Équipe ayant travaillé sur ce projet

| Rôle | Nom |
|---|---|
| Equipe en charge de la récupération des données d'indisponibilités (S6) | Bechir Bechir, Valentin Lavigne |
| Equipe en charge de la production réelle des réacteurs (S7) | Bechir Bechir, Antônio |
| Equipe en charge du site Internet contenant les visualisations | Oumar El_Hadj Amadou, Corentin Prizzon|
| Encadrement du projet | EDF, CentraleSupelec |
| Repo d'origine | [cre-dev/pub-data-visualization](https://github.com/cre-dev/pub-data-visualization) |


''' Ce script nettoie le CSV brut de production nucléaire téléchargé depuis l'API RTE et écrit les fichiers finaux.

 Attention : ce script suppose que la production a déjà été téléchargée en exécutant download_rte_production.py
 (fichier scripts/production/production_nucleaire_rte.csv) et que output/indisponibilites_nucleaire_final.csv existe
 (on s'en sert pour avoir les 59 noms de réacteurs du S6).

 Après exécution, on trouve dans le dossier output :
  - production_nucleaire.csv : production horaire de chaque réacteur (unit_name, datetime_utc, production_mw). C'est le livrable D2.2.
  - correspondance_production.csv : lien entre nos noms de réacteurs et les noms / codes EIC de RTE (pour le Groupe 1).
  - production_annuelle.csv : production de chaque réacteur par année en GWh (pour le calcul du CO2 du Groupe 1).'''

import pandas as pd
import os
import unicodedata

BASE_DIR   = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))) # On définit le chemin de base du projet.
OUTPUT_DIR = os.path.join(BASE_DIR, "output") # Dossier où on écrit les fichiers finaux

# Noms RTE qui ne se rapprochent pas tout seuls des noms du CSV des indisponibilités : "NOM RTE": "NOM DU CSV"
# (vide pour l'instant : sur les mois testés, RTE écrit les noms exactement comme dans notre CSV)
corrections_manuelles = {
}

# Bornes des valeurs possibles pour un réacteur, en MW. RTE publie quelques pics isolés d'une heure (jusqu'à 32 000 MW) qu'on retire.
# Le plus gros réacteur (Flamanville 3) fait environ 1650 MW, et un réacteur à l'arrêt ne consomme que quelques dizaines de MW.
production_min = -200
production_max = 1700


def normaliser(nom):
    """
    Met un nom de réacteur sous une forme commune pour comparer les noms RTE et ceux du CSV des indisponibilités.
    """
    nom = str(nom).upper().strip()
    nom = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode() # On enlève les accents (É -> E)
    nom = nom.replace("-", " ")
    nom = nom.replace("SAINT ", "ST ") # Dans notre CSV on écrit ST ALBAN, ST LAURENT
    nom = " ".join(nom.split()) # On enlève les espaces en trop
    return nom


# Tout d'abord on charge le CSV brut de l'API RTE
print("Chargement production RTE...")
rte_path = os.path.join(BASE_DIR, "scripts", "production", "production_nucleaire_rte.csv")
df = pd.read_csv(rte_path, sep=",")
print(f"Production RTE brut : {len(df)} lignes")

aberrantes = (df["value"] < production_min) | (df["value"] > production_max)
df = df[~aberrantes].copy() # On retire les valeurs impossibles (erreurs ponctuelles de RTE)
print(f"Valeurs aberrantes retirées (hors {production_min} / {production_max} MW) : {aberrantes.sum()}")

# Les dates RTE sont en heure de Paris (+01:00 ou +02:00), on les passe en UTC et on les ramène à l'heure pile
df["datetime_utc"] = pd.to_datetime(df["start_date"], utc=True, format="ISO8601").dt.floor("h")

# Ensuite on rapproche les noms RTE des 59 noms du CSV des indisponibilités
print("\nRapprochement des noms...")
indispo_path = os.path.join(OUTPUT_DIR, "indisponibilites_nucleaire_final.csv")
df_indispo = pd.read_csv(indispo_path, sep=";", usecols=["unit_name"])
noms_csv = sorted(df_indispo["unit_name"].dropna().unique())
print(f"Réacteurs dans le CSV des indisponibilités : {len(noms_csv)}")

nom_par_cle = {normaliser(n): n for n in noms_csv} # Dictionnaire : nom normalisé -> nom du CSV

correspondance = {}
non_rapproches = []
for nom_rte in df["nom_rte"].dropna().unique():
    if nom_rte in corrections_manuelles:
        correspondance[nom_rte] = corrections_manuelles[nom_rte] # Les corrections à la main passent en premier
    elif normaliser(nom_rte) in nom_par_cle:
        correspondance[nom_rte] = nom_par_cle[normaliser(nom_rte)]
    else:
        non_rapproches.append(nom_rte)

if non_rapproches:
    print(f"Noms RTE non rapprochés ({len(non_rapproches)}) : {sorted(non_rapproches)}")
    print("  -> à ajouter dans corrections_manuelles en haut du script")
else:
    print("Tous les noms RTE ont été rapprochés")

df["unit_name"] = df["nom_rte"].map(correspondance)
df = df[df["unit_name"].notna()].copy() # On enlève les lignes dont le nom n'a pas été rapproché

# Fichier de correspondance pour le Groupe 1 (colonne nom_rte_production de leur fiche)
df_corresp = df[["unit_name", "nom_rte", "eic_code"]].drop_duplicates()
df_corresp = df_corresp.rename(columns={"nom_rte": "nom_rte_production", "eic_code": "eic_code_rte"})
df_corresp = df_corresp.sort_values("unit_name")

# On supprime les doublons : une seule valeur par réacteur et par heure (moyenne si RTE en donne plusieurs)
print("\nNettoyage...")
avant = len(df)
df_final = df.groupby(["unit_name", "datetime_utc"], as_index=False)["value"].mean()
df_final = df_final.rename(columns={"value": "production_mw"})
print(f"Doublons (réacteur, heure) : {avant} -> {len(df_final)} ({avant - len(df_final)} lignes regroupées)")

# Production annuelle en GWh : chaque valeur est une puissance moyenne sur 1 h, donc des MWh. On divise par 1000 pour avoir des GWh
df_final["annee"] = df_final["datetime_utc"].dt.tz_convert("Europe/Paris").dt.year # Année en heure de Paris, sinon la 1re heure du 1er janvier (23h UTC) partirait dans l'année d'avant
df_annuel = df_final.groupby(["unit_name", "annee"], as_index=False)["production_mw"].sum()
df_annuel["production_gwh"] = (df_annuel["production_mw"] / 1000).round(1)
df_annuel = df_annuel[["unit_name", "annee", "production_gwh"]]

df_final = df_final.drop(columns=["annee"])
df_final = df_final.sort_values(["unit_name", "datetime_utc"]).reset_index(drop=True)
df_final["production_mw"] = df_final["production_mw"].round(1)
df_final["datetime_utc"] = df_final["datetime_utc"].dt.strftime("%Y-%m-%dT%H:%M:%SZ") # Format demandé : 2025-01-01T00:00:00Z

# Ecriture des fichiers
output_file = os.path.join(OUTPUT_DIR, "production_nucleaire.csv")
df_final.to_csv(output_file, sep=",", index=False, encoding="utf-8")
print(f"\nCSV exporté : {output_file}")

corresp_file = os.path.join(OUTPUT_DIR, "correspondance_production.csv")
df_corresp.to_csv(corresp_file, sep=",", index=False, encoding="utf-8")
print(f"CSV exporté : {corresp_file}")

annuel_file = os.path.join(OUTPUT_DIR, "production_annuelle.csv")
df_annuel.to_csv(annuel_file, sep=",", index=False, encoding="utf-8")
print(f"CSV exporté : {annuel_file}")

# Résumé
reacteurs_trouves = df_final["unit_name"].unique()
sans_production = [n for n in noms_csv if n not in reacteurs_trouves]
print("\n---")
print(f"Lignes : {len(df_final)}")
print(f"Période : {df_final['datetime_utc'].min()} -> {df_final['datetime_utc'].max()}")
print(f"Réacteurs trouvés : {len(reacteurs_trouves)} / {len(noms_csv)}")
print(f"Réacteurs sans production : {sans_production if sans_production else 'aucun'}")
print("---")

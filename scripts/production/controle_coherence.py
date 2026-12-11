''' Ce script compare la production réelle des réacteurs (RTE) avec les indisponibilités déclarées (T2.4).

 Pour chaque réacteur et chaque heure, on calcule la puissance disponible déclarée :
  - si un ou plusieurs arrêts sont en cours, la dispo est le minimum de leurs "available capacity (MW)" ;
  - sinon, la dispo est la puissance nominale du réacteur.

 On repère ensuite trois types d'écarts :
  1. arret_complet_mais_production : arrêt complet déclaré (dispo = 0) mais production > 50 MW ;
  2. production_au_dessus_dispo : baisse de puissance déclarée mais production supérieure à la dispo + 30 MW ;
  3. production_au_dessus_nominal : aucune baisse déclarée et production supérieure à la puissance nominale + 30 MW.
 Le type 3 n'est pas une erreur de déclaration : un réacteur peut dépasser un peu sa puissance nominale, surtout en hiver quand l'eau de refroidissement est froide.
 On ne garde que les écarts d'au moins 3 heures de suite.

 Attention : il faut d'abord avoir lancé generate_csv_production.py (output/production_nucleaire.csv)
 et avoir output/indisponibilites_nucleaire_final.csv.
 Le résultat est écrit dans output/controle_production_ecarts.csv, pour remonter ces écarts à EDF.'''

import pandas as pd
import os

BASE_DIR   = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))) # On définit le chemin de base du projet.
OUTPUT_DIR = os.path.join(BASE_DIR, "output")

seuil_arret = 50 # MW : au-dessus, on considère que le réacteur produit alors qu'il est déclaré à l'arrêt
marge = 30 # MW : marge tolérée au-dessus de la dispo déclarée
duree_min = 3 # heures de suite minimum pour garder un écart (on ignore les petits décalages d'horaires)

# Tout d'abord on charge la production
print("Chargement production...")
df_prod = pd.read_csv(os.path.join(OUTPUT_DIR, "production_nucleaire.csv"))
df_prod["datetime_utc"] = pd.to_datetime(df_prod["datetime_utc"], utc=True, format="ISO8601")
print(f"Production : {len(df_prod)} lignes")

# Puis les indisponibilités (generate_csv_final.py n'a gardé que la dernière version de chaque déclaration)
print("\nChargement indisponibilités...")
df_ind = pd.read_csv(os.path.join(OUTPUT_DIR, "indisponibilites_nucleaire_final.csv"), sep=";", low_memory=False)
print(f"Indisponibilités : {len(df_ind)} lignes")

nominal = df_ind.groupby("unit_name")["nominal capacity (MW)"].max() # Puissance nominale de chaque réacteur (la plus grande déclarée)

# "Inactif" veut dire que l'arrêt est terminé, pas qu'il est faux : il faut le garder
statut = df_ind["outage_status"].fillna("").str.strip()
a_exclure = statut.isin(["", "DISMISSED"]) | statut.str.lower().str.contains("annul")
df_ind = df_ind[~a_exclure].copy() # On enlève les statuts vides, rejetés ou annulés

df_ind["debut"] = pd.to_datetime(df_ind["outage_begin_dt (UTC)"], utc=True, format="ISO8601", errors="coerce")
df_ind["fin"] = pd.to_datetime(df_ind["outage_end_dt (UTC)"], utc=True, format="ISO8601", errors="coerce")
df_ind = df_ind[df_ind["debut"].notna() & df_ind["fin"].notna() & (df_ind["fin"] > df_ind["debut"])] # On enlève les arrêts sans dates valides
print(f"Arrêts gardés après nettoyage : {len(df_ind)}")

# Calcul de la dispo déclarée heure par heure, réacteur par réacteur
print("\nCalcul de la dispo déclarée...")
resultats = []
for unit, df_u in df_prod.groupby("unit_name"):
    if unit not in nominal.index:
        print(f"  {unit} : pas de puissance nominale, réacteur ignoré")
        continue
    df_u = df_u.set_index("datetime_utc").sort_index()
    df_u["nominal_mw"] = nominal[unit]
    df_u["dispo_mw"] = nominal[unit] # Par défaut le réacteur est disponible à pleine puissance
    for _, arret in df_ind[df_ind["unit_name"] == unit].iterrows():
        fin = arret["fin"] - pd.Timedelta("1s") # L'heure qui commence à la fin de l'arrêt ne fait plus partie de l'arrêt
        periode = df_u.loc[arret["debut"]:fin, "dispo_mw"] # Heures couvertes par l'arrêt
        df_u.loc[arret["debut"]:fin, "dispo_mw"] = periode.clip(upper=arret["available capacity (MW)"]) # On garde le minimum des arrêts en cours
    resultats.append(df_u.reset_index())

df = pd.concat(resultats, ignore_index=True)

# Repérage des trois types d'écarts (une heure ne compte que dans un seul type)
df["type_ecart"] = ""
df.loc[(df["dispo_mw"] == 0) & (df["production_mw"] > seuil_arret), "type_ecart"] = "arret_complet_mais_production"
df.loc[(df["type_ecart"] == "") & (df["production_mw"] > df["dispo_mw"] + marge), "type_ecart"] = "production_au_dessus_dispo"
df.loc[(df["type_ecart"] == "production_au_dessus_dispo") & (df["dispo_mw"] == df["nominal_mw"]), "type_ecart"] = "production_au_dessus_nominal" # Pas de baisse déclarée à cette heure-là

df_ecarts = df[df["type_ecart"] != ""].sort_values(["unit_name", "type_ecart", "datetime_utc"]).copy()

# On regroupe les heures qui se suivent en une seule période d'écart
nouvelle_periode = (
    (df_ecarts["unit_name"] != df_ecarts["unit_name"].shift())
    | (df_ecarts["type_ecart"] != df_ecarts["type_ecart"].shift())
    | (df_ecarts["datetime_utc"].diff() != pd.Timedelta("1h"))
) # Une nouvelle période commence si on change de réacteur, de type d'écart, ou s'il y a un trou d'au moins une heure
df_ecarts["periode"] = nouvelle_periode.cumsum()

df_periodes = df_ecarts.groupby("periode").agg(
    unit_name=("unit_name", "first"),
    type_ecart=("type_ecart", "first"),
    debut_utc=("datetime_utc", "min"),
    fin_utc=("datetime_utc", "max"),
    nb_heures=("datetime_utc", "count"),
    production_moyenne_mw=("production_mw", "mean"),
    dispo_declaree_mw=("dispo_mw", "mean"),
)
df_periodes = df_periodes[df_periodes["nb_heures"] >= duree_min].copy() # On garde les écarts d'au moins 3 h de suite
df_periodes["fin_utc"] = df_periodes["fin_utc"] + pd.Timedelta("1h") # La dernière heure compte jusqu'à sa fin
df_periodes["production_moyenne_mw"] = df_periodes["production_moyenne_mw"].round(0)
df_periodes["dispo_declaree_mw"] = df_periodes["dispo_declaree_mw"].round(0)
for col in ["debut_utc", "fin_utc"]:
    df_periodes[col] = df_periodes[col].dt.strftime("%Y-%m-%dT%H:%M:%SZ")

output_file = os.path.join(OUTPUT_DIR, "controle_production_ecarts.csv")
df_periodes.to_csv(output_file, sep=",", index=False, encoding="utf-8")
print(f"\nCSV exporté : {output_file}")

# Résumé par réacteur
print("\n---")
print(f"Ecarts d'au moins {duree_min} h : {len(df_periodes)}")
for type_ecart in ["arret_complet_mais_production", "production_au_dessus_dispo", "production_au_dessus_nominal"]:
    sel = df_periodes[df_periodes["type_ecart"] == type_ecart]
    print(f"  {type_ecart} : {len(sel)} écarts, {sel['nb_heures'].sum()} heures")

resume = df_periodes.pivot_table(index="unit_name", columns="type_ecart", values="nb_heures", aggfunc="sum", fill_value=0)
resume["total_heures"] = resume.drop(columns="production_au_dessus_nominal", errors="ignore").sum(axis=1) # Les dépassements de la puissance nominale ne sont pas des erreurs de déclaration, on ne les compte pas dans le total
print("\nHeures d'écart par réacteur :")
print(resume.sort_values("total_heures", ascending=False).to_string())
print("---")

'''Script de mise à jour des données de production réelle des réacteurs nucléaires.

Avant de lancer les scripts, il faut s'assurer que (CF README.md) :
  - Les clés d'API ont été définies (RTE_CLIENT_ID, RTE_CLIENT_SECRET) et que l'application RTE est abonnée à Actual Generation. Sinon, referez vous à .env.example.
  - Le CSV des indisponibilités output/indisponibilites_nucleaire_final.csv existe (on s'en sert pour les noms des réacteurs).

Après exécution, le programme affiche un résumé avec la taille du CSV final.
Le CSV final est mis à jour dans output/production_nucleaire.csv
'''

import subprocess
import sys
import os
from datetime import datetime

env_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".env")# On cherche un fichier .env à la racine du projet pour charger les variables d'environnement.
# Si ce fichier existe, on lit chaque ligne et on ajoute les variables d'environnement définies dans ce fichier à l'environnement d'exécution du script.
if os.path.isfile(env_file):
    for line in open(env_file):
        if "=" in line and not line.startswith("#"):
            k, v = line.strip().split("=", 1) # On sépare la ligne en deux : la clé (k) et la valeur (v).
            os.environ.setdefault(k, v) # On ajoute la variable seulement si elle n'est pas déjà définie.

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))) # On définit le chemin de base du projet.
SCRIPTS  = os.path.join(BASE_DIR, "scripts", "production") # Dossier des scripts de production
OUTPUT   = os.path.join(BASE_DIR, "output") # Dossier où les données finales sont sauvegardées


print(">> Mise a jour de la production nucleaire")
print(f"  {datetime.now().strftime('%Y-%m-%d %H:%M')}")

errors = []

for var in ["RTE_CLIENT_ID", "RTE_CLIENT_SECRET"]:
    if not os.environ.get(var):
        errors.append(f"Variable manquante : {var}") # Sans ces variables on ne peut pas appeler l'API RTE

indispo_csv = os.path.join(OUTPUT, "indisponibilites_nucleaire_final.csv")
if not os.path.isfile(indispo_csv):
    errors.append(f"CSV des indisponibilités introuvable : {indispo_csv}") # Il sert à rapprocher les noms des réacteurs
else:
    print("OK  CSV des indisponibilités trouvé")

if errors:
    print("\nPROBLEMES DETECTES :")
    for e in errors:
        print(f"  {e}")
    print("\nCorrigez ces problèmes avant de relancer.")
    print("Voir .env.example pour les variables d'environnement.")
    sys.exit(1)

print("OK  Variables d'environnement OK")
print()

steps = [
    ("1/2 Téléchargement RTE API",  "download_rte_production.py"),
    ("2/2 Nettoyage → CSV final",   "generate_csv_production.py"),
]

for msg, script in steps:
    print(f"\n>> {msg}")
    result = subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script)],
        cwd=BASE_DIR
    )
    if result.returncode != 0:
        print(f"\nEchec : {script}")
        sys.exit(1)
    # On exécute chaque script dans l'ordre. Si un script échoue (code de retour différent de 0), on s'arrête.

print("\n>> Resume")

csv_path = os.path.join(OUTPUT, "production_nucleaire.csv")
if os.path.exists(csv_path):
    size_mb = os.path.getsize(csv_path) / (1024 * 1024)
    with open(csv_path, "r") as f:
        line_count = sum(1 for _ in f) - 1  # -1 pour le header
    print(f"  CSV final : {csv_path}")
    print(f"  {line_count:,} lignes")
    print(f"  {size_mb:.1f} Mo")
    print(f"  Mis a jour : {datetime.now().strftime('%Y-%m-%d %H:%M')}")
else:
    print("  CSV final non trouvé")

print("\n>> Mise a jour terminee")

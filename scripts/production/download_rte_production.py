'''Ce fichier récupère la production réelle des réacteurs nucléaires depuis l'API RTE (Actual Generation)
Attention : Il faut mettre RTE_CLIENT_ID et RTE_CLIENT_SECRET dans l'environnement avant de lancer ce script (cf README.md)
L'application RTE doit aussi être abonnée à l'API Actual Generation.
Lancez :
   export RTE_CLIENT_ID='votre_id'
   export RTE_CLIENT_SECRET='votre_secret'
Le script rend un CSV brut avec la production horaire de chaque réacteur depuis 2015, sauvegardé dans scripts/production/production_nucleaire_rte.csv
Aucun nettoyage n'est fait ici, c'est le rôle de generate_csv_production.py
'''
import requests
import base64
import csv
import time
import os
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
env_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".env") # On cherche un fichier .env à la racine du projet pour charger les variables d'environnement.
# Si ce fichier existe, on lit chaque ligne et on ajoute les variables d'environnement définies dans ce fichier à l'environnement d'exécution du script.
# Le format attendu du fichier .env est une ligne par variable, avec le format KEY=VALUE, et les lignes commençant par # sont considérées comme des commentaires.
if os.path.isfile(env_file):
    for line in open(env_file):
        if "=" in line and not line.startswith("#"):
            k, v = line.strip().split("=", 1) # On sépare la ligne en deux : la clé (k) et la valeur (v). Le 1 permet de garder les valeurs qui contiennent elles-mêmes un signe égal.
            os.environ.setdefault(k, v) # On ajoute la variable seulement si elle n'est pas déjà définie.

client_id = os.environ.get("RTE_CLIENT_ID")
client_secret = os.environ.get("RTE_CLIENT_SECRET")
if not client_id or not client_secret:
    print("ERREUR : RTE_CLIENT_ID et RTE_CLIENT_SECRET non définis")
    print("Lancez :")
    print("  export RTE_CLIENT_ID='votre_id'")
    print("  export RTE_CLIENT_SECRET='votre_secret'")
    sys.exit(1)

url_base = "https://digital.iservices.rte-france.com"
url_api = f"{url_base}/open_api/actual_generation/v1/actual_generations_per_unit"

annee_debut = 2015
annee_fin = datetime.now().year # On va jusqu'à l'année en cours
nb_jours_bloc = 7 # RTE refuse plus de 7 jours par appel (erreur ACTUALGEN_PERUNIT_F03), on découpe donc chaque mois en blocs de 7 jours
paris = ZoneInfo("Europe/Paris") # RTE découpe les journées en heure de Paris : avec des dates à 00:00 UTC (01:00 à Paris), il sautait le premier jour de chaque bloc
delai_max = 60 # secondes : si RTE ne répond pas, on s'arrête au lieu d'attendre sans fin

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
fichier_csv = os.path.join(SCRIPT_DIR, "production_nucleaire_rte.csv")
fichier_tmp = fichier_csv + ".tmp" # On écrit d'abord ici : si le téléchargement est coupé, l'ancien CSV n'est pas perdu

def get_proxy_config():
    """
    Construit le dictionnaire de proxy si les variables sont définies dans l'environnement.
    """
    proxies = {}
    http = os.environ.get("HTTP_PROXY")
    https = os.environ.get("HTTPS_PROXY")

    if http:
        proxies["http"] = http
    if https:
        proxies["https"] = https

    return proxies # Si HTTP_PROXY et HTTPS_PROXY ne sont pas définies, le dictionnaire est vide et les requêtes partent directement sans proxy.


def get_token():
    """
    Récupère un jeton d'accès (access_token) auprès du serveur d'authentification.
    Utilise la méthode 'Basic Auth' pour envoyer les identifiants client.
    """
    credentials = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode() # On concatène l'ID client et le code secret, puis on encode en base64 (format requis)
    proxies = get_proxy_config()
    r = requests.post(
        f"{url_base}/token/oauth/",
        headers={"Authorization": f"Basic {credentials}"},
        proxies=proxies,
        timeout=delai_max ) # Requête POST pour obtenir le token d'accès, comme au S6.
    if r.status_code != 200:
        print(f"Erreur token: {r.status_code} {r.text}") #La requête n'est pas acceptée
        return None
    return r.json()["access_token"]


def download_block(token, debut, fin):
    """
    Télécharge la production de tous les groupes de production entre deux dates (7 jours au plus).
    """
    headers = {"Authorization": f"Bearer {token}"}
    proxies = get_proxy_config()
    params = {
        "start_date": debut.isoformat(),
        "end_date": fin.isoformat(), # Dates en heure de Paris avec le décalage, ex: 2026-11-01T00:00:00+01:00
    }
    r = requests.get(url_api, headers=headers, params=params, proxies=proxies, timeout=delai_max)

    if r.status_code == 500: # RTE renvoie parfois une erreur 500 passagère, on attend un peu et on réessaie une seule fois
        time.sleep(10)
        r = requests.get(url_api, headers=headers, params=params, proxies=proxies, timeout=delai_max)

    if r.status_code in [200, 206]: # 206 est une réponse partielle mais valide
        data = r.json()
        return data.get("actual_generations_per_unit", [])
    elif r.status_code == 401:
        return "TOKEN_EXPIRED" # Le token a expiré, il faut le renouveler
    elif r.status_code == 404:
        return [] # Pas de données pour cette période
    else:
        print(f"  Erreur {r.status_code}: {r.text[:200]}")
        return []


def download_month(token, year, month):
    """
    Télécharge un mois complet en le découpant en blocs de 7 jours (dates en heure de Paris).
    """
    debut_mois = datetime(year, month, 1, tzinfo=paris)
    if month == 12:
        fin_mois = datetime(year + 1, 1, 1, tzinfo=paris) # En décembre, la fin est le 1er janvier de l'année suivante
    else:
        fin_mois = datetime(year, month + 1, 1, tzinfo=paris)

    maintenant = datetime.now(paris).replace(minute=0, second=0, microsecond=0)
    if fin_mois > maintenant:
        fin_mois = maintenant # On ne demande pas de dates dans le futur

    units = []
    debut = debut_mois
    while debut < fin_mois:
        fin = min(debut + timedelta(days=nb_jours_bloc), fin_mois)
        result = download_block(token, debut, fin)
        if result == "TOKEN_EXPIRED":
            return "TOKEN_EXPIRED" # On laisse main() renouveler le token et relancer le mois
        units += result
        debut = fin
        time.sleep(0.5) # Petite pause entre deux appels pour ne pas surcharger l'API (un appel prend déjà environ 2,5 s)
    return units


def filter_nuclear(units):
    return [u for u in units if u.get("unit", {}).get("production_type") == "NUCLEAR"] #On garde uniquement les groupes nucléaires


def extract_row(u, v):
    """
    Transforme une valeur de production en une ligne plate.
    'u' est un groupe de production, 'v' une de ses valeurs (une heure).
    """
    unit = u.get("unit", {})
    return [
        unit.get("name", ""), # Nom du réacteur chez RTE (ex: BUGEY 2)
        unit.get("eic_code", ""), # Code EIC du réacteur
        v.get("start_date", ""),
        v.get("end_date", ""), # Début et fin du pas de temps
        v.get("value", ""), # Production nette injectée en MW (peut être un peu négative quand le réacteur est arrêté)
    ]


def main():
    '''Point d'entrée du script. Télécharge la production nucléaire mois par mois et écrit le CSV brut au fur et à mesure.'''
    print(">> Telechargement de la production nucleaire RTE")
    print(f"Periode: {annee_debut} - {annee_fin}")

    token = get_token()
    if not token: #Pas d'autorisation pour obtenir le token, on ne peut pas continuer
        print("Impossible d'obtenir le token. Veuillez vérifiez vos identifiants.")
        sys.exit(1) # Code d'erreur : le script de mise à jour s'arrête au lieu de continuer avec l'ancien CSV

    print("Token OK\n")

    total_brut = 0
    total_nuclear = 0
    total_valeurs = 0
    maintenant = datetime.now(paris)

    # Contrairement au S6, on ne garde pas tout en mémoire (environ 5 millions de valeurs) : on écrit dans le fichier temporaire à la fin de chaque mois
    with open(fichier_tmp, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["nom_rte", "eic_code", "start_date", "end_date", "value"])

        for year in range(annee_debut, annee_fin + 1):
            for month in range(1, 13):
                if datetime(year, month, 1, tzinfo=paris) >= maintenant:
                    break # Mois dans le futur, on s'arrête

                print(f"  {year}-{month:02d}...", end=" ", flush=True)

                result = download_month(token, year, month)

                if result == "TOKEN_EXPIRED":
                    print("token expire, renouvellement...", end=" ", flush=True)
                    token = get_token() # Si le token a expiré, on tente de le renouveler une fois.
                    if not token:
                        print("ERREUR: impossible de renouveler le token")
                        sys.exit(1) # L'ancien CSV est gardé
                    result = download_month(token, year, month)
                    if result == "TOKEN_EXPIRED":
                        print("ERREUR persistante")
                        sys.exit(1) # On s'arrête : il manquerait un mois dans le CSV

                nuclear = filter_nuclear(result)
                total_brut += len(result)
                total_nuclear += len(nuclear)

                rows = []
                for u in nuclear:
                    for v in u.get("values", []):
                        rows.append(extract_row(u, v)) # Une ligne par valeur horaire
                writer.writerows(rows) # On écrit le mois d'un coup
                total_valeurs += len(rows)

                print(f"{len(result)} groupes -> {len(nuclear)} nucleaires, {len(rows)} valeurs")

    print("\n---")
    print(f"Total groupes brut: {total_brut}")
    print(f"Total groupes nucleaires: {total_nuclear}")
    print("---")

    if total_valeurs > 0:
        os.replace(fichier_tmp, fichier_csv) # Tout est téléchargé, le nouveau fichier prend la place de l'ancien
        print(f"\nCSV exporte: {fichier_csv}")
        print(f"Nombre de lignes: {total_valeurs}")
    else:
        print("\nAucune donnée n'a été récupérée.")
        sys.exit(1)

if __name__ == "__main__":
    main()

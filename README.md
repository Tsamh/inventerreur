# inventerreur

**Contrôle qualité automatisé des données d'inventaire** : doublons, valeurs manquantes, stocks négatifs, réservations impossibles, codes mal formés, prix incohérents, dépassement de capacité... Chaque jour, le relevé d'inventaire des entrepôts est vérifié par 26 règles, les anomalies sont historisées dans MySQL et les équipes opérationnelles reçoivent un rapport ligne à ligne, par entrepôt, ainsi qu'un tableau de bord Metabase.

> *inventerreur* = inventaire + erreur : l'outil qui débusque les erreurs avant qu'elles ne deviennent des ruptures de stock.

## Contexte

Une entreprise de logistique gère six entrepôts au Sénégal (Dakar, Diamniadio, Thiès, Saint-Louis, Kaolack, Ziguinchor). Des données d'inventaire erronées provoquent des ruptures, des commandes inexactes et des pertes financières. Le projet met en place un système qui :

1. charge le relevé d'inventaire depuis un **fichier CSV** ou une **base relationnelle** (MySQL) ;
2. détecte les **doublons**, **valeurs manquantes** et **incohérences** (stock négatif, quantité réservée supérieure au stock, prix de vente sous le coût...) ;
3. applique des **règles de validation** par champ (plages autorisées, référentiels, formats) ;
4. **automatise** les contrôles avec une exécution planifiée chaque matin ;
5. produit des **rapports d'anomalies exploitables** : HTML, CSV par entrepôt, historique SQL et tableau de bord.

## Choix techniques

| Besoin | Technologie | Pourquoi |
|---|---|---|
| Langage, préparation | **Python 3.11, pandas** | typage tolérant : une valeur illisible devient une anomalie au lieu de faire échouer le chargement |
| Règles de validation | **great_expectations 1.x** | attentes déclaratives (unicité composée, plages, regex, référentiels, comparaison de colonnes) avec le détail des lignes fautives |
| Orchestration | **Prefect 3** | flux et tâches avec reprises, planification cron (fuseau Africa/Dakar), artefacts de synthèse visibles dans l'interface |
| Base de données | **MySQL 8.4** (SQLAlchemy, PyMySQL) | source de l'inventaire et historique des contrôles ; SQLite pour les tests |
| Visualisation | **Metabase** | tableau de bord créé automatiquement par l'API REST à partir de questions SQL versionnées |
| Déploiement | **Docker Compose** | MySQL, serveur Prefect, contrôle planifié, Metabase et jeu de démonstration |

## Architecture

```mermaid
flowchart LR
    A[Export ERP CSV] -->|importer| B[(MySQL<br/>table inventaire)]
    A --> C
    B --> C[Prefect<br/>controle-qualite-inventaire]
    C --> D[great_expectations<br/>+ contrôles pandas]
    D --> E[(MySQL<br/>qc_executions<br/>qc_resultats_regles<br/>qc_anomalies<br/>qc_entrepots)]
    D --> F[Rapports<br/>HTML, CSV par entrepôt, JSON]
    E --> G[Metabase<br/>Qualité de l'inventaire]
```

Le flux Prefect enchaîne quatre tâches : `charger-inventaire` (2 reprises), `controler-inventaire`, `historiser-controle` (transaction unique, idempotente) et `publier-rapport` (fichiers + artefacts Prefect). Il peut s'arrêter en échec si le lot est jugé bloquant (`--arreter-si-bloquant`), pour empêcher qu'un inventaire corrompu alimente les traitements suivants.

## Les règles

| Famille | Codes | Exemples |
|---|---|---|
| Structure | STR-01, STR-02 | colonnes attendues présentes, fichier non vide |
| Doublons | DUP-01 | un seul relevé par (date, entrepôt, article) |
| Valeurs manquantes | NUL-01 à NUL-06 | date, entrepôt, article, catégorie, stock, coût renseignés |
| Plages autorisées | VAL-01 à VAL-05 | stock positif et plausible, seuil de réappro, coût entre 1 et 5 000 000 FCFA |
| Cohérence | COH-01 à COH-03 | réservé inférieur au stock, prix de vente supérieur au coût, dernière sortie antérieure à l'inventaire |
| Référentiels | REF-01, REF-02 | entrepôt et catégorie connus |
| Formats | FMT-01 à FMT-05 | `SKU-XXX-00000`, `FRN-000`, emplacement `A00-00`, dates `AAAA-MM-JJ` |
| Capacité, typage | CAP-01, TYP-01 | stock total sous la capacité de l'entrepôt, nombres lisibles |

Chaque règle porte une **sévérité** (critique, majeure, mineure). Le résultat d'une exécution donne :

- un **score qualité** : part des lignes sans aucune anomalie ;
- un **statut** : `OK` (aucune anomalie), `ALERTE`, ou `BLOQUANT` (structure invalide ou plus de 5 % de lignes en anomalie critique) ;
- le **détail ligne à ligne** : numéro de ligne dans le fichier, règle, colonne, valeur constatée, entrepôt, article.

## Données

Le générateur `python -m inventerreur generer` produit un relevé réaliste (environ 1 000 lignes pour 400 articles répartis sur les six entrepôts, coûts en FCFA) et y injecte une part contrôlée de **14 types de défauts** traçables. Les tests vérifient que chaque défaut injecté est bien retrouvé par la règle attendue. Tout export CSV (séparateur `,` ou `;`) ou table SQL respectant les colonnes suivantes peut être contrôlé :

`date_inventaire, entrepot_id, sku, designation, categorie, quantite_stock, quantite_reservee, seuil_reappro, cout_unitaire, prix_vente, date_derniere_sortie, fournisseur_id, emplacement`

## Démarrage rapide (local)

```bash
python -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
pip install -r requirements-dev.txt && pip install -e .

python -m inventerreur generer --sortie donnees/inventaire.csv
python -m inventerreur controler --source donnees/inventaire.csv --base sqlite:///donnees/qualite.db
```

Sortie typique :

```
Contrôle 0754a13e8e92 : ALERTE, score 95.81 %, 47 anomalies - rapport rapports/2026-12-26_1006_0754a13e8e92/rapport.html
```

Le dossier du rapport contient `rapport.html` (synthèse, indicateurs par entrepôt, règles, anomalies), `anomalies.csv`, un fichier `anomalies_<entrepôt>.csv` par équipe (séparateur `;`, ouvrable directement dans Excel) et `resume.json`.

## Avec Docker Compose (MySQL, Prefect, Metabase)

```bash
cp .env.example .env          # puis changer les mots de passe
docker compose up -d --build  # MySQL, serveur Prefect, contrôle planifié, Metabase
docker compose --profile demo run --rm demo   # génère un inventaire, l'importe dans MySQL et le contrôle
docker compose run --rm -e METABASE_URL=http://metabase:3000 controle metabase   # crée le tableau de bord
```

- Prefect : http://localhost:4200 (déploiement `controle-quotidien`, tous les jours à 6 h, heure de Dakar ; exécution manuelle possible depuis l'interface)
- Metabase : http://localhost:3000, tableau de bord **Qualité de l'inventaire**
- MySQL : `localhost:3307`

### Tableau de bord Metabase

Les questions sont des fichiers SQL versionnés dans `inventerreur/questions/` (titre, type de graphique et position dans des commentaires d'en-tête). La commande `metabase` crée le compte administrateur au premier lancement, déclare la base MySQL, crée ou met à jour les questions puis les dispose sur le tableau de bord :

- score qualité du dernier contrôle et fiche du dernier lot ;
- évolution du score dans le temps ;
- anomalies par jour et par sévérité ;
- règles non conformes ;
- qualité, ruptures et valeur du stock par entrepôt ;
- liste des anomalies critiques à corriger.

## Tests

```bash
pytest
```

20 tests : générateur, chargement CSV et SQL, détection de chaque défaut injecté, inventaire sain, colonne manquante, valeurs illisibles, capacité, historisation idempotente, rapports, questions SQL exécutées sur la base d'historique, configuration Metabase simulée (premier lancement puis relance) et flux Prefect de bout en bout.

## Structure

```
inventerreur/
├── inventerreur/
│   ├── referentiel.py   # entrepôts, catégories, colonnes, formats
│   ├── generateur.py    # inventaire réaliste + défauts injectés
│   ├── chargement.py    # CSV ou SQL, typage tolérant
│   ├── regles.py        # règles great_expectations
│   ├── controle.py      # exécution, anomalies ligne à ligne, score, statut
│   ├── stockage.py      # historique MySQL / SQLite
│   ├── rapport.py       # HTML, CSV par entrepôt, JSON, indicateurs
│   ├── flux.py          # flux Prefect et déploiement planifié
│   ├── metabase.py      # configuration du tableau de bord par API
│   ├── questions/       # questions SQL du tableau de bord
│   └── __main__.py      # CLI : generer, importer, controler, servir, metabase
├── tests/
├── Dockerfile
└── docker-compose.yml
```

## Pistes d'amélioration

- Envoi automatique du rapport aux responsables d'entrepôt (e-mail ou Slack via un bloc Prefect).
- Règles statistiques (écart brutal du stock d'un jour à l'autre, détection de valeurs aberrantes par catégorie).
- Mise en quarantaine des lignes en anomalie critique dans une table dédiée avant chargement dans l'entrepôt de données.

## Auteur

Samba Hama TRAORE - [GitHub](https://github.com/Tsamh)

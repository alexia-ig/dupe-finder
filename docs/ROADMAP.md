# Roadmap — Dupe Finder

> Source : sections 14 et 15 de [DOSSIER_CONCEPTION.md](DOSSIER_CONCEPTION.md).

Six phases séquentielles. Après le socle, la phase 1 livre une **tranche verticale** : une version minimale qui marche de bout en bout sur les soins visage (ingestion → dbt → API → front). Les phases suivantes améliorent chaque couche. Les soins passent en premier : les parfums réutilisent ensuite le même socle. Une branche git par étape ou par phase, fusionnée dans `main` par pull request avec la CI au vert.

> **Changement de découpage (après la phase 0).** Le plan initial du dossier de conception allait couche par couche, en sept phases. Il est remplacé par ce découpage en tranche verticale. Les durées sont à réestimer à la fin de la phase 1.

Légende : `[x]` fait · `[~]` fait en partie · `[ ]` à faire.

## Phase 0 — Socle (2-3 jours)

- [x] Dépôt git, branche `main`, dossier de conception archivé
- [x] Documentation découpée dans `docs/` (PRD, architecture, modèle de données, scoring, roadmap, ADR)
- [x] Structure du monorepo, README par dossier
- [x] Projet Python géré avec uv (Python 3.12)
- [x] Projet dbt (dbt-duckdb), `profiles.yml` avec targets `dev` / `ci` / `prod`, packages dbt_utils et dbt_expectations
- [x] pre-commit (ruff, ruff-format, mypy, sqlfluff), test pytest minimal
- [x] Makefile (`setup`, `lint`, `test`, `check`)
- [x] `CLAUDE.md`, README racine
- [x] CI GitHub Actions (`ci.yml`) : au vert sur la pull request `phase-0` → `main` (actions épinglées par SHA)
- **Sortie :** `make check` passe en local et en CI.

> **Note.** En phase 0, la CI se limite à `make check` (lint + tests + `dbt debug`). Le `dbt build` sur un échantillon de 200 produits et les tests front prévus dans [ARCHITECTURE.md](ARCHITECTURE.md) arrivent avec les phases concernées.

## Phase 1 — Tranche verticale soins visage

Quatre étapes, avec un point d'arrêt et de validation après chacune.

### 1a — Ingestion

- [x] Ajouter Polars aux dépendances
- [x] Export Open Beauty Facts téléchargé dans `data/raw/source/`, avec ses métadonnées (URL, date, taille, SHA-256)
- [x] Règle de filtre « soins visage » validée sur les effectifs réels : R1, balises visage explicites ([ADR 0002](adr/0002-regle-filtre-soins-visage.md))
- [x] `data/raw/obf_face_care.parquet` : produits avec une liste d'ingrédients non vide, colonnes retenues
- [x] Audit chiffré : [AUDIT_OBF.md](AUDIT_OBF.md)
- [x] Fixture CI de 200 produits, tirage déterministe : `tests/fixtures/obf_face_care_sample.parquet`
- [x] Cibles Makefile `ingest`, `audit`, `fixture`
- **Sortie :** `make ingest` et `make fixture` fonctionnent, audit rédigé avec de vrais chiffres.

### 1b — dbt minimal

- [x] Sources dbt sur le Parquet (`data/raw/` en `dev`, `tests/fixtures/` en `ci`)
- [x] Staging
- [x] Découpage des listes d'ingrédients en tokens ordonnés
- [x] Normalisation simple : token nettoyé pris tel quel (`identity`) et petite table de synonymes
- [x] Score « formule partagée » seul (J, Jaccard pondéré)
- [x] Cible Makefile `build`
- **Sortie :** top voisins calculé pour chaque produit, tests dbt au vert en `dev` et en `ci`.
  - Bilan (`dev`, export `ff6f2aa`, règle R1.1) : 906 produits retenus sur 1 005, 99 exclus avec leur motif ; 892 ont au moins un voisin. Les 14 autres ne partagent aucun ingrédient avec un produit de leur groupe (sous-catégorie × filtre UV), souvent des groupes de 1 ou 2 produits.

> **Décisions de l'étape 1b.** Principe : le plus simple qui reste juste, le reste est noté pour la phase 2.
>
> - **Filtres UV** : les 43 produits avec filtres UV sont gardés. Une colonne `contains_uv_filter` vaut vrai si la composition contient un filtre UV organique (seed `uv_filters`) **ou** si le nom du produit contient `spf`, `lsf` ou `fps` (mot entier). Un produit n'est comparé qu'aux produits de même valeur. Le dioxyde de titane et l'oxyde de zinc ne comptent pas (souvent opacifiants ou pigments).
> - **Séparateurs autres que la virgule** : ces listes (61 dans l'audit) sont exclues avec un motif.
> - **Barres obliques et parenthèses** : on garde le premier terme (`aqua/water/eau` → `aqua`, `aqua (water)` → `aqua`), sauf pour les noms officiels protégés (seed `protected_inci_names`, par exemple `caprylic/capric triglyceride`).
> - **Listes invalides** : moins de 3 ingrédients après découpage, exclues avec un motif.
> - **Doublons marque + nom** : on garde la fiche la plus récemment modifiée ; les autres sont tracées.
> - **Toutes les exclusions** (séparateurs, listes invalides, doublons) sont regroupées dans un seul modèle, `int_products_excluded`, avec un motif par produit.
> - **Bascule `dev` / `ci`** : le chemin du Parquet source est une variable dbt (`obf_face_care_path`) ; le Makefile la fait pointer vers la fixture quand `DBT_TARGET=ci`. La CI lance `make build DBT_TARGET=ci` après `make check`.
> - **Méthode de rapprochement** : `identity` (le token nettoyé sert lui-même de nom maître) ou `synonym`. La méthode `exact` arrivera avec CosIng en phase 2, quand le rapprochement sera validé contre un référentiel.
> - **Voisins** : top 20 par produit, même sous-catégorie et même `contains_uv_filter`, classés sur J seul.
> - **Même produit sous deux noms** : deux produits de la même marque avec J = 1 ne sont pas proposés comme voisins (très probablement le même produit traduit, par exemple CeraVe « Hydraterende Reinigingscrème » et « Hydrating Facial Cleanser »).
> - **Produits pour ongles** : exclus par la règle R1.1 (amendement 1 de l'[ADR 0002](adr/0002-regle-filtre-soins-visage.md)) : 22 dissolvants et 1 produit dépilatoire gardés à tort par l'exception « démaquillants ».

### 1b+ — Pondération par rareté

- [x] Poids d'un ingrédient = poids de position × idf, avec idf = ln(N / nombre de produits qui contiennent l'ingrédient), N = produits retenus
- [x] J sans idf conservé dans une colonne à part, pour comparer
- **Sortie :** les mêmes 5 exemples que l'étape 1b (un par sous-catégorie, meilleur voisin au J médian), présentés avant et après, et la distribution du J du meilleur voisin avant et après.

> **Pourquoi.** À l'étape 1b, la ressemblance des sérums et des masques vient surtout de la base (eau, glycérine, propanediol), présente presque partout : l'idf réduit le poids de ces ingrédients communs. Étape validée séparément, après la fusion de 1b.
>
> **Décisions prises.**
>
> - **Exposant réglable** : poids = w(p) × idf^`idf_power`, **0,5 par défaut** (comparaison avant / idf^1 / idf^0,5 dans [SCORING.md](SCORING.md)). Avec 1, la rareté écrase la position.
> - **Ingrédients présents partout** : pas de plancher (l'eau a un idf de 0,10) ; une union de poids nulle écarte la paire.
> - **Ingrédients vus dans un seul produit** : idf = 0 (seuil `idf_min_product_count` = 2). 2 697 ingrédients sur 3 998 sont dans ce cas, dans 667 produits sur 906 ; avec l'idf brut, ils pesaient en médiane 17 % du poids d'un produit sans pouvoir être communs.
> - Le classement des voisins se fait sur `similarity_j_idf` ; `similarity_j` (position seule) reste à côté.

### 1c — API

- [x] FastAPI en lecture seule : recherche d'un produit, top 5 des produits proches
- [x] Fiche produit, `/health`, documentation OpenAPI, CORS limité à localhost
- [x] Score de 0 à 100, étiquettes de ressemblance et ingrédients communs calculés dans dbt
- [x] Tests des routes (base DuckDB construite dans le test) et tests d'intégration en CI sur la base `ci`
- [x] Cibles Makefile `api` et `test-integration`
- **Sortie :** les deux routes répondent en local, avec leurs tests.

> **Décisions prises.**
>
> - **Dépendances** : `fastapi` et `uvicorn` (principal), `httpx` (dev) ; `duckdb` déclaré explicitement (l'API l'importe directement), à la version déjà verrouillée.
> - **Aucun calcul dans l'API** : score, étiquettes, recherche normalisée (`search_text`) et ingrédients communs (`fct_product_similarity_ingredient`) viennent de dbt.
> - **Étiquettes** « Très proche / Proche / Assez proche » : seuils provisoires 0,50 / 0,35 / 0,20 en `vars`, à caler à l'étape 1d. Le score de 0 à 100 n'est pas un pourcentage ([SCORING.md](SCORING.md)).
> - **Affichage** : les cartes de résultats montrent l'étiquette et les ingrédients communs principaux, sans score chiffré ; le score reste dans l'API pour le tri et la transparence technique ([PRD.md](PRD.md)).
> - `/compare/inci` reportée.

### 1d — Front

- [ ] Recherche et page de résultats
- [ ] Commande `make demo`
- **Sortie :** parcours complet fonctionnel en local sur les soins visage.

> **Décisions prises.**
>
> - **Polars** est ajouté à l'étape 1a pour l'ingestion.
> - **Chemin des données brutes** : Python télécharge l'export OBF, le filtre sur les soins visage et écrit du **Parquet dans `data/raw/`**. dbt déclare ces fichiers comme **sources** (lecture de Parquet externe par dbt-duckdb). Aucune table `raw` n'est donc créée par Python dans DuckDB : la frontière Python / dbt est le fichier Parquet.
> - **Cible `dev`** : tous les soins visage filtrés.
> - **Cible `ci`** : un Parquet figé de 200 produits, versionné dans `tests/fixtures/`, chargé **par le même chemin que les vraies données** (mêmes sources dbt, seul l'emplacement change selon la cible). Pas de seed dbt pour des données brutes : les seeds restent réservés aux référentiels saisis à la main.
> - **Reporté aux phases suivantes** : CosIng, actifs clés, profil fonctionnel, parfums, module de rapprochement assisté.

## Phase 2 — Qualité de la normalisation

- [ ] Rapprochement CosIng (nom INCI officiel, CAS, fonctions)
- [ ] Table de synonymes complète, rapprochement flou
- [ ] Méthode de rapprochement `exact` (validée contre CosIng), qui remplace `identity` de l'étape 1b
- [ ] Seuil de reconnaissance des ingrédients par produit (mesurable avec CosIng)
- [ ] Listes à séparateurs autres que la virgule (tirets, points, puces, retours à la ligne), exclues à l'étape 1b
- [ ] Listes en plusieurs langues (95 produits dans l'audit) et mentions « may contain »
- [ ] Dédoublonnage multilingue complet : un même produit vendu sous des noms traduits (à l'étape 1b, seule la règle « même marque et J = 1 » l'écarte des voisins)
- [ ] Normalisation des marques : variantes d'une même marque comptées comme des marques différentes (« Vivi verde » et « vivi verde coop » ; « Garnier Skinactive », « Garnier » et « L'Oréal, L'Oreal Consumer products, Garnier »). Conséquence : les règles « même marque » (doublons, J = 1) ne les voient pas
- [ ] Rapprochements laissés de côté à l'étape 1b, à trancher avec CosIng :
  - [ ] `vitamin e` (8 produits) et `vitamina e` (2) : `tocopherol` ou `tocopheryl acetate` ?
  - [ ] `ci 77891` (36) et `titanium dioxide` (33) : même molécule, fonctions différentes (pigment ou filtre UV) ;
  - [ ] `butyrospermum parkii` seul (13) : écrit « Butyrospermum Parkii (Shea Butter) » ou sans précision, beurre ou extrait selon le produit.
- [ ] PubChem et Wikidata
- [ ] Module de rapprochement assisté et son jeu d'évaluation
- [ ] `dim_ingredient` complet
- [ ] **Classification par nom** des produits sans catégorie ou à catégories génériques (règles R3/R4 de l'[ADR 0002](adr/0002-regle-filtre-soins-visage.md)) :
  - [ ] colonne `category_source` (`category` ou `name`) pour tracer l'origine de la classification ;
  - [ ] revue manuelle d'un échantillon pour mesurer la précision avant d'adopter la règle ;
  - [ ] objectif : 1 500 soins visage ou plus.
- [ ] Réévaluer l'exclusion des produits « visage et corps » (ADR 0002)
- [ ] Règles de qualité de [DATA_MODEL.md](DATA_MODEL.md) en tests dbt
- [ ] **Décider** le nom et la forme de `mart_data_quality` (préfixe hors convention, table dbt ou artefact d'exécution)
- **Sortie :** taux de reconnaissance ≥ 90 % sur l'échantillon, tests dbt au vert.

## Phase 3 — Score complet

- [ ] **Source de vérité unique pour les coefficients du score**, lue à la fois par dbt (`vars`) et par l'implémentation Python de `scoring/` (parité SQL / Python)
- [ ] Composantes A (actifs clés) et F (profil fonctionnel), en plus de J
- [ ] `fct_product_similarity` complet et explication du score dans l'API et le front
- [ ] Comparaison d'une liste INCI collée (US4)
- [ ] 20 paires de référence
- [ ] Réglage définitif de `idf_power` (0,5 depuis l'étape 1b+) sur le Rappel@5 des paires de référence
- [ ] Alléger de façon ciblée les ingrédients sans rapport avec l'efficacité, à partir des fonctions CosIng : allergènes de parfum à déclarer selon la réglementation européenne, conservateurs, régulateurs de pH. Justification (étape 1b+, idf^1) : la Butcher's Son Hydro Cream entrait dans le top 3 d'une crème L'Oréal grâce à deux allergènes de parfum (`alpha-isomethyl ionone`, `citronellol`), et le sérum Balea était rapproché par ses conservateurs (`sorbic acid`, `benzoic acid`, `dehydroacetic acid`).
- [ ] Tests unitaires dbt (`unit_tests`) sur les deux cas de la règle d'actifs ([SCORING.md](SCORING.md)) :
  - [ ] référence avec actif clé, candidat sans actif commun → score plafonné à 40
  - [ ] référence sans actif clé → A retirée, score = 100 × (0,85 J + 0,15 F)
- **Sortie :** Rappel@5 ≥ 75 % sur les soins.

## Phase 4 — Parfums

- [ ] Test de l'API Aromatheca et décision sur le volume du seed parfums
- [ ] Seed des notes
- [ ] `dim_note`
- [ ] **Définition mathématique** de « une note présente à un autre étage compte à moitié »
- [ ] Score par étage
- [ ] 20 paires de référence
- [ ] Univers parfums dans l'API et le front
- **Sortie :** Rappel@5 ≥ 75 % sur les parfums.

## Phase 5 — Mise en ligne

- [ ] Page Méthode et qualité
- [ ] Déploiement (front, API)
- [ ] Docs dbt publiées
- [ ] Rafraîchissement mensuel (`refresh.yml`)
- [ ] README, démo GIF
- [ ] Décisions d'architecture (ADR)
- **Sortie :** URL publique partageable sur le CV.

## Après le MVP

- **V2 :** affichage des prix (Open Prices et saisie datée, derrière un connecteur de prix générique), signalements, recherche de parfums par notes, solaires et autres catégories, embeddings comparés au score de base, variante Snowflake.
- **V3 :** scan de code-barres, OCR d'étiquette.

## Dette technique

- [ ] **Avertissement Starlette sur `TestClient`** (relevé à l'étape 1c, Starlette 1.10.0 via FastAPI 0.166.0, httpx 0.29.0). Les tests de l'API affichent : `` StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead. `` Décision : ne rien ajouter et ne pas filtrer l'avertissement ; à traiter quand FastAPI documentera la migration.

## Risques et parades

Les deux risques principaux sont la qualité des données OBF et la rareté des données ouvertes sur les parfums. Le premier se vérifie dès l'étape 1a (audit OBF), le second au début de la phase 4.

| Risque | Probabilité | Impact | Parade |
| --- | --- | --- | --- |
| Trop peu de soins visage avec une liste d'ingrédients exploitable | Moyenne | Élevé | Mesurer à l'étape 1a ; compléter à la main 100 produits populaires |
| Données ouvertes sur les notes de parfums trop maigres | Élevée | Élevé | Seed manuel de 150 à 300 parfums populaires, sources datées ; Aromatheca en complément |
| Saisie du seed parfums trop longue | Moyenne | Moyen | Limiter aux familles les plus demandées ; formulaire de saisie simple ou tableur structuré |
| Ingrédients ou notes en plusieurs langues, mal saisis | Élevée | Moyen | Tables de synonymes, rapprochement flou, rapports des termes non reconnus |
| Export CosIng difficile à obtenir ou incomplet | Moyenne | Moyen | Démarrer sans fonctions (score J + A), ajouter F ensuite |
| Score jugé peu pertinent | Moyenne | Élevé | Paires de référence par univers, réglage des coefficients |
| Liens cassés ou obsolètes | Moyenne | Faible | Contrôle HTTP mensuel en CI ; le lien OBF, toujours disponible, sert de secours |
| Périmètre qui gonfle | Élevée | Moyen | S'en tenir au périmètre du [PRD](PRD.md) ; tout ajout passe en V2 |
| Code généré mal compris | Moyenne | Élevé en entretien | Relire chaque changement, demander à Claude Code d'expliquer ses choix, rédiger soi-même les décisions d'architecture |

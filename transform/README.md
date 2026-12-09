# transform/

Projet dbt (adaptateur `dbt-duckdb`) : staging → intermediate → marts. Voir [docs/DATA_MODEL.md](../docs/DATA_MODEL.md).

- `models/staging/` : `stg_<source>__<entité>`, vues de renommage et typage.
- `models/intermediate/` : `int_*`, normalisation (tokenisation, rapprochement).
- `models/marts/` : `dim_*` et `fct_*`, tables lues par l'API.
- `seeds/` : référentiels saisis à la main. Étape 1b : `synonyms` (variantes → nom maître), `protected_inci_names` (noms officiels à barre oblique, gardés entiers), `uv_filters` (filtres UV organiques). À venir : actifs, liens, notes, paires de test.
- `tests/` : tests singuliers. Les tests unitaires dbt (`unit_tests`) sont dans les fichiers `_*__unit_tests.yml` à côté des modèles.
- `macros/` : macros du projet (`inci_weight` : poids de position du score).
- `sqlfluff_libs/` : imitations Python des macros de paquets (`dbt_utils`), pour le lint SQL seulement ; dbt utilise toujours les vrais paquets.

La source OBF est un fichier Parquet lu sur place : `data/raw/obf_face_care.parquet` en `dev`, la fixture `tests/fixtures/obf_face_care_sample.parquet` en `ci` (variable dbt `obf_face_care_path`, réglée par le `Makefile`). `make build` lance `dbt build` (seeds, modèles, tests) sur la cible `DBT_TARGET`.

Toujours lancer dbt **depuis ce dossier** (les chemins DuckDB de `profiles.yml` sont relatifs) ; la cible se choisit avec `DBT_TARGET` (`dev` par défaut). Le plus simple : passer par le `Makefile` racine.

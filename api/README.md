# api/

API FastAPI **en lecture seule** sur le fichier DuckDB produit par dbt (`make build`). Routes décrites dans [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md#3-api-et-interface-web) ; contrat de réponse dans `schemas.py` et sur `/docs` (OpenAPI).

```bash
make api                       # http://127.0.0.1:8000/docs, base data/dev.duckdb
make api DBT_TARGET=ci         # sur la base ci
make test-integration          # routes sur la base construite par make build
```

- **Aucun calcul ici** : score, étiquettes, recherche normalisée et ingrédients communs viennent des marts dbt (`dim_product`, `fct_product_ingredient`, `fct_product_similarity`, `fct_product_similarity_ingredient`). Les requêtes (`queries.py`) ne font que sélectionner et joindre, toujours paramétrées.
- **Base** : chemin dans `DUPE_FINDER_DB_PATH` (défaut : `data/dev.duckdb`). Une connexion en lecture seule par requête, fermée aussitôt, pour ne jamais bloquer `make build`.
- **CORS** : `localhost` et `127.0.0.1` seulement (tout port), méthode GET.
- Étape 1c : soins visage, score = J avec poids de rareté seul. Explication complète du score (A, F) en phase 3 ; `/compare/inci` reportée.

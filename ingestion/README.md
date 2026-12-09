# ingestion/

Téléchargement des sources ouvertes et écriture de fichiers **Parquet bruts dans `data/raw/`**. dbt les lit ensuite comme sources : Python n'écrit rien dans DuckDB ([docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md)).

## Open Beauty Facts (`ingestion/obf/`, étape 1a)

| Module | Rôle | Commande |
| --- | --- | --- |
| `download.py` | Télécharge l'export Parquet (Hugging Face), vérifie le SHA-256 publié, écrit les métadonnées de provenance | `make ingest` |
| `filters.py` | Règle R1 « soins visage » et sélection des colonnes (fonctions pures) | — |
| `build.py` | Construit `data/raw/obf_face_care.parquet` et son enregistrement de lignage | `make ingest` |
| `hard_cases.py` | Heuristiques de cas difficiles (audit et fixture) | — |
| `audit.py` | Indicateurs de l'extraction, rapport `data/raw/obf_face_care.audit.md` | `make audit` |
| `fixture.py` | Fixture CI de 200 produits, tirage déterministe | `make fixture` |

- **Version épinglée** : `make ingest` télécharge le commit `OBF_REVISION` du Makefile, celui de l'audit. Dernière version : `make ingest OBF_REVISION=main`.
- **Règle de filtre** : [ADR 0002](../docs/adr/0002-regle-filtre-soins-visage.md). **Audit** : [docs/AUDIT_OBF.md](../docs/AUDIT_OBF.md).
- Bibliothèque standard pour le réseau et les empreintes, Polars pour les données. Les tests (`tests/ingestion/`) n'accèdent ni au réseau ni au disque, sauf dossiers temporaires.

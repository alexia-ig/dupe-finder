# data/

**Contenu ignoré par git** (seuls ce README et `.gitkeep` sont versionnés).

- `raw/source/` : export Open Beauty Facts téléchargé (`beauty.parquet`) et ses métadonnées de provenance (`.meta.json` : URL épinglée, commit, date, taille, SHA-256, licence).
- `raw/obf_face_care.parquet` : soins visage retenus (règle R1), avec son enregistrement de lignage (`.meta.json`), et le rapport brut d'audit (`obf_face_care.audit.md`).
- `dev.duckdb`, `ci.duckdb`, `prod.duckdb` : bases produites par dbt, une par cible.

Tout se régénère avec `make ingest` puis `make audit`.

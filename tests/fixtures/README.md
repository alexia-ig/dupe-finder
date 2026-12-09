# tests/fixtures/

## `obf_face_care_sample.parquet`

Échantillon figé de 200 soins visage, tiré de `data/raw/obf_face_care.parquet` (règle R1, [ADR 0002](../../docs/adr/0002-regle-filtre-soins-visage.md)). Il sert de source dbt pour la cible `ci`, par le même chemin de chargement que les vraies données. Même schéma que le fichier brut.

- **Tirage déterministe** : graine `dupe-finder-ci-v1`, ordre fixé par `sha256(graine:code)`, au moins 3 produits par indicateur de cas difficile, répartition par sous-catégorie avec un minimum de 5. Détails : [ingestion/obf/fixture.py](../../ingestion/obf/fixture.py).
- **Lignage** : `obf_face_care_sample.parquet.meta.json` (empreinte du fichier, graine, effectifs, export source et son commit).
- **Régénérer** : `make ingest` puis `make fixture`. Le fichier ne change que si l'export source, la règle ou la graine changent.

## Licence

Données issues d'[Open Beauty Facts](https://world.openbeautyfacts.org/), © contributeurs d'Open Beauty Facts, sous [Open Database License (ODbL) 1.0](https://opendatacommons.org/licenses/odbl/1-0/) ; contenus sous [Database Contents License](https://opendatacommons.org/licenses/dbcl/1-0/). Cet échantillon est une base dérivée, redistribuée sous la même licence.

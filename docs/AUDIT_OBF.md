# Audit de l'export Open Beauty Facts — soins visage

> Étape 1a de la phase 1. Chiffres réels, calculés par `make audit` sur l'export épinglé ci-dessous. Rapport brut régénérable : `data/raw/obf_face_care.audit.md` (non versionné).

> **Amendement (2026-12-09, étape 1b).** Ces chiffres portent sur la règle R1 d'origine (1 028 produits). La règle R1.1 exclut en plus 22 dissolvants pour ongles et 1 produit dépilatoire, soit **1 005 produits** : voir l'amendement 1 de l'[ADR 0002](adr/0002-regle-filtre-soins-visage.md). Le rapport brut régénéré par `make audit` donne les chiffres de la règle en vigueur.

## 1. Source

| Élément | Valeur |
| --- | --- |
| Fichier | `beauty.parquet`, dépôt Hugging Face `openfoodfacts/product-database` (lien depuis https://world.openbeautyfacts.org/data) |
| Version | commit `ff6f2aa58d6a7b440200775d53ded8c931249ff8`, mis à jour le 2026-11-20 |
| Taille | 68 837 902 octets |
| SHA-256 | `d1bacef18cf9163c5d74b0ae0a12e8f33c9b332b047233cc1ea8feaa02f5770a` (identique à l'empreinte publiée) |
| Licence | ODbL 1.0 (base), Database Contents License (contenus) |
| Règle de filtre | R1, balises visage explicites ([ADR 0002](adr/0002-regle-filtre-soins-visage.md)) |
| Fichier produit | `data/raw/obf_face_care.parquet`, SHA-256 `5922c108…54661b9`, construction déterministe |

**Format.** Parquet, 91 colonnes. Les champs textuels (`product_name`, `ingredients_text`) sont des listes multilingues de paires `{lang, text}`. La clé `main` désigne la langue principale du produit ; elle existe pour 24 019 des 24 110 produits avec ingrédients. L'ingestion retient `main`, sinon la première liste non vide par ordre de code de langue.

**Reproduire.** `make ingest` (télécharge cette version précise, vérifie l'empreinte, construit le fichier) puis `make audit`.

## 2. Entonnoir

| Étape | Produits | Part de l'étape précédente |
| --- | --- | --- |
| Export complet | 80 841 | — |
| Avec au moins une liste d'ingrédients non vide | 24 110 | 29,8 % |
| Balisés soins visage (R1), avec ou sans ingrédients | 2 051 | — |
| **Soins visage (R1) avec liste d'ingrédients** | **1 028** | 50,1 % des 2 051 |

- **Seuls 29,8 % des produits de l'export ont une liste d'ingrédients.** C'est la première limite de la source.
- **Un soin visage balisé sur deux n'a pas de liste d'ingrédients** (1 023 sur 2 051) : ces produits sont inutilisables pour le score.
- 9 134 produits avec ingrédients n'ont aucune catégorie, et 5 218 n'ont que des catégories génériques : c'est le gisement de la classification par nom prévue en phase 2 (ADR 0002).
- **Filtres solaires non balisés : 43 soins retenus (4,2 %)** contiennent des filtres UV organiques (avobenzone, homosalate, octocrylene, ethylhexyl methoxycinnamate…), dont 36 crèmes hydratantes. Ce sont surtout des crèmes de jour avec SPF (« Soin de jour FPS 15 », « … SPF 50 ») qu'aucune balise ne range dans le solaire. La règle R1, fondée sur les balises, ne les exclut donc pas, alors que le PRD exclut les solaires (voir la section 8).

**Sous-catégories** (base de la comparaison « dans la même catégorie ») :

| Sous-catégorie | Produits | Part |
| --- | --- | --- |
| Crème hydratante (`moisturizer`) | 346 | 33,7 % |
| Nettoyant (`cleanser`) | 283 | 27,5 % |
| Masque ou exfoliant (`mask_exfoliant`) | 145 | 14,1 % |
| Sérum (`serum`) | 111 | 10,8 % |
| Tonique (`toner`) | 73 | 7,1 % |
| Visage sans type précis (`face_other`) | 47 | 4,6 % |
| Contour des yeux (`eye_care`) | 23 | 2,2 % |

## 3. Taux de remplissage

Sur les 1 028 produits retenus. Une valeur est « remplie » si elle n'est ni nulle, ni vide, ni composée uniquement d'espaces.

| Colonne | Rempli | Commentaire |
| --- | --- | --- |
| `code` (code-barres) | 100,0 % | Aucun doublon |
| `product_name` | 98,2 % | 19 produits sans nom : à exclure de la recherche ou à afficher par code |
| `brands` | 96,4 % | 37 produits sans marque : la règle d'unicité « marque + nom » ne s'applique pas à eux |
| `categories_tags` | 100,0 % | Par construction (filtre R1) |
| `ingredients_text` | 100,0 % | Par construction |
| `ingredients_lang` | 100,0 % | Langue déclarée par OBF, pas détectée |
| `lang` | 100,0 % | |
| `quantity` (contenance) | 90,1 % | Texte libre (« 50 ml », « 1 », « 14g ») : non normalisé |
| `last_modified_t` | 100,0 % | |

## 4. Langue des listes d'ingrédients

La langue est celle que déclare OBF pour la liste. Dans 99,8 % des cas, c'est la langue principale du produit.

| Langue | Produits | Part |
| --- | --- | --- |
| Anglais (`en`) | 421 | 41,0 % |
| Français (`fr`) | 329 | 32,0 % |
| Allemand (`de`) | 85 | 8,3 % |
| Néerlandais (`nl`) | 56 | 5,4 % |
| Turc (`tr`) | 49 | 4,8 % |
| Espagnol (`es`) | 33 | 3,2 % |
| Italien (`it`) | 14 | 1,4 % |
| Portugais (`pt`) | 13 | 1,3 % |
| 12 autres langues (`pl`, `ar`, `nb`, `ru`, `ro`, `el`, `fi`, `hu`, `lt`, `sv`, `vi`, `xx`) | 28 | 2,7 % |

**À nuancer.** La nomenclature INCI est en grande partie indépendante de la langue (noms latins ou anglais). Une liste déclarée `fr` peut être entièrement en INCI. Le vrai problème est le **mélange** : traductions ajoutées (« Aqua/Water/Eau »), mots courants traduits (« eau », « Wasser », « huile minérale »), notices multilingues collées (voir la section 6).

## 5. Longueur des listes

Découpage **naïf** sur les virgules et points-virgules, pour l'audit seulement. Le vrai découpage sera fait en dbt à l'étape 1b.

| Mesure | min | p10 | p25 | médiane | p75 | p90 | max |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Éléments | 1 | 5 | 13 | 21 | 29 | 39 | 85 |
| Caractères | 5 | 151 | 278 | 438 | 641 | 870 | 10 416 |

- **103 listes ont moins de 5 éléments** selon ce découpage :
  - 61 utilisent **un autre séparateur** que la virgule : tirets « - » (30), points « . » (29), puces « • » (17), retours à la ligne (6), barre verticale (1). Une liste peut en combiner plusieurs ;
  - 42 sont **réellement courtes ou invalides** : actifs seuls (« Salicylic Acid 2% », « Vitamin c, hyaluronic acid, »), texte sans rapport (« Test. », « Algérie »), description marketing.
- **9 listes dépassent 60 éléments**, et **4 dépassent 2 000 caractères** : notices complètes, souvent multilingues, collées dans le champ ingrédients.

## 6. Cas difficiles

Repérés par des heuristiques (`ingestion/obf/hard_cases.py`). Ce sont des **indicateurs pour orienter la normalisation**, pas une mesure exacte de la qualité : faux positifs et faux négatifs sont possibles.

| Indicateur | Ce qu'il repère | Produits | Part |
| --- | --- | --- | --- |
| `hc_slash` | Barre oblique | 576 | 56,0 % |
| `hc_parentheses` | Parenthèses | 448 | 43,6 % |
| `hc_multilingual` | Au moins deux mots « eau » de langues différentes (`water`, `eau`, `agua`, `wasser`, `acqua`) | 95 | 9,2 % |
| `hc_asterisk` | Astérisque (renvoi « *issu de l'agriculture biologique ») | 82 | 8,0 % |
| `hc_typo` | Élément proche d'un INCI courant sans lui être égal | 75 | 7,3 % |
| `hc_percent` | Pourcentage | 48 | 4,7 % |
| `hc_brackets` | Crochets | 29 | 2,8 % |
| `hc_prefix` | Préfixe « Ingredients: », « Ingrédients : »… | 17 | 1,7 % |
| `hc_non_latin` | Écriture non latine (cyrillique, arabe…) | 16 | 1,6 % |
| `hc_may_contain` | « May contain », « +/- » (colorants facultatifs) | 4 | 0,4 % |
| **Au moins un des indicateurs** | | **780** | **75,9 %** |

### Exemples

**Barres obliques : séparateur de traduction ou partie du nom officiel.**
- Traduction : « `Aqua/Water/Eau`, Aloe Barbadensis Leaf Juice… » (`0041507050365`).
- Nom INCI officiel, à **ne pas** couper : « `acrylates/c10-30 alkyl acrylate crosspolymer` » (`00022844`), « `Caprylic/Capric Triglyceride` ».
- Erreur de saisie : « Ethylhexy/Methoxycinnamate » (`00035187`).

**Parenthèses : synonyme, nom commun ou précision.**
- « `Water (Aqua)` », « `Butyrospermum Parkii (Shea Butter)` » (`0000933257014`).
- Parenthèse mal placée : « `CAPRYLIC (CAPRIC TRIGLYCERIDE)` » (`00012282`).

**Séparateurs autres que la virgule.**
- Points : « AQUA (WATER). PARAFFINUM LIQUIDUM. STEARIC ACID… » (`00002739`).
- Tirets : « AQUA - SODIUM LAURETH SULFATE - prunus armeniaca seed powder… » (`00034572`).

**Mélange de langues.**
- « Water / Aqua / Eau, Mineral Oil / Paraffinum Liquidum / Huile Minérale… » (`0020714598907`).

**Préfixes et texte parasite.**
- « INGREDIENTS: Water (eau), Glycerin… » (`0062600061515`).
- Texte de page web récupéré : « …Natural Fragrance [less] Read more on how to read an ingredient list &gt;&gt; » (`01133479`), avec des entités HTML non décodées.
- Actifs listés à part : « Avobenzone 2.8%, Homosalate 9.5%… Inactive ingredients: Water, Glycerin… » (`0302994113002`).

**Mentions de colorants facultatifs.**
- « [+/- MAY CONTAIN CI 77891 / TITANIUM DIOXIDE, CI 77491…] » (`3600522455967`).

**Écritures non latines et notices multilingues.**
- Russe, néerlandais et arabe mélangés dans une même liste (`3282770037753`, `3525801703006`).
- Texte manifestement issu d'une reconnaissance de caractères ratée : « MUTHLENE GLIMTOL, PPG-26-ВОЛЕТ-26, EDHNCHEXMOSEVERIN… » (`3666057216718`).

**Fautes et graphies non standard** (candidats, à confirmer) :
- fautes de frappe : « Phenoxyethandl », « Potassum Sorbate », « Ehtylhexylglycerin », « Buitylene Glycol », « Dimethlcone » ;
- confusion courante : « Xantham Gum » pour Xanthan Gum (8 produits) ;
- césures héritées de l'étiquette : « Niacina - mide », « BUTYLENE GLY - COL », « phenoxy - ethanol » ;
- espaces parasites : « Sod ium Hyaluronate », « p henoxyethanol » ;
- graphies d'autres langues : « niacinamida », « pantenol », « carbomère ».

## 7. Fraîcheur et unicité

- **Dernière modification des fiches** : la plus ancienne date du 2016-02-27, la médiane du 2026-02-17, la plus récente du 2026-11-19. La moitié des fiches a été modifiée dans les 9 derniers mois.
- **Âge de l'export** : publié le 2026-11-20. La règle de fraîcheur de [DATA_MODEL.md](DATA_MODEL.md) (≤ 35 jours) porte sur l'export, pas sur les fiches. Elle est à suivre au rafraîchissement, puisque la version est épinglée.
- **Codes-barres en double : 0.**
- **20 lignes partagent la même marque et le même nom normalisé** (minuscules, espaces réduits) : même produit vendu sous plusieurs codes-barres (formats, pays) ou vrais doublons. La règle d'unicité du modèle de données doit trancher.

## 8. Implications pour l'étape 1b (points à décider)

Ces constats orientent la normalisation simple de l'étape 1b. Rien n'est tranché ici.

1. **Séparateurs.** Couper seulement sur les virgules laisse 61 listes en un ou deux blocs. Faut-il gérer aussi les points, tirets et puces dès l'étape 1b, ou exclure ces listes ?
2. **Barres obliques.** Couper à chaque barre casserait des noms officiels (`Caprylic/Capric Triglyceride`). Il faudra soit une liste de noms protégés, soit traiter la barre comme un séparateur de **synonymes** au sein d'un même élément.
3. **Parenthèses.** Les traiter comme des synonymes du même ingrédient (« Water (Aqua) ») et non comme des éléments distincts.
4. **Nettoyage préalable.** Préfixes « Ingredients: », entités HTML, marqueurs de note (`*`, `°`, `²`), blocs « may contain / +/- », pourcentages.
5. **Listes invalides.** Seuil minimal pour qu'un produit entre dans le calcul du score (par exemple au moins 5 éléments reconnus), les autres étant marqués « fiabilité faible » ou exclus.
6. **Synonymes de l'eau.** `water`, `eau`, `aqua`, `wasser`, `agua` → `aqua` : c'est l'entrée la plus rentable de la petite table de synonymes.
7. **Doublons marque + nom** (20 lignes) : les dédoublonner, ou les garder et éviter qu'ils se proposent comme dupes l'un de l'autre.
8. **Soins avec filtres solaires** (43 produits, section 2) : les exclure (cohérent avec l'exclusion des solaires du PRD, mais une crème de jour SPF n'est pas un écran solaire), les garder avec un badge, ou les comparer seulement entre eux. Une exclusion se ferait sur la composition, pas sur les balises, et changerait donc la règle de l'ADR 0002.

## 9. Limites de l'audit

- Les cas difficiles et les fautes sont repérés par des **heuristiques** : les chiffres sont des ordres de grandeur. La précision du rapprochement sera mesurée en phase 2 sur un jeu de termes annotés.
- La longueur des listes repose sur un **découpage naïf** ; les chiffres changeront avec le vrai découpage de l'étape 1b.
- L'audit porte sur la **règle R1** seulement : les produits classés par nom (phase 2) devront être audités à leur tour.

# ADR 0002 — Règle de filtre « soins visage » sur Open Beauty Facts

- **Statut :** accepté
- **Date :** 2026-12-09
- **Auteur :** Alexia Igué (décision). Contexte et options rédigés avec Claude Code à partir de l'analyse de l'export.

## Contexte

L'étape 1a doit extraire les soins visage de l'export Open Beauty Facts (OBF) pour alimenter la tranche verticale de la phase 1. Le PRD visait 1 500 à 3 000 soins visage exploitables.

**Export analysé** : `beauty.parquet` du dépôt Hugging Face `openfoodfacts/product-database`, commit `ff6f2aa58d6a7b440200775d53ded8c931249ff8` (mis à jour le 2026-11-20), SHA-256 `d1bacef1…5770a`.

| Mesure | Produits |
| --- | --- |
| Export complet | 80 841 |
| Avec au moins une liste d'ingrédients non vide | 24 110 |
| … sans aucune catégorie | 9 134 |
| … avec seulement des catégories génériques (`open-beauty-facts`, `non-food-products`, `cosmetic-products`…) | 5 218 |

**Le vocabulaire des catégories est hétérogène.** Il mélange des balises canoniques de la taxonomie OBF (`en:face`, `en:facial-creams`, `en:micellar-water`) et du texte libre dans plusieurs langues (`en:Face serums`, `en:Cremas faciales`, `nl:Skincare`). La traîne est longue : 532 balises liées au visage concernent moins de 8 produits chacune.

**Exclusions imposées par le PRD** : solaires et maquillage. Parmi les produits balisés « visage », 471 relèvent aussi d'un univers exclu : baumes à lèvres (145), produits visage **et** corps (113 avec `body`, 91 avec `body-creams`), solaire (environ 190 toutes balises confondues), maquillage.

## Options envisagées

Dans toutes les options, les balises sont d'abord normalisées (minuscules, préfixe de langue retiré, espaces remplacés par des tirets) et les univers exclus sont retirés. Les démaquillants restent : ce sont des nettoyants. Les effectifs portent sur les produits avec une liste d'ingrédients.

### R1 — Balises visage explicites : 1 028 produits

Une balise désigne un type de soin visage (sérum, nettoyant, tonique, masque ou exfoliant, crème hydratante, contour des yeux) ou le visage en général (`face`, `soins-du-visage`…).

- Pour : fiabilité élevée, règle simple à expliquer et à tester.
- Contre : sous l'objectif du PRD.

### R2 — R1 + balises ambiguës : 1 115 produits

Ajoute les balises génériques de soin de peau (`skincare`, `skin-care`, `moisturizers`, `cleansers`, `serum`…) sans univers exclu.

- Pour : +87 produits.
- Contre : visage ou corps indéterminé ; les ajouts tombent presque tous en `face_other`, sans type exploitable pour comparer dans la même catégorie.

### R3 — R1 + classification par nom des produits sans catégorie : environ 1 546 produits

Mots-clés multilingues dans le nom du produit (« serum », « face wash », « crème de nuit », « Gesichtscreme »…), appliqués aux 9 134 produits sans catégorie : +518 après exclusion des noms qui mentionnent un filtre solaire (« LSF »).

- Pour : atteint l'objectif du PRD.
- Contre : précision non mesurée. Des erreurs sont visibles dans un échantillon (soin corps nommé « Serum Burst Lotion », crème avec filtre solaire).

### R4 — R2 + classification par nom pour les produits sans catégorie ou à catégories génériques : environ 1 829 produits

- Pour : volume maximal.
- Contre : bruit le plus élevé, précision non mesurée.

## Décision

**R1 pour la phase 1** (option C de l'arrêt de validation), décidée par Alexia Igué.

- La tranche verticale de la phase 1 n'a pas besoin de volume : elle doit d'abord fonctionner de bout en bout.
- La classification par nom (R3/R4) est **reportée en phase 2**, avec une colonne `category_source` (`category` ou `name`) et une revue manuelle d'un échantillon pour en mesurer la précision avant de l'adopter.
- **Produits « visage et corps »** : exclus pour l'instant, à réévaluer en phase 2.
- **BB et CC crèmes** : exclues. Elles sont teintées et souvent dotées d'un filtre solaire, deux critères déjà exclus par le PRD. Dans l'export analysé, les 24 produits concernés étaient déjà tous exclus par une autre balise (maquillage ou solaire) ; la règle explicite protège contre de futurs produits balisés seulement `bb-cream`.
- **`face_other`** (produits balisés visage sans type précis) : gardés. Ils ne sont comparés qu'entre eux.
- **Version de l'export épinglée** sur le commit `ff6f2aa` (`make ingest`, variable `OBF_REVISION`) pour que l'audit et ces chiffres restent reproductibles.

## Conséquences

- **Volume de la phase 1 : 1 028 soins visage**, répartis en crème hydratante (346), nettoyant (283), masque ou exfoliant (145), sérum (111), tonique (73), `face_other` (47) et contour des yeux (23).
- **L'objectif du PRD est révisé** : environ 1 000 soins visage en phase 1, 1 500 ou plus visés en phase 2 grâce à la classification par nom.
- Le contour des yeux (23 produits) est une sous-catégorie très mince : peu de voisins possibles pour la comparaison « dans la même catégorie ».
- La règle vit dans `ingestion/obf/filters.py`, versionnée (`RULE_VERSION`) et tracée dans les métadonnées de lignage de `data/raw/obf_face_care.parquet`. Toute évolution de la règle passe par un nouvel ADR ou une mise à jour de celui-ci.
- Ce qui ferait revoir la décision : une précision mesurée suffisante de la classification par nom en phase 2, ou un volume jugé insuffisant pour évaluer le score (Rappel@5 sur les paires de référence).

## Amendement 1 — 2026-12-09 : produits pour ongles (règle R1.1)

- **Auteur :** Alexia Igué (décision). Constat et chiffres établis avec Claude Code à l'étape 1b.

**Contexte.** À l'étape 1b, le calcul des voisins a fait apparaître des dissolvants pour vernis à ongles parmi les nettoyants visage (« Dissolvant pour les ongles » Leader Price et « Dissolvant » Casino, J = 1 entre eux). Cause : l'exception de la règle R1, prévue pour garder les démaquillants (`remov`, `demaquill`), annulait aussi l'exclusion « ongles » pour la balise `nail-polish-remover`, et l'exclusion « cheveux » pour `hair-removal`. Par ailleurs, le motif `nail` excluait aussi toute balise contenant `snail` (bave d'escargot), sans effet sur l'export analysé.

**Décision.** Les produits pour ongles sont exclus.

- L'exception est restreinte aux démaquillants du visage et des yeux : `make-up-remov` / `makeup-remov`, `demaquill`, `démaquill`.
- Les produits pour ongles sont exclus sans exception (balises `nail`, `ongle`, `nagel`, `dissolvant`), `nail` seulement comme mot entier de la balise, pour garder `snail-…`.
- Version de la règle : `R1.1-2026-12-09` (`RULE_VERSION`, tracée dans les métadonnées de lignage).

**Produits concernés.** 23 produits sortent, aucun n'entre :

- 22 dissolvants pour vernis à ongles (balise `nail-polish-remover`), tous classés nettoyants ;
- 1 masque dépilatoire pour les jambes (balise `hair-removal`), classé masque.

**Conséquences.** Le volume passe de 1 028 à **1 005 soins visage** : crème hydratante 346, nettoyant 261, masque ou exfoliant 144, sérum 111, tonique 73, `face_other` 47, contour des yeux 23. La fixture CI de 200 produits est retirée avec la même graine (3 dissolvants y figuraient). Les chiffres de [AUDIT_OBF.md](../AUDIT_OBF.md) restent ceux de la règle R1 d'origine.

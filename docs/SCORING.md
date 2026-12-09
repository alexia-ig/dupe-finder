# Algorithme de similarité — Dupe Finder

> Source : section 8 de [DOSSIER_CONCEPTION.md](DOSSIER_CONCEPTION.md), avec la règle de plafond corrigée (voir « Règles métier »). Ce fichier fait foi.

Le score combine trois composantes simples et explicables, calculées en SQL dans dbt. Les embeddings ne viennent qu'en V2, comparés à cette base.

## 1. Mode soins

**Principe de pondération.** En Europe, l'INCI liste les ingrédients par concentration décroissante. En dessous de 1 %, l'ordre est libre. On pondère donc fort les premières positions, puis on applique un plancher constant à la traîne de liste.

$$
w(p) = \max\left( \frac{1}{\sqrt{p}},\ w_{\min} \right) \quad \text{avec } w_{\min} = 0{,}15
$$

**Pondération par rareté (étape 1b+).** Un ingrédient présent presque partout (eau, glycérine) dit peu de chose sur la ressemblance de deux formules. Le poids de position est donc multiplié par l'idf de l'ingrédient :

$$
\text{poids}(i) = w(p_i) \times \text{idf}(i)^{\,\alpha} \quad \text{avec } \text{idf}(i) = \ln\frac{N}{n_i}
$$

- $N$ : nombre de produits retenus ; $n_i$ : nombre de produits retenus qui contiennent l'ingrédient $i$.
- $\alpha$ = `idf_power` (**0,5** par défaut, voir la décision ci-dessous) : un exposant inférieur à 1 atténue la rareté face à la position.
- **Pas de plancher** : un ingrédient présent partout a un idf proche de 0, c'est l'effet recherché. Si l'union des poids de deux produits vaut 0, la paire est écartée (pas de 0/0).
- **Ingrédients vus dans un seul produit** (moins de `idf_min_product_count` = 2 produits) : idf = 0. Ils ne peuvent jamais être communs à deux produits, ils ne feraient que gonfler l'union ; ce sont souvent des erreurs de saisie. Un actif rare mais réel sera pris en compte par la composante A.

**Décision sur l'exposant (étape 1b+, 2026-12-09).** Trois versions comparées sur les 906 soins visage retenus (`dev`, export `ff6f2aa`). Les valeurs de J ne sont pas comparables d'une version à l'autre (l'idf change l'échelle) : seuls l'ordre et le contenu des voisins se comparent.

| | Avant (position seule) | idf^1 | idf^0,5 |
| --- | --- | --- | --- |
| J du meilleur voisin : p10 · médiane · p90 | 0,164 · 0,286 · 0,539 | 0,098 · 0,178 · 0,473 | 0,132 · 0,213 · 0,511 |
| Top 3 identiques à « avant » | — | 63,5 % | 73,5 % |
| Meilleur voisin identique à « avant » | — | 61,9 % | 72,8 % |
| Part des top 3 de la même marque que la référence | 12,4 % | 12,8 % | 12,9 % |

- Les deux versions avec idf font disparaître l'eau et la glycérine des ingrédients communs les plus lourds. Ce qui ressort décrit la technologie de la formule (acides gras et potasse des mousses savon, polymères et peptides des crèmes).
- **idf^1 : la rareté écrase la position.** Des ingrédients de fin de liste (moins de 1 %, ordre libre) deviennent décisifs. Exemples : la Butcher's Son Hydro Cream entre dans le top 3 d'une crème L'Oréal grâce à deux allergènes de parfum (`alpha-isomethyl ionone`, `citronellol`) ; le sérum Balea est rapproché par ses conservateurs (`sorbic acid`, `benzoic acid`, `dehydroacetic acid`).
- **idf^0,5 retenu** (décision d'Alexia Igué) : la base commune ne domine plus, sans donner le premier rôle aux ingrédients mineurs. Réglage définitif en phase 3 avec le Rappel@5 sur les paires de référence.

**Composantes du score.**

1. **Jaccard pondéré sur tous les ingrédients** (J) : somme des poids minimum sur les ingrédients communs, divisée par la somme des poids maximum sur l'union, avec les poids ci-dessus. Le J à poids de position seuls (sans idf) est conservé à côté, pour comparaison.
2. **Recouvrement des actifs clés** (A) : Jaccard sur les seuls ingrédients du référentiel d'actifs (niacinamide, rétinol, acide salicylique…). Un dupe sans le même actif principal n'en est pas un.
3. **Profil fonctionnel** (F) : similarité cosinus entre les vecteurs de fonctions CosIng (humectant, émollient, conservateur…) pondérés par position.

Cas général (la référence contient au moins un actif clé) :

$$
\text{score} = 100 \times \left( 0{,}55\,J + 0{,}35\,A + 0{,}10\,F \right)
$$

Les coefficients sont des hypothèses de départ, à ajuster sur le jeu de 20 paires de référence ([PRD.md](PRD.md#2-périmètre-du-mvp)). Ils vivent dans `dbt_project.yml` comme variables, pas en dur dans le SQL (source de vérité unique partagée avec Python : voir [ROADMAP.md](ROADMAP.md), phase 3).

**Règles métier.**

- **Plafond sans actif commun.** Si la référence contient au moins un actif clé et que le candidat n'en partage aucun, le score est plafonné à 40/100.
- **Référence sans actif clé.** Si la référence ne contient aucun actif clé, la composante A est retirée et les poids renormalisés (pas de 0/0) :

  $$
  \text{score} = 100 \times \left( 0{,}85\,J + 0{,}15\,F \right)
  $$

- Les produits de fiabilité faible ([DATA_MODEL.md](DATA_MODEL.md)) sont affichés avec un badge, jamais masqués sans le dire.
- Même marque et même nom normalisé : exclu des résultats (c'est le même produit).

**Score et étiquettes (étape 1c, provisoires).**

- **Score de 0 à 100** = arrondi de 100 × J avec poids de rareté (`similarity_score`). En attendant A et F (phase 3), il ne contient que J. **Ce n'est pas un pourcentage de ressemblance** : un score de 50 ne veut pas dire « 50 % de la formule en commun ». Il sert au tri et reste exposé par l'API pour la transparence technique, mais **l'interface ne l'affiche pas** ([PRD.md](PRD.md)) : elle montre l'étiquette et les ingrédients communs principaux.
- **Étiquettes**, calculées dans dbt sur `similarity_j_idf`, seuils en variables :

  | Étiquette | Code | Seuil (`vars`) |
  | --- | --- | --- |
  | Très proche | `very_close` | ≥ 0,50 (`label_very_close_min`) |
  | Proche | `close` | ≥ 0,35 (`label_close_min`) |
  | Assez proche | `somewhat_close` | ≥ 0,20 (`label_somewhat_close_min`) |
  | (aucune) | null | < 0,20 : le voisin est renvoyé sans étiquette |

- **Origine des seuils** : distribution réelle (`dev`, 906 produits). Le meilleur voisin a un J idf de 0,167 au 25ᵉ centile, 0,213 en médiane, 0,288 au 75ᵉ, 0,511 au 90ᵉ ; 0,50 correspond donc à peu près au 90ᵉ centile. Sur les 4 439 paires du top 5 : 4 % « Très proche », 3 % « Proche », 23 % « Assez proche », 69 % sans étiquette.
- **Pour l'étape 1d** : **392 produits sur 906 (43 %) n'ont aucun voisin étiqueté** dans leur top 5 (dont 14 sans aucun voisin). La part varie beaucoup selon la sous-catégorie : nettoyant 26 %, crème hydratante 44 %, masque 44 %, sérum 49 %, tonique 59 %, `face_other` 78 %, contour des yeux 86 %. L'interface devra dire clairement quand aucun produit vraiment proche n'existe.
- Seuils **provisoires**, à caler à l'étape 1d en regardant les résultats dans l'interface.

**Explicabilité.** L'API renvoie, pour chaque résultat, l'étiquette, le nombre d'ingrédients communs et les plus lourds d'entre eux, classés par contribution (à terme aussi les trois composantes et les ingrédients propres à chaque produit). L'explication s'appuie sur l'étiquette et sur ces ingrédients partagés, jamais sur un pourcentage : « Assez proche : 12 ingrédients en commun, dont les principaux : myristic acid, lauric acid, potassium hydroxide ». Le score de 0 à 100 ne se lit pas comme une part de la formule (voir « Score et étiquettes »).

**Évaluation.** Rappel@5 sur les paires de référence, suivi dans un modèle dbt dédié pour voir l'effet de chaque changement de réglage.

## 2. Mode parfums

Pour un parfum, le score compare les notes par étage, plus la famille olfactive. Le cœur et le fond pèsent plus que la tête, qui s'évapore en quelques minutes.

$$
\text{score}_{\text{parfum}} = 100 \times \left( 0{,}20\,J_{\text{tête}} + 0{,}35\,J_{\text{cœur}} + 0{,}35\,J_{\text{fond}} + 0{,}10\,F_{\text{famille}} \right)
$$

- Chaque J est un Jaccard sur les notes maîtres de l'étage. Une note présente à un autre étage compte à moitié (définition mathématique à formaliser en phase 4, voir [ROADMAP.md](ROADMAP.md)).
- F vaut 1 si la famille principale est la même, 0,5 si elle est voisine (ambré et oriental, par exemple), 0 sinon.
- Si un parfum n'a pas de pyramide (notes à plat), on applique un seul Jaccard sur toutes les notes, et le résultat porte un badge « comparaison simplifiée ».
- Limite à afficher : des notes communes ne garantissent pas une odeur identique, car les dosages et les matières premières diffèrent.

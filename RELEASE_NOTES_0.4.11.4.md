# IAQuote 0.4.11.4 — identification universelle du catalogue

Cette archive contient l'application complète et remplace la V0.4.11.3.

## Correction architecturale

- La nature commerciale d'un article est déterminée par un référentiel indépendant du moteur de devis.
- Les 75 catégories non vides observées dans le catalogue de 270 articles sont couvertes explicitement.
- La catégorie importée depuis le CSV est prioritaire ; la désignation ne sert qu'aux catégories vides, inconnues ou explicitement ambiguës.
- La catégorie `Alimentation` distingue une unité ATX/SFX documentée d'un adaptateur ; `Alimentation PC` reste une alimentation complète.
- Les articles hors assemblage PC reçoivent l'état `identified` sans fausse exigence de socket, NVMe, puissance ou dimensions.
- Seules les familles dotées d'une grille utile sont qualifiées techniquement ; une information réellement nécessaire absente reçoit `needs_review`.
- Les anciens états `insufficient` et `not_applicable` ne sont plus produits. Ils restent lisibles jusqu'à la première requalification complète.
- Les cartes mémoire et disques externes restent distingués du stockage interne et ne peuvent plus être présélectionnés comme disque système d'un PC.
- Le JSON enrichi et les corrections manuelles ne sont jamais réécrits.

## Données et migration

Le schéma 12 ajoute seulement :

- `products.functional_family` ;
- `products.identification_status` ;
- `products.identification_source` ;
- `qualification_runs.identified_items`.

La migration est additive et idempotente. Elle ne reconstruit aucune table et ne modifie aucun identifiant, devis, enrichissement ou JSON source.

## Validation

- 51 diagnostics isolés, dont 11 défauts historiques attendus comme corrigés.
- Tests de couverture des 75 catégories du catalogue.
- Tests des catégories vides, de l'alimentation ambiguë et des familles inconnues.
- Tests empêchant le stockage amovible/externe de devenir le disque système d'un devis PC.

Après déploiement, lancer une qualification complète, option « Uniquement les articles non traités » décochée.

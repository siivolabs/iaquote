# IAQuote 0.4.11 — notes de livraison

Cette archive contient l'application complète, prête à être placée à la racine du dépôt.

## Résultat principal

IAQuote dispose maintenant d'un moteur unique de qualification pour les données existantes et futures. Le JSON enrichi original est conservé ; une représentation canonique séparée, traçable et régénérable alimente les contrôles techniques.

## Corrections validées

Les 11 défauts documentés par la V0.4.10 sont corrigés :

- distinction ventirad, ventilateur de boîtier et boîtier ;
- sockets AM4 et LGA1700 ;
- longueur GPU et hauteur de ventirad maximales ;
- puissance nominale des alimentations ;
- capacités mémoire et stockage, dont 1 To vers 1 000 Go ;
- priorité réelle des corrections manuelles ;
- avertissement lorsque la hauteur d'un ventirad est inconnue.

## Ergonomie

- Nouveau devis et Catalogue sont les deux entrées principales.
- Qualification, Enrichissement, Historique et Diagnostics sont regroupés sous Administration.
- La racine de l'application ouvre directement le formulaire de devis.
- Les diagnostics sont exportables en JSON ou CSV.
- Le bouton d'enrichissement est restauré et reste désactivé de manière sûre sans configuration de source.

## Compatibilité

Migration additive vers le schéma 10. Volume `iaquote_iaquote_data`, utilisateur `10001:0`, identifiants, devis, prestations et enrichissements originaux conservés.

## Vérifications locales

La suite déterministe et les tests Python passent. Les tests HTTP nécessitent Flask et sont également exécutés par la CI GitHub définie dans le dépôt.

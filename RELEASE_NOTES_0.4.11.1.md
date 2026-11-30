# IAQuote 0.4.11.1 — notes de livraison

Cette archive contient l'application complète et remplace la V0.4.11 sans migration supplémentaire.

## Correction ciblée

La capacité thermique en watts n'est plus exigée pour chaque ventirad ou watercooling. Son absence ne produit plus d'avertissement et ne rend jamais un refroidisseur incompatible à elle seule.

IAQuote applique désormais la politique suivante :

1. vérifier le type de refroidissement, le socket et les dimensions ;
2. appliquer une capacité ou recommandation constructeur lorsqu'elle est explicitement disponible ;
3. en l'absence d'indice thermique comparable, laisser Qwen3 arbitrer selon le processeur, l'usage, le silence recherché et le budget, sans inventer de valeur ;
4. lors d'une réparation déterministe, préférer les compatibilités physiques documentées avant le prix.

Une capacité explicitement insuffisante reste une erreur bloquante. Les incertitudes de socket ou de dimensions restent visibles, car elles concernent la compatibilité physique.

## Compatibilité

- aucune modification du schéma SQLite 10 ;
- volume `iaquote_iaquote_data`, identifiants, devis, prestations et enrichissements conservés ;
- mise à jour directe depuis la V0.4.11.

## Validation

- suite Python complète ;
- 40 diagnostics déterministes, dont `COMP-010` pour l'absence d'indice thermique ;
- tests ciblés sur la capacité explicite, l'absence de capacité, la réparation déterministe et les instructions transmises à Qwen3.
# IAQuote 0.4.11.3 — notes de livraison

Cette archive contient l'application complète et remplace la V0.4.11.2.

## Correction ciblée

- La qualification distingue désormais la RAM, le stockage interne, le stockage amovible, le stockage externe, les alimentations complètes et les accessoires d'alimentation.
- Une mémoire PC n'est plus contrôlée comme un stockage.
- Une carte mémoire ou un disque externe n'a plus à fournir une interface NVMe.
- Un adaptateur Molex/SATA n'est plus contrôlé comme une alimentation ATX et reçoit l'état `not_applicable`.
- Les champs canoniques automatiques hors contexte sont retirés pendant la requalification ; `technical_json` et `manual_technical_json` restent intacts.
- Les corrections manuelles conservent leur priorité, y compris lorsqu'elles renseignent explicitement un champ normalement absent de la famille.

## Données et migration

Le schéma 11 ajoute uniquement `qualification_runs.not_applicable_items`. La migration est additive, idempotente et ne reconstruit aucune table. Le volume Docker, les identifiants, les séquences, le JSON enrichi et les corrections vendeur sont conservés.

Après déploiement, relancer **Administration → Qualification du catalogue** afin de recalculer les familles, les JSON canoniques et les statuts.

## Validation attendue après déploiement

- Kingston 8 Go DDR4 3200 MHz CL22 1Rx16 : `qualified`, famille RAM, sans exigence NVMe.
- Kingston Canvas Select Plus SDCS3/64GB : `qualified`, stockage amovible, capacité conservée.
- Kingston XS2000 1 To : `qualified`, stockage externe, sans exigence NVMe.
- Nedis Adaptateur d'alimentation Molex vers 2x SATA : `not_applicable`, sans exigence de puissance PSU.

Exécuter ensuite les 46 diagnostics et vérifier qu'aucune régression n'est signalée.

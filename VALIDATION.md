# Validation de livraison — IAQuote V0.3.3

Date : 24 novembre 2026

## Incident traité

Lors d'un enrichissement global, les premières réponses HTTP 403 ont été suivies
de refus de connexion. Le worker précédent isolait chaque exception par article et
continuait donc à solliciter la source. Les refus réseau étaient enregistrés comme
des échecs produit et la tâche produisait une cascade d'erreurs.

La V0.3.3 traite désormais ces événements comme un problème global d'accès à la
source. Le premier 403, 429, refus de connexion, délai dépassé ou HTTP 5xx ouvre un
disjoncteur persistant. La référence en cours revient à `pending`, les suivantes ne
sont pas appelées, et la reprise doit être explicite.

## Contrôles exécutés sur la V0.3.3

- compilation de tous les fichiers Python : réussie ;
- contrôle syntaxique de `app/static/enrichment.js` avec Node.js : réussi ;
- rendu Jinja de la page suspendue avec motif, erreur et bouton de reprise : réussi ;
- migration d'une base au schéma historique vers le schéma 4 : réussie ;
- conservation des données historiques et de `last_error` : vérifiée ;
- migrations exécutées deux fois sans duplication ni perte : vérifiées ;
- HTTP 403 simulé : une seule tentative, tâche `blocked`, deux références `pending`,
  aucun enrichissement `failed` créé ;
- refus de connexion simulé : arrêt sur la première référence, aucune cascade ;
- HTTP 429 simulé : `Retry-After` persisté et reprise anticipée refusée ;
- lot prudent simulé : pause après une requête, reprise manuelle, fin du lot suivant ;
- appel direct du worker sur une tâche bloquée : aucune requête émise ;
- redémarrage simulé pendant une tâche : passage à `paused` et reprise manuelle requise ;
- construction du wheel `iaquote-0.3.3` : réussie ;
- modèles Jinja, JavaScript et CSS présents dans le wheel : vérifiés.

La suite de 38 tests de la V0.3.2 avait réussi sur l'archive source utilisée comme
base. Six régressions de sécurité réseau ont été ajoutées. Le miroir Python de cet
environnement ne fournissait pas Flask/Werkzeug ; la suite Pytest HTTP complète de
la V0.3.3 n'a donc pas pu être relancée ici. Le workflow GitHub Actions inclus doit
installer les dépendances réelles et exécuter `python -m pytest -q` avant toute
construction ou publication de l'image. Une publication GHCR n'est pas considérée
comme validée tant que ce workflow n'est pas vert.

## Garanties de données

- migration SQLite 4 additive et idempotente ;
- aucun `DROP TABLE`, remplacement du fichier SQLite ou effacement du volume dans
  le code d'exécution ;
- fiches déjà vérifiées réutilisées ;
- état du disjoncteur conservé dans `enrichment_jobs` (`block_reason`, `blocked_at`,
  `resume_not_before`, `last_error`, `requests_in_run`) ;
- anciens produits, enrichissements, tâches, erreurs et devis conservés.

## Périmètre réseau

Aucun catalogue externe n'a été contacté pendant cette validation. Les contrôles
réseau utilisent des réponses simulées afin de ne pas créer de trafic ni risquer
une nouvelle restriction. La cadence par défaut est de 15 secondes et le lot de
20 requêtes, mais ces valeurs ne constituent pas une autorisation de la source.
L'utilisation reste subordonnée aux modalités d'accès acceptées par son exploitant.

# Migration vers IAQuote 0.4.5

La migration est exécutée au démarrage dans une transaction. Elle ne supprime, ne renomme et ne reconstruit aucune table ou colonne.

## Schéma 9

La V0.4.5 conserve toutes les tables du schéma 8 et ajoute une seule table, `generation_events_v4`, pour le suivi en temps réel :

- identifiant auto-incrémenté et référence vers `generation_runs_v4.id` ;
- étape et pourcentage réel ;
- niveau, message en langage courant et détails techniques JSON ;
- horodatage UTC.

La création est additive et idempotente. Les générations historiques, leurs métriques du schéma 8 et toutes les propositions restent inchangées. Aucun événement artificiel n'est ajouté aux anciennes générations.

Le mécanisme d'écriture adaptative de la V0.4.2 est conservé :

- `quotes` reçoit les champs historiques obligatoires lorsqu'ils existent ;
- le schéma V0.4 historique conserve `client_name`, `constraints_text` et la relation `proposals_v4.quote_id -> quote_requests_v4.id` ;
- le schéma compact conserve sa relation par `quotes.id` ;
- les lignes de proposition utilisent les colonnes d'instantané déjà présentes.

Aucune colonne `quote_id` n'est ajoutée à une table historique et aucune clé existante n'est remappée.

## Procédure sûre

```bash
docker run --rm --user 0:0 -v iaquote_iaquote_data:/data:ro \
  -v "$PWD":/backup alpine sh -c 'cp /data/devisia.sqlite /backup/devisia-before-0.4.5.sqlite'
```

Déployer ensuite sans supprimer `iaquote_iaquote_data`.

Les tests automatisés reconstruisent le schéma historique, préservent 279 articles et les identifiants existants, puis créent un nouveau devis et une proposition complète. Ils vérifient aussi DIMM/SO-DIMM, le refroidissement CPU, les pertes de performances GPU, le positionnement des boîtiers, le calcul électrique, les événements de progression et les compteurs Ollama.

## Retour arrière

Arrêter 0.4.5 puis redéployer l'image 0.4.4. La table `generation_events_v4` est ignorée par la V0.4.4 et peut rester en place ; ne pas la supprimer pour éviter une opération destructive. Restaurer la sauvegarde uniquement si les données applicatives créées après le déploiement doivent elles aussi revenir à leur état antérieur.

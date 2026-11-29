# Migration vers IAQuote 0.4.4

La migration est exécutée au démarrage dans une transaction. Elle ne supprime, ne renomme et ne reconstruit aucune table ou colonne.

## Schéma 8

La V0.4.4 ne modifie pas le schéma SQLite. Elle conserve le schéma 8 introduit par la V0.4.3, dont les quatre compteurs de `generation_runs_v4` :

- `prompt_chars` ;
- `prompt_tokens` ;
- `completion_tokens` ;
- `model_calls`.

L'ajout est idempotent. Les générations historiques restent valides et reçoivent simplement zéro pour les métriques qui n'étaient pas enregistrées.

Le mécanisme d'écriture adaptative de la V0.4.2 est conservé :

- `quotes` reçoit les champs historiques obligatoires lorsqu'ils existent ;
- le schéma V0.4 historique conserve `client_name`, `constraints_text` et la relation `proposals_v4.quote_id -> quote_requests_v4.id` ;
- le schéma compact conserve sa relation par `quotes.id` ;
- les lignes de proposition utilisent les colonnes d'instantané déjà présentes.

Aucune colonne `quote_id` n'est ajoutée à une table historique et aucune clé existante n'est remappée.

## Procédure sûre

```bash
docker run --rm --user 0:0 -v iaquote_iaquote_data:/data:ro \
  -v "$PWD":/backup alpine sh -c 'cp /data/devisia.sqlite /backup/devisia-before-0.4.4.sqlite'
```

Déployer ensuite sans supprimer `iaquote_iaquote_data`.

Les tests automatisés reconstruisent le schéma historique, préservent 279 articles et les identifiants existants, puis créent un nouveau devis et une proposition complète. Ils vérifient aussi la taille bornée du prompt compact, la tolérance budgétaire, les corrections ciblées et les compteurs Ollama.

## Retour arrière

Arrêter 0.4.4 puis redéployer l'image 0.4.3. Aucune migration inverse n'est requise, car la V0.4.4 n'ajoute ni table ni colonne. Restaurer la sauvegarde uniquement si les données applicatives ont été modifiées après le déploiement et doivent elles aussi revenir à leur état antérieur.

# Migration vers IAQuote 0.4.2

La migration est exécutée au démarrage dans une transaction. Elle ne supprime ni ne renomme aucune table ou colonne. Elle ajoute uniquement la table `generation_runs_v4`, les index manquants et l'entrée de migration 7.

## Procédure sûre

```bash
docker run --rm --user 0:0 -v iaquote_iaquote_data:/data:ro \
  -v "$PWD":/backup alpine sh -c 'cp /data/devisia.sqlite /backup/devisia-before-0.4.2.sqlite'
```

Déployer ensuite sans supprimer `iaquote_iaquote_data`. Les identifiants SQLite existants sont conservés, car aucune table historique n'est recréée et aucune séquence n'est réinitialisée.

## Retour arrière

Arrêter 0.4.2, restaurer la sauvegarde si nécessaire, puis redéployer l'image 0.4.1. La nouvelle table de diagnostic peut également rester présente : 0.4.1 l'ignore.

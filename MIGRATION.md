# Migration vers IAQuote 0.4.10

La migration est exécutée au démarrage dans une transaction. Elle ne supprime, ne renomme et ne reconstruit aucune table ou colonne.

## Schéma 9 inchangé

La V0.4.10 conserve intégralement le schéma 9 de la V0.4.9. Aucune table ni colonne n'est ajoutée. Les tables de devis, d'enrichissement, de progression et tous leurs identifiants restent inchangés.

La V0.4.10 n'apporte aucune correction au moteur de génération ou de validation. Elle ajoute uniquement un référentiel de diagnostics en lecture seule et son écran d'administration. Tous les comportements de la V0.4.9 restent actifs, notamment les références `106002`, `S1960012` et `C03E0001` pour Montage, BIOS et Installation :

- les choix de prestations sont mémorisés dans la demande existante, sans nouvelle colonne ;
- le JSON enrichi original reste inchangé et la normalisation est calculée en lecture seule ;
- les corrections manuelles restent prioritaires ;
- les écritures adaptatives V0.4.7, dont `imported_at` et les coûts inconnus à `NULL`, restent actives ;
- les enrichissements, caractéristiques manuelles, identifiants et séquences restent en place ;
- aucune copie, reconstruction ou réimportation du catalogue n'est effectuée.

Le mécanisme d'écriture adaptative des devis reste lui aussi inchangé :

- `quotes` reçoit les champs historiques obligatoires lorsqu'ils existent ;
- le schéma V0.4 historique conserve `client_name`, `constraints_text` et la relation `proposals_v4.quote_id -> quote_requests_v4.id` ;
- le schéma compact conserve sa relation par `quotes.id` ;
- les lignes de proposition utilisent les colonnes d'instantané déjà présentes.

Aucune colonne `quote_id` n'est ajoutée à une table historique et aucune clé existante n'est remappée.

## Procédure sûre

```bash
docker run --rm --user 0:0 -v iaquote_iaquote_data:/data:ro \
  -v "$PWD":/backup alpine sh -c 'cp /data/devisia.sqlite /backup/devisia-before-0.4.10.sqlite'
```

Déployer ensuite sans supprimer `iaquote_iaquote_data` et sans modifier l'utilisateur `10001:0`.

La suite de développement continue de recréer ses propres bases temporaires. Le nouveau référentiel embarqué ne crée aucune base : il bloque explicitement SQLite et le réseau dans ses processus enfants, puis vérifie classification, normalisation, compatibilités, contraintes commerciales et prestations avec des fiches figées.

## Retour arrière

Arrêter 0.4.10 puis redéployer l'image 0.4.9. Le schéma est identique ; aucune suppression de table ni restauration n'est nécessaire. Restaurer la sauvegarde uniquement si les données applicatives créées après le déploiement doivent elles aussi revenir à leur état antérieur.

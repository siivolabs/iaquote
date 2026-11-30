# Migration vers IAQuote 0.4.7

La migration est exécutée au démarrage dans une transaction. Elle ne supprime, ne renomme et ne reconstruit aucune table ou colonne.

## Schéma 9 inchangé

La V0.4.7 conserve intégralement le schéma 9 de la V0.4.6. Aucune table ni colonne n'est ajoutée par ce correctif. Les tables de devis, d'enrichissement, de progression et tous leurs identifiants restent inchangés.

La correction de `products.imported_at` se situe volontairement dans la couche d'écriture :

- `PRAGMA table_info(products)` détermine les colonnes réellement présentes ;
- une création renseigne `imported_at` avec l'horodatage UTC si la colonne existe ;
- une modification ne touche jamais `imported_at` et ne remplace que les champs éditables ;
- un coût d'achat non renseigné reste `NULL` ;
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
  -v "$PWD":/backup alpine sh -c 'cp /data/devisia.sqlite /backup/devisia-before-0.4.7.sqlite'
```

Déployer ensuite sans supprimer `iaquote_iaquote_data` et sans modifier l'utilisateur `10001:0`.

Les tests automatisés recréent les schémas compact et historique, préservent les articles et identifiants existants, créent et modifient des articles hardware/software/service avec `imported_at`, puis vérifient les devis, les compatibilités, les prestations, le NVMe, l'équilibre CPU/GPU, les alternatives, les quatre statuts de validation, la progression et les compteurs Ollama.

## Retour arrière

Arrêter 0.4.7 puis redéployer l'image 0.4.6. Le schéma est identique ; aucune suppression de table ni restauration n'est nécessaire. Restaurer la sauvegarde uniquement si les données applicatives créées après le déploiement doivent elles aussi revenir à leur état antérieur.

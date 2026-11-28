# Migration vers IAQuote 0.4.1 depuis IAQuote 0.3.x ou 0.4.0

1. Sauvegarder le volume `iaquote_data` par précaution.
2. Publier le contenu de ce dossier à la racine du dépôt.
3. Laisser la CI tester puis publier l'image.
4. Dans Dockge, effectuer **Pull**, puis **Recreate/Deploy**.
5. Ne pas supprimer ni recréer le volume `iaquote_data`.
6. Vérifier `/api/health`, le catalogue, puis une proposition de test.

L'image s'exécute avec l'identité historique `10001:0`, également imposée par
`compose.yml`. Un volume 0.3.x appartenant à `10001:0` est donc réutilisé sans
`chown`, sans copie de base et sans exécution en root.

Au premier démarrage, l'application :

- conserve les colonnes et tables existantes;
- ajoute uniquement les colonnes V0.4.x manquantes;
- conserve `stock_shop` et `stock_central` séparément;
- maintient l'ancien champ `stock` comme reflet du stock boutique;
- tente de reprendre les JSON techniques depuis les tables d'enrichissement historiques reconnues;
- ne remplace aucune correction manuelle existante lors des imports suivants.

Si les droits du volume ont déjà été changés manuellement vers `100:101` pour
contourner la régression 0.4.0, restaurer `10001:0` après sauvegarde avant de
redéployer. Cette opération n'est pas nécessaire pour un volume 0.3.x intact.

Aucune base SQLite n'est incluse dans l'archive.

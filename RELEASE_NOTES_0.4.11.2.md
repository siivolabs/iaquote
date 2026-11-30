# IAQuote 0.4.11.2 — notes de livraison

Cette archive contient l'application complète et remplace la V0.4.11.1 sans migration de schéma supplémentaire.

## Correctifs

- cartes microSD/SDHC/SDXC exclues de la famille RAM ;
- minimum de 16 Go de mémoire installée pour les PC gaming neufs ;
- présélection gaming orientée vers les références de 16 Go ou plus ;
- hauteur du Fox Spirit GT120 (150 mm) normalisée depuis le texte enrichi existant ;
- composants non concernés préservés pendant une correction ciblée ;
- références proposées, retenues, ajoutées et supprimées tracées pour chaque tentative.

## Garanties de compatibilité

- aucune table ou colonne SQLite ajoutée, supprimée ou reconstruite ;
- `technical_json`, corrections manuelles et données qualifiées existantes préservés ;
- volume `iaquote_iaquote_data`, utilisateur Docker `10001:0` et port `8094` inchangés ;
- fonctionnalités validées des V0.4.11 et V0.4.11.1 conservées.

## Validation incluse

- 43 diagnostics déterministes sans accès réseau, SQLite de production ni Ollama ;
- tests ciblés couvrant classification microSD, hauteur GT120, plancher RAM, verrouillage des rôles et traçabilité avant/après ;
- suite Python complète et construction Docker à exécuter dans la CI avant publication.

## Déploiement

1. sauvegarder le volume `iaquote_iaquote_data` ;
2. remplacer le contenu du dépôt par celui de l'archive ;
3. attendre la réussite de la CI et la publication de l'image `0.4.11.2` ;
4. dans Dockge, effectuer **Pull**, puis **Recreate/Deploy** sans supprimer le volume ;
5. vérifier `/api/health`, les 43 diagnostics et une génération Fortnite/Roblox.
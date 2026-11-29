# IAQuote 0.4.2

IAQuote est une application locale de préparation de propositions commerciales. La version 0.4.2 fiabilise le cœur de génération sans remplacer la base SQLite, les identifiants, les tables historiques ni les fonctionnalités 0.4.1.

## Fiabilité de génération

- présélection contextuelle sur tout le catalogue disponible, avec couverture des rôles indispensables ;
- application des contraintes explicites (AMD/Intel, budget, usages) ;
- validation de la complétude, du stock, du budget et des incompatibilités déterministes ;
- deux demandes de correction à Qwen3 avant de déclarer la proposition invalide ;
- aucun fallback commercial : une indisponibilité Ollama ou une réponse invalide ne crée aucune ligne dans `proposals_v4` ;
- suivi progressif et diagnostic persistant dans la nouvelle table additive `generation_runs_v4` ;
- trois arguments commerciaux obligatoires et adaptés à la demande.

## Compatibilité

- `DATABASE_PATH=/data/devisia.sqlite` inchangé ;
- utilisateur Docker historique `10001:0` inchangé ;
- volume externe `iaquote_iaquote_data` monté sur `/data` ;
- tables `products`, `quotes`, `quote_requests_v4`, `proposals_v4`, `proposal_lines_v4`, `pack_items`, enrichissements et données existantes conservées ;
- migration additive et idempotente vers le schéma 7 ;
- aucune base SQLite incluse dans le dépôt ou l'archive.
- création de devis compatible avec les colonnes obligatoires conservées par les bases 0.3.x, sans modification de leur schéma ;
- prise en charge du schéma V0.4 historique (`client_name`, `constraints_text`, propositions liées à la demande) et du schéma compact V0.4.2 ;
- instantanés de lignes complets dans `proposal_lines_v4`, avec conservation des désignations, prix, stocks, caractéristiques et connaissances du schéma existant.

## Déploiement

1. Sauvegarder le volume `iaquote_iaquote_data`.
2. Publier le contenu de cette archive à la racine du dépôt.
3. Attendre la réussite de la CI et la publication des images `ghcr.io/siivolabs/iaquote:latest` et `ghcr.io/siivolabs/iaquote:0.4.2`.
4. Dans Dockge : **Pull**, puis **Recreate/Deploy**.
5. Ne pas supprimer le volume et ne pas modifier ses permissions.
6. Vérifier : `curl -sS http://127.0.0.1:8094/api/health`.

Réponse attendue : `{"database":"ok","status":"ok","version":"0.4.2"}`.

## Développement

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e '.[test]'
pytest
flask --app 'app:create_app' run --host 0.0.0.0 --port 8094
```

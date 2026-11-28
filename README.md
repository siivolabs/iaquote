# IAQuote 0.4.1

IAQuote est une application locale de préparation de propositions commerciales. La version 0.4.1 conserve le catalogue universel de la 0.4.0 (matériel, logiciel, prestation, pack), les caractéristiques JSON dynamiques, les connaissances complémentaires facultatives, la génération avec Qwen3/Ollama, les alternatives, la comparaison et les vues vendeur/client séparées. Elle corrige la compatibilité Docker avec les volumes historiques.

## Déploiement

1. Sauvegarder puis conserver le volume Docker existant contenant `/data/devisia.sqlite`.
2. Construire/publier l'image ou laisser la CI publier `ghcr.io/siivolabs/iaquote:latest`.
3. Déployer `compose.yml` dans Dockge.
4. Ne jamais supprimer le volume `iaquote_data` pendant une mise à niveau.

La migration est additive et idempotente. Elle conserve toutes les tables et colonnes existantes, ajoute le schéma V0.4.x et ne remplace aucune correction manuelle par un import CSV. L'image et le fichier Compose utilisent explicitement l'identité historique `10001:0`; aucune modification des droits du volume 0.3.x n'est nécessaire.

## Variables principales

- `DATABASE_PATH=/data/devisia.sqlite`
- `OLLAMA_BASE_URL=http://host.docker.internal:11434`
- `OLLAMA_MODEL=qwen3:32b`
- `OLLAMA_TIMEOUT_SECONDS=180`
- `ENRICHMENT_DELAY_SECONDS=30`
- `ENRICHMENT_BATCH_SIZE=0` (`0` = pas de limite de lot)
- `ENRICHMENT_URL_TEMPLATE` vide par défaut
- `ENRICHMENT_ALLOWED_HOSTS` liste séparée par des virgules

L'enrichissement sortant est désactivé tant qu'aucun modèle d'URL et aucun hôte autorisé ne sont configurés. Les refus HTTP 403/429 et les erreurs réseau suspendent immédiatement la tâche.

## Développement

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e '.[test]'
pytest
flask --app 'app:create_app' run --host 0.0.0.0 --port 8094
```

## Santé

```bash
curl -sS http://127.0.0.1:8094/api/health
```

Réponse attendue : `{"database":"ok","status":"ok","version":"0.4.1"}`.

## Calcul des coûts des prestations

Une prestation créée sans prix d'achat fournisseur est considérée comme ayant un coût direct d'achat nul dans une proposition. Les articles matériels, logiciels et packs conservent au contraire un coût inconnu lorsque leur prix d'achat HT n'est pas renseigné. Ainsi, le mode de repli hors ligne peut enregistrer une marge globale pour un PC assemblé comprenant une prestation de montage, sans masquer un coût produit réellement manquant.

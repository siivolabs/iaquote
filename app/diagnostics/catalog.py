from __future__ import annotations

from collections import OrderedDict

BASELINE_VERSION = "0.4.9"

CATEGORIES = OrderedDict([
    ("classification", {
        "label": "Classification des articles",
        "module": "app.diagnostics.cases_classification",
        "description": "Fonction principale des composants et distinction des familles de refroidissement.",
    }),
    ("normalization", {
        "label": "Normalisation technique",
        "module": "app.diagnostics.cases_normalization",
        "description": "Lecture déterministe des libellés enrichis sans réécriture du catalogue.",
    }),
    ("compatibility", {
        "label": "Compatibilités matérielles",
        "module": "app.diagnostics.cases_compatibility",
        "description": "Sockets, mémoire, dimensions, refroidissement et puissance.",
    }),
    ("commercial", {
        "label": "Contraintes commerciales",
        "module": "app.diagnostics.cases_commercial",
        "description": "Usages, marque, stockage, budget, prix et marges.",
    }),
    ("services", {
        "label": "Prestations",
        "module": "app.diagnostics.cases_services",
        "description": "Choix explicites, références déterministes et calcul des prestations.",
    }),
])

# État de référence constaté sur le code V0.4.9. Un échec portant l'un de ces
# identifiants est affiché comme défaut historique, jamais comme succès. Si le
# test passe dans une version ultérieure, il est affiché comme « corrigé ».
KNOWN_DEFECTS = {
    "CLS-001": {
        "title": "Arctic Freezer 36 classé comme processeur",
        "expected": "cooler",
        "observed": "cpu",
        "component": "app.services.proposals._role",
    },
    "CLS-004": {
        "title": "Un boîtier est interprété comme refroidisseur CPU",
        "expected": "aucun type de refroidissement",
        "observed": "cpu_cooler",
        "component": "app.services.compatibility.cooling_kind",
    },
    "NORM-001": {
        "title": "Socket AM4 de la carte mère B550 non normalisé",
        "expected": "am4",
        "observed": "absent",
        "component": "app.services.normalization.normalized_technical",
    },
    "NORM-002": {
        "title": "Socket Intel 1700 du Core i5-12400F non normalisé",
        "expected": "lga1700",
        "observed": "absent",
        "component": "app.services.normalization.normalized_technical",
    },
    "NORM-003": {
        "title": "Longueur GPU maximale du CS-110 non normalisée",
        "expected": "255 mm",
        "observed": "absent",
        "component": "app.services.normalization.normalized_technical",
    },
    "NORM-004": {
        "title": "Hauteur ventirad maximale du CS-110 non normalisée",
        "expected": "138 mm",
        "observed": "absent",
        "component": "app.services.normalization.normalized_technical",
    },
    "NORM-005": {
        "title": "Puissance Textorm TX350+ non normalisée",
        "expected": "350 W",
        "observed": "absent (le repli du validateur trouve 350 W)",
        "component": "app.services.normalization.normalized_technical",
    },
    "NORM-006": {
        "title": "Capacité G.Skill Aegis 16 Go non normalisée",
        "expected": "16 Go",
        "observed": "absent",
        "component": "app.services.normalization.normalized_technical",
    },
    "NORM-007": {
        "title": "Capacité SSD 1 To convertie en 1 Go",
        "expected": "1000 Go",
        "observed": "1 Go",
        "component": "app.services.normalization.normalized_technical",
    },
    "NORM-010": {
        "title": "Une correction manuelle de socket ne remplace pas une valeur enrichie différente",
        "expected": "lga1700 prioritaire",
        "observed": "socket canonique indéterminé lorsque AM4 et LGA1700 coexistent",
        "component": "app.services.normalization.normalized_technical",
    },
    "COMP-009": {
        "title": "Hauteur de ventirad inconnue non signalée",
        "expected": "avertissement de compatibilité dimensionnelle indéterminée",
        "observed": "aucun diagnostic dimensionnel",
        "component": "app.services.compatibility.check",
    },
}

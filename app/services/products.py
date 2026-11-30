from __future__ import annotations

from ..db import utcnow


def _table_info(con) -> list:
    return list(con.execute('PRAGMA table_info("products")'))


def _column_name(row) -> str:
    return row["name"] if hasattr(row, "keys") and "name" in row.keys() else row[1]


def insert_compatible(con, data: dict) -> None:
    """Create an article without rebuilding a historical products table.

    Genuine V0.3/V0.4 databases can retain ``products.imported_at TEXT NOT
    NULL``. SQLite deliberately leaves that table intact, so writes adapt to
    the columns already on disk and preserve all unrelated data.
    """
    if con.execute("SELECT 1 FROM products WHERE code=?", (data["code"],)).fetchone():
        raise ValueError(f"La référence {data['code']} existe déjà.")
    now = utcnow()
    candidates = {
        **data,
        "type_manually_set": 1,
        "active": 1,
        "created_at": now,
        "updated_at": now,
        # Filtered out on newer databases, required by historical ones.
        "imported_at": now,
    }
    info = _table_info(con)
    available = {_column_name(row) for row in info}
    values = {name: value for name, value in candidates.items() if name in available}
    missing = []
    for row in info:
        name = _column_name(row)
        notnull = row["notnull"] if hasattr(row, "keys") and "notnull" in row.keys() else row[3]
        default = row["dflt_value"] if hasattr(row, "keys") and "dflt_value" in row.keys() else row[4]
        primary_key = row["pk"] if hasattr(row, "keys") and "pk" in row.keys() else row[5]
        if notnull and default is None and not primary_key and name not in values:
            missing.append(name)
    if missing:
        raise RuntimeError(
            "Le schéma historique du catalogue exige des champs non pris en charge : "
            + ", ".join(sorted(missing))
        )
    if not values:
        raise RuntimeError("Aucun champ catalogue compatible n'a été trouvé.")
    columns = ",".join(f'"{name}"' for name in values)
    placeholders = ",".join("?" for _ in values)
    con.execute(
        f'INSERT INTO products({columns}) VALUES({placeholders})',
        tuple(values.values()),
    )


def update_compatible(con, code: str, data: dict) -> None:
    """Update editable fields while preserving imported_at and enrichments."""
    if not con.execute("SELECT 1 FROM products WHERE code=?", (code,)).fetchone():
        raise ValueError("Article introuvable.")
    available = {_column_name(row) for row in _table_info(con)}
    candidates = {name: value for name, value in data.items() if name != "code"}
    candidates.update({"type_manually_set": 1, "updated_at": utcnow()})
    values = {name: value for name, value in candidates.items() if name in available}
    if not values:
        raise RuntimeError("Aucun champ modifiable n'est disponible dans ce schéma catalogue.")
    assignments = ",".join(f'"{name}"=?' for name in values)
    con.execute(
        f'UPDATE products SET {assignments} WHERE code=?',
        (*values.values(), code),
    )

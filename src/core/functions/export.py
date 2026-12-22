"""Préparation tabulaire et sérialisation des résultats d'un run."""
from __future__ import annotations

import csv
import json
from io import StringIO

from models.contracts.run import RunOperation, RunResults

type ExportRow = dict[str, str | None]


class ExportError(ValueError):
    """Les résultats ne peuvent pas être exportés fidèlement."""


def _text(value: object) -> str | None:
    """Convertit une valeur en texte exportable.

    :param value: Valeur à convertir.
    :returns: Chaîne de caractères représentant la valeur ou None si la valeur est None.
    """
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _row(
    status: str,
    group: str | None,
    score: str | None,
    left: RunOperation | None,
    right: RunOperation | None,
) -> ExportRow:
    """Construit une ligne exportable à partir des informations d'une paire d'opérations.

    :param status: Statut de la paire ("match", "unmatched_left", "unmatched_right").
    :param group: Identifiant du groupe de correspondance.
    :param score: Score de la correspondance.
    :param left: Opération de gauche.
    :param right: Opération de droite.
    :returns: Dictionnaire représentant la ligne exportable.
    """
    row: ExportRow = {
        "status": status,
        "group_id": group,
        "score": score,
        "source_line_left": str(left.line) if left is not None else None,
        "source_line_right": str(right.line) if right is not None else None,
    }
    for prefix, operation in (("left_", left), ("right_", right)):
        if operation is not None:
            row.update({prefix + key: _text(value) for key, value in operation.data.items()})
    return row


def _attach_review_history(results: RunResults, rows: list[ExportRow]) -> list[str]:
    if not results.reviews:
        return []
    anchors: dict[str, ExportRow] = {}
    for row in rows:
        line = row["source_line_left"]
        if line is not None:
            anchors.setdefault(line, row)
    history: dict[str, list[dict[str, object]]] = {}
    for event in results.reviews:
        decision = results.decisions[event.candidate_index]
        if not decision.left or str(decision.left[0]) not in anchors:
            raise ExportError("Les données nécessaires à l'export des décisions sont absentes.")
        line = str(decision.left[0])
        history.setdefault(line, []).append({
            "id": event.id, "candidate_index": event.candidate_index,
            "action": event.action, "reason": event.reason,
            "created_at": event.created_at.isoformat(),
            "left": list(decision.left), "right": list(decision.right),
            "automatic_status": decision.status, "automatic_reason": decision.reason,
            "score": str(decision.score),
        })
    for line, events in history.items():
        anchors[line]["review_history"] = json.dumps(events, ensure_ascii=False)
    return ["review_history"]


def prepare_export(results: RunResults) -> tuple[list[str], list[ExportRow]]:
    """Construit les lignes exportables sans inventer de paires dans les groupes N-M.

    :param results: Résultats publiés du run.
    :returns: Colonnes et lignes de l'export.
    :raises ExportError: Si les données source nécessaires sont absentes.
    """
    if results.unmatched_left is None or results.unmatched_right is None:
        raise ExportError("Ce résultat ancien ne contient pas les opérations non rapprochées.")

    rows: list[ExportRow] = []
    for index, decision in enumerate(
        (item for item in results.decisions if item.status == "match"
         or (item.review is not None and item.review.action == "confirm")), 1
    ):
        left, right = decision.left_operations, decision.right_operations
        if (
            left is None or right is None
            or tuple(op.line for op in left) != decision.left
            or tuple(op.line for op in right) != decision.right
            or not left or not right
        ):
            raise ExportError("Ce résultat ne contient pas les opérations d'un match.")
        group = f"M{index:06d}"
        score = str(decision.score)
        if len(left) == 1:
            pairs = ((left[0], operation) for operation in right)
        elif len(right) == 1:
            pairs = ((operation, right[0]) for operation in left)
        else:
            for operation in left:
                rows.append(_row("match", group, score, operation, None))
            pairs = ((None, operation) for operation in right)
        rows.extend(_row("match", group, score, l_op, r_op) for l_op, r_op in pairs)

    rows.extend(_row("unmatched_left", None, None, op, None) for op in results.unmatched_left)
    rows.extend(_row("unmatched_right", None, None, None, op) for op in results.unmatched_right)
    fixed = [
        "status", "group_id", "score", "source_line_left", "source_line_right",
    ] + _attach_review_history(results, rows)
    fields = sorted({key for row in rows for key in row if key not in fixed})
    columns = fixed + fields
    return columns, [{column: row.get(column) for column in columns} for row in rows]


def serialize_export(results: RunResults, format_file: str) -> bytes:
    """Sérialise les mêmes lignes en CSV, JSON ou script SQL.

    :param results: Résultats publiés du run.
    :param format_file: Format demandé.
    :returns: Contenu UTF-8 de l'export.
    :raises ExportError: Si les données ne sont pas exportables.
    """
    columns, rows = prepare_export(results)
    if format_file == "json":
        return (json.dumps(rows, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if format_file == "csv":
        stream = StringIO(newline="")
        writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        return stream.getvalue().encode("utf-8")
    if format_file != "sql":
        raise ExportError(f"Format d'export inconnu : {format_file}")
    if any("\x00" in value or len(value) > 65535 for row in rows
           for value in row.values() if value is not None):
        raise ExportError("Une valeur ne peut pas être représentée dans le script SQL.")
    if any("\x00" in column for column in columns):
        raise ExportError("Un nom de colonne ne peut pas être représenté en SQL.")
    quoted = [f'"{column.replace(chr(34), chr(34) * 2)}"' for column in columns]
    definitions = ",\n".join(f"    {name} VARCHAR(65535)" for name in quoted)
    statements = [f'CREATE TABLE "reconciliation" (\n{definitions}\n);']
    value_rows: list[str] = []
    for row in rows:
        values: list[str] = []
        for column in columns:
            value = row[column]
            values.append("NULL" if value is None else "'" + value.replace("'", "''") + "'")
        value_rows.append(f"    ({', '.join(values)})")
    if value_rows:
        column_list = ",\n".join(f"    {name}" for name in quoted)
        values_list = ",\n".join(value_rows)
        statements.append(
            f'INSERT INTO "reconciliation" (\n{column_list}\n) VALUES\n{values_list};'
        )
    return ("\n\n".join(statements) + "\n").encode("utf-8")

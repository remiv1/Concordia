"""Construction et export des rapports de test."""
from __future__ import annotations

from collections import Counter
from base64 import b64encode
from dataclasses import dataclass, field
from decimal import Decimal
from io import BytesIO
from pathlib import Path
import re
from typing import Any, Protocol, cast
from xml.sax.saxutils import escape
from reportlab.graphics import renderSVG
from reportlab.graphics.charts.piecharts import Pie, WedgeProperties
from reportlab.graphics.widgetbase import TypedPropertyCollection
from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.styles import StyleSheet1, getSampleStyleSheet
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)
from reportlab.pdfgen.canvas import Canvas

from .editor import METRICS


@dataclass(frozen=True)
class Section:
    """Indicateur et valeurs présentés dans le rapport."""

    title: str
    description: str
    rows: list[tuple[str, int]]
    message: str = ""


@dataclass(frozen=True)
class ScoreContribution:
    """Contribution d'une étape de décision."""

    label: str
    score: str | None
    weight: str


@dataclass(frozen=True)
class Decision:
    """Décision et contributions destinées à l'affichage."""

    status: str
    score: str
    left: list[int]
    right: list[int]
    rule_results: dict[str, str]
    contributions: list[ScoreContribution] | None
    operations: dict[str, list[dict[str, Any]] | None]
    candidate_index: int | None = None
    review: dict[str, Any] | None = None
    has_alternative: bool = False
    automatic_reason: str | None = None


@dataclass(frozen=True)
class Report:
    """Rapport calculé à partir des résultats publiés."""

    run_id: str
    model_id: str
    version: str
    sections: list[Section]
    decisions: list[Decision]
    model_name: str = ""
    summary: list[tuple[str, int | None]] = field(default_factory=list[tuple[str, int | None]])


BELOW_THRESHOLD_LABEL = "Sous le seuil"
DECISION_LABELS = {
    "match": "Concordance", "ambiguous": "Ambiguïté", "below_threshold": BELOW_THRESHOLD_LABEL,
}
RULE_LABELS = {"passed": "Réussie", "failed": "Échouée", "not_evaluable": "Non évaluable"}
REVIEW_LABELS = {"confirm": "Confirmée", "reject": "Rejetée"}
MARKDOWN_COUNT_SEPARATOR = "| --- | ---: |"
REASON_LABELS = {
    "threshold_reached": "Seuil de rapprochement atteint.",
    "below_match_threshold": "Score insuffisant pour une confirmation automatique.",
    "overlap": "Une opération intervient dans plusieurs rapprochements concurrents.",
    "equal_score": "Plusieurs propositions obtiennent le même score.",
    "below_ambiguous_threshold": "Score inférieur au seuil d'ambiguïté.",
}
LOGO_PATH = Path(__file__).parent / "static" / "logo.png"


class _SVGExporter(Protocol): #pylint: disable=R0903
    def drawToString(self, drawing: Drawing) -> str: ...  # pylint: disable=invalid-name,C0116


class _SliceProperties(Protocol):
    def setProperties(self, properties: dict[str, Any]) -> None: ...  # pylint: disable=invalid-name,C0116

    def setVector(self, **properties: list[colors.Color]) -> None: ...  # pylint: disable=invalid-name,C0116 #NOSONAR


def _score(value: Any) -> str:
    return f"{Decimal(str(value)):.2f}"


def _contributions(steps: list[dict[str, Any]] | None) -> list[ScoreContribution] | None:
    if steps is None:
        return None
    contributions: list[ScoreContribution] = []
    for step in steps:
        separator = f" {step['logic'].upper()} " if step["logic"] else ", "
        contributions.append(ScoreContribution(
            label=separator.join(step["rules"]),
            score=_score(step["contribution"]) if step["evaluated"] else None,
            weight=_score(step["weight"]),
        ))
    return contributions


def _has_alternative(
    index: int | None, candidate: dict[str, Any], decisions: list[dict[str, Any]],
) -> bool:
    if index is None or candidate["status"] != "ambiguous":
        return False
    left, right = set(candidate["left"]), set(candidate["right"])
    return any(
        other_index != index and other["status"] == "ambiguous" and not other.get("review")
        and (left.intersection(other["left"]) or right.intersection(other["right"]))
        for other_index, other in enumerate(decisions)
    )


def sorted_decisions(results: dict[str, Any]) -> list[Decision]:
    """Trie les décisions sur leur score exact et prépare leur affichage."""
    decisions: list[dict[str, Any]] = results["decisions"]
    below_threshold: list[dict[str, Any]] = results["below_threshold"] or []
    candidates: list[tuple[int | None, dict[str, Any]]] = list(enumerate(decisions))
    candidates.extend((None, item) for item in below_threshold)
    ordered = sorted(candidates, key=lambda pair: Decimal(str(pair[1]["score"])), reverse=True)
    return [
        Decision(
            status=item["status"], score=_score(item["score"]),
            left=item["left"], right=item["right"], rule_results=item["rule_results"],
            contributions=_contributions(item["score_details"]),
            operations={"Gauche": item["left_operations"], "Droite": item["right_operations"]},
            candidate_index=index, review=item.get("review"),
            has_alternative=_has_alternative(index, item, decisions),
            automatic_reason=REASON_LABELS.get(item.get("reason", "")),
        )
        for index, item in ordered
    ]


def _decision_distribution(candidates: list[dict[str, Any]]) -> Section:
    counts = Counter(item["status"] for item in candidates)
    rows = [(label, counts[key]) for key, label in (
        ("match", "Concordance"), ("ambiguous", "Ambiguïté"),
        ("below_threshold", BELOW_THRESHOLD_LABEL),
    )]
    return Section(METRICS["decision_distribution"], "Candidats publiés par décision.", rows)


def _deterministic_coverage(candidates: list[dict[str, Any]]) -> Section:
    title = METRICS["deterministic_coverage"]
    if any(item["score_details"] is None for item in candidates):
        return Section(
            title, "Candidats publiés arrêtés par une étape bloquante.", [],
            "Indisponible : les détails de score sont absents.",
        )
    stopped = sum(
        any(step["evaluated"] and step["condition_met"] and step["stop"]
            for step in item["score_details"])
        for item in candidates
    )
    total = len(candidates)
    share = f"{100 * stopped / total:.1f} %" if total else "non calculable"
    return Section(
        title, "Candidats publiés arrêtés par une étape bloquante : "
        f"{stopped}/{total} ({share}).",
        [("Arrêtés", stopped), ("Autres", total - stopped)],
    )


def _rule_usage(candidates: list[dict[str, Any]], rule_ids: list[str]) -> Section:
    counts: Counter[str] = Counter(dict.fromkeys(rule_ids, 0))
    for item in candidates:
        counts.update(item["rule_results"].keys())
    return Section(
        METRICS["rule_usage"],
        "Nombre de candidats publiés pour lesquels l'évaluation de chaque règle a été "
        "tentée, y compris les règles non évaluables.",
        sorted(counts.items()),
    )


def _score_distribution(candidates: list[dict[str, Any]]) -> Section:
    counts = [0, 0, 0]
    missing = 0
    for item in candidates:
        thresholds = item["thresholds"]
        if thresholds is None:
            missing += 1
            continue
        score = Decimal(str(item["score"]))
        if score >= Decimal(str(thresholds["match"])):
            counts[0] += 1
        elif score >= Decimal(str(thresholds["ambiguous"])):
            counts[1] += 1
        else:
            counts[2] += 1
    rows = [
        ("Score >= seuil de validation", counts[0]),
        ("Score >= seuil d'ambiguïté et < seuil de validation", counts[1]),
        ("Score < seuil d'ambiguïté", counts[2]),
    ]
    if missing:
        rows.append(("Seuils indisponibles", missing))
    return Section(
        METRICS["score_distribution"],
        "Candidats publiés par tranche, selon leurs seuils et scores exacts.", rows,
    )


def _selected_metrics(config: dict[str, Any]) -> list[str]:
    metrics: object = config.get("metrics")
    if not isinstance(metrics, list):
        raise ValueError("La configuration des indicateurs du rapport n'est pas prise en charge.")
    selected: list[str] = []
    for metric in cast(list[object], metrics):
        if not isinstance(metric, str) or metric not in METRICS:
            raise ValueError(
                "La configuration des indicateurs du rapport n'est pas prise en charge."
            )
        if metric not in selected:
            selected.append(metric)
    return selected


def build_report(
    run: dict[str, Any], results: dict[str, Any], settings: dict[str, Any],
) -> Report | None:
    """Construit le rapport lorsque le modèle figé le demande."""
    config = settings["test_report"]
    if settings["model_status"] not in ("TEST", "SURVEY") or not isinstance(config, dict):
        return None
    config_data = cast(dict[str, Any], config)
    if config_data.get("enabled") is not True:
        return None

    selected = _selected_metrics(config_data)
    candidates = results["decisions"] + (results["below_threshold"] or [])
    sections: list[Section] = []
    for metric in selected:
        if metric == "decision_distribution":
            sections.append(_decision_distribution(candidates))
        elif metric == "deterministic_coverage":
            sections.append(_deterministic_coverage(candidates))
        elif metric == "rule_usage":
            sections.append(_rule_usage(candidates, settings["rule_ids"]))
        elif metric == "score_distribution":
            sections.append(_score_distribution(candidates))
    return Report(
        str(run["id"]), run["model_id"], run["model_version"], sections,
        sorted_decisions(results),
        model_name=run.get("model_name") or run["model_id"],
        summary=[
            ("Rapprochements confirmés", results["matches"]),
            ("Propositions encore ambiguës", results["ambiguous"]),
            ("Confirmations humaines", sum(
                item.get("review", {}).get("action") == "confirm"
                for item in results["decisions"] if item.get("review")
            )),
            ("Rejets humains", sum(
                item.get("review", {}).get("action") == "reject"
                for item in results["decisions"] if item.get("review")
            )),
            ("Opérations non rapprochées à gauche",
             None if results.get("unmatched_left") is None else len(results["unmatched_left"])),
            ("Opérations non rapprochées à droite",
             None if results.get("unmatched_right") is None else len(results["unmatched_right"])),
        ],
    )


def _markdown_safe(value: str) -> str:
    return value.replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")


def _count_text(count: int | None) -> str:
    return str(count) if count is not None else "Indisponible"


def _overview_distribution(decisions: list[Decision]) -> list[tuple[str, int]]:
    counts: Counter[str] = Counter()
    for decision in decisions:
        if decision.review is not None:
            counts[decision.review["action"]] += 1
        elif decision.status == "match":
            counts["confirm"] += 1
        else:
            counts[decision.status] += 1
    return [(label, counts[key]) for key, label in (
        ("confirm", "Confirmées"), ("reject", "Rejetées"),
        ("ambiguous", "À examiner"), ("below_threshold", BELOW_THRESHOLD_LABEL),
    )]


def _overview_chart(decisions: list[Decision]) -> Drawing:
    rows = _overview_distribution(decisions)
    total = sum(count for _, count in rows)
    drawing = Drawing(500, 180)
    palette = ["#06696c", "#b84242", "#c08a23", "#87949f"]
    if total:
        slices = TypedPropertyCollection(WedgeProperties)
        properties = cast(_SliceProperties, slices)
        properties.setProperties({"strokeColor": colors.white})
        properties.setVector(fillColor=[colors.HexColor(color) for color in palette])
        pie = Pie(slices=slices)
        pie.x, pie.y, pie.width, pie.height = 10, 5, 170, 170
        pie.data = [count for _, count in rows]
        pie.labels = []
        drawing.add(pie)
    else:
        drawing.add(String(10, 90, "Aucune proposition publiée", fontSize=11))
    for index, (label, count) in enumerate(rows):
        y = 140 - index * 32
        marker = Rect(225, y - 2, 10, 10)
        marker.fillColor = colors.HexColor(palette[index])
        marker.strokeColor = None
        drawing.add(marker)
        share = f"{100 * count / total:.1f} %" if total else "—"
        drawing.add(String(245, y, f"{label} : {count} ({share})", fontSize=11))
    return drawing


def _coverage_summary(report: Report) -> str:
    summary = dict(report.summary)
    left = _count_text(summary.get("Opérations non rapprochées à gauche"))
    right = _count_text(summary.get("Opérations non rapprochées à droite"))
    return f"Opérations sans rapprochement confirmé : gauche {left} ; droite {right}."


def _review_outcome(decision: Decision) -> str:
    if decision.review is None:
        return "À examiner"
    return REVIEW_LABELS[decision.review["action"]]


def _ambiguity_reason(decision: Decision) -> str:
    if decision.review is not None:
        reason = decision.review.get("reason") or "Justification humaine non renseignée."
        if re.fullmatch(r"Incompatible avec la proposition \d+ confirmée\.", reason):
            return "Alternative incompatible avec un rapprochement confirmé."
        return " ".join(reason.split())
    return decision.automatic_reason or "Motif automatique indisponible."


def _ambiguity_groups(decisions: list[Decision]) -> list[tuple[str, str, int]]:
    counts = Counter(
        (_review_outcome(decision), _ambiguity_reason(decision))
        for decision in decisions if decision.status == "ambiguous"
    )
    return [(outcome, reason, count) for (outcome, reason), count in sorted(
        counts.items(), key=lambda item: (-item[1], item[0]),
    )]


def _markdown_ambiguities(decisions: list[Decision]) -> list[str]:
    groups = _ambiguity_groups(decisions)
    lines = ["## Ambiguïtés et arbitrages", ""]
    if not groups:
        return lines + ["Aucune proposition ambiguë publiée.", ""]
    lines.extend([
        "Synthèse par décision actuelle et motif, sans détail opérationnel.", "",
        "| Décision actuelle | Motif / justification | Propositions |",
        "| --- | --- | ---: |",
    ])
    for outcome, reason, count in groups:
        lines.append(
            f"| {outcome} | {_markdown_safe(reason)} | {count} |"
        )
    return lines + [""]


def markdown(report: Report) -> bytes:
    """Sérialise le rapport au format Markdown UTF-8."""
    lines = [
        f'<img alt="Logo Concordia" width="160" '
        f'src="data:image/png;base64,{b64encode(LOGO_PATH.read_bytes()).decode("ascii")}">',
        "", "# Rapport de rapprochement · Concordia", "",
        f"Modèle : {_markdown_safe(report.model_name or report.model_id)}",
        f"Version : {_markdown_safe(report.version)}",
        f"Exécution : {_markdown_safe(report.run_id)}", "",
        "## Vue d'ensemble", "",
    ]
    chart = cast(_SVGExporter, renderSVG).drawToString(
        _overview_chart(report.decisions),
    ).encode("utf-8")
    lines.extend([
        f'<img alt="Répartition des propositions publiées" width="500" '
        f'src="data:image/svg+xml;base64,{b64encode(chart).decode("ascii")}">', "",
        "| Propositions publiées | Nombre |", MARKDOWN_COUNT_SEPARATOR,
    ])
    lines.extend(
        f"| {label} | {count} |" for label, count in _overview_distribution(report.decisions)
    )
    lines.extend([
        "", "Le camembert porte sur les propositions publiées, et non sur les opérations. "
        "Il tient compte des dernières décisions humaines.", "",
        _coverage_summary(report), "",
    ])
    lines.extend(_markdown_ambiguities(report.decisions))
    lines.extend([
        "## Analyse du modèle", "",
        "Les indicateurs suivants décrivent les décisions automatiques. Les candidats publiés "
        "ne représentent pas nécessairement tous les candidats évalués.", "",
    ])
    for section in report.sections:
        lines.extend([f"## {section.title}", "", section.description, ""])
        if section.message:
            lines.extend([section.message, ""])
        elif section.rows:
            lines.extend(["| Valeur | Nombre |", MARKDOWN_COUNT_SEPARATOR])
            lines.extend(f"| {_markdown_safe(label)} | {count} |" for label, count in section.rows)
            lines.append("")
        else:
            lines.extend(["Aucune donnée à afficher.", ""])
    if not report.sections:
        lines.extend(["Aucun indicateur sélectionné.", ""])
    return "\n".join(lines).encode("utf-8")


def _pdf_ambiguities(story: list[Any], decisions: list[Decision], styles: StyleSheet1) -> None:
    story.append(Paragraph("Ambiguïtés et arbitrages", styles["Heading1"]))
    groups = _ambiguity_groups(decisions)
    if not groups:
        story.append(Paragraph("Aucune proposition ambiguë publiée.", styles["Normal"]))
        return
    story.append(Paragraph(
        "Synthèse par décision actuelle et motif, sans détail opérationnel.", styles["Normal"],
    ))
    rows = [[Paragraph(label, styles["Normal"]) for label in (
        "Décision actuelle", "Motif / justification", "Propositions",
    )]]
    rows.extend([
        Paragraph(outcome, styles["Normal"]), Paragraph(escape(reason), styles["Normal"]),
        Paragraph(str(count), styles["Normal"]),
    ] for outcome, reason, count in groups)
    table = Table(rows, colWidths=[85, 345, 70], repeatRows=1, hAlign="LEFT", splitInRow=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#edf4f6")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#d8e0e4")),
    ]))
    story.append(table)


def pdf(report: Report) -> bytes:
    """Sérialise le rapport au format PDF avec graphiques."""

    output = BytesIO()
    styles = getSampleStyleSheet()
    styles["Normal"].fontSize = 10
    styles["Normal"].leading = 14
    styles["Heading1"].textColor = colors.HexColor("#06696c")
    styles["Heading2"].textColor = colors.HexColor("#1b2a41")
    document = SimpleDocTemplate(
        output, title="Rapport de rapprochement Concordia", pageCompression=0,
        pagesize=A4, leftMargin=12 * mm, rightMargin=12 * mm,
        topMargin=12 * mm, bottomMargin=12 * mm,
    )
    logo = Image(str(LOGO_PATH), width=110, height=110 * 579 / 1051)
    logo.hAlign = "LEFT"
    story: list[Any] = [
        logo,
        Paragraph("Rapport de rapprochement", styles["Title"]),
        Paragraph(
            f"Modèle : {escape(report.model_name or report.model_id)} · "
            f"Version : {escape(report.version)}<br/>"
            f"Exécution : {escape(report.run_id)}", styles["Normal"],
        ),
        Spacer(1, 12),
        Paragraph("Vue d'ensemble", styles["Heading1"]),
    ]
    story.extend([
        _overview_chart(report.decisions),
        Paragraph(
            "Le camembert porte sur les propositions publiées, et non sur les opérations. "
            "Il tient compte des dernières décisions humaines.", styles["Normal"],
        ),
        Paragraph(_coverage_summary(report), styles["Normal"]),
    ])
    _pdf_ambiguities(story, report.decisions, styles)
    story.extend([
        Paragraph("Analyse du modèle", styles["Heading1"]),
        Paragraph(
            "Les candidats publiés incluent les décisions et les meilleurs diagnostics sous le "
            "seuil ; ils ne représentent pas nécessairement tous les candidats évalués.",
            styles["Normal"],
        ),
        Paragraph("Les indicateurs décrivent les décisions automatiques.", styles["Normal"]),
    ])
    for section in report.sections:
        story.extend([
            Spacer(1, 12), Paragraph(escape(section.title), styles["Heading2"]),
            Paragraph(escape(section.description), styles["Normal"]), Spacer(1, 6),
        ])
        if section.message:
            story.append(Paragraph(escape(section.message), styles["Normal"]))
        elif not section.rows:
            story.append(Paragraph("Aucune donnée à afficher.", styles["Normal"]))
        else:
            maximum = max(count for _, count in section.rows)
            for label, count in section.rows:
                drawing = Drawing(document.width, 12)
                background = Rect(0, 2, document.width, 7)
                background.fillColor = colors.HexColor("#edf4f6")
                background.strokeColor = None
                drawing.add(background)
                if maximum:
                    foreground = Rect(0, 2, document.width * count / maximum, 7)
                    foreground.fillColor = colors.HexColor("#06696c")
                    foreground.strokeColor = None
                    drawing.add(foreground)
                story.append(KeepTogether([
                    Paragraph(f"{escape(label)} : {count}", styles["Normal"]), drawing,
                ]))
    if not report.sections:
        story.append(Paragraph("Aucun indicateur sélectionné.", styles["Normal"]))
    document.build(story, onFirstPage=_pdf_footer, onLaterPages=_pdf_footer)
    return output.getvalue()


def _pdf_footer(canvas: Canvas, document: SimpleDocTemplate) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#5d5d5d"))
    canvas.drawString(document.leftMargin, 6 * mm, "Concordia · Rapport de rapprochement")
    canvas.drawRightString(A4[0] - document.rightMargin, 6 * mm, f"Page {document.page}")
    canvas.restoreState()

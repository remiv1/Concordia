"""Construction et export des rapports de test."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
from io import BytesIO
from typing import Any, cast
from xml.sax.saxutils import escape
from reportlab.graphics.shapes import Drawing, Rect
from reportlab.lib import colors
from reportlab.lib.styles import StyleSheet1, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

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


@dataclass(frozen=True)
class Report:
    """Rapport calculé à partir des résultats publiés."""

    run_id: str
    model_id: str
    version: str
    sections: list[Section]
    decisions: list[Decision]


DECISION_LABELS = {
    "match": "Concordance", "ambiguous": "Ambiguïté", "below_threshold": "Sous le seuil",
}
RULE_LABELS = {"passed": "Réussie", "failed": "Échouée", "not_evaluable": "Non évaluable"}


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
        )
        for index, item in ordered
    ]


def _decision_distribution(candidates: list[dict[str, Any]]) -> Section:
    counts = Counter(item["status"] for item in candidates)
    rows = [(label, counts[key]) for key, label in (
        ("match", "Concordance"), ("ambiguous", "Ambiguïté"),
        ("below_threshold", "Sous le seuil"),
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
    )


def _markdown_safe(value: str) -> str:
    return value.replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")


def _contribution_text(step: ScoreContribution) -> str:
    return f"{step.score} / {step.weight} points" if step.score is not None else "Non évaluée"


def _markdown_review(review: dict[str, Any] | None) -> list[str]:
    if review is None:
        return []
    action = "Confirmée" if review["action"] == "confirm" else "Rejetée"
    lines = [f"Décision humaine : {action}", ""]
    if review["reason"]:
        lines.extend([f"Justification : {_markdown_safe(review['reason'])}", ""])
    return lines


def _markdown_decisions(decisions: list[Decision]) -> list[str]:
    lines = ["## Décisions", ""]
    for decision in decisions:
        left = ", ".join(str(line) for line in decision.left)
        right = ", ".join(str(line) for line in decision.right)
        lines.extend([
            f"### {DECISION_LABELS[decision.status]} · {decision.score} points",
            "", f"Gauche : {left} · Droite : {right}", "",
        ])
        lines.extend(_markdown_review(decision.review))
        if decision.contributions is None:
            lines.extend(["Détails des scores indisponibles.", ""])
        elif decision.contributions:
            lines.extend(["| Étape | Contribution |", "| --- | ---: |"])
            for step in decision.contributions:
                lines.append(f"| {_markdown_safe(step.label)} | {_contribution_text(step)} |")
            lines.append("")
        else:
            lines.extend(["Aucune étape de score.", ""])
        if decision.rule_results:
            lines.extend(["| Règle | Résultat |", "| --- | --- |"])
            lines.extend(
                f"| {_markdown_safe(rule)} | {RULE_LABELS[result]} |"
                for rule, result in decision.rule_results.items()
            )
            lines.append("")
    if not decisions:
        lines.extend(["Aucune décision à afficher.", ""])
    return lines


def markdown(report: Report) -> bytes:
    """Sérialise le rapport au format Markdown UTF-8."""
    lines = [
        "# Rapport de test", "", f"Modèle : {_markdown_safe(report.model_id)}",
        f"Version : {_markdown_safe(report.version)}",
        f"Exécution : {_markdown_safe(report.run_id)}", "",
        "Les candidats publiés incluent les décisions et les meilleurs diagnostics sous le seuil ; "
        "ils ne représentent pas nécessairement tous les candidats évalués.", "",
        "Les indicateurs décrivent les décisions automatiques.", "",
    ]
    for section in report.sections:
        lines.extend([f"## {section.title}", "", section.description, ""])
        if section.message:
            lines.extend([section.message, ""])
        elif section.rows:
            lines.extend(["| Valeur | Nombre |", "| --- | ---: |"])
            lines.extend(f"| {_markdown_safe(label)} | {count} |" for label, count in section.rows)
            lines.append("")
        else:
            lines.extend(["Aucune donnée à afficher.", ""])
    if not report.sections:
        lines.extend(["Aucun indicateur sélectionné.", ""])
    lines.extend(_markdown_decisions(report.decisions))
    return "\n".join(lines).encode("utf-8")


def _pdf_review(story: list[Any], review: dict[str, Any] | None, styles: StyleSheet1) -> None:
    if review is not None:
        action = "Confirmée" if review["action"] == "confirm" else "Rejetée"
        story.append(Paragraph(f"Décision humaine : {action}", styles["Normal"]))
        if review["reason"]:
            story.append(Paragraph(
                f"Justification : {escape(review['reason'])}", styles["Normal"],
            ))


def _pdf_decisions(story: list[Any], decisions: list[Decision], styles: StyleSheet1) -> None:
    story.extend([Spacer(1, 12), Paragraph("Décisions", styles["Heading1"])])
    for decision in decisions:
        left = ", ".join(str(line) for line in decision.left)
        right = ", ".join(str(line) for line in decision.right)
        story.extend([
            Paragraph(
                f"{DECISION_LABELS[decision.status]} · {decision.score} points",
                styles["Heading2"],
            ),
            Paragraph(f"Gauche : {left} · Droite : {right}", styles["Normal"]),
        ])
        _pdf_review(story, decision.review, styles)
        if decision.contributions is None:
            story.append(Paragraph("Détails des scores indisponibles.", styles["Normal"]))
        elif decision.contributions:
            for step in decision.contributions:
                story.append(Paragraph(
                    f"{escape(step.label)} : {_contribution_text(step)}", styles["Normal"],
                ))
        else:
            story.append(Paragraph("Aucune étape de score.", styles["Normal"]))
        for rule, result in decision.rule_results.items():
            story.append(Paragraph(
                f"{escape(rule)} : {RULE_LABELS[result]}", styles["Normal"],
            ))
    if not decisions:
        story.append(Paragraph("Aucune décision à afficher.", styles["Normal"]))


def pdf(report: Report) -> bytes:
    """Sérialise le rapport au format PDF avec graphiques."""

    output = BytesIO()
    styles = getSampleStyleSheet()
    document = SimpleDocTemplate(output, title="Rapport de test Concordia", pageCompression=0)
    story: list[Any] = [
        Paragraph("Rapport de test", styles["Title"]),
        Paragraph(
            f"Modèle : {escape(report.model_id)} · Version : {escape(report.version)}<br/>"
            f"Exécution : {escape(report.run_id)}", styles["Normal"],
        ),
        Spacer(1, 12),
        Paragraph(
            "Les candidats publiés incluent les décisions et les meilleurs diagnostics sous le "
            "seuil ; ils ne représentent pas nécessairement tous les candidats évalués.",
            styles["Normal"],
        ),
        Paragraph("Les indicateurs décrivent les décisions automatiques.", styles["Normal"]),
    ]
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
                story.append(Paragraph(f"{escape(label)} : {count}", styles["Normal"]))
                drawing = Drawing(280, 12)
                background = Rect(0, 2, 280, 7)
                background.fillColor = colors.HexColor("#edf4f6")
                background.strokeColor = None
                drawing.add(background)
                if maximum:
                    foreground = Rect(0, 2, 280 * count / maximum, 7)
                    foreground.fillColor = colors.HexColor("#06696c")
                    foreground.strokeColor = None
                    drawing.add(foreground)
                story.append(drawing)
    if not report.sections:
        story.append(Paragraph("Aucun indicateur sélectionné.", styles["Normal"]))
    _pdf_decisions(story, report.decisions, styles)
    document.build(story)
    return output.getvalue()

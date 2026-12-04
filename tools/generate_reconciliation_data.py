#!/usr/bin/env python3
"""Génération de jeux CSV synthétiques pour la réconciliation bancaire."""

from __future__ import annotations

import argparse
import calendar
import csv
import random
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

HIGH = "élevée"
MEDIUM = "moyenne"
LOW = "faible"
Complexity = Literal["faible", "moyenne", "élevée"]

BANK_FIELDS = (
    "operation_id",
    "booking_date",
    "value_date",
    "description",
    "amount",
    "currency",
    "counterparty",
    "reference",
)
ACCOUNTING_FIELDS = (
    "entry_id",
    "date",
    "journal",
    "account_code",
    "description",
    "debit",
    "credit",
    "currency",
    "reference",
)
COUNTERPARTIES = (
    "ALPHA FOURNITURES",
    "ATELIER DU CANAL",
    "BOULANGERIE DES HALLES",
    "CABINET DURAND",
    "ENERGIE ET SERVICES",
    "LOGISTIQUE RHONE",
    "MARCHE CENTRAL",
    "SAS MOBILITE",
)
CURRENCIES = ("EUR", "EUR", "EUR", "USD", "GBP")
SCENARIO_WEIGHTS: dict[Complexity, tuple[tuple[str, int], ...]] = {
    LOW: (("standard", 65), ("libelle_date", 25), ("frais", 10)),
    MEDIUM: (
        ("standard", 35),
        ("libelle_date", 20),
        ("frais", 10),
        ("fractionne", 10),
        ("groupe", 10),
        ("sans_comptabilite", 15),
    ),
    HIGH: (
        ("standard", 15),
        ("libelle_date", 15),
        ("frais", 15),
        ("fractionne", 15),
        ("groupe", 15),
        ("sans_comptabilite", 15),
        ("doublon", 10),
    ),
}


def add_months(value: date, months: int) -> date:
    """Ajoute un nombre de mois à une date en bornant le jour au mois cible."""
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def format_amount(cents: int) -> str:
    """Formate un nombre de centimes avec un point décimal."""
    sign = "-" if cents < 0 else ""
    absolute_cents = abs(cents)
    return f"{sign}{absolute_cents // 100}.{absolute_cents % 100:02d}"


def format_date(value: date) -> str:
    """Formate une date en ISO 8601."""
    return value.isoformat()


def amount_to_accounting(cents: int) -> tuple[str, str]:
    """Convertit un montant signé en colonnes débit et crédit."""
    if cents >= 0:
        return format_amount(cents), "0.00"
    return "0.00", format_amount(abs(cents))


def pick_date(rng: random.Random, start: date, end: date) -> date:
    """Choisit une date dans un intervalle inclusif."""
    span = (end - start).days
    return start + timedelta(days=rng.randint(0, span))


def make_bank_operation( # pylint: disable=R0913,R0917
    rng: random.Random,
    operation_number: int,
    start: date,
    end: date,
    sign: int | None = None,
    currency: str | None = None,
) -> dict[str, str]:
    """Construit une opération bancaire synthétique."""
    counterparty = rng.choice(COUNTERPARTIES)
    booking_date = pick_date(rng, start, end)
    value_date = booking_date + timedelta(days=rng.randint(-1, 2))
    direction = sign if sign is not None else rng.choice((-1, 1))
    amount = direction * rng.randint(500, 250_000)
    description = rng.choice(
        (
            f"VIR SEPA {counterparty}",
            f"PAIEMENT CB {counterparty}",
            f"PRELEVEMENT {counterparty}",
            f"REMISE {counterparty}",
        )
    )
    return {
        "operation_id": f"BNK-{operation_number:06d}",
        "booking_date": format_date(booking_date),
        "value_date": format_date(value_date),
        "description": description,
        "amount": format_amount(amount),
        "currency": currency if currency is not None else rng.choice(CURRENCIES),
        "counterparty": counterparty,
        "reference": (
            f"REF-{rng.randrange(10_000_000, 99_999_999)}"
            if rng.random() >= 0.2
            else ""
        ),
    }


def bank_amount_cents(operation: dict[str, str]) -> int:
    """Lit le montant signé d'une ligne bancaire en centimes."""
    amount = operation["amount"]
    sign = -1 if amount.startswith("-") else 1
    whole, fractional = amount.lstrip("-").split(".")
    return sign * (int(whole) * 100 + int(fractional))


def make_accounting_entry( # pylint: disable=R0913,R0917
    rng: random.Random, # pylint: disable=W0613 # NOSONAR
    entry_number: int,
    cents: int,
    entry_date: date,
    description: str,
    currency: str,
    reference: str = "",
) -> dict[str, str]:
    """Construit une écriture comptable pour le compte bancaire."""
    debit, credit = amount_to_accounting(cents)
    return {
        "entry_id": f"ACC-{entry_number:06d}",
        "date": format_date(entry_date),
        "journal": "BQ",
        "account_code": "512000",
        "description": description,
        "debit": debit,
        "credit": credit,
        "currency": currency,
        "reference": reference,
    }


def weighted_scenario(rng: random.Random, complexity: Complexity) -> str:
    """Tire un scénario selon le niveau de complexité."""
    scenarios, weights = zip(*SCENARIO_WEIGHTS[complexity], strict=True)
    return rng.choices(scenarios, weights=weights, k=1)[0]


def accounting_date(
    rng: random.Random,
    operation: dict[str, str],
    shifted: bool = False,
) -> date:
    """Détermine la date comptable associée à une opération bancaire."""
    base = date.fromisoformat(operation["booking_date"])
    return base + timedelta(days=rng.randint(-3, 5) if shifted else 0)


def accounting_description(operation: dict[str, str]) -> str:
    """Construit un libellé comptable abrégé d'après le type d'opération."""
    bank_description = operation["description"]
    if bank_description.startswith("VIR SEPA"):
        prefix = "VIRT"
    elif bank_description.startswith("PAIEMENT CB"):
        prefix = "CB"
    elif bank_description.startswith("PRELEVEMENT"):
        prefix = "PRVLT"
    else:
        prefix = "REMISE"
    return f"{prefix} {operation['counterparty']}"


def make_group( # pylint: disable=R0913,R0917
    rng: random.Random,
    operation_number: int,
    remaining: int,
    entry_number: int,
    start: date,
    end: date,
    default_currency: str,
    divergent_currency: bool,
) -> tuple[list[dict[str, str]], dict[str, str], int]:
    """Crée un lot d'opérations rapproché par une écriture comptable unique."""
    group_size = rng.randint(2, min(3, remaining))
    sign = rng.choice((-1, 1))
    currency = rng.choice(CURRENCIES) if divergent_currency else default_currency
    bank_rows = [
        make_bank_operation(
            rng,
            operation_number + offset,
            start,
            end,
            sign,
            currency,
        )
        for offset in range(group_size)
    ]
    total = sum(bank_amount_cents(row) for row in bank_rows)
    counterparties = ", ".join(row["counterparty"] for row in bank_rows)
    accounting_row = make_accounting_entry(
        rng,
        entry_number,
        total,
        accounting_date(rng, bank_rows[0], shifted=True),
        f"MOUVEMENT GROUPE {counterparties}",
        currency,
    )
    return bank_rows, accounting_row, operation_number + group_size


def make_operation_accounting_entries(
    rng: random.Random,
    operation: dict[str, str],
    scenario: str,
    entry_number: int,
) -> tuple[list[dict[str, str]], int]:
    """Crée les écritures comptables liées à une opération bancaire."""
    if scenario == "sans_comptabilite":
        return [], entry_number

    cents = bank_amount_cents(operation)
    entry_date = accounting_date(
        rng, operation, shifted=scenario == "libelle_date"
    )
    description = accounting_description(operation)
    entries: list[dict[str, str]] = []

    if scenario == "frais":
        fee = rng.randint(25, 350)
        main_amount = cents - (fee if cents > 0 else -fee)
        entries.append(
            make_accounting_entry(
                rng,
                entry_number,
                main_amount,
                entry_date,
                description,
                operation["currency"],
                operation["reference"],
            )
        )
        entry_number += 1
        entries.append(
            make_accounting_entry(
                rng,
                entry_number,
                cents - main_amount,
                entry_date,
                "FRAIS BANCAIRES",
                operation["currency"],
            )
        )
        return entries, entry_number + 1

    if scenario == "fractionne":
        first_part = rng.randint(1, abs(cents) - 1)
        first_part *= 1 if cents > 0 else -1
        for part, label in (
            (first_part, f"ACOMPTE {operation['counterparty']}"),
            (cents - first_part, f"SOLDE {operation['counterparty']}"),
        ):
            entries.append(
                make_accounting_entry(
                    rng,
                    entry_number,
                    part,
                    entry_date,
                    label,
                    operation["currency"],
                )
            )
            entry_number += 1
        return entries, entry_number

    if scenario == "libelle_date":
        description = rng.choice(
            (
                "VIRT FOURNISSEUR",
                "PRVLT FOURNISSEUR",
                "CB CLIENT",
                "FACTURE CLIENT",
                "PAIEMENT AUTOMATIQUE",
            )
        )
    entries.append(
        make_accounting_entry(
            rng,
            entry_number,
            cents,
            entry_date,
            description,
            operation["currency"],
            operation["reference"] if scenario == "standard" else "",
        )
    )
    entry_number += 1
    if scenario == "doublon":
        entries.append(
            make_accounting_entry(
                rng,
                entry_number,
                cents,
                entry_date,
                description,
                operation["currency"],
            )
        )
        entry_number += 1
    return entries, entry_number


def generate_rows( # pylint: disable=R0914,R0913,R0917
    transactions: int,
    months: int,
    complexity: Complexity,
    seed: int,
    start_date: date,
    divergent_currency: bool,
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Génère les lignes bancaires et comptables liées par scénario."""
    rng = random.Random(seed)
    default_currency = rng.choice(CURRENCIES)
    period_end = add_months(start_date, months) - timedelta(days=1)
    bank_rows: list[dict[str, str]] = []
    accounting_rows: list[dict[str, str]] = []
    entry_number = 1
    operation_number = 1

    while operation_number <= transactions:
        scenario = weighted_scenario(rng, complexity)
        remaining = transactions - operation_number + 1

        if scenario == "groupe" and remaining >= 2:
            group, group_entry, operation_number = make_group(
                rng,
                operation_number,
                remaining,
                entry_number,
                start_date,
                period_end,
                default_currency,
                divergent_currency,
            )
            bank_rows.extend(group)
            accounting_rows.append(group_entry)
            entry_number += 1
            continue

        operation_currency = (
            rng.choice(CURRENCIES) if divergent_currency else default_currency
        )
        operation = make_bank_operation(
            rng,
            operation_number,
            start_date,
            period_end,
            currency=operation_currency,
        )
        bank_rows.append(operation)
        entries, entry_number = make_operation_accounting_entries(
            rng, operation, scenario, entry_number
        )
        accounting_rows.extend(entries)
        operation_number += 1

    orphan_count = {
        LOW: 0,
        MEDIUM: max(1, transactions // 100),
        HIGH: max(1, transactions // 30),
    }[complexity]
    for orphan_number in range(orphan_count):
        orphan_date = pick_date(rng, start_date, period_end)
        cents = rng.choice((-1, 1)) * rng.randint(500, 250_000)
        accounting_rows.append(
            make_accounting_entry(
                rng,
                entry_number,
                cents,
                orphan_date,
                f"ECRITURE SANS RELEVE {orphan_number + 1:03d}",
                rng.choice(CURRENCIES) if divergent_currency else default_currency,
            )
        )
        entry_number += 1

    bank_rows.sort(key=lambda row: (row["booking_date"], row["operation_id"]))
    accounting_rows.sort(key=lambda row: (row["date"], row["entry_id"]))
    return bank_rows, accounting_rows


def write_csv(path: Path, fields: tuple[str, ...], rows: list[dict[str, str]]) -> None:
    """Écrit un CSV UTF-8 avec des fins de ligne compatibles tableur."""
    with path.open("w", encoding="utf-8", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fields, extrasaction="raise")
        writer.writeheader()
        writer.writerows(rows)


def positive_int(value: str) -> int:
    """Valide un entier strictement positif passé en argument."""
    try:
        parsed = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("un entier est attendu") from error
    if parsed <= 0:
        raise argparse.ArgumentTypeError("la valeur doit être supérieure à zéro")
    return parsed


def parse_start_date(value: str) -> date:
    """Valide une date ISO 8601 passée en argument."""
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("utilisez le format AAAA-MM-JJ") from error


def parse_args() -> argparse.Namespace:
    """Construit et analyse les arguments de la ligne de commande."""
    parser = argparse.ArgumentParser(
        description=(
            "Génère deux CSV synthétiques pour éprouver des rapprochements "
            "bancaires et comptables."
        )
    )
    parser.add_argument(
        "--period-months",
        type=positive_int,
        default=3,
        help="nombre de mois de la période à générer",
    )
    parser.add_argument(
        "--transactions",
        type=positive_int,
        default=500,
        help="nombre de transactions à générer",
    )
    parser.add_argument(
        "--complexity",
        choices=(LOW, MEDIUM, HIGH),
        default=MEDIUM,
        help="niveau de complexité des données générées",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="graine pour le générateur de nombres aléatoires",
    )
    parser.add_argument(
        "--start-date",
        type=parse_start_date,
        default=date(2025, 1, 1),
        help="date de début de la période à générer. Format AAAA-MM-JJ",
    )
    parser.add_argument(
        "--divergent-currency",
        action="store_true",
        help="autorise plusieurs devises dans les deux jeux de données",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("generated/reconciliation"),
        help="répertoire de sortie pour les fichiers CSV générés",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="remplace les fichiers de sortie s'ils existent déjà",
    )
    return parser.parse_args()


def main() -> int:
    """Génère les fichiers CSV demandés par la ligne de commande."""
    args = parse_args()
    output_dir: Path = args.output_dir
    bank_path = output_dir / "bank_transactions.csv"
    accounting_path = output_dir / "accounting_entries.csv"
    existing_files = [path for path in (bank_path, accounting_path) if path.exists()]
    if existing_files and not args.overwrite:
        names = ", ".join(str(path) for path in existing_files)
        raise SystemExit(
            f"Fichier(s) déjà présent(s) : {names}. "
            "Utilisez --overwrite pour les remplacer."
        )

    bank_rows, accounting_rows = generate_rows(
        args.transactions,
        args.period_months,
        args.complexity,
        args.seed,
        args.start_date,
        args.divergent_currency,
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(bank_path, BANK_FIELDS, bank_rows)
    write_csv(accounting_path, ACCOUNTING_FIELDS, accounting_rows)
    print(f"Opérations bancaires : {bank_path} ({len(bank_rows)} lignes)")
    print(f"Écritures comptables : {accounting_path} ({len(accounting_rows)} lignes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

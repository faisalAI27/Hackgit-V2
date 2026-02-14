from __future__ import annotations

import argparse
import logging
from pathlib import Path

from dotenv import load_dotenv
from rich.console import Console
from rich.logging import RichHandler
from rich.panel import Panel
from rich.table import Table

from aidbridge.agents.orchestrator import make_case_from_legacy_input
from aidbridge.config import StorageConfig
from aidbridge.models import ApplicantForm
from aidbridge.pipeline import AidBridgePipeline
from aidbridge.storage import Storage, load_applicants

console = Console()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="AidBridge AI CLI demo")
    parser.add_argument(
        "--sample",
        type=int,
        nargs="?",
        const=1,
        default=None,
        help="Run sample applicant by 1-based index (default: 1)",
    )
    parser.add_argument(
        "--funds",
        type=int,
        default=None,
        help="Available funds for allocation decision (default: settings budget)",
    )
    parser.add_argument("--applicants", type=str, help="Path to applicants JSON")
    parser.add_argument("--docs-base", type=str, help="Base directory for document paths")
    return parser


def _configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(message)s",
        handlers=[RichHandler(rich_tracebacks=True)],
    )


def _render_report(
    report,
    form: ApplicantForm,
    available_funds: int,
) -> None:
    validation_passed = "Intake validation failed" not in report.reasons

    summary = Table.grid(padding=(0, 2))
    summary.add_row("Applicant", form.applicant_id)
    summary.add_row("aid_category", str(form.aid_category))
    summary.add_row("requested_amount", f"PKR {form.requested_amount:,.0f}")
    summary.add_row("validation_passed", str(validation_passed))
    summary.add_row("DecisionStatus", report.status.value)
    summary.add_row("fraud_score", str(report.fraud_score))
    summary.add_row("need_score", str(report.need_score))
    summary.add_row("recommended_amount", f"PKR {report.recommended_amount:,.0f}")
    summary.add_row("available_funds", f"PKR {available_funds:,.0f}")

    console.print(Panel(summary, title="AidBridge Decision Report", expand=False))

    reasons = "\n".join(f"- {reason}" for reason in report.reasons) or "- None"
    next_steps = "\n".join(f"- {step}" for step in report.next_steps) or "- None"

    console.print(Panel(reasons, title="Reasons", expand=False))
    console.print(Panel(next_steps, title="Next Steps", expand=False))


def _run_sample_mode(pipeline: AidBridgePipeline, sample_index: int, funds: int | None) -> None:
    base = Path(__file__).resolve().parent / "sample_data"
    applicants_path = base / "applicants.json"
    applicants = load_applicants(applicants_path)

    if not applicants:
        raise ValueError("No applicants found in sample_data/applicants.json")

    idx = sample_index - 1
    if idx < 0 or idx >= len(applicants):
        raise ValueError(
            f"Sample index out of range: {sample_index}. Valid range is 1..{len(applicants)}"
        )

    applicant = applicants[idx]
    doc_paths = [base / rel_path for rel_path in applicant.get("documents", [])]
    case = make_case_from_legacy_input(applicant, doc_paths)

    available_funds = int(
        funds if funds is not None else round(pipeline.settings.starting_budget)
    )
    report, _filled_case = pipeline.run_case(case=case, available_funds=available_funds)

    _render_report(
        report=report,
        form=case.form,
        available_funds=available_funds,
    )


def _run_file_mode(
    pipeline: AidBridgePipeline,
    applicants_path: str,
    docs_base: str,
    funds: int | None,
) -> None:
    applicants = load_applicants(applicants_path)
    if not applicants:
        raise ValueError("No applicants found in the provided applicants file")

    applicant = applicants[0]
    base = Path(docs_base)
    doc_paths = [base / rel_path for rel_path in applicant.get("documents", [])]
    case = make_case_from_legacy_input(applicant, doc_paths)

    available_funds = int(
        funds if funds is not None else round(pipeline.settings.starting_budget)
    )
    report, _filled_case = pipeline.run_case(case=case, available_funds=available_funds)

    _render_report(
        report=report,
        form=case.form,
        available_funds=available_funds,
    )


def main() -> None:
    load_dotenv()
    _configure_logging()

    parser = build_parser()
    args = parser.parse_args()

    use_sample = args.sample is not None or (not args.applicants and not args.docs_base)

    if use_sample:
        pipeline = AidBridgePipeline(storage=Storage(StorageConfig(backend="memory")))
        sample_index = args.sample if args.sample is not None else 1
        _run_sample_mode(pipeline=pipeline, sample_index=sample_index, funds=args.funds)
        return

    if not args.applicants or not args.docs_base:
        parser.error("Use --sample [index] or provide both --applicants and --docs-base")

    pipeline = AidBridgePipeline()
    _run_file_mode(
        pipeline=pipeline,
        applicants_path=args.applicants,
        docs_base=args.docs_base,
        funds=args.funds,
    )


if __name__ == "__main__":
    main()

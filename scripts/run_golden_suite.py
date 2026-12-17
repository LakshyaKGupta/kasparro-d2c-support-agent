"""Run and record the golden scenarios without inventing model metrics."""

import argparse
import json
import os
import statistics
import sys
from datetime import date
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent import GeminiProvider, OfflineProvider  # noqa: E402
from evaluator import evaluate_draft  # noqa: E402
from models import Action, Classification, DecisionResult, Intent  # noqa: E402
from order_store import OrderStore  # noqa: E402
from policy_store import PolicyStore  # noqa: E402
from workflow import process_message  # noqa: E402


def run_case(case, orders, policies, as_of, provider, live):
    usage_before = dict(getattr(provider, "usage", {}))
    result = process_message(
        case["message"],
        case.get("order_id"),
        orders,
        policies,
        provider,
        as_of=as_of,
        use_gemini_judge=live,
        policy_overrides=case.get("policy_overrides"),
    )
    actual_policy_ids = [row["policy_id"] for row in result.evidence]
    match = (
        result.classification.intent.value == case["expected_intent"]
        and result.decision.action.value == case["expected_decision"]
        and set(case["expected_policy_ids"]).issubset(actual_policy_ids)
        and result.validation.passed
    )
    return {
        "case_id": case["case_id"],
        "scenario": case["scenario"],
        "input_message": case["message"],
        "order_id_input": case.get("order_id"),
        "expected_intent": case["expected_intent"],
        "actual_intent": result.classification.intent.value,
        "expected_decision": case["expected_decision"],
        "actual_decision": result.decision.action.value,
        "expected_policy_evidence": case["expected_policy_ids"],
        "actual_policy_evidence": actual_policy_ids,
        "actual_response": result.draft.draft,
        "accuracy_score": result.validation.overall_score,
        "validation_passed": result.validation.passed,
        "validation_issues": result.validation.issues,
        "latency_ms": round(result.latency_ms, 3),
        "token_usage": {
            key: getattr(provider, "usage", {}).get(key, 0) - usage_before.get(key, 0)
            for key in ("prompt_tokens", "output_tokens", "thinking_tokens", "calls")
        },
        "pass": match,
    }


def run_suite(iterations: int = 3, live: bool = False) -> dict:
    suite = json.loads((ROOT / "test_cases.json").read_text(encoding="utf-8"))
    orders = OrderStore.from_file(ROOT / "mock_orders.json")
    policies = PolicyStore.from_file(ROOT / "policy.json")
    as_of = date.fromisoformat(suite["as_of_date"])
    runs = []
    provider = GeminiProvider() if live else OfflineProvider()

    for run_number in range(1, iterations + 1):
        usage_before = dict(getattr(provider, "usage", {}))
        cases = [run_case(case, orders, policies, as_of, provider, live) for case in suite["cases"]]
        passed = sum(case["pass"] for case in cases)
        run_usage = {
            key: getattr(provider, "usage", {}).get(key, 0) - usage_before.get(key, 0)
            for key in ("prompt_tokens", "output_tokens", "thinking_tokens", "calls")
        }
        runs.append({
            "run": run_number,
            "passed": passed,
            "total": len(cases),
            "pass_rate_percent": round(passed / len(cases) * 100, 2),
            "decision_accuracy_percent": round(
                sum(case["actual_decision"] == case["expected_decision"] for case in cases)
                / len(cases) * 100,
                2,
            ),
            "average_latency_ms": round(statistics.mean(case["latency_ms"] for case in cases), 3),
            "token_usage": run_usage,
            "estimated_cost_usd": estimate_cost(provider.model if live else None, run_usage),
            "decision_signature": [
                [case["case_id"], case["actual_intent"], case["actual_decision"]]
                for case in cases
            ],
            "cases": cases,
        })

    negative_results = run_negative_controls(suite["negative_controls"], policies, orders)
    signatures = [run["decision_signature"] for run in runs]
    stable = all(signature == signatures[0] for signature in signatures[1:])
    total_usage = {
        key: sum(run["token_usage"][key] for run in runs)
        for key in ("prompt_tokens", "output_tokens", "thinking_tokens", "calls")
    }
    cost_supported = live and getattr(provider, "model", None) == "gemini-3.8-flash"
    return {
        "suite_name": suite["suite_name"],
        "evaluation_date": suite["as_of_date"],
        "run_mode": "live_gemini" if live else "offline_deterministic_demo",
        "provider": "GeminiProvider" if live else "OfflineProvider (no Gemini API call)",
        "model": provider.model if live else None,
        "llm_judge_executed": live,
        "total_token_usage": total_usage,
        "pricing_basis": "Gemini 3.8 Flash paid-tier published USD rates as of 2026-12-17; actual billing may differ." if cost_supported else None,
        "cost_measurement": (
            "Estimated from measured tokens and published paid-tier rates."
            if cost_supported
            else "Unavailable: no live token usage or applicable published pricing basis was recorded."
        ),
        "decision_stability_percent": 100.0 if stable else 0.0,
        "negative_controls": negative_results,
        "runs": runs,
    }


def estimate_cost(model: str | None, usage: dict[str, int]) -> float | None:
    if model != "gemini-3.8-flash":
        return None
    input_rate_usd_per_million = 0.75
    output_rate_usd_per_million = 3.75
    amount = (
        usage.get("prompt_tokens", 0) * input_rate_usd_per_million
        + (usage.get("output_tokens", 0) + usage.get("thinking_tokens", 0)) * output_rate_usd_per_million
    ) / 1_000_000
    return round(amount, 8)


def run_negative_controls(controls, policies, orders):
    order = orders.get_order("ORD006")
    classification = Classification(
        intent=Intent.REFUND_STATUS,
        order_id="ORD006",
        missing_information=[],
        confidence=0.99,
    )
    decision = DecisionResult(
        action=Action.ANSWER,
        reason="Mock order records a completed refund.",
        facts={"order_id": "ORD006", "refund_status": "Completed"},
    )
    evidence = policies.retrieve(Intent.REFUND_STATUS, "COD refund")
    results = []
    for control in controls:
        validation = evaluate_draft(
            control["draft"],
            classification,
            decision,
            order,
            evidence,
            message="How is my COD refund processed? ORD006",
        )
        results.append({
            "control_id": control["control_id"],
            "draft": control["draft"],
            "expected_rejection_reason": control["reason"],
            "rejected": not validation.passed,
            "issues": validation.issues,
            "pass": not validation.passed,
        })
    return results


def write_report(results: dict, output: Path) -> None:
    output.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=3)
    parser.add_argument("--output", type=Path, default=ROOT / "data/golden_test_results.json")
    parser.add_argument("--live", action="store_true", help="Use Gemini for classification, drafting, and judge; this makes API calls.")
    args = parser.parse_args()
    if args.iterations < 1:
        parser.error("--iterations must be at least 1")
    if args.live and not (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")):
        parser.error("--live requires GEMINI_API_KEY or GOOGLE_API_KEY.")
    results = run_suite(args.iterations, live=args.live)
    write_report(results, args.output)
    print(f"Recorded {len(results['runs'])} run(s) to {args.output}")
    for run in results["runs"]:
        print(
            f"Run {run['run']}: {run['passed']}/{run['total']} passed; "
            f"decision accuracy {run['decision_accuracy_percent']}%; "
            f"average latency {run['average_latency_ms']} ms"
        )
    rejected = sum(row["rejected"] for row in results["negative_controls"])
    print(f"Negative controls rejected: {rejected}/{len(results['negative_controls'])}")
    print(f"Decision stability: {results['decision_stability_percent']}%")
    if not all(case["pass"] for run in results["runs"] for case in run["cases"]):
        raise SystemExit(1)
    if not all(row["pass"] for row in results["negative_controls"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()

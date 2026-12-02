"""Compare Gemini's extracted impact facts and calculated needs with synthetic labels.

Run from backend with: python -m ml.evaluate_synthetic_gemini
This sends only the synthetic report_text examples in synthetic_resource_cases.json to Gemini.
"""
import asyncio
import json
from pathlib import Path

from app.services.ai import assess_incident
from app.services.resource_planning import calculate_requirements, requirement_quantity

DATASET = Path(__file__).resolve().with_name("synthetic_resource_cases.json")
COUNT_FIELDS = (
    "estimated_affected", "people_needing_water", "meal_recipients",
    "estimated_injured", "estimated_displaced", "estimated_missing",
)


def metric(expected_values, predicted_values, missing_count):
    if not expected_values:
        return {"n": 0, "mae": None, "over_rate": None, "missing_predictions": missing_count}
    errors = [predicted - expected for expected, predicted in zip(expected_values, predicted_values)]
    return {
        "n": len(errors),
        "mae": round(sum(abs(error) for error in errors) / len(errors), 2),
        "over_rate": round(sum(error > 0 for error in errors) / len(errors), 3),
        "missing_predictions": missing_count,
    }


def safe_error_kind(error):
    message = str(error or "").upper()
    for code in ("503", "429", "403", "401", "400", "TIMEOUT"):
        if code in message:
            return f"HTTP_{code}" if code.isdigit() else code
    return "provider_error"


async def main():
    cases = json.loads(DATASET.read_text(encoding="utf-8"))
    rows = []
    for case in cases:
        assessment, error = await assess_incident(case["report_text"], None)
        if not assessment:
            rows.append({"scenario_id": case["scenario_id"], "status": "unavailable", "error_kind": safe_error_kind(error)})
            continue
        predicted_requirements = calculate_requirements(assessment)
        expected_requirements = {entry["resource"]: entry["quantity"] for entry in case["requirements"]}
        rows.append({
            "scenario_id": case["scenario_id"],
            "status": "completed",
            "impact": {field: assessment.get(field) for field in COUNT_FIELDS},
            "requirements": {name: {"quantity": requirement_quantity(value), "unit": value.get("unit", "units")}
                             for name, value in predicted_requirements.items()},
            "expected_requirements": expected_requirements,
        })

    completed = {row["scenario_id"]: row for row in rows if row["status"] == "completed"}
    count_metrics = {}
    for field in COUNT_FIELDS:
        expected, predicted, missing = [], [], 0
        for case in cases:
            row = completed.get(case["scenario_id"])
            if case["impact"].get(field) is None:
                continue
            value = row["impact"].get(field) if row else None
            if value is None:
                missing += 1
                continue
            expected.append(case["impact"][field])
            predicted.append(value)
        count_metrics[field] = metric(expected, predicted, missing)

    resource_metrics = {}
    for case in cases:
        row = completed.get(case["scenario_id"])
        for entry in case["requirements"]:
            name = entry["resource"]
            metric_row = resource_metrics.setdefault(name, {"expected": [], "predicted": [], "missing": 0})
            value = row["requirements"].get(name, {}).get("quantity") if row else None
            if value is None:
                metric_row["missing"] += 1
                continue
            metric_row["expected"].append(entry["quantity"])
            metric_row["predicted"].append(value)
    resource_metrics = {
        name: metric(values["expected"], values["predicted"], values["missing"])
        for name, values in resource_metrics.items()
    }
    print(json.dumps({
        "description": "Synthetic benchmark only; not evidence of real-world reliability.",
        "completed_cases": len(completed),
        "total_cases": len(cases),
        "impact_metrics": count_metrics,
        "resource_metrics": resource_metrics,
        "cases": rows,
    }, indent=2))


if __name__ == "__main__":
    asyncio.run(main())

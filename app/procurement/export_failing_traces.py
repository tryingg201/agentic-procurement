"""Export sanitized strict-failure traces without changing source artifacts."""
import argparse
import json
import re
from pathlib import Path

from app.procurement.privacy import redact_sensitive


def export_failing_traces(artifact_folder, output_dir):
    artifact_folder = Path(artifact_folder)
    output_dir = Path(output_dir)
    rows = [
        json.loads(line)
        for line in (artifact_folder / "runs.jsonl")
        .read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    failures = [
        row for row in rows
        if row.get("score", {}).get("strict_pass") is False
    ]
    output_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", artifact_folder.name)
    destination = output_dir / f"{safe_name}-failing-traces.jsonl"

    with destination.open("x", encoding="utf-8") as output:
        for row in failures:
            trace = {
                "source_artifact": artifact_folder.name,
                "case_id": row["case_id"],
                "repetition": row["repetition"],
                "elapsed_ms": row.get("elapsed_ms"),
                "result": row.get("result"),
                "score": row.get("score"),
                "events": row.get("events", []),
            }
            output.write(
                json.dumps(
                    redact_sensitive(trace),
                    ensure_ascii=False,
                ) + "\n"
            )

    return destination, len(failures)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--artifact",
        action="append",
        required=True,
        type=Path,
        help="Source artifact folder; may be supplied more than once",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("evidence/failing_traces"),
    )
    args = parser.parse_args()

    for artifact in args.artifact:
        path, count = export_failing_traces(
            artifact, args.output_dir
        )
        print(f"Exported {count} sanitized strict-failure traces: {path}")


if __name__ == "__main__":
    main()

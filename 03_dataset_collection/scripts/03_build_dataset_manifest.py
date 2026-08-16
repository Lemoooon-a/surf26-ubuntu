"""Combine all session manifests into one read-only project overview."""

from __future__ import annotations

import csv
from pathlib import Path


STEP_DIRECTORY = Path(__file__).resolve().parents[1]
DATA_DIRECTORY = STEP_DIRECTORY / "data"
SESSIONS_DIRECTORY = DATA_DIRECTORY / "sessions"
OUTPUT_PATH = DATA_DIRECTORY / "dataset_manifest.csv"


def main() -> None:
    manifest_paths = sorted(SESSIONS_DIRECTORY.glob("*/manifest.csv"))
    if not manifest_paths:
        raise FileNotFoundError(
            f"No session manifests found under {SESSIONS_DIRECTORY}"
        )

    combined_rows: list[dict[str, str]] = []
    fieldnames: list[str] | None = None
    for manifest_path in manifest_paths:
        with manifest_path.open(
            "r", newline="", encoding="utf-8-sig"
        ) as handle:
            reader = csv.DictReader(handle)
            if fieldnames is None:
                fieldnames = list(reader.fieldnames or [])
            for row in reader:
                row["session_directory"] = manifest_path.parent.name
                combined_rows.append(row)

    assert fieldnames is not None
    output_fields = ["session_directory", *fieldnames]
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=output_fields)
        writer.writeheader()
        writer.writerows(combined_rows)

    print(f"Sessions: {len(manifest_paths)}")
    print(f"Captures: {len(combined_rows)}")
    print(f"Written: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()

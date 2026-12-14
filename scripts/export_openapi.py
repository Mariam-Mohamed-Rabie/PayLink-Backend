"""Export the FastAPI OpenAPI schema to docs/openapi.{json,yaml}.

Usage:
    python scripts/export_openapi.py             # write files
    python scripts/export_openapi.py --check     # exit 1 if files differ
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]
DOCS_DIR = REPO_ROOT / "docs"
JSON_PATH = DOCS_DIR / "openapi.json"
YAML_PATH = DOCS_DIR / "openapi.yaml"


def _generate() -> dict:
    # Import lazily so `--help` works without the DB env var set.
    from paylink.app import app

    return app.openapi()


def _check(existing: dict, fresh: dict) -> int:
    if existing == fresh:
        print(f"OK: {JSON_PATH} matches the current app.")
        return 0
    print(
        f"DRIFT: {JSON_PATH} does not match the app's OpenAPI schema. "
        "Re-run `python scripts/export_openapi.py` to regenerate.",
        file=sys.stderr,
    )
    return 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    spec = _generate()

    if args.check:
        if not JSON_PATH.exists():
            print(f"MISSING: {JSON_PATH}", file=sys.stderr)
            return 1
        existing = json.loads(JSON_PATH.read_text())
        return _check(existing, spec)

    DOCS_DIR.mkdir(exist_ok=True)
    JSON_PATH.write_text(json.dumps(spec, indent=2, sort_keys=False) + "\n")
    YAML_PATH.write_text(yaml.safe_dump(spec, sort_keys=False))
    print(f"Wrote {JSON_PATH}")
    print(f"Wrote {YAML_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

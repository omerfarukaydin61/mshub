"""`python -m mshub_hub.schema <output.json>` — writes the manifest JSON Schema (make schema)."""

import json
import sys
from pathlib import Path

from mshub_hub.manifest import Manifest


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: python -m mshub_hub.schema <output.json>", file=sys.stderr)
        return 2
    schema = Manifest.model_json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["title"] = "mshub entry manifest (services/<name>/mshub.yaml)"
    text = json.dumps(schema, ensure_ascii=False, indent=2) + "\n"
    Path(sys.argv[1]).write_bytes(text.encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

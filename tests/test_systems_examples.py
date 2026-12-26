"""The shared examples file holds what the real schemas accept and send."""

import json
from pathlib import Path

from miles.systems.models import System

EXAMPLES = (
    Path(__file__).resolve().parent.parent
    / "frontend"
    / "src"
    / "api"
    / "systems.examples.json"
)
# A part with no schema here isn't checked, so a new part needs a line.
SCHEMAS = {"system": System}


def test_every_example_validates_and_dumps_the_same_json() -> None:
    examples = json.loads(EXAMPLES.read_text(encoding="utf-8"))
    assert set(examples) == set(SCHEMAS)
    for part, schema in SCHEMAS.items():
        given = json.dumps(examples[part])
        dumped = schema.model_validate_json(given).model_dump(mode="json")
        # As text, so that key order and 1 against "1" count too.
        assert json.dumps(dumped) == given

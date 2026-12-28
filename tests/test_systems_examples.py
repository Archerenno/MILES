"""The shared examples file holds what the real schemas accept and send."""

import json
from pathlib import Path

import pytest

from miles.api.systems import AdvanceResponse, SkipResponse
from miles.systems import rotation
from miles.systems.models import Primitive, System

EXAMPLES = (
    Path(__file__).resolve().parent.parent
    / "frontend"
    / "src"
    / "api"
    / "systems.examples.json"
)
# A part with no schema here isn't checked, so a new part needs a line.
SCHEMAS = {
    "system": System,
    "rotation_definition": rotation.RotationDefinition,
    "rotation_state": rotation.RotationState,
    "primitive": Primitive,
    "rotation_advance": AdvanceResponse,
    "rotation_skip": SkipResponse,
}


def test_every_example_validates_and_dumps_the_same_json() -> None:
    examples = json.loads(EXAMPLES.read_text(encoding="utf-8"))
    assert set(examples) == set(SCHEMAS)
    for part, schema in SCHEMAS.items():
        given = json.dumps(examples[part])
        dumped = schema.model_validate_json(given).model_dump(mode="json")
        # As text, so that key order and 1 against "1" count too.
        assert json.dumps(dumped) == given


def test_the_rotation_examples_agree_with_each_other() -> None:
    examples = json.loads(EXAMPLES.read_text(encoding="utf-8"))
    definition = rotation.RotationDefinition.model_validate(
        examples["rotation_definition"]
    )
    state = rotation.RotationState.model_validate(examples["rotation_state"])
    primitive = examples["primitive"]
    assert primitive["definition"] == examples["rotation_definition"]
    assert primitive["state"] == examples["rotation_state"]
    assert rotation.fits(definition, state)
    assert primitive["derived"] == rotation.derived(definition, state)


@pytest.mark.parametrize(
    ("part", "action"),
    [("rotation_advance", rotation.advance), ("rotation_skip", rotation.skip)],
)
def test_the_rotation_answers_follow_from_the_example(part, action) -> None:
    examples = json.loads(EXAMPLES.read_text(encoding="utf-8"))
    definition = rotation.RotationDefinition.model_validate(
        examples["rotation_definition"]
    )
    before = rotation.RotationState.model_validate(examples["rotation_state"])
    state, result = action(definition, before)
    answer = examples[part]
    assert answer["result"] == result.model_dump(mode="json")
    assert answer["primitive"]["state"] == state.model_dump(mode="json")
    assert answer["primitive"]["derived"] == rotation.derived(definition, state)
    assert answer["primitive"]["definition"] == examples["rotation_definition"]
    assert answer["primitive"]["state_version"] == (
        examples["primitive"]["state_version"] + 1
    )

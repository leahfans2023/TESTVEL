from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator


def test_example_config_validates():
    schema = json.loads(Path("/workspace/app/schema.json").read_text())
    data = json.loads(Path("/workspace/config.example.json").read_text())
    Draft202012Validator(schema).validate(data)


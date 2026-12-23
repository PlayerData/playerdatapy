"""Runs the code blocks in the "Create a session and attach data" docs section.

The blocks are executed against a fake transport that validates every query and
its variables against schema.graphql, so a snippet that drifts from the schema
or no longer runs fails here.
"""

import ast
import re
from pathlib import Path

import httpx
import pytest
from graphql import build_schema, parse, validate
from graphql.execution.values import get_variable_values

from playerdatapy import input_types
from playerdatapy.async_base_client import AsyncBaseClient
from playerdatapy.gqlauth import GraphqlAuth

ROOT = Path(__file__).resolve().parent.parent
SECTION_HEADING = "## Create a session and attach data"

CANNED_DATA = {
    "CreateSession": {
        "createSession": {
            "errors": [],
            "session": {"id": "SESSION_ID", "startTime": "2026-01-10T10:00:00Z"},
        }
    },
    "UpsertDataRecordings": {
        "upsertDataRecordings": {
            "errors": [],
            "dataRecordings": [
                {"athlete": {"id": "ATHLETE_ID"}, "edge": {"id": "EDGE_ID"}}
            ],
        }
    },
}


@pytest.fixture(scope="module")
def schema():
    return build_schema((ROOT / "schema.graphql").read_text())


def python_blocks():
    text = (ROOT / "docs" / "examples.md").read_text()
    section = text[text.index(SECTION_HEADING) :]
    return re.findall(r"```python\n(.*?)```", section, flags=re.DOTALL)


@pytest.fixture
def sent_operations(monkeypatch, schema):
    sent = []

    def fake_auth_init(self, *args, **kwargs):
        self.graphql_url = "http://localhost/api/graphql"
        self.httpx_auth = None

    async def fake_execute(self, query, operation_name=None, variables=None, **kwargs):
        processed, _, _ = self._process_variables(variables)
        document = parse(query)
        assert validate(schema, document) == []
        operation = document.definitions[0]
        coerced = get_variable_values(schema, operation.variable_definitions, processed)
        assert not isinstance(coerced, list), coerced
        operation_name = operation.name.value
        sent.append((operation_name, processed))
        return httpx.Response(200, json={"data": CANNED_DATA[operation_name]})

    monkeypatch.setattr(GraphqlAuth, "__init__", fake_auth_init)
    monkeypatch.setattr(AsyncBaseClient, "execute", fake_execute)
    return sent


def attributes_sent(sent, operation_name):
    (variables,) = [v for name, v in sent if name == operation_name]
    (attributes,) = [v for key, v in variables.items() if key.startswith("attributes")]
    return attributes


def assert_sent_the_inputs_that_matter(sent):
    session = attributes_sent(sent, "CreateSession")
    assert set(session) == {
        "clubId",
        "sessionType",
        "startTime",
        "endTime",
        "athleteIds",
    }
    (recording,) = attributes_sent(sent, "UpsertDataRecordings")
    assert set(recording) == {"athleteId", "edgeId"}


def test_docs_section_has_four_code_blocks():
    assert len(python_blocks()) == 4


def test_typed_example_runs_and_sends_valid_mutations(sent_operations):
    namespace = {"__name__": "docs_typed_example"}
    for block in python_blocks()[:3]:
        exec(compile(block, "docs/examples.md", "exec"), namespace)

    assert [name for name, _ in sent_operations] == [
        "CreateSession",
        "UpsertDataRecordings",
    ]
    assert sent_operations[1][1]["sessionId_0"] == "SESSION_ID"
    assert_sent_the_inputs_that_matter(sent_operations)


def test_direct_example_runs_and_sends_valid_mutations(sent_operations):
    namespace = {"__name__": "docs_direct_example"}
    exec(compile(python_blocks()[3], "docs/examples.md", "exec"), namespace)

    assert [name for name, _ in sent_operations] == [
        "CreateSession",
        "UpsertDataRecordings",
    ]
    assert_sent_the_inputs_that_matter(sent_operations)


@pytest.mark.parametrize(
    "model_name", ["MutateSessionAttributes", "UpsertDataRecordingsAttributes"]
)
def test_input_names_in_docs_exist_on_the_model(model_name):
    model = getattr(input_types, model_name)
    known = set(model.model_fields) | {
        field.alias for field in model.model_fields.values() if field.alias
    }
    used = set()
    for block in python_blocks():
        for node in ast.walk(ast.parse(block)):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == model_name
            ):
                used |= {keyword.arg for keyword in node.keywords}

    assert used
    assert used <= known

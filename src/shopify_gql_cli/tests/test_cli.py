"""CLI routing tests for raw GraphQL commands."""

import json
import re
from unittest.mock import patch

import pytest
from click.testing import CliRunner

from shopify_gql_cli.cli import cli

QUERY = "query($id: ID!) { product(id: $id) { title } }"
VARIABLES = '{"id": "gid://shopify/Product/1"}'
RESPONSE = {"product": {"title": "Widget"}}


@pytest.fixture
def execute_raw():
    with (
        patch("shopify_gql_cli.cli.make_client") as make_client,
        patch("shopify_gql_cli.cli.graphql.execute_raw", return_value=RESPONSE) as raw,
    ):
        yield raw, make_client.return_value


@pytest.mark.parametrize(
    "command",
    [
        ["graphql", "execute"],
        ["graphql", "query"],
        ["query"],
        ["--json", "graphql", "query"],
        ["--json", "query"],
    ],
)
def test_raw_query_commands_execute_the_query(execute_raw, command):
    raw, client = execute_raw

    result = CliRunner().invoke(cli, [*command, QUERY, "-v", VARIABLES])

    assert result.exit_code == 0, result.output
    raw.assert_called_once_with(client, QUERY, variables=json.loads(VARIABLES))
    assert json.loads(result.output) == RESPONSE


def test_query_without_argument_is_a_usage_error(execute_raw):
    raw, _ = execute_raw

    result = CliRunner().invoke(cli, ["query"])

    assert result.exit_code == 2
    assert "Missing argument 'QUERY'" in result.output
    raw.assert_not_called()


@pytest.mark.parametrize("group", [[], ["graphql"]])
def test_help_lists_query_command(group):
    help_text = CliRunner().invoke(cli, [*group, "--help"]).output

    assert re.search(r"^\s+query\s", help_text, re.MULTILINE), help_text

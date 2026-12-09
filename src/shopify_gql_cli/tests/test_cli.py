"""CLI routing tests for raw GraphQL commands."""

import json
import re
from unittest.mock import patch

import pytest
from click.testing import CliRunner

from shopify_gql_cli.cli import CliContext, _run_repl, cli
from shopify_gql_cli.core.client import ShopifyAPIError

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


class ScriptedSkin:
    """ReplSkin stand-in that feeds fixed input lines, then ends the session."""

    def __init__(self, lines):
        self.lines = iter(lines)
        self.errors = []

    def __call__(self, *_args, **_kwargs):
        return self

    def print_banner(self):
        pass

    def print_goodbye(self):
        pass

    def create_prompt_session(self):
        return None

    def get_input(self, _session):
        try:
            return next(self.lines)
        except StopIteration:
            raise EOFError from None

    def error(self, message):
        self.errors.append(message)


def run_repl(lines):
    skin = ScriptedSkin(lines)
    with patch("shopify_gql_cli.utils.repl_skin.ReplSkin", skin):
        _run_repl(CliContext(json_output=False, store=None, token=None))
    return skin


def test_repl_runs_quoted_query_containing_spaces(execute_raw):
    raw, client = execute_raw

    skin = run_repl([f"query '{QUERY}' -v '{VARIABLES}'"])

    assert skin.errors == []
    raw.assert_called_once_with(client, QUERY, variables=json.loads(VARIABLES))


def test_repl_reports_unbalanced_quotes(execute_raw):
    raw, _ = execute_raw

    skin = run_repl(["query '{ shop { name } }"])

    assert len(skin.errors) == 1
    assert "No closing quotation" in skin.errors[0]
    raw.assert_not_called()


@pytest.fixture
def cancel_order():
    with (
        patch("shopify_gql_cli.cli.make_client"),
        patch(
            "shopify_gql_cli.cli.orders.cancel_order",
            return_value={"job": None, "orderCancelUserErrors": []},
        ) as cancel,
    ):
        yield cancel


def test_orders_cancel_passes_reason_upper_cased(cancel_order):
    result = CliRunner().invoke(cli, ["orders", "cancel", "123", "--reason", "customer"])

    assert result.exit_code == 0, result.output
    assert cancel_order.call_args.kwargs["reason"] == "CUSTOMER"


def test_orders_cancel_requires_reason(cancel_order):
    result = CliRunner().invoke(cli, ["orders", "cancel", "123"])

    assert result.exit_code == 2
    assert "--reason" in result.output
    cancel_order.assert_not_called()


def test_orders_cancel_rejects_unknown_reason(cancel_order):
    result = CliRunner().invoke(cli, ["orders", "cancel", "123", "--reason", "bored"])

    assert result.exit_code == 2
    cancel_order.assert_not_called()


def test_orders_cancel_fails_on_user_errors():
    with patch("shopify_gql_cli.cli.make_client") as make_client:
        make_client.return_value.execute.return_value = {
            "data": {
                "orderCancel": {
                    "job": None,
                    "orderCancelUserErrors": [
                        {"field": ["orderId"], "message": "Order does not exist", "code": "NOT_FOUND"}
                    ],
                }
            }
        }
        result = CliRunner().invoke(cli, ["orders", "cancel", "999", "--reason", "other"])

    assert result.exit_code == 1
    assert isinstance(result.exception, ShopifyAPIError)
    assert "Order does not exist" in str(result.exception)

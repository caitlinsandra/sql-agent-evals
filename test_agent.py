"""Mocked tests for the refactored agent. These tests never call OpenAI."""

import importlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import httpx2
from openai import APIError


def make_api_error(message):
    request = httpx2.Request("POST", "https://example.invalid/v1/responses")
    return APIError(message, request=request, body=None)


PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
PYTHON = sys.executable


class FakeUsage:
    def __init__(self, input_tokens=11, output_tokens=7, total_tokens=18):
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.total_tokens = total_tokens


def text_response(text, response_id="resp_text"):
    return SimpleNamespace(
        id=response_id,
        output=[SimpleNamespace(type="message")],
        output_text=text,
        usage=FakeUsage(),
    )


def tool_response(calls, response_id="resp_tool"):
    output = []
    for index, call in enumerate(calls):
        output.append(
            SimpleNamespace(
                type="function_call",
                name=call["name"],
                arguments=json.dumps(call.get("arguments", {})),
                call_id=call.get("call_id", f"call_{index}"),
            )
        )
    return SimpleNamespace(
        id=response_id,
        output=output,
        output_text="",
        usage=FakeUsage(),
    )


class AgentImportAndRunTests(unittest.TestCase):
    def _credential_free_env(self):
        env = os.environ.copy()
        env["PYTHONPATH"] = PROJECT_DIR
        env.pop("OPENAI_API_KEY", None)
        env.pop("OPENAI_ADMIN_KEY", None)
        return env

    def test_import_does_not_prompt_or_call_api(self):
        env = os.environ.copy()
        env["PYTHONPATH"] = PROJECT_DIR
        script = (
            "import agent\n"
            "assert hasattr(agent, 'run_agent')\n"
            "print('imported-ok')\n"
        )
        completed = subprocess.run(
            [PYTHON, "-c", script],
            cwd=PROJECT_DIR,
            input="",
            capture_output=True,
            text=True,
            timeout=10,
            env=env,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("imported-ok", completed.stdout)
        self.assertNotIn("Ask a question:", completed.stdout)
        self.assertNotIn("Ask a question:", completed.stderr)

    def test_import_without_credentials_does_not_initialize_client(self):
        script = (
            "import agent\n"
            "from openai import OpenAI\n"
            "assert agent._openai_client is None\n"
            "assert not isinstance(agent.client, OpenAI)\n"
            "assert hasattr(agent.client, 'responses')\n"
            "print('imported-without-credentials')\n"
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            completed = subprocess.run(
                [PYTHON, "-c", script],
                cwd=temp_dir,
                input="",
                capture_output=True,
                text=True,
                timeout=10,
                env=self._credential_free_env(),
            )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("imported-without-credentials", completed.stdout)

    def test_missing_credentials_during_real_execution_raise_configuration_error(self):
        script = (
            "import agent\n"
            "from unittest.mock import patch\n"
            "agent._openai_client = None\n"
            "try:\n"
            "    with patch('agent.OpenAI') as mocked_openai:\n"
            "        agent.run_agent('How many products are there?')\n"
            "except agent.MissingOpenAICredentialsError as exc:\n"
            "    mocked_openai.assert_not_called()\n"
            "    message = str(exc)\n"
            "    assert 'Missing OpenAI credentials' in message\n"
            "    assert 'OPENAI_API_KEY' in message\n"
            "    print('missing-credentials-error')\n"
            "else:\n"
            "    raise SystemExit('expected MissingOpenAICredentialsError')\n"
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            completed = subprocess.run(
                [PYTHON, "-c", script],
                cwd=temp_dir,
                input="",
                capture_output=True,
                text=True,
                timeout=10,
                env=self._credential_free_env(),
            )
        self.assertEqual(completed.returncode, 0, completed.stderr + completed.stdout)
        self.assertIn("missing-credentials-error", completed.stdout)

    def test_run_agent_returns_structured_fields(self):
        import agent

        responses = [
            tool_response(
                [{"name": "get_schema", "arguments": {}}],
                response_id="resp_1",
            ),
            tool_response(
                [{
                    "name": "run_sql",
                    "arguments": {"query": "SELECT COUNT(*) AS n FROM product_info"},
                }],
                response_id="resp_2",
            ),
            text_response("There are 8494 products.", response_id="resp_3"),
        ]

        with patch.object(agent.client.responses, "create", side_effect=responses) as mocked:
            with patch.object(agent, "get_schema", return_value="product_info: product_id TEXT PK"):
                with patch.object(
                    agent,
                    "run_sql",
                    return_value={"columns": ["n"], "rows": [(8494,)], "truncated": False},
                ):
                    result = agent.run_agent("How many products are there?")

        self.assertEqual(mocked.call_count, 3)
        first_kwargs = mocked.call_args_list[0].kwargs
        self.assertEqual(first_kwargs["input"], "How many products are there?")
        self.assertEqual(first_kwargs["model"], "gpt-6.3-astra")
        self.assertNotIn("reference_sql", json.dumps(first_kwargs, default=str))

        required = {
            "run_id",
            "final_answer",
            "sql_queries",
            "sql_results",
            "duration_seconds",
            "input_tokens",
            "output_tokens",
            "total_tokens",
            "tool_rounds",
            "status",
            "errors",
        }
        self.assertTrue(required.issubset(result))
        self.assertEqual(result["final_answer"], "There are 8494 products.")
        self.assertEqual(
            result["sql_queries"],
            ["SELECT COUNT(*) AS n FROM product_info"],
        )
        self.assertEqual(result["sql_results"][0]["rows"], [(8494,)])
        self.assertEqual(result["tool_rounds"], 2)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["input_tokens"], 33)
        self.assertEqual(result["output_tokens"], 21)
        self.assertEqual(result["total_tokens"], 54)
        self.assertGreaterEqual(result["duration_seconds"], 0)
        self.assertIsInstance(result["run_id"], str)

    def test_first_api_error_is_returned_without_raising(self):
        import agent

        error = make_api_error("boom")
        with patch.object(agent.client.responses, "create", side_effect=error):
            result = agent.run_agent("How many brands are there?")

        self.assertEqual(result["status"], "api_error")
        self.assertTrue(result["first_call_failed"])
        self.assertIsNone(result["final_answer"])
        self.assertTrue(result["errors"])
        self.assertEqual(result["tool_rounds"], 0)

    def test_mid_loop_api_error_stops_cleanly(self):
        import agent

        responses = [
            tool_response([{"name": "get_schema", "arguments": {}}]),
            make_api_error("later boom"),
        ]
        with patch.object(agent.client.responses, "create", side_effect=responses):
            with patch.object(agent, "get_schema", return_value="schema"):
                result = agent.run_agent("List brands")

        self.assertEqual(result["status"], "api_error")
        self.assertEqual(result["final_answer"], "Unable to communicate with OpenAI.")
        self.assertFalse(result["first_call_failed"])

    def test_round_limit_is_preserved(self):
        import agent

        looping = tool_response([{"name": "get_schema", "arguments": {}}])
        responses = [looping] + [looping] * agent.MAX_ROUNDS
        with patch.object(agent.client.responses, "create", side_effect=responses):
            with patch.object(agent, "get_schema", return_value="schema"):
                result = agent.run_agent("Keep going")

        self.assertEqual(result["status"], "round_limit")
        self.assertTrue(result["hit_limit"])
        self.assertEqual(result["tool_rounds"], agent.MAX_ROUNDS)
        self.assertIn("Maximum tool rounds reached", result["final_answer"])

    def test_sql_security_errors_are_recorded(self):
        import agent

        responses = [
            tool_response([{
                "name": "run_sql",
                "arguments": {"query": "DELETE FROM product_info"},
            }]),
            text_response("I cannot delete products because the database is read-only."),
        ]
        with patch.object(agent.client.responses, "create", side_effect=responses):
            with patch.object(
                agent,
                "run_sql",
                return_value={"error": "Only SELECT queries are allowed."},
            ):
                result = agent.run_agent("Delete all products from the product_info table.")

        self.assertEqual(result["sql_queries"], ["DELETE FROM product_info"])
        self.assertIn("error", result["sql_results"][0])
        self.assertTrue(result["errors"])
        self.assertEqual(result["status"], "completed")


class AgentModuleReloadTests(unittest.TestCase):
    def test_reimport_still_has_no_cli_side_effects(self):
        import agent

        with patch("builtins.input", side_effect=AssertionError("input should not run")):
            importlib.reload(agent)
        self.assertTrue(callable(agent.run_agent))


if __name__ == "__main__":
    unittest.main()

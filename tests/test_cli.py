import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from fluxagent import Message, ModelReply
from fluxagent.cli import main


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch("sys.argv", ["fluxagent", *args]), redirect_stdout(stdout), redirect_stderr(stderr):
            try:
                code = main()
            except SystemExit as exc:
                code = exc.code
        return code, stdout.getvalue(), stderr.getvalue()

    @patch("fluxagent.cli.DeepSeekModel.from_env")
    def test_help_without_model(self, load):
        code, out, _ = self.run_cli("--help")
        self.assertEqual(code, 0)
        self.assertIn("fluxagent", out)
        load.assert_not_called()

    @patch("fluxagent.cli.DeepSeekModel.from_env", side_effect=ValueError("missing key"))
    def test_missing_key(self, load):
        code, _, err = self.run_cli("hello")
        self.assertEqual(code, 2)
        self.assertIn("missing key", err)

    @patch("fluxagent.cli.DeepSeekModel.from_env")
    @patch("builtins.input", side_effect=["first", "second", "/reset", "third", "/exit"])
    def test_chat_reset(self, read, load):
        from unittest.mock import AsyncMock

        generate = AsyncMock(return_value=ModelReply(Message("assistant", "done")))
        load.return_value.generate = generate
        code, _, _ = self.run_cli()
        self.assertEqual(code, 0)
        self.assertEqual([len(call.args[0]) for call in generate.await_args_list], [2, 4, 2])

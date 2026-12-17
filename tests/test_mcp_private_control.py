"""Strict MCP control uses the real authenticated Windows control channel.

No screen or user application is opened by these tests.
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from freefall import mcp, server
from freefall.config import Config


class Attached:
    def __init__(self, *, owner=True, private=True, platform="windows"):
        self.owner = owner
        self.private_capture = private
        self.platform = platform
        self.calls = []

    async def call(self, **request):
        self.calls.append(request)
        return request


@unittest.skipUnless(sys.platform == "win32", "Windows TCP control channel")
class PrivateControlTests(unittest.IsolatedAsyncioTestCase):
    async def test_private_control_fails_closed_and_only_forwards_allowed_calls(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "control.json"
            hub = server.Hub(Config())
            bridge = mcp.Bridge()
            with patch.dict(os.environ, {"FREEFALL_MCP_REQUIRE_PRIVATE_SESSION": "1"}), patch.object(
                mcp, "socket_path", lambda port: path
            ):
                try:
                    with self.assertRaisesRegex(ValueError, "refusing local screen capture"):
                        await bridge.call("observe")
                    async with await server._start_windows_control(hub, path):
                        with self.assertRaisesRegex(ValueError, "refusing local screen capture"):
                            await bridge.call("observe")
                        for session in (
                            Attached(owner=False),
                            Attached(private=False),
                            Attached(platform="macos"),
                        ):
                            hub.sessions.add(session)
                            with self.assertRaisesRegex(ValueError, "refusing control"):
                                await bridge.call("observe")
                            self.assertEqual(session.calls, [])
                            hub.sessions.remove(session)
                        session = Attached()
                        hub.sessions.add(session)
                        self.assertEqual(await bridge.call("observe"), {"op": "observe", "include_elements": True})
                        self.assertEqual(
                            await bridge.call("act", lines=['type "test"']),
                            {"op": "act", "lines": ['type "test"']},
                        )
                        with self.assertRaisesRegex(ValueError, "direct external"):
                            await bridge.call("run_task", text="test")
                        with self.assertRaisesRegex(ValueError, "dry-run or background"):
                            await bridge.call("set_mode", mode="drive")
                        self.assertEqual(len(session.calls), 2)
                        hub.sessions.remove(session)
                        with self.assertRaisesRegex(ValueError, "refusing local screen capture"):
                            await bridge.call("observe")
                    self.assertIsNone(bridge.local)
                finally:
                    await bridge.close()


if __name__ == "__main__":
    unittest.main()

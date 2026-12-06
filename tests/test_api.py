"""Exercise the Superbits client against a local HTTP server."""

import importlib
from pathlib import Path
import sys
import types
import unittest

from aiohttp import ClientSession, web

# Load the API without importing the Home Assistant integration entry point.
package = types.ModuleType("superbits_test")
package.__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components" / "superbits_hnr")]
sys.modules[package.__name__] = package
api = importlib.import_module("superbits_test.api")


class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.status = 200
        self.body = b""
        app = web.Application()
        app.router.add_get("/{user_id}/hnrlog", self.handle)
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        self.original_url = api.API_BASE_URL
        api.API_BASE_URL = f"http://127.0.0.1:{port}/{{user_id}}/hnrlog"
        self.session = ClientSession()

    async def asyncTearDown(self):
        await self.session.close()
        await self.runner.cleanup()
        api.API_BASE_URL = self.original_url

    async def handle(self, request):
        return web.Response(status=self.status, body=self.body, content_type="application/json")

    async def fetch(self):
        return await api.async_get_hnr_data(self.session, 123, "test-cookie")

    async def test_empty_success_is_zero(self):
        for body in (b"", b"  \n"):
            self.body = body
            self.assertEqual(await self.fetch(), {"total": 0, "hitrun": 0, "records": [], "active_hnr": []})

    async def test_records_are_still_counted(self):
        self.body = b'[{"nohitnrun": false, "torrent": {"id": 1, "name": "Example"}}]'
        result = await self.fetch()
        self.assertEqual((result["total"], result["hitrun"]), (1, 1))

    async def test_unexpected_and_invalid_json_remain_errors(self):
        for body in (b"null", b"{}", b"not json"):
            self.body = body
            with self.assertRaises(api.SuperbitsConnectionError):
                await self.fetch()

    async def test_authentication_and_rate_limit_errors_remain_errors(self):
        for status, error in ((401, api.SuperbitsAuthError), (403, api.SuperbitsAuthError), (429, api.SuperbitsRateLimitError)):
            self.status = status
            with self.assertRaises(error):
                await self.fetch()


if __name__ == "__main__":
    unittest.main()

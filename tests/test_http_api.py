import io
import json
import tempfile
import unittest
from pathlib import Path

from winprep.api import Api, rpc_handlers
from winprep.http_api import ApiRouter, JsonRpcEndpoint
from winprep.model_config import DEFAULTS


class FakeRequest:
    """只实现 JSON RPC 端点用到的 HTTP 请求接口。"""

    def __init__(self, body=b"", headers=None):
        self.headers = headers or {}
        self.rfile = io.BytesIO(body)
        self.wfile = io.BytesIO()
        self.status = None
        self.sent_headers = {}
        self.errors = []

    def send_response(self, code):
        self.status = code

    def send_header(self, key, value):
        self.sent_headers[key] = value

    def end_headers(self):
        pass

    def send_error(self, code):
        self.errors.append(code)

    def json(self):
        return json.loads(self.wfile.getvalue().decode("utf-8"))


def call(endpoint, path, params=None, token="secret", raw=None):
    body = raw if raw is not None else json.dumps({"params": params or []}).encode("utf-8")
    request = FakeRequest(body, {"X-WinPrep-Token": token, "Content-Length": str(len(body))})
    endpoint.handle(request, path)
    return request


def endpoint(handlers=None):
    return JsonRpcEndpoint(ApiRouter(handlers or {}), "secret")


class TestApiRouter(unittest.TestCase):
    def test_dispatch_calls_handler_with_params(self):
        router = ApiRouter({"sum": lambda a, b: a + b})
        self.assertEqual(router.dispatch("sum", [1, 2]), 3)
        self.assertEqual(router.methods, {"sum"})

    def test_unknown_method_raises_lookup_error(self):
        with self.assertRaises(LookupError):
            ApiRouter({}).dispatch("nope", [])


class TestJsonRpcEndpoint(unittest.TestCase):
    def test_ping(self):
        res = call(endpoint(), "/api/ping")
        self.assertEqual(res.status, 200)
        self.assertEqual(res.json(), {"ok": True, "result": "pong"})

    def test_forbidden_without_token(self):
        res = call(endpoint(), "/api/ping", token="wrong")
        self.assertEqual(res.status, 403)
        self.assertEqual(res.json()["error"], "forbidden")

    def test_unknown_method(self):
        res = call(endpoint(), "/api/nope")
        self.assertEqual(res.status, 404)
        self.assertIn("unknown method", res.json()["error"])

    def test_bad_params(self):
        res = call(endpoint({"echo": lambda: None}), "/api/echo", raw=b'{"params": "x"}')
        self.assertEqual(res.status, 400)
        self.assertIn("bad request", res.json()["error"])

    def test_success_envelope(self):
        res = call(endpoint({"sum": lambda a, b: a + b}), "/api/sum", [2, 3])
        self.assertEqual(res.status, 200)
        self.assertEqual(res.json(), {"ok": True, "result": 5})
        self.assertEqual(res.sent_headers["Content-Type"], "application/json; charset=utf-8")

    def test_handler_exception_is_500(self):
        def boom():
            raise KeyError("missing")

        res = call(endpoint({"boom": boom}), "/api/boom")
        self.assertEqual(res.status, 500)
        self.assertFalse(res.json()["ok"])
        self.assertIn("missing", res.json()["error"])

    def test_non_api_path(self):
        res = call(endpoint(), "/index.html")
        self.assertEqual(res.errors, [404])
        self.assertIsNone(res.status)


class _Stub:
    def alpha(self):
        return 1

    def beta(self, x):
        return x

    def _hidden(self):
        return 2


class TestRpcHandlers(unittest.TestCase):
    def test_lists_public_methods_only(self):
        handlers = rpc_handlers(_Stub())
        self.assertEqual(sorted(handlers), ["alpha", "beta"])
        self.assertEqual(handlers["beta"](5), 5)


class TestApiFacade(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.api = Api(Path(self.tmp.name))

    def tearDown(self):
        self.tmp.cleanup()

    def test_reset_model_config_returns_view_directly(self):
        res = self.api.reset_model_config()
        self.assertNotIn("ok", res)
        self.assertEqual(res["base_url"], DEFAULTS["base_url"])
        self.assertTrue((Path(self.tmp.name) / "data" / "model_config.json").exists())

    def test_rpc_handlers_cover_business_methods(self):
        handlers = rpc_handlers(self.api)
        for name in (
            "get_boot",
            "setup_state",
            "setup_run",
            "setup_skip",
            "net_state",
            "net_run",
            "get_tasks_md",
            "parse_tasks",
            "save_tasks_md",
            "get_model_config",
            "save_model_config",
            "reset_model_config",
            "test_model_config",
            "run_state",
            "run_start",
            "run_execute",
            "run_confirm",
            "run_skip",
            "run_retry",
            "run_pause",
            "run_resume",
            "run_stop",
            "run_continuous",
            "history_list",
            "history_get",
            "history_delete",
            "history_clear",
            "history_export",
            "relaunch_admin",
        ):
            self.assertIn(name, handlers)
        for gone in ("probe_all", "run_step", "fix_all", "agent_start", "agent_state", "agent_confirm", "agent_pause"):
            self.assertNotIn(gone, handlers)
        self.assertFalse(any(name.startswith("_") for name in handlers))


if __name__ == "__main__":
    unittest.main()

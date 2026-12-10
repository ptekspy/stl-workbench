import importlib.util
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("workbench_server",ROOT/"server.py")
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(("127.0.0.1",0),module.Handler)
        cls.base=f"http://127.0.0.1:{cls.server.server_port}"
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def test_serves_viewer_modules_and_models(self):
        for path, expected in [("/","text/html"),("/src/worker.js","text/javascript"),("/models/manifest.json","application/json"),("/models/stl/flanged-spool.stl","model/stl")]:
            with self.subTest(path=path),urlopen(self.base+path,timeout=3) as response:
                self.assertEqual(response.status,200)
                self.assertEqual(response.headers.get_content_type(),expected)
                self.assertGreater(len(response.read()),0)
                self.assertIn("default-src 'self'",response.headers["Content-Security-Policy"])

    def test_does_not_serve_git_source_or_parent_paths(self):
        for path in ["/.git/config","/models/../README.md","/models/%2e%2e/server.py","/server.py","/models/","/src/","/models/%2e%2e/%2e%2e/README.md"]:
            with self.subTest(path=path),self.assertRaises(HTTPError) as caught:
                urlopen(self.base+path,timeout=3)
            self.assertEqual(caught.exception.code,404)
            caught.exception.close()


if __name__=="__main__":
    unittest.main()

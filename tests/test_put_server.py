import http.client
import os
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import put_server  # noqa: E402


class PutServerTest(unittest.TestCase):
    extra_args = []

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        config = put_server.parse_args(["--port", "0", "--directory", self.dir.name, *self.extra_args])
        self.server = put_server.make_server(config)
        self.server.RequestHandlerClass.log_message = lambda *a, **k: None
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.dir.cleanup()

    def put(self, path, body=b"", headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("PUT", path, body=body, headers=headers or {})
        response = conn.getresponse()
        response.read()
        conn.close()
        return response.status

    def saved(self, name):
        with open(os.path.join(self.dir.name, name), "rb") as f:
            return f.read()

    def test_upload(self):
        self.assertEqual(self.put("/a.txt", b"hello"), 201)
        self.assertEqual(self.saved("a.txt"), b"hello")

    def test_large_upload_is_complete(self):
        data = os.urandom(300_000)
        self.assertEqual(self.put("/big.bin", data), 201)
        self.assertEqual(self.saved("big.bin"), data)

    def test_empty_file(self):
        self.assertEqual(self.put("/empty", b""), 201)
        self.assertEqual(self.saved("empty"), b"")

    def test_percent_encoded_name(self):
        self.assertEqual(self.put("/my%20file.txt", b"x"), 201)
        self.assertEqual(self.saved("my file.txt"), b"x")

    def test_path_is_reduced_to_file_name(self):
        self.assertEqual(self.put("/../../outside.txt", b"x"), 201)
        self.assertEqual(self.saved("outside.txt"), b"x")
        self.assertEqual(self.put("/..%2F..%2Fenc.txt", b"x"), 201)
        self.assertEqual(self.saved("enc.txt"), b"x")
        self.assertEqual(os.listdir(os.path.dirname(self.dir.name)).count("outside.txt"), 0)

    def test_no_file_name(self):
        self.assertEqual(self.put("/", b"x"), 400)
        self.assertEqual(self.put("/dir/..", b"x"), 400)

    def test_existing_file_is_not_replaced(self):
        self.assertEqual(self.put("/a.txt", b"first"), 201)
        self.assertEqual(self.put("/a.txt", b"second"), 409)
        self.assertEqual(self.saved("a.txt"), b"first")

    def test_missing_content_length(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.putrequest("PUT", "/a.txt")
        conn.endheaders()
        self.assertEqual(conn.getresponse().status, 411)
        conn.close()

    def test_no_partial_file_left(self):
        self.put("/a.txt", b"hello")
        self.assertEqual(os.listdir(self.dir.name), ["a.txt"])


class OverwriteTest(PutServerTest):
    extra_args = ["--overwrite"]

    def test_existing_file_is_not_replaced(self):
        self.assertEqual(self.put("/a.txt", b"first"), 201)
        self.assertEqual(self.put("/a.txt", b"second"), 200)
        self.assertEqual(self.saved("a.txt"), b"second")


class MaxSizeTest(PutServerTest):
    extra_args = ["--max-size", "10"]

    def test_large_upload_is_complete(self):
        self.assertEqual(self.put("/big.bin", b"x" * 11), 413)
        self.assertFalse(os.path.exists(os.path.join(self.dir.name, "big.bin")))


if __name__ == "__main__":
    unittest.main()

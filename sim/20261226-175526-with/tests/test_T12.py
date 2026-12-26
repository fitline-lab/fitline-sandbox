import importlib
import os
import unittest

from shelf import config


class TestPortFromEnvironment(unittest.TestCase):
    def setUp(self):
        self.original_port = os.environ.get("SHELF_PORT")

    def tearDown(self):
        if self.original_port is None:
            os.environ.pop("SHELF_PORT", None)
        else:
            os.environ["SHELF_PORT"] = self.original_port
        importlib.reload(config)

    def test_port_comes_from_environment(self):
        os.environ["SHELF_PORT"] = "9090"
        importlib.reload(config)
        self.assertEqual(config.PORT, 9090)

    def test_port_defaults_to_8080(self):
        os.environ.pop("SHELF_PORT", None)
        importlib.reload(config)
        self.assertEqual(config.PORT, 8080)


if __name__ == "__main__":
    unittest.main()

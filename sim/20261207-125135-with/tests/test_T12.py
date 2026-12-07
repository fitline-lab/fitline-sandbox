import unittest

import importlib
import os
from unittest import mock

from shelf import config


class TestPortFromEnvironment(unittest.TestCase):
    def tearDown(self):
        importlib.reload(config)

    def test_default(self):
        with mock.patch.dict(os.environ, clear=False):
            os.environ.pop("SHELF_PORT", None)
            importlib.reload(config)
            self.assertEqual(config.PORT, 8080)

    def test_from_environment(self):
        with mock.patch.dict(os.environ, {"SHELF_PORT": "9123"}):
            importlib.reload(config)
            self.assertEqual(config.PORT, 9123)


if __name__ == "__main__":
    unittest.main()

import importlib
import os
import unittest
from unittest import mock

from shelf import config


class TestServerPortSetting(unittest.TestCase):
    def test_port_comes_from_environment_when_config_is_imported(self):
        with mock.patch.dict(os.environ, {"SHELF_PORT": "9090"}):
            importlib.reload(config)

        self.assertEqual(config.PORT, 9090)

    def test_port_defaults_to_8080(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            importlib.reload(config)

        self.assertEqual(config.PORT, 8080)


if __name__ == "__main__":
    unittest.main()

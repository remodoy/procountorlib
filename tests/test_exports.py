import unittest

import procountorlib


class ExportsTest(unittest.TestCase):
    def test_import_all(self):
        namespace = {}
        exec("from procountorlib import *", namespace)
        self.assertIs(namespace["ProcountorAPIClient"], procountorlib.ProcountorAPIClient)


if __name__ == "__main__":
    unittest.main()

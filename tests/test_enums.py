import unittest

from procountorlib.procountorlib import Unit


class UnitTest(unittest.TestCase):
    def test_values_are_strings(self):
        for unit in Unit:
            with self.subTest(unit=unit.name):
                self.assertIsInstance(unit.value, str)

    def test_lot(self):
        self.assertEqual(Unit("LOT"), Unit.LOT)


if __name__ == "__main__":
    unittest.main()

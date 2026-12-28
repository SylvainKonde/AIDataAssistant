"""Tests des règles de ChartData.js, exécutées par le moteur JavaScript de Qt."""

import json
import unittest
from pathlib import Path

from PySide6.QtCore import QCoreApplication
from PySide6.QtQml import QJSEngine

SOURCE = Path(__file__).resolve().parents[1] / "frontend" / "components" / "ChartData.js"
APP = QCoreApplication.instance() or QCoreApplication([])


def result(rows, **extra):
    columns = list(rows[0]) if rows else ["nom", "total"]
    return {"success": True, "columns": columns, "rows": rows, **extra}


class ChartDataTest(unittest.TestCase):
    def setUp(self):
        self.engine = QJSEngine()
        code = SOURCE.read_text(encoding="utf-8").replace(".pragma library", "")
        self.assertFalse(self.engine.evaluate(code).isError())

    def js(self, expression):
        value = self.engine.evaluate(f"JSON.stringify({expression})")
        self.assertFalse(value.isError(), value.toString())
        return json.loads(value.toString())

    def build(self, data, kind="bar", x="nom", y="total"):
        args = ", ".join(json.dumps(v) for v in (data, kind, x, y))
        return self.js(f"build({args})")

    def test_numbers(self):
        for text, expected in (('"12.50"', 12.5), ('"0"', 0), ('"0.5"', 0.5), ("-3", -3)):
            self.assertEqual(self.js(f"toNumber({text})"), expected, text)
        for text in ('"007"', '"-01"', '"1e5"', '" 1"', '""', "true", "null",
                     '"9007199254740993"'):
            self.assertIsNone(self.js(f"toNumber({text})"), text)

    def test_leading_zero_column_is_not_numeric(self):
        data = result([{"code": "007", "n": 1}, {"code": "12", "n": 2}])
        self.assertEqual(self.js(f"numericColumns({json.dumps(data)})"), ["n"])

    def test_default_axes_avoid_identifiers(self):
        data = result([{"id": 1, "nom": "a", "total": "4.00"}])
        self.assertEqual(self.js(f"defaultAxes({json.dumps(data)})"), {"x": "nom", "y": "total"})

    def test_null_is_never_zero(self):
        data = result([{"nom": "a", "total": None}, {"nom": None, "total": 2}])
        chart = self.build(data)
        self.assertEqual([p["value"] for p in chart["points"]], [None, 2])
        self.assertEqual(chart["points"][1]["label"], "(NULL)")
        self.assertIn("NULL", chart["warnings"][0])
        self.assertFalse(self.build(data, "pie")["ok"])

    def test_order_is_preserved_without_aggregation(self):
        data = result([{"nom": "b", "total": 1}, {"nom": "a", "total": 2},
                       {"nom": "b", "total": 3}])
        self.assertEqual([p["value"] for p in self.build(data, "line")["points"]], [1, 2, 3])
        self.assertFalse(self.build(data, "pie")["ok"])

    def test_truncation(self):
        rows = [{"nom": "a", "total": 1}]
        chart = self.build(result(rows, truncated=True))
        self.assertIn("tronqué", chart["warnings"][0])
        self.assertFalse(self.build(result(rows, truncated=True), "pie")["ok"])
        cut = result(rows, truncatedCells=[{"row": 0, "column": "nom"}])
        self.assertFalse(self.build(cut, "pie")["ok"])

    def test_impossible_cases(self):
        many = [{"nom": str(i), "total": i} for i in range(31)]
        cases = [
            (result([]), "bar"), (result([{"nom": "a"}]), "bar"),
            (result([{"nom": "a", "total": "x"}]), "bar"),
            (result([{"nom": "a", "total": None}]), "bar"),
            (result(many), "bar"), (result(many[:9]), "pie"),
            (result([{"nom": "a", "total": -1}]), "pie"),
            (result([{"nom": "a", "total": 0}]), "pie"),
            (None, "bar"), ({"success": False}, "bar"),
        ]
        for data, kind in cases:
            chart = self.build(data, kind)
            self.assertFalse(chart["ok"], (data, kind))
            self.assertTrue(chart["message"])

    def test_valid_pie(self):
        chart = self.build(result([{"nom": "a", "total": "1.5"}, {"nom": "b", "total": "0.5"}]),
                           "pie")
        self.assertTrue(chart["ok"])
        self.assertEqual(chart["total"], 2)


if __name__ == "__main__":
    unittest.main()

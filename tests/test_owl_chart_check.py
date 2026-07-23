import importlib.util
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "owl-chart" / "scripts" / "owl-chart-check.py"


def load_checker():
    spec = importlib.util.spec_from_file_location("owl_chart_check", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ChartCheckTests(unittest.TestCase):
    def setUp(self):
        self.checker = load_checker()
        self.temp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp.cleanup()

    def write_report(self, text):
        path = Path(self.temp.name) / "report.md"
        path.write_text(text, encoding="utf-8")
        return path

    def test_valid_chartsview_and_table_count(self):
        path = self.write_report(
            """# Report

Takeaway: values increased.
```chartsview
type: Line
data:
  - x: 1
    y: 2
  - x: 2
    y: 3
options:
  xField: "x"
  yField: "y"
```

| x | y |
|---|---|
| 1 | 2 |

Source: example
"""
        )
        result = self.checker.validate(path, min_charts=1, require_table_fallback=True, max_tables=1)
        self.assertTrue(result["ok"])
        self.assertEqual(result["metrics"]["charts"], 1)
        self.assertEqual(result["metrics"]["valid_charts"], 1)
        self.assertEqual(result["metrics"]["tables"], 1)

    def test_chartjs_and_ad_hoc_schemas_fail(self):
        for body, expected in [
            (
                """type: line
labels: [a, b]
datasets:
  - label: value
    data: [1, 2]""",
                "unsupported_or_mis-cased_type=line",
            ),
            (
                """type: Bar
x: [a, b]
y: [1, 2]""",
                "data_missing",
            ),
        ]:
            with self.subTest(expected=expected):
                path = self.write_report(
                    f"""# Report

Takeaway: example.
```chartsview
{body}
```

| x | y |
|---|---|
| a | 1 |

Source: example
"""
                )
                result = self.checker.validate(path, min_charts=1, require_table_fallback=True)
                self.assertFalse(result["ok"])
                self.assertTrue(any(expected in failure for failure in result["failures"]))

    def test_referenced_fields_must_exist_in_every_row(self):
        path = self.write_report(
            """# Report

Takeaway: example.
```chartsview
type: Column
data:
  - asset: A
    move: 1
  - asset: B
options:
  xField: "asset"
  yField: "move"
```

| asset | move |
|---|---|
| A | 1 |

Source: example
"""
        )
        result = self.checker.validate(path, min_charts=1, require_table_fallback=True)
        self.assertFalse(result["ok"])
        self.assertIn("chart_1: data_row_2_missing_fields=move", result["failures"])

    def test_yaml_chart_and_excess_tables_fail(self):
        path = self.write_report(
            """# Report

```yaml
type: line
data:
  labels: [a, b]
```

| x | y |
|---|---|
| 1 | 2 |

| a | b |
|---|---|
| 3 | 4 |

来源: example
"""
        )
        result = self.checker.validate(path, min_charts=1, require_table_fallback=True, max_tables=1)
        self.assertFalse(result["ok"])
        self.assertIn("chart_like_yaml_fences=1; use ```chartsview fences", result["failures"])
        self.assertIn("tables=2 above maximum 1", result["failures"])


if __name__ == "__main__":
    unittest.main()

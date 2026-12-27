import unittest
from collections import Counter

from demo import analyze, evaluate, fit, simulate


class Demo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = simulate()
        cls.stats, cls.pred = analyze(cls.rows)

    def test_design(self):
        self.assertEqual(self.rows, simulate())
        self.assertNotEqual(self.rows, simulate(43))
        self.assertEqual(Counter(r.farm for r in self.rows), {f"F{i:02}": 15 for i in range(1, 9)})
        for r in self.rows:
            self.assertAlmostEqual(r.GMea ** 2, r.Beta_glic * r.Arilsulf)

    def test_metrics(self):
        self.assertEqual(evaluate([(1, 1), (0, 0), (0, 1), (0, 1), (0, 1)]), (.625, .4))
        with self.assertRaises(ValueError):
            evaluate([(1, 0)])

    def test_midpoint_and_boundary(self):
        records = [r._replace(Beta_glic=i, Prod_rel_pct=80 if i >= 6 else 79)
                   for i, r in enumerate(self.rows[:10], 1)]
        self.assertEqual(fit(records, "Beta_glic", 80), ((1, 1), 5.5))
        with self.assertRaises(ValueError):
            fit(records[:9], "Beta_glic", 80)
        with self.assertRaises(ValueError):
            fit([records[0]] * 10, "Beta_glic", 80)

    def test_predictions(self):
        self.assertEqual(len(self.stats), 9)
        self.assertEqual(len(self.pred), 1080)
        for field, cut, _, _, held in self.stats:
            subset = [p for p in self.pred if p[:2] == (field, cut)]
            self.assertEqual({p[3] for p in subset}, {r.orchard for r in self.rows})
            recalls = [sum(p[6] == c for p in subset if p[5] == c) /
                       sum(p[5] == c for p in subset) for c in (0, 1)]
            self.assertAlmostEqual(held, sum(recalls) / 2)

    def test_held_farm_cannot_change_own_thresholds(self):
        changed = [r._replace(Prod_rel_pct=5) if r.farm == "F01" else r for r in self.rows]
        _, after = analyze(changed)
        self.assertEqual([p[:5] for p in self.pred if p[2] == "F01"],
                         [p[:5] for p in after if p[2] == "F01"])

    def test_duplicate_orchard(self):
        with self.assertRaisesRegex(ValueError, "Duplicate orchard"):
            analyze([self.rows[1], *self.rows[1:]])

    def test_invalid_observation(self):
        for changes in (dict(GMea=0), dict(GMea=self.rows[0].GMea + 1),
                        dict(Prod_rel_pct=float("nan")), dict(Prod_rel_pct=101),
                        dict(Beta_glic=-1), dict(Arilsulf=float("inf"))):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, "Invalid synthetic"):
                analyze([self.rows[0]._replace(**changes), *self.rows[1:]])

    def test_full_tie_keeps_lowest_midpoint(self):
        rows = [r._replace(Beta_glic=i, Prod_rel_pct=90 if i % 2 == 0 else 60)
                for i, r in enumerate(self.rows[:10], 1)]
        self.assertEqual(fit(rows, "Beta_glic", 80), ((.6, .6), 1.5))

    def test_accuracy_breaks_balanced_accuracy_tie(self):
        rows = [r._replace(Beta_glic=i, Prod_rel_pct=90 if i in (5, 10) else 60)
                for i, r in enumerate(self.rows[:10], 1)]
        self.assertEqual(fit(rows, "Beta_glic", 80), ((.75, .9), 9.5))

    def test_each_farm_split_by_independent_counts(self):
        # Rank splits with integer counts, avoiding floating point tie comparisons.
        index = {r.orchard: r for r in self.rows}
        for field, cut, full, *_ in self.stats:
            for farm in [None] + sorted({r.farm for r in self.rows}):
                train = sorted((getattr(r, field), r.Prod_rel_pct >= cut)
                               for r in self.rows if r.farm != farm)
                pos = sum(y for _, y in train)
                neg = len(train) - pos
                tp, tn = pos, 0
                candidates = []
                for (x, y), (next_x, _) in zip(train, train[1:]):
                    tp -= y
                    tn += not y
                    if x != next_x:
                        candidates.append((tp * neg + tn * pos, tp + tn, -(x + next_x) / 2))
                threshold = -max(candidates)[2]
                if farm is None:
                    self.assertEqual(full, threshold)
                    continue
                held = [p for p in self.pred if p[:3] == (field, cut, farm)]
                self.assertEqual(len(held), 15)
                for _, _, _, orchard, split, actual, predicted in held:
                    row = index[orchard]
                    self.assertEqual(row.farm, farm)
                    self.assertEqual(split, threshold)
                    self.assertEqual(actual, row.Prod_rel_pct >= cut)
                    self.assertEqual(predicted, getattr(row, field) >= threshold)

    def test_synthetic_exports(self):
        import csv
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import demo

        with tempfile.TemporaryDirectory() as tmp, patch.object(demo, "OUT", Path(tmp)):
            demo.main()
            for name, count, width in [("synthetic_orchards", 120, 6),
                                       ("thresholds", 9, 5), ("predictions", 1080, 7)]:
                with (Path(tmp) / (name + ".csv")).open(encoding="utf-8") as stream:
                    rows = list(csv.reader(stream))
                self.assertEqual(len(rows), count + 1)
                self.assertTrue(all(len(row) == width for row in rows))
            self.assertTrue((Path(tmp) / "synthetic.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

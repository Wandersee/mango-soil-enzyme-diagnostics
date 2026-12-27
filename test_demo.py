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

    def test_invalid(self):
        for bad in [self.rows[1], self.rows[0]._replace(GMea=0),
                    self.rows[0]._replace(Prod_rel_pct=float("nan"))]:
            with self.assertRaises(ValueError):
                analyze([bad, *self.rows[1:]])

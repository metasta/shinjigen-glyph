import unittest

import shinjigen as sj


class DatabaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = sj.load()
        cls.index = {r.number: r for r in cls.rows}

    def test_pages_and_parents(self):
        self.assertEqual(len(self.index), 10021)
        self.assertEqual(len({r.parent for r in self.rows}), 7272)
        for n, parent, kind, page in [
            ("1", "1", "親字", 1), ("1361", "1360", "別体", 213),
            ("2462", "2461", "旧字", 367), ("2655", "2654", "別体", 386),
            ("3572", "3571", "別体", 500), ("3614", "3613", "別体", 505),
            ("3450", "3449", "旧字", 483), ("4783", "4783", "親字", 643),
            ("4956'", "4956'", "親字", 661), ("6508'", "6508'", "親字", 824),
            ("7321", "7321", "親字", 896), ("9920", "9919", "別体", 1176),
        ]:
            r = self.index[n]
            self.assertEqual((r.parent, r.kind, r.page), (parent, kind, page), n)

    def test_find(self):
        for key in ("憧", "2692'", "mj011936", "U+61A7"):
            self.assertEqual([r.number for r in sj.find(self.rows, key)], ["2692", "2692'"])
        self.assertEqual([r.kind for r in sj.find(self.rows, "瓣")],
                         ["新字", "旧字", "旧字", "旧字", "本字"])
        self.assertEqual(sj.find(self.rows, "藳")[-1].glyph, "藳\U000E0102")
        self.assertEqual(sj.find(self.rows, "說\U000E0102")[-1].number, "7646")
        self.assertEqual(sj.find(self.rows, "豨の別体字", note=True)[0].number, "4783")
        self.assertEqual(sj.find(self.rows, "99999"), [])

    def test_invalid_lines(self):
        for before, after in [("一", "二"), ("親字", "親字 "), ("MJ006294", "MJ1"),
                              ("親字", "別体"), ("一", "一二"), ("親字\t", "親字")]:
            text = "1\tMJ006294\tU+4E00\t一\t1\t親字\t".replace(before, after)
            with self.assertRaises(ValueError):
                sj.parse(text, {1: 1})

if __name__ == "__main__":
    unittest.main()

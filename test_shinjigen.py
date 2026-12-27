import csv
import io
import json
import re
import sqlite3
import unittest
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import check_mj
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

    def test_hachi_glyphs(self):
        # 94ページ。右払いが短い横画から始まるのは旧字だけ。
        self.assertEqual(
            [(r.number, r.kind, r.mj) for r in sj.find(self.rows, "八")],
            [("489", "新字", "MJ007274"), ("490", "旧字", "MJ007273")],
        )

    def test_hai_glyphs(self):
        # 377ページ。「非」の左下の画が縦画の右に突き出るのは別体だけ。
        self.assertEqual(
            [(r.number, r.kind, r.mj) for r in sj.find(self.rows, "㥱")],
            [("2565", "親字", "MJ011623"), ("2566", "別体", "MJ001251")],
        )

    def test_ki_glyphs(self):
        # 470ページ。「晷」の中央右に縦画と横画があるのは俗字3341。
        self.assertEqual(
            [(r.number, r.kind, r.mj) for r in sj.find(self.rows, "晷")],
            [("3340", "親字", "MJ013317"), ("3341", "俗字", "MJ013316")],
        )

    def test_old_form_labels(self):
        # 新字自身にも記号が付く。「体」はB、「體」はAで、掲載順とは限らない。
        labels = defaultdict(list)
        for r in self.rows:
            if "の旧字(" not in r.note:
                continue
            match = re.match(r"^(.+?)の旧字\(([A-D])\);", r.note)
            self.assertIsNotNone(match, r.number)
            self.assertEqual(match[1], self.index[r.parent].glyph, r.number)
            self.assertIn(r.kind, ("新字", "旧字"), r.number)
            labels[r.parent].append(match[2])
            for label in re.findall(r"なりたち：（([A-D])）", r.note):
                self.assertEqual(label, match[2], r.number)
        sizes = Counter(r.parent for r in self.rows if r.kind in ("新字", "旧字"))
        for parent, group in labels.items():
            self.assertEqual(sorted(group), list("ABCD"[:sizes[parent]]), parent)
        for r in self.rows:
            for label in re.findall(r"\(([A-D])\)(?:の①)?に同じ", r.note):
                self.assertIn(label, labels[r.parent], r.number)
        self.assertTrue(self.index["4235"].note.startswith("浜の旧字(A);"))

    def test_note_references(self):
        # 7478'「覆」など。MJ021367「舛」のようなMJ番号は除く。
        ref = re.compile(r"(?<![0-9A-Za-z-])([1-9][0-9]*'?)「([^」]+)」")
        for r in self.rows:
            for number, glyph in ref.findall(r.note):
                self.assertEqual(self.index[number].glyph, glyph, r.number)
            for number, mj in re.findall(r"新字([0-9]+'?)(?:「[^」]+」)?（(MJ[0-9]+)）", r.note):
                self.assertEqual((number, mj), (r.parent, self.index[r.parent].mj), r.number)
        # 「衿」の註では本字の番号だけが括弧内にある。
        variant = self.index["7451"]
        self.assertEqual((variant.parent, variant.kind), ("7450", "本字"))
        self.assertIn(f"「{variant.glyph}」は{variant.page}ページで7450「襟」の本字（7451）",
                      self.index["7341"].note)
        self.assertIn("→" + self.index["9170"].glyph, self.index["8908"].note)

    def test_note_format(self):
        for r in self.rows:
            if not r.note:
                continue
            self.assertNotRegex(r.note, r"国　|↓|※（|；", r.number)
            for part in r.note.split(";"):
                self.assertTrue(part, r.number)
                if "国：" in part and not part.startswith("熟語："):
                    self.assertTrue(part.startswith("国："), r.number)
                if part.startswith("熟語："):
                    title = re.match(r"熟語：【([^】]+)】", part)
                    self.assertIsNotNone(title, r.number)
                    self.assertIn(r.glyph, title[1], r.number)

    def test_note_mj_references(self):
        for r in self.rows:
            refs = list(check_mj.note_references(r.note))
            names = re.findall(r"(?i)MJ[0-9]+", r.note)
            self.assertEqual([mj for mj, _ in refs], names, r.number)
            for mj in names:
                self.assertRegex(mj, r"^MJ[0-9]{6}$", r.number)

        # 4185では同じ基底文字に異なるセレクタが付く。5111は第2列が未記載でも註に番号がある。
        self.assertEqual(list(check_mj.note_references(self.index["4185"].note)),
                         [("MJ016161", "瀞\U000E0103"), ("MJ016159", "瀞\U000E0106")])
        self.assertEqual(list(check_mj.note_references(self.index["5111"].note)),
                         [("MJ017787", None)])

    def test_note_mj_errors(self):
        table = {"MJ016161": ("U+701E", "701E_E0103")}
        self.assertIsNone(check_mj.note_error("MJ016161", "瀞", table))
        self.assertIsNone(check_mj.note_error("MJ016161", "瀞\U000E0103", table))
        self.assertIsNone(check_mj.note_error("MJ016161", None, table))
        self.assertIn("IVS", check_mj.note_error("MJ016161", "瀞\U000E0106", table))
        self.assertIn("UCS", check_mj.note_error("MJ016161", "静", table))
        self.assertIn("未収録", check_mj.note_error("MJ016159", None, table))

    def test_kai_glyphs(self):
        # 603ページ。親字と俗字はともに U+6F11 で、MJ文字図形名が異なる。
        for key in ("漑", "U+6F11", "MJ015819"):
            self.assertEqual(
                [(r.number, r.kind, r.mj, r.ucs, r.glyph) for r in sj.find(self.rows, key)],
                [("4416", "親字", "MJ015816", "U+6F11", "漑"),
                 ("4417", "俗字", "MJ015819", "U+6F11", "漑")],
                key,
            )

    def test_ri_glyphs(self):
        # 614ページ。別体「漓」のつくりの中央から下りる画はほぼ垂直。
        self.assertEqual(
            [(r.number, r.kind, r.mj) for r in sj.find(self.rows, "漓")],
            [("4541", "親字", "MJ016234"), ("4542", "別体", "MJ057964")],
        )

    def test_sho_glyph(self):
        # 734ページ。「稍」の「肖」の上部は、旧字5438「硝」と同じく左が払い、右が点。
        for key in ("稍", "U+7A0D", "MJ019077"):
            self.assertEqual(
                [(r.number, r.mj) for r in sj.find(self.rows, key)],
                [("5625", "MJ019077")],
                key,
            )

    def test_input_note_format(self):
        for r in self.rows:
            prefix, marker, comment = r.note.partition("入力者註：")
            if not marker:
                continue
            # 5085「疏」では抜粋と註の区切りが抜けていた。
            if prefix:
                self.assertTrue(prefix.endswith(";"), r.number)
            self.assertNotIn(marker, comment, r.number)
            self.assertNotIn(";", comment, r.number)
            self.assertTrue(comment.endswith("。"), r.number)
            self.assertFalse(comment.startswith("正確には"), r.number)
            if "？" in comment:
                self.assertRegex(comment, r"旧註では「.+？」と提案している。$", r.number)

    def test_input_note_observations(self):
        # 同じ部品でも字ごとに突き出る画や比較対象が異なる。
        for number in ("6292", "6589"):
            self.assertIn("どちらも左の縦画を越えて左に突き出ない", self.index[number].note)
        for number in ("1753", "7261", "7936"):
            self.assertIn("中の横画だけが左の縦画を越えて左に突き出る", self.index[number].note)
        for number in ("606", "3293", "3432", "3433", "3442", "4385", "5867"):
            self.assertIn("二本とも右の縦画から離れている", self.index[number].note)
        self.assertIn("左の縦画の上端が左払いを越えて突き出る", self.index["4194"].note)
        for number in ("1897", "8502"):
            self.assertIn("「儿」の下にある横画が右の縦画から離れている", self.index[number].note)
        self.assertIn("「儿」の右脚が上にはねる", self.index["8540"].note)

    def test_related_character_search(self):
        for glyph, number in (("兔", "468"), ("叱", "947")):
            self.assertIn(self.index[number], sj.find(self.rows, glyph, note=True))

    def test_chu_glyph(self):
        # 925ページ。「註」の「主」は縦画が上の横画をまっすぐ貫く。
        for key in ("註", "U+8A3B", "MJ024400"):
            self.assertEqual(
                [(r.number, r.mj) for r in sj.find(self.rows, key)],
                [("7592", "MJ024400")],
                key,
            )

    def test_zei_glyph(self):
        # 962ページの見出しと963ページの熟語で「贅」の左上の横画の長さが異なる。
        for key in ("贅", "U+8D05", "MJ025118"):
            self.assertEqual(
                [(r.number, r.mj) for r in sj.find(self.rows, key)],
                [("7931", "MJ025118")],
                key,
            )

    def test_ketsu_glyph(self):
        # 970ページ。「趹」の「夬」は右払いが左払いを横切らない。
        for key in ("趹", "U+8DB9", "MJ068068"):
            self.assertEqual(
                [(r.number, r.mj) for r in sj.find(self.rows, key)],
                [("7973", "MJ068068")],
                key,
            )

    def test_ku_glyph(self):
        # 983ページ。8125のつくりは「句」。意味欄にも「音符句」とある。
        for key in ("軥", "U+8EE5", "MJ025574"):
            self.assertEqual(
                [(r.number, r.mj, r.ucs, r.glyph) for r in sj.find(self.rows, key)],
                [("8125", "MJ025574", "U+8EE5", "軥")],
                key,
            )

    def test_hei_glyph(self):
        # 1,018ページ。「邴」の見出しでは「丙」の中央の画が上で細い。
        for key in ("邴", "U+90B4", "MJ026269"):
            self.assertEqual(
                [(r.number, r.mj) for r in sj.find(self.rows, key)],
                [("8427", "MJ026269")],
                key,
            )

    def test_so_glyph(self):
        # 1,124ページ。「馺」の見出しでは「及」の上の横画が左に突き出ない。
        for key in ("馺", "U+99BA", "MJ028636"):
            self.assertEqual(
                [(r.number, r.mj) for r in sj.find(self.rows, key)],
                [("9340", "MJ028636")],
                key,
            )

    def test_find(self):
        for key in ("憧", "2692'", "mj011936", "U+61A7"):
            self.assertEqual([r.number for r in sj.find(self.rows, key)], ["2692", "2692'"])
        self.assertEqual([r.kind for r in sj.find(self.rows, "瓣")],
                         ["新字", "旧字", "旧字", "旧字", "本字"])
        self.assertEqual(sj.find(self.rows, "藳")[-1].glyph, "藳\U000E0102")
        self.assertEqual(sj.find(self.rows, "說\U000E0102")[-1].number, "7646")
        self.assertEqual(sj.find(self.rows, "豨の別体字", note=True)[0].number, "4783")
        self.assertEqual(sj.find(self.rows, "99999"), [])

    def test_note_scopes(self):
        for mode, count in [("source", 2234), ("comment", 426), ("related", 2)]:
            self.assertEqual(len(sj.find(self.rows, "", mode=mode)), count)
        for r in self.rows:
            source, comment = sj.split_note(r.note)
            self.assertNotIn("入力者註：", source)
            self.assertFalse(source.endswith(";"))
            parts = [source, "入力者註：" + comment if comment else ""]
            self.assertEqual(";".join(filter(None, parts)), r.note, r.number)

        for mode, key, expected in [
            ("note", "兔", ["468", "8300"]), ("source", "兔", ["8300"]),
            ("comment", "兔", ["468"]), ("related", "兔", ["468"]),
            ("related", "叱", ["947"]), ("related", "逸", []),
            ("source", "陜 別字", ["8882"]),
            ("comment", "中の横画だけ　「凡」", ["1753", "7261", "7936"]),
            ("comment", "趙 中の横画だけ", []), ("source", "趙 中の横画だけ", []),
        ]:
            self.assertEqual([r.number for r in sj.find(self.rows, key, mode=mode)],
                             expected, (mode, key))

    def test_search_filters(self):
        hits = sj.find(self.rows, "酉 はね", mode="comment")
        self.assertEqual([r.number for r in hits], ["8489", "8503", "8508", "8540", "8543", "9522"])
        self.assertEqual(sj.find(self.rows, "瓣", kind="親字"), [])
        self.assertEqual(sj.find(self.rows, "瓣", kind="旧字"), sj.find(self.rows, "弁"))
        self.assertEqual(sj.find(self.rows, "643", mode="page"),
                         [r for r in self.rows if r.page == 643])
        rows = sj.find(self.rows, "「月」 二本とも 離れている", mode="comment", kind="俗字")
        self.assertEqual([r.number for r in rows], ["4385"])
        self.assertEqual(sj.find(self.rows, "「月」 二本とも 離れている",
                                 mode="comment", kind="俗字", group=True),
                         sj.find(self.rows, "4385"))

    def test_relations(self):
        records = sj.read_relations(self.rows)
        self.assertEqual(len(records), len(set(records)))
        self.assertEqual(len(records), 1668)
        self.assertEqual(len({r[:6] for r in records}), 1563)
        self.assertEqual({r.relation for r in records}, sj.RELATIONS)
        for r in records:
            self.assertIn(r.evidence, sj.split_note(self.index[r.source_number].note)[0])
        # 「僊」の旧註の解釈を逆向きの本字関係として数えない。
        self.assertEqual([(r.subject, r.relation, r.object, r.qualifier) for r in records
                          if "380" in (r.subject, r.object)],
                         [("137", "俗字", "380", "もと"), ("380", "加える", "-", "さらに、人")])
        # 「辧」の親字は「弁」だが、「辨」の本字。
        self.assertEqual(self.index["2248"].parent, "2244")
        self.assertEqual([(r.object, r.source_number, r.page) for r in records
                          if r.subject == "2248"], [("2245", "2245", 335)])
        self.assertEqual({(r.relation, r.qualifier, r.page) for r in records
                          if r.subject == "4072"},
                         {(kind, q, p) for kind, q in [("別字", "もと"), ("混用", "-")]
                          for p in [559, 563]})

    def test_relation_search(self):
        records = sj.read_relations(self.rows)

        def search(key, relation=None):
            return sj.find_relations(self.rows, records, key, relation)

        self.assertEqual(search("仙"), search("僊", "俗字"))
        for kind in ("別字", "混用"):
            self.assertEqual(search("汩", kind), search("汨", kind))
        self.assertEqual(search("汨", "異体"), search("MJ002161"))
        self.assertEqual(len(search("汨", "混用")), 2)
        self.assertEqual(search("仙", "本字"), [])
        self.assertEqual(search("弁", "本字"), [])
        self.assertEqual(search("弁", "別体"), search("MJ034205"))
        self.assertEqual(search("辨"), search("辧"))
        self.assertEqual(search("MJ025738"), search("2245"))
        self.assertEqual(search("芸"), search("u+82b8"))
        self.assertEqual([r.source_number for r in search("芸")], ["1412", "6697", "6707"])
        self.assertEqual(search("99999"), [])

    def test_distinct_characters(self):
        records = [r for r in sj.read_relations(self.rows) if r.relation == "別字"]
        # 「戉」との比較から、列挙された戊・戍・戌相互の関係を作らない。
        pairs = {(r.subject_glyph, r.object_glyph) for r in records if r.source_number == "2756"}
        self.assertEqual(pairs, {("戉", g) for g in "戊戍戌"})
        for n, page in [("3274", 461), ("3493", 493), ("4875", 655), ("5146", 681)]:
            self.assertEqual([r.page for r in records if r.source_number == n], [page])
            self.assertEqual(self.index[n].page + 1, page)

    def test_distinct_character_coverage(self):
        entries = {r.number for r in self.rows if "別字" in sj.split_note(r.note)[0]}
        records = [r for r in sj.read_relations(self.rows) if r.relation == "別字"]
        # 部品、同形の「欠」、相手字の明記がない例などは校訂記録に残す。
        excluded = {"396", "556", "1016", "3236", "8201"}
        self.assertEqual(len(entries), 224)
        self.assertEqual({r.source_number for r in records}, entries - excluded)
        self.assertEqual(len(records), 245)
        self.assertEqual(len({r[:6] for r in records}), 181)
        for source, number in [("3386", "5359'"), ("6078", "6100"), ("7034", "5881")]:
            matches = [r for r in records if r.source_number == source]
            self.assertEqual(len(matches), 1)
            self.assertIn(number, (matches[0].subject, matches[0].object))

    def test_usage_coverage(self):
        records = sj.read_relations(self.rows)
        for kind, excluded, total, facts in [("通用", "8280", 39, 39), ("混用", "8201", 18, 16)]:
            # 「鼓」の部首解説と参考欄は別々に数える。
            sections = {(r.number, part) for r in self.rows
                        for part in sj.split_note(r.note)[0].split(";")
                        if kind in part or (kind == "通用" and "に通じ用いる" in part)}
            self.assertEqual(len(sections), 29 if kind == "通用" else 19)
            selected = [r for r in records if r.relation == kind]
            self.assertEqual({(r.source_number, sj.SECTIONS[r.section] + r.evidence) for r in selected},
                             {(n, part) for n, part in sections if n != excluded})
            self.assertEqual(len(selected), total)
            self.assertEqual(len({r[:6] for r in selected}), facts)

    def test_usage_pairs(self):
        records = sj.read_relations(self.rows)

        def pairs(key, kind="通用"):
            return [(r.subject, r.object, r.source_number, r.qualifier)
                    for r in sj.find_relations(self.rows, records, key, kind)]

        self.assertEqual(pairs("235"), [])
        self.assertEqual(pairs("倂"), [("236", "2156", "235", "-")])
        self.assertEqual(pairs("外", "混用"), [])
        self.assertEqual(pairs("夕", "混用"), [("1544", "3423", "836", "「外」の音符")])
        self.assertEqual(pairs("九"), [("4878", "57", "4878", "「玖」の語義②")])
        self.assertEqual(pairs("九"), pairs("玖"))
        self.assertEqual(pairs("否"), [("18", "1004", "1004", "熟語「否徳」")])
        self.assertEqual({r[1] for r in pairs("款")}, {"2628", "3938", "1854"})
        for source, n in [("638", "626"), ("3182", "2562"), ("6779", "4332")]:
            self.assertIn((n, source, source, "-"), pairs(source))
        self.assertEqual(Counter(r[3] for r in pairs("鼓", "混用")), {"六朝ごろ以後": 1, "現在": 2})

    def test_listed_variant_in_evidence(self):
        records = sj.read_relations(self.rows)
        for key in ("922", "叜", "MJ008013", "叜󠄀"):
            hits = sj.find_relations(self.rows, records, key, "加える")
            self.assertEqual([(r.subject, r.object) for r in hits], [("2938", "922")])
        self.assertEqual(sj.find_relations(self.rows, records, "叜󠄁"), [])

    def test_mj_in_multiple_sources(self):
        records = sj.read_relations(self.rows)
        for glyph, mj in [("儿", "MJ007206"), ("垔", "MJ009009"), ("臤", "MJ021288"),
                          ("辵", "MJ025752"), ("𠂇", "MJ030373"), ("𣎳", "MJ037919"),
                          ("穌", "MJ019155"), ("廴", "MJ011098")]:
            hits = sj.find_relations(self.rows, records, glyph)
            self.assertGreater(len(hits), 1)
            self.assertEqual(sj.find_relations(self.rows, records, mj), hits)
        # 「潮」のなりたちに出る二つの「朝」。
        self.assertEqual([(r.relation, r.subject, r.object) for r in records if r.source_number == "4477"],
                         [("原字", "-", "3450"), ("改める", "3449", "-")])

    def test_unlisted_variant_of_cheng(self):
        records = sj.read_relations(self.rows)
        for key in ("牚", "牚󠄁", "MJ016805", "U+725A"):
            hits = sj.find_relations(self.rows, records, key, "加える")
            self.assertEqual([(r.subject, r.object, r.object_glyph) for r in hits],
                             [("3084", "-", "牚󠄁")])
        for key in ("4731", "MJ016804"):
            self.assertEqual(sj.find_relations(self.rows, records, key, "加える"), [])

    def test_structure_search(self):
        records = sj.read_relations(self.rows)
        for glyph, old in [
            ("𠬶", "［侵のつくり］"), ("𰀁", "［半の下部の形］"), ("𠂋", "［后の口を除いた部分］"),
            ("𱔞", "［囊の下部］"), ("𪟊", "［寡から宀を除いた形］"), ("𢆉", "［幸から土を除いた形］"),
            ("𰧭", "［款から欠を除いた形］"), ("𭴘", "［盡の皿を除いた形］"), ("𱰭", "［葘の下部］"),
            ("𰀂", "［虐の旧字の下部の形］"), ("𱼭", "［隉の右側］"),
            ("𬀷", "※(⿱𠂉昜)"), ("𭈎", "※(口＋芺)"), ("𫠥", "※(⿺𠃊丙)"), ("𭔰", "※(⿰豆寸)"),
            ("𰀒", "［丙を上下に二つ重ねた形］"), ("𨠅", "［酉と欠を左右に並べた形］"),
            ("𭩢", "［巨の下に木を置いた形］"), ("𥦓", "［穴の下に釆を置いた形］"),
            ("𦬇", "［艹の下に廾を置いた形］"), ("𦉶", "［罒の下に勹を置いた形］"),
        ]:
            hits = sj.find_relations(self.rows, records, glyph)
            self.assertTrue(hits, glyph)
            for key in (old, old.strip("※()［］"), f"U+{ord(glyph):04X}"):
                self.assertEqual(sj.find_relations(self.rows, records, key), hits, key)
        self.assertEqual([r.source_number for r in sj.find_relations(self.rows, records, "MJ056870")],
                         ["8871"])

    def test_different_forms_of_suan(self):
        records = sj.read_relations(self.rows)
        hits = sj.find_relations(self.rows, records, "𮅕")
        self.assertEqual(hits, sj.find_relations(self.rows, records, "U+2E155"))
        self.assertEqual([r.source_number for r in hits], ["895", "6205"])
        self.assertEqual(len({r[:6] for r in hits}), 2)
        for hit, description in zip(hits, ("［篡から厶を除いた形］", "［算の下の廾を大に替えた形］")):
            self.assertEqual(sj.find_relations(self.rows, records, description), [hit])
        self.assertEqual(sj.find_relations(self.rows, records, "MJ058270"), [])
        self.assertEqual(sj.find_relations(self.rows, records, "𠦂"),
                         sj.find_relations(self.rows, records, "［皐の白を除いた形］"))
        self.assertEqual(sj.find_relations(self.rows, records, "MJ031726"), [])

    def test_wang_forms(self):
        records = sj.read_relations(self.rows)
        def sources(key):
            return [r.source_number for r in sj.find_relations(self.rows, records, key)]

        self.assertEqual(sources("㞷"), ["788", "2331", "8221"])
        self.assertEqual(sources("U+37B7"), sources("㞷"))
        self.assertEqual(sources("㞷［中央の縦画は上下に続く］"), ["788"])
        self.assertEqual(sources("㞷［上部は止の形］"), ["2331"])
        self.assertEqual(sources("MJ000836"), ["8221"])

    def test_unlisted_variant(self):
        records = sj.read_relations(self.rows)
        for key in ("止󠄂", "MJ014824", "mj014823", "U+6B62", "止"):
            found = sj.find_relations(self.rows, records, key, "混用")
            self.assertEqual([r[:5] for r in found], [("3947", "止", "混用", "-", "止󠄂")])
        self.assertEqual(sj.find_relations(self.rows, records, "止\U000E0101", "混用"), [])

    def test_unlisted_characters(self):
        records = sj.read_relations(self.rows)
        unlisted = [r for r in records if r.object == "-"]
        self.assertEqual(Counter(r.relation for r in unlisted),
                         {"くずれ": 1, "代用": 4, "俗字": 10, "別体": 3, "別字": 25, "加える": 53, "原字": 27, "原形": 1,
                          "取り替える": 2, "変わった形": 124, "変わる": 17, "変形": 5, "改める": 4, "混用": 4, "異体": 2,
                          "異形": 1, "省略": 6, "省略形": 61, "誤字": 3, "通用": 3})
        for r in unlisted:
            self.assertIn(r, sj.find_relations(self.rows, records, r.object_glyph))
        for key in ("陜", "u+965c", "MJ027593"):
            self.assertEqual([r.subject for r in sj.find_relations(self.rows, records, key)],
                             ["4778", "8882"])
        self.assertEqual(sj.find(self.rows, "陜"), [])
        self.assertEqual([r.object_glyph for r in sj.find_relations(self.rows, records, "柿")], ["杮"])
        self.assertEqual([r.page for r in unlisted if r.object_glyph == "𣎳"], [486, 1162])

    def test_honji_coverage(self):
        entries = {r.number for r in self.rows if "本字" in sj.split_note(r.note)[0]}
        records = [r for r in sj.read_relations(self.rows) if r.relation == "本字"]
        self.assertEqual(len(entries), 51)
        self.assertEqual({r.source_number for r in records}, entries - {"2937", "3230", "3443", "4278"})
        self.assertEqual(len(records), 49)
        self.assertEqual(len({r[:6] for r in records}), 49)
        for r in records:
            self.assertIn("本字", re.sub(r"［[^］]*］", "", r.evidence))
        for source, target in [("27", "2797"), ("170", "6804"), ("1765", "2739"),
                               ("3295", "6304"), ("4688'", "6338"), ("4279", "4278"),
                               ("1436", "1437"), ("6679", "6680"), ("9497", "9498")]:
            self.assertEqual([r.object for r in records if r.source_number == source], [target])

    def test_honji_qualifiers(self):
        records = sj.read_relations(self.rows)

        def claims(key):
            return {(r.subject_glyph, r.object_glyph, r.qualifier, r.source_number)
                    for r in sj.find_relations(self.rows, records, key, "本字")}

        self.assertEqual(claims("羴"), {("羴", "羶", "とされている", "6290"),
                                        ("羴", "羼", "とすべきもの", "6290")})
        self.assertEqual(self.index["6291"].parent, "6290")
        self.assertEqual(claims("孌"), {("孌", g, "一説に、「もつれる」の意", "1770") for g in "恋戀"})
        self.assertEqual(claims("諡"), {("諡", "謚", "一説に", "7726")})
        self.assertEqual(self.index["7727"].kind, "別体")
        self.assertEqual(claims("吅"), {("吅", "嚴", "一説に", "1285")})
        self.assertEqual(claims("嚴"), claims("吅"))
        self.assertEqual(claims("厳"), set())

    def test_zokuji_coverage(self):
        notes = {r.number: sj.split_note(r.note)[0] for r in self.rows if "俗字" in sj.split_note(r.note)[0]}
        self.assertEqual(len(notes), 212)
        # 「窓」の同じ一文は5697だけを出典にする。
        adoption = {n for n, text in notes.items() if "俗字による" in text} - {"5697", "5701"}
        self.assertEqual(len(adoption), 136)
        excluded = adoption | {"615", "1318", "1871", "2939", "3948", "4000", "5421", "5701", "6171", "8121"}
        records = [r for r in sj.read_relations(self.rows) if r.relation == "俗字"]
        self.assertEqual({r.source_number for r in records}, set(notes) - excluded)
        self.assertEqual(len(records), 69)
        self.assertEqual(len({r[:6] for r in records}), 67)

    def test_zokuji_pairs(self):
        records = sj.read_relations(self.rows)

        def pairs(key):
            return {(r.subject, r.object, r.qualifier) for r in
                    sj.find_relations(self.rows, records, key, "俗字")}

        self.assertEqual(pairs("乗"), set())
        self.assertEqual(pairs("狭"), set())
        self.assertEqual(pairs("狹"), {("4778", "-", "-")})
        self.assertEqual(pairs("廻"), pairs("MJ060224"))
        self.assertEqual(pairs("舌"), {("6628", "6629", "楷書では")})
        self.assertEqual(pairs("胆"), {("6461", "6573", "一説に"), ("6461", "6462", "古くから")})
        self.assertEqual(pairs("秤"), {("5612", "5610", "もと"), ("5612", "5609", "もと")})
        self.assertEqual({(r.subject, r.object) for r in records if r.source_number == "266"},
                         {("4051", "4052"), ("2427", "2426"), ("8932", "8934")})
        self.assertEqual(pairs("屏"), {("1939", "1938", "-")})
        self.assertEqual(pairs("碍"), {("5443", "5444", "-")})
        self.assertEqual(pairs("舡"), {("6643", "6651", "俗字として用いられたことがある")})

    def test_unlisted_subject(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "relations.tsv"
            path.write_text("\t".join(sj.Relation._fields[:-1]) + "\n" +
                            "-\t𢑷\t本字\t2305\t彙\t-\t2305\tなりたち\t343\n", encoding="utf-8")
            records = sj.read_relations(self.rows, path)
            for key in ("彙", "𢑷", "mj035744", "U+22477"):
                self.assertEqual(sj.find_relations(self.rows, records, key), records)

    def test_genji_coverage(self):
        notes = {r.number: sj.split_note(r.note)[0] for r in self.rows if "原字" in sj.split_note(r.note)[0]}
        self.assertEqual((len(notes), sum(v.count("原字") for v in notes.values())), (263, 273))
        records = sj.find_relations(self.rows, sj.read_relations(self.rows), relation="原字")
        # 相手を特定できない3行と、同じ説明を別の行から採った2行。
        self.assertEqual(set(notes) - {r.source_number for r in records},
                         {"1326", "1327", "3170", "1883", "4335"})
        self.assertEqual((len(records), len({r[:6] for r in records})), (311, 308))
        self.assertEqual(Counter(r.section for r in records), {"なりたち": 278, "部首解説": 32, "参考": 1})
        self.assertEqual({(r.source_number, r.page) for r in records
                          if r.page != self.index[r.source_number].page},
                         {("4717", 632), ("5196", 684), ("6405", 813)})
        self.assertEqual({(r.source_number, r.object) for r in records
                          if r.object_glyph in "有技機暮"},
                         {("897", "3425"), ("3152", "2826"), ("2163", "3807"), ("6823", "3371")})

    def test_genji_search(self):
        records = sj.read_relations(self.rows)

        def search(key):
            return sj.find_relations(self.rows, records, key, "原字")

        for key in ("桼", "MJ013949", "U+687C", "漆", "4426"):
            self.assertEqual([(r.subject_glyph, r.object_glyph, r.qualifier) for r in search(key)],
                             [("桼", "漆", "「うるし」の意")])
        self.assertEqual([(r.object_glyph, r.qualifier) for r in search("臤")],
                         [("堅", "-"), ("賢", "一説に")])
        self.assertEqual([r.object_glyph for r in search("甹")], ["娉", "聘"])
        self.assertEqual([r.subject for r in search("劃")], ["5024"])
        self.assertEqual({r.source_number for r in search("戠")}, {"3820"})
        self.assertEqual(search("戠"), search("膱"))
        self.assertEqual(search("稠")[0].subject_glyph, "［田の四つの区画に草の芽のような線を描いた形］")
        self.assertEqual(search("麠"), search("［慶から心を除いた形］"))
        self.assertEqual([r.object_glyph for r in search("MJ047381")], ["盧", "籚"])
        self.assertEqual({r.source_number for r in records if r.subject == r.object == "-"},
                         {"61", "263", "631", "644", "928", "1031", "1460", "1937", "2163", "2235",
                          "2237", "2363", "2373", "2645", "2773", "2983", "3193", "3233", "3324",
                          "3412", "3439", "3643", "3708", "3820", "3902", "4004", "4057", "4106",
                          "4248", "4278", "4288", "4461", "4582", "4621", "4675", "5009", "5083",
                          "5204", "5257", "5263", "5264", "5551", "5688", "5727", "5913", "5986",
                          "6009", "6239", "6240", "6297", "6391", "6434", "6514", "6637", "6779",
                          "6806", "6875", "6899", "6916", "7094", "7316", "7429", "7441", "7534",
                          "7802", "7871", "7881", "7885", "7945", "7954", "7971", "8113", "8182",
                          "8207", "8255", "8296", "8801", "8871", "8984", "9814", "9912"})

    def test_ryakuji_coverage(self):
        sections = {(r.number, part) for r in self.rows
                    for part in sj.split_note(r.note)[0].split(";") if "略字" in part}
        self.assertEqual(len({n for n, _ in sections}), 36)
        self.assertEqual((len(sections), sum(part.count("略字") for _, part in sections)), (37, 38))
        excluded = {"266", "1016", "1922", "3948", "6142"}
        records = sj.find_relations(self.rows, sj.read_relations(self.rows), relation="略字")
        self.assertEqual({(r.source_number, sj.SECTIONS[r.section] + r.evidence) for r in records},
                         {(n, part) for n, part in sections if n not in excluded})
        self.assertEqual((len(records), len({r[:5] for r in records})), (35, 33))
        self.assertEqual(Counter(r.section for r in records),
                         {"なりたち": 18, "参考": 7, "国": 7, "部首解説": 2, "熟語": 1})
        self.assertEqual([(r.source_number, r.page) for r in records
                          if r.page != self.index[r.source_number].page], [("188", 55)])
        self.assertEqual({r.source_number for r in records if "誤" in r.qualifier},
                         {"127", "188", "387", "5084"})

    def test_ryakuji_search(self):
        records = sj.read_relations(self.rows)

        def search(key):
            return sj.find_relations(self.rows, records, key, "略字")

        self.assertEqual([r.object_glyph for r in search("厂")], list("雁鴈歴暦"))
        self.assertEqual([r.section for r in search("蟲")], ["部首解説", "なりたち"])
        self.assertEqual([r.source_number for r in search("働")], ["127", "387"])
        self.assertEqual(search("仂"), search("働"))
        self.assertEqual([r.source_number for r in search("欠")], ["183"])
        self.assertEqual(search("県"), [])
        self.assertEqual(search("7029"), [])
        self.assertEqual([r[:5] for r in search("薬")], [("6909", "葯", "略字", "7028", "薬")])
        self.assertEqual([r.object for r in search("淨")], ["4185"])
        self.assertEqual([r.object for r in search("疋")], ["8951"])
        self.assertEqual(search("6625"), [])
        self.assertEqual(search("MJ006310"), [])
        form = "与［下の横画が右の縦画を突き抜けない形］"
        for key in (form, "与", "U+4E0E", "與", "6626"):
            self.assertEqual([r[:5] for r in search(key)], [("-", form, "略字", "6626", "與")])

    def test_variant_terms_coverage(self):
        notes = {r.number: sj.split_note(r.note)[0] for r in self.rows}
        self.assertIn("［同］異体。", notes["615"])
        self.assertIn("［同］別体字。", notes["5054"])
        self.assertEqual(sum(r.kind == "別体" for r in self.rows), 682)
        records = sj.read_relations(self.rows)
        for term, count, excluded in [
            ("別体", 23, {"615", "5054", "1703", "3483"}),
            ("異体", 18, {"615", "5054", "3764"}),
        ]:
            sources = {n for n, note in notes.items() if term in note}
            hits = sj.find_relations(self.rows, records, relation=term)
            self.assertEqual({r.source_number for r in hits}, sources - excluded)
            self.assertEqual(len(hits), count)
            self.assertTrue(all(term in r.evidence for r in hits))

    def test_variant_terms_search(self):
        records = sj.read_relations(self.rows)

        def pairs(key, term="別体"):
            return [(r.subject_glyph, r.object_glyph, r.qualifier, r.source_number)
                    for r in sj.find_relations(self.rows, records, key, term)]

        self.assertEqual(pairs("窗"), [("牕", "窗", "-", "5699"), ("窻", "窗", "-", "5701")])
        self.assertEqual(pairs("羈"), [("羇", "羈", "-", "6264")])
        self.assertEqual(pairs("弁"), [("弁", "㝸", "「かんむり」の意", "2244")])
        self.assertEqual(pairs("婿"), [])
        self.assertEqual(pairs("3446"), [("朞", "期", "もと", "3448")])
        self.assertEqual(pairs("3447"), [])
        self.assertEqual(pairs("MJ005976") + pairs("MJ029226"), pairs("鰶"))
        self.assertEqual([p[0] for p in pairs("鰶")], ["䱥", "鯯"])
        self.assertEqual(pairs("屋", "異体"), [])
        self.assertEqual(pairs("MJ007930", "異体"), [("厔", "室", "-", "1931")])
        self.assertEqual(pairs("吅", "異体"), [("嚴", "吅", "一説に", "1285")])
        self.assertEqual(pairs("厳", "異体"), [])
        self.assertEqual(pairs("最", "異体"), [("最", "冣", "一説に、同じ字の異体", "925")])
        self.assertEqual(pairs("鴈", "異体"), [("雁", "鴈", "もと同義の異体字", "8944")])
        self.assertEqual(pairs("戸", "異体"), [("𠂋", "戸", "-", "969")])

    def test_koji_coverage(self):
        notes = {r.number: sj.split_note(r.note)[0] for r in self.rows}
        sources = {n for n, note in notes.items() if "古字" in note}
        self.assertEqual((len(sources), sum(v.count("古字") for v in notes.values())), (16, 17))
        hits = sj.find_relations(self.rows, sj.read_relations(self.rows), relation="古字")
        self.assertEqual(len(hits), 12)
        self.assertEqual({r.source_number for r in hits}, sources - {"400", "615", "5505", "7879"})
        headings = {(r.number, r.parent) for r in self.rows if r.kind == "古字"}
        self.assertEqual(len(headings), 95)
        self.assertEqual(headings & {(r.subject, r.object) for r in hits}, {("2223", "2222")})

    def test_koji_search(self):
        records = sj.read_relations(self.rows)

        def search(key):
            return sj.find_relations(self.rows, records, key, "古字")

        self.assertEqual(search("MJ031644"), search("115"))
        self.assertEqual(search("114"), [])
        self.assertEqual(search("MJ035254"), search("絶"))
        self.assertEqual(search("巫")[0].subject_glyph, "［左右に向かい合う二つの形の下に廾を置いた字］")
        self.assertEqual(search("筮"), [])
        self.assertEqual([(r.subject, r.object, r.qualifier) for r in search("婦")],
                         [("7857", "1694", "熟語「刀自」")])
        self.assertEqual({(r.subject_glyph, r.relation, r.qualifier) for r in
                          sj.find_relations(self.rows, records, "賢")},
                         {("臤", "原字", "一説に"), ("臤", "古字", "一説に")})

    def test_ikei_seiji_goji_coverage(self):
        notes = {r.number: sj.split_note(r.note)[0] for r in self.rows}
        self.assertIn("形声。音符牙。もと、冱の誤字", notes["544"])
        self.assertIn("もと、𪓑(MJ056391)を正字形とした", notes["9841"])
        records = sj.read_relations(self.rows)
        for kind, count, excluded in [
            ("異形", 3, set()),
            ("正字", 3, {"615", "3948", "4581"}),
            ("誤字", 6, {"7909", "9461", "9497"}),
        ]:
            sources = {n for n, note in notes.items() if kind in note}
            hits = sj.find_relations(self.rows, records, relation=kind)
            self.assertEqual(len(sources), count + len(excluded))
            self.assertEqual(len(hits), count)
            self.assertEqual({r.source_number for r in hits}, sources - excluded)
        self.assertEqual(sum(r.kind == "誤字" for r in self.rows), 34)

    def test_ikei_seiji_goji_search(self):
        records = sj.read_relations(self.rows)

        def search(key, kind):
            return [(r.subject, r.object, r.qualifier) for r in sj.find_relations(self.rows, records, key, kind)]

        self.assertEqual(search("皃", "異形"), [("6755", "7846", "-")])
        self.assertEqual(search("明", "異形"), [("3293", "3291", "-")])
        self.assertEqual(search("MJ031651", "異形"), [("5390", "-", "一説に")])
        self.assertEqual(search("疑", "異形"), [])
        self.assertEqual(search("7958", "正字"), search("7959", "正字"))
        self.assertEqual(search("起", "正字"), [("7959", "7958", "一説に、音符を巳とする形が正字")])
        self.assertEqual(search("MJ056391", "正字"), [("-", "9841", "もと、正字形とした")])
        self.assertIn("むしろ𠕁・冊・册と書くべきもの", search("冊", "正字")[0][2])
        self.assertEqual(search("MJ008211", "誤字"), [("-", "1073", "-")])
        self.assertEqual(search("邪", "誤字"), [("8436", "8428", "-")])
        self.assertEqual(search("冱", "誤字"), [("544", "542", "もと")])
        self.assertEqual(search("MJ029382", "誤字"), [("9618", "-", "もと")])

    def test_genkei_coverage(self):
        notes = {r.number: sj.split_note(r.note)[0] for r in self.rows}
        self.assertIn("音符早", notes["6789"])
        self.assertIn("皁（どんぐり）の原形", notes["6789"])
        self.assertIn("二つ目の「翌」は旧字6305に近い", notes["3295"])
        records = sj.read_relations(self.rows)
        for kind, total, count, excluded in [
            ("原形", 12, 11, {"5918", "6789"}),
            ("古い字形", 10, 3, {"1834", "1893", "2079", "2081", "2161", "2376", "6610"}),
        ]:
            sources = {n for n, note in notes.items() if kind in note}
            hits = sj.find_relations(self.rows, records, relation=kind)
            self.assertEqual(len(sources), total)
            self.assertEqual(len(hits), count)
            self.assertEqual({r.source_number for r in hits}, sources - excluded)

    def test_genkei_search(self):
        records = sj.read_relations(self.rows)

        def search(key, kind="原形"):
            return sj.find_relations(self.rows, records, key, kind)

        self.assertEqual(search("匕")[0].subject_glyph, "［人を反対向きにした形］")
        self.assertEqual(search("人"), [])
        self.assertEqual(search("矜")[0].qualifier, "一説に")
        self.assertEqual(search("MJ035807"), search("MJ001056"))
        self.assertEqual(search("㢟")[0][:5], ("-", "𢓊", "原形", "-", "㢟"))
        self.assertEqual(search("延"), [])
        self.assertEqual(search("流"), [])
        self.assertEqual(search("育")[0].object, "6431")
        self.assertEqual(search("㐬"), search("MJ057397"))
        self.assertEqual(search("㐬󠄂"), search("MJ057397"))
        self.assertEqual(search("㐬󠄁"), [])
        self.assertEqual(search("MJ000025"), [])
        self.assertEqual([(r.relation, r.subject_glyph) for r in search("磬", None)],
                         [("原字", "殸"), ("加える", "磬"), ("原形", "声")])
        self.assertEqual([(r.relation, r.object) for r in search("翌", None)],
                         [("本字", "6304"), ("原形", "6305")])
        self.assertEqual([r.object for r in search("［立の右に羽根を添えた形］")], ["6306", "6305"])
        self.assertEqual(search("御", "古い字形")[0].object, "2366")
        self.assertEqual(search("弁", "古い字形")[0].subject, "-")
        self.assertEqual(search("卞", "古い字形"), [])
        self.assertEqual(search("草", "古い字形")[0].qualifier, "もと、古い字形と同じだった")

    def test_change_coverage(self):
        notes = {r.number: sj.split_note(r.note)[0] for r in self.rows}
        records = sj.read_relations(self.rows)
        sources = set()
        for kind, total, count, excluded in [
            ("変形", 10, 13, set()),
            ("もとの字", 3, 2, {"5264"}),
            ("くずれ", 10, 2, {"1356", "1437", "1502", "3182", "8502", "8874", "8908", "9171"}),
        ]:
            found = {n for n, note in notes.items() if kind in note}
            sources.update(found)
            hits = sj.find_relations(self.rows, records, relation=kind)
            self.assertEqual(len(found), total)
            self.assertEqual(len(hits), count)
            self.assertEqual({r.source_number for r in hits}, found - excluded)
        old = {n for n, note in notes.items() if "古い形" in note}
        self.assertEqual(len(old), 7)
        self.assertEqual(old & sources, {"112"})
        self.assertEqual(len(old | sources), 29)

    def test_change_search(self):
        records = sj.read_relations(self.rows)

        def search(key, kind="変形"):
            return sj.find_relations(self.rows, records, key, kind)

        self.assertEqual([(r.object_glyph, r.page, r.qualifier) for r in search("乚")],
                         [("司", 27, "一説に"), ("䇂", 28, "一説に")])
        self.assertEqual(search("MJ003241"), search("U+41C2"))
        self.assertEqual(search("䇂")[0].source_number, "61")
        self.assertEqual(search("亂"), [])
        self.assertEqual(search("也")[0].object_glyph, "它")
        self.assertEqual(search("父")[0].subject_glyph, "寸")
        self.assertEqual(search("巨")[0].subject_glyph, "匚")
        self.assertEqual(search("肉")[0].qualifier, "にくづき")
        self.assertEqual(search("3424"), [])
        self.assertEqual(search("舟")[0].subject_glyph, "［月の内側を二点にした形］")
        self.assertEqual([(r.subject_glyph, r.qualifier) for r in search("［鳥のすをかたどった形］")],
                         [("甾", "巢の上部"), ("畄", "巣の上部")])
        self.assertEqual(search("礼")[0].object, "5507")
        intermediate = "与［下の横画が右の縦画を突き抜けない形］"
        self.assertEqual(search("6625")[0].object_glyph, intermediate)
        self.assertEqual(search(intermediate, "略字")[0].object, "6626")
        self.assertEqual(search("亹", "くずれ")[0].qualifier, "古い形の誤写")
        self.assertEqual(search("卞", "くずれ")[0].object_glyph,
                         search("弁", "古い字形")[0].subject_glyph)
        self.assertEqual(search("塵", "もとの字")[0].subject_glyph, "𪋻")
        self.assertEqual(search("鄰", "もとの字")[0].object, "8932")

    def test_kawari_all_sources(self):
        notes = {r.number: sj.split_note(r.note)[0] for r in self.rows}
        counts = Counter({n: text.count("変わった形") for n, text in notes.items() if "変わった形" in text})
        hits = sj.find_relations(self.rows, sj.read_relations(self.rows), relation="変わった形")
        self.assertEqual((len(counts), sum(counts.values())), (231, 252))
        self.assertEqual((len(hits), len({r[:6] for r in hits})), (261, 252))
        actual = Counter(r.source_number for r in hits)
        self.assertEqual(set(counts) - set(actual), {"5203", "5351", "6487", "6823"})
        self.assertEqual(counts - actual, Counter(("5203", "5259", "5273", "5351", "5740",
                                                   "6487", "6627", "6669", "6823", "7954")))
        self.assertEqual({r.source_number for r in hits if r.qualifier == "誤り"},
                         {n for n, text in notes.items() if "誤り変わった形" in text})
        self.assertEqual({r.source_number for r in hits if r.qualifier == "一説に"},
                         {"477", "6213", "7094", "8206", "8801"})

    def test_kawari_coverage(self):
        notes = {r.number: sj.split_note(r.note)[0] for r in self.rows
                 if int(r.number.rstrip("'")) <= 2000}
        occurrences = Counter({n: text.count("変わった形") for n, text in notes.items()
                               if "変わった形" in text})
        hits = sj.find_relations(self.rows, sj.read_relations(self.rows), relation="変わった形")
        hits = [r for r in hits if r.source_number in notes]
        self.assertEqual((len(occurrences), len(hits), len({r[:6] for r in hits})), (41, 43, 41))
        self.assertEqual(Counter(r.source_number for r in hits), occurrences)
        self.assertEqual({r.source_number for r in hits if r.qualifier == "誤り"},
                         {"645", "842", "1031", "1079", "1819", "1839", "1947"})

    def test_kawari_2001_to_4001(self):
        notes = {r.number: sj.split_note(r.note)[0] for r in self.rows
                 if 2001 <= int(r.number.rstrip("'")) <= 4001}
        occurrences = Counter({n: text.count("変わった形") for n, text in notes.items()
                               if "変わった形" in text})
        self.assertEqual(len(occurrences), 49)
        self.assertIn("3382「㬥」", notes["3381"])
        # 一つの「変わった形」に対して二通りの組み合わせがある項目。
        occurrences.update(("2308", "2363", "2428", "2759", "3193", "3439", "3922"))
        hits = sj.find_relations(self.rows, sj.read_relations(self.rows), relation="変わった形")
        self.assertEqual(Counter(r.source_number for r in hits if r.source_number in notes), occurrences)
        self.assertEqual({r.source_number for r in hits if r.source_number in notes and r.qualifier == "誤り"},
                         {"2363", "2780", "3382", "3426", "3429", "3799", "3820"})

    def test_kawari_variants(self):
        records = sj.read_relations(self.rows)

        def search(key):
            return sj.find_relations(self.rows, records, key, "変わった形")

        self.assertEqual(search("旉"), search("U+65C9"))
        self.assertEqual(search("旉"), search("尃"))
        self.assertEqual([r.subject_glyph for r in search("旉")], ["旉󠄁", "旉󠄂"])
        for glyph, mj in (("旉󠄁", "MJ013115"), ("旉󠄂", "MJ013116")):
            self.assertEqual(search(mj), search(glyph))
            self.assertEqual([r.subject_glyph for r in search(mj)], [glyph])
        self.assertEqual([r.source_number for r in search("MJ014824")],
                         ["2395", "3951", "3957", "7339", "7954", "7971"])
        self.assertEqual([r.source_number for r in search("MJ000010")], ["3995"])
        self.assertEqual([r.source_number for r in search("冎")], ["615", "2852"])
        self.assertEqual([r.source_number for r in search("𦎧")], ["1793", "3182"])
        self.assertEqual([r.source_number for r in search("▽")], ["3820", "4002"])
        self.assertEqual([r.source_number for r in search("3263")], ["3267", "3354", "9323"])
        self.assertEqual([r.source_number for r in search("3405")], ["3422"])
        self.assertEqual([r.source_number for r in search("851")], ["2848"])
        self.assertEqual([r.source_number for r in search("3423") if r.qualifier == "誤り"],
                         ["1839", "3426", "3429"])
        self.assertEqual([(r.object_glyph, r.qualifier) for r in search("［款から欠を除いた形］")],
                         [("祟", "祟、または奈"), ("奈", "祟、または奈")])

    def test_kawari_3997(self):
        records = sj.read_relations(self.rows)
        diagram = "［乂の下に枝を重ねた木のような形］"
        for key in ("2300", "㣇", "MJ001092", diagram):
            hits = sj.find_relations(self.rows, records, key, "変わった形")
            self.assertEqual([(r.subject_glyph, r.object) for r in hits if r.source_number == "3997"],
                             [(diagram, "2300")])

    def test_kawari_4002_to_6000(self):
        notes = {r.number: sj.split_note(r.note)[0] for r in self.rows
                 if 4002 <= int(r.number.rstrip("'")) <= 6000}
        occurrences = Counter({n: text.count("変わった形") for n, text in notes.items()
                               if "変わった形" in text})
        self.assertEqual(len(occurrences), 52)
        # 変化後の形が二つ、または元の形に二つの候補がある。
        occurrences.update(("4014", "5041", "5244", "5393", "5918"))
        # 火光・水のはいったたらい・直線・瞢の音符の由来・いれずみの針は備考で引く。
        occurrences.subtract(("5203", "5259", "5273", "5351", "5740"))
        hits = sj.find_relations(self.rows, sj.read_relations(self.rows), relation="変わった形")
        hits = [r for r in hits if r.source_number in notes]
        self.assertEqual(Counter(r.source_number for r in hits), +occurrences)
        self.assertEqual({r.source_number for r in hits if r.qualifier == "誤り"},
                         {"4002", "4582", "5280", "5551", "5587"})
        self.assertEqual([(r.object_glyph, r.qualifier) for r in hits if "または" in r.qualifier],
                         [("幺", "幺、または𢆶"), ("𢆶", "幺、または𢆶"),
                          ("大", "大または夫"), ("夫", "大または夫")])

    def test_kawari_6001_to_8001(self):
        notes = {r.number: sj.split_note(r.note)[0] for r in self.rows
                 if 6001 <= int(r.number.rstrip("'")) <= 8001}
        occurrences = Counter({n: text.count("変わった形") for n, text in notes.items()
                               if "変わった形" in text})
        self.assertEqual(len(occurrences), 55)
        # 「衆」は「罒・血」と「眾の下部・乑」の二組。
        occurrences.update(("6416", "6434", "7316", "7316", "7429", "7857"))
        # 元の字形を特定できない例と「月と口が合わさって」の説明は備考に残す。
        occurrences.subtract(("6487", "6627", "6669", "6823", "7954"))
        hits = sj.find_relations(self.rows, sj.read_relations(self.rows), relation="変わった形")
        hits = [r for r in hits if r.source_number in notes]
        self.assertEqual(Counter(r.source_number for r in hits), +occurrences)
        self.assertEqual({r.source_number for r in hits if r.qualifier == "誤り"},
                         {"6004", "6227", "6239", "6415", "6416", "6483", "7316", "7525", "7904", "7905"})
        self.assertEqual([r.source_number for r in hits if r.qualifier == "一説に"], ["6213", "7094"])
        self.assertEqual([(r.source_number, r.page) for r in hits if r.subject_glyph == "龰"],
                         [("7954", 965), ("7971", 969)])

    def test_kawari_components(self):
        records = sj.read_relations(self.rows)

        def search(key):
            return sj.find_relations(self.rows, records, key, "変わった形")

        self.assertEqual([r.object for r in search("MJ025551")], ["8108"])
        self.assertEqual([r.subject for r in search("2792") if r.source_number == "6436"], ["2791"])
        self.assertEqual([r.subject_glyph for r in search("MJ020527")], ["㓁", "𦉰", "罒"])
        self.assertEqual([r.object_glyph for r in search("MJ020528")], ["口", "网"])
        self.assertEqual([r.source_number for r in search("MJ001092")],
                         ["3997", "6415", "6416", "6416", "7298"])
        self.assertEqual([r.object for r in search("MJ031651")], ["2300"])
        self.assertEqual([r.section for r in search("2301") if r.source_number == "7298"], ["意味"])
        self.assertEqual([r.subject for r in search("要")], ["7475"])
        self.assertEqual(search("MJ024201"), [])
        self.assertEqual([r.subject_glyph for r in search("MJ031335")], ["𠜳"])

    def test_kawari_8002_to_9920(self):
        notes = {r.number: sj.split_note(r.note)[0] for r in self.rows
                 if 8002 <= int(r.number.rstrip("'")) <= 9920}
        occurrences = Counter({n: text.count("変わった形") for n, text in notes.items()
                               if "変わった形" in text})
        self.assertEqual((len(occurrences), sum(occurrences.values())), (34, 38))
        occurrences.update(["8411"])  # 「邢」の音符は二つ。
        hits = sj.find_relations(self.rows, sj.read_relations(self.rows), relation="変わった形")
        hits = [r for r in hits if r.source_number in notes]
        self.assertEqual(Counter(r.source_number for r in hits), occurrences)
        self.assertEqual([r.source_number for r in hits if r.qualifier == "誤り"],
                         ["8128", "8411", "8411", "8498", "9854", "9912"])
        self.assertEqual([(r.object_glyph, r.page) for r in hits if r.source_number == "9912"],
                         [("［龍の頭部をかたどった形］", 1173), ("乙", 1173)])

    def test_kawari_final_search(self):
        records = sj.read_relations(self.rows)

        def search(key):
            return sj.find_relations(self.rows, records, key, "変わった形")

        self.assertEqual([r.source_number for r in search("勹")], ["6227", "8113"])
        self.assertEqual([r.source_number for r in search("761")], ["6227"])
        self.assertEqual([r.object for r in search("勹（シュン）")], ["-"])
        self.assertEqual(search("辵"), search("MJ025752"))
        self.assertEqual([r.object_glyph for r in search("辵")],
                         ["彳", "［彳の右に下向きの足の形を置いた形］", "凵", "行"])
        self.assertEqual([r.subject for r in search("MJ012946")], ["3152"])
        self.assertEqual([r.subject for r in search("868")], ["8450"])
        self.assertEqual(search("8449"), [])
        self.assertEqual([r.object for r in search("43")], ["5008"])
        self.assertEqual([r.subject for r in search("MJ037312")], ["8108"])
        self.assertEqual([r.qualifier for r in search("MJ011123")], ["-", "誤り"])
        self.assertEqual([r.qualifier for r in search("开")], ["-", "誤り", "一説に"])
        self.assertEqual([r.source_number for r in search("MJ010947")], ["2308", "8411", "8801"])
        self.assertEqual([r.source_number for r in search("开［左の縦画がまっすぐな形］")], ["8801"])
        self.assertEqual(search("𰕎"), search("U+3054E"))
        self.assertEqual([r.source_number for r in search("𰕎")], ["8182"])

    def test_kawari_same_character(self):
        records = sj.read_relations(self.rows)

        def search(key, kind="変わった形"):
            return sj.find_relations(self.rows, records, key, kind)

        self.assertEqual(search("㐬󠄂", None), search("MJ057397", None))
        self.assertEqual([r.relation for r in search("MJ057397", None)], ["原形", "変わった形"])
        self.assertEqual(search("㐬󠄁", None), search("MJ000025", None))
        self.assertEqual(search("MJ000025"), search("U+342C"))
        self.assertEqual([(r.subject_glyph, r.object_glyph) for r in search("㐬")], [("㐬󠄁", "㐬󠄂")])
        self.assertEqual(search("MJ014943"), search("MJ057930"))
        self.assertEqual([(r.subject, r.object_glyph) for r in search("毒")], [("4011", "毒󠄂")])
        self.assertEqual([(r.subject, r.object) for r in search("麻")], [("9804", "9805")])
        self.assertEqual([r.source_number for r in search("MJ000944")], ["5390"])
        self.assertEqual(search("129"), [])
        self.assertEqual([r.subject for r in search("𠧪")], ["840"])
        self.assertEqual([r.source_number for r in search("具")], ["5821"])

    def test_kawari_search(self):
        records = sj.read_relations(self.rows)

        def search(key):
            return sj.find_relations(self.rows, records, key, "変わった形")

        self.assertEqual([r.source_number for r in search("貝")], ["645", "842", "1079", "7897"])
        self.assertEqual(search("貝")[:3], [r for r in search("鼎") if r.subject_glyph == "貝"])
        self.assertEqual(search("鼎")[-1].subject_glyph, "［眞から匕を除いた形］")
        self.assertEqual(search("兓")[0].qualifier, "一説に")
        self.assertEqual(search("八")[0].subject, "489")
        self.assertEqual(search("帝")[0].object, "2102")
        self.assertEqual(search("凡")[0].subject, "567")
        self.assertEqual(search("寸")[0].object, "16")
        self.assertEqual(search("又")[0].object, "897")
        self.assertEqual([r.object_glyph for r in search("MJ007449")], ["勿", "刀"])
        self.assertEqual([r.source_number for r in search("刀")], ["4903", "6046", "7857"])
        self.assertEqual(search("冖"), search("MJ007328"))
        self.assertEqual(search("⿱𠂉昜")[0].object_glyph, "易")
        self.assertEqual(search("⿱文丨"), search("※(⿱文丨)"))
        self.assertEqual([(r.subject_glyph, r.object_glyph, r.qualifier) for r in search("⿱文丨")],
                         [("※(⿱文丨)", "不", "-"), ("立", "※(⿱文丨)", "さらに")])
        self.assertEqual(search("文"), [])
        self.assertEqual(search("3424"), [])
        self.assertEqual([(r.subject, r.object, r.qualifier) for r in search("夕")],
                         [("1544", "3423", "-"), ("3423", "1544", "誤り")])
        self.assertEqual([r.qualifier for r in search("MJ010959")], ["-", "誤り"])
        self.assertEqual(search("丮")[1].subject_glyph, "丸")
        self.assertEqual(search("𦎧")[0].subject_glyph, "享")
        self.assertEqual(search("毌")[0].object_glyph, "［田の四つの区画にそれぞれ点を置いた形］")

    def test_kawaru_coverage(self):
        counts = {r.number: len(re.findall("変わ(?!った形)", sj.split_note(r.note)[0])) for r in self.rows}
        candidates = {n for n, count in counts.items() if count}
        self.assertEqual((len(candidates), sum(counts.values())), (43, 44))
        excluded = {"519", "904", "2305", "2331", "2482", "2794", "3227", "3237", "5102", "8278", "9882"}
        records = sj.find_relations(self.rows, sj.read_relations(self.rows), relation="変わる")
        self.assertEqual(len(records), 41)
        self.assertEqual({r.source_number for r in records}, (candidates - excluded) | {"446", "3139", "5088"})
        self.assertEqual(Counter(r.section for r in records), {"なりたち": 38, "部首解説": 2, "熟語": 1})
        self.assertEqual({r.qualifier for r in records}, sj.KAWARU_QUALIFIERS)
        pairs = defaultdict(list)
        for r in records:
            pairs[r.source_number].append((r.object_glyph, r.subject_glyph))
        self.assertEqual(pairs["1092"], [("爿", "戸"), ("爿", "戶")])
        self.assertEqual(pairs["1888"], [("又", "寸"), ("弓", "身")])
        self.assertEqual(pairs["2235"], [("［階段を表す形］", "廴"), ("人", "𡈼")])
        self.assertEqual(pairs["8936"], [("土", "𠇍")])

    def test_kaeru(self):
        notes = [r for r in self.rows if re.search("変え|変じ|かわ(?:った|って|る)", sj.split_note(r.note)[0])]
        self.assertEqual(len(notes), 29)
        records = sj.read_relations(self.rows)
        changed = {r.source_number: (r.object_glyph, r.subject_glyph)
                   for r in records if r.relation == "変える"}
        self.assertEqual(changed, {"98": ("享", "亨"), "280": ("俟", "俣"), "587": ("刀", "刁"),
                                   "768": ("勻", "匂"), "1198": ("區", "喿"), "2068": ("己", "已"),
                                   "3259": ("夫", "无"), "9497": ("斲", "𭔰")})
        self.assertEqual([r.object for r in sj.find_relations(self.rows, records, "MJ009415", "変わる")],
                         ["446"])

    def test_kawaru_search(self):
        records = sj.read_relations(self.rows)

        def search(key):
            return sj.find_relations(self.rows, records, key, "変わる")

        self.assertEqual([(r.object, r.subject, r.source_number) for r in search("又")],
                         [("897", "1878", "1878"), ("897", "1878", "1888"), ("898", "16", "6276")])
        self.assertEqual(search("MJ007986"), search("丑"))
        self.assertEqual([(r.object, r.source_number) for r in search("鼻")], [("9876", "1185")])
        self.assertEqual(search("MJ030041"), search("鼻"))
        self.assertEqual(search("MJ030042"), [])
        self.assertEqual([r.subject for r in search("奔")], ["1573"])
        self.assertEqual([r.subject for r in search("羽")], ["6295"])
        self.assertEqual(search("MJ000944"), search("㠯󠄂"))
        self.assertEqual([r.subject for r in search("MJ000944")], ["2068"])
        self.assertEqual(search("129"), [])
        self.assertEqual([r.source_number for r in search("MJ002258")], ["5257"])
        self.assertEqual(search("4685"), [])
        self.assertEqual(search("MJ025752"), search("彳"))
        self.assertEqual([r.source_number for r in search("辵")], ["8280"])
        self.assertEqual([(r.page, r.qualifier) for r in search("緐")], [(789, "のち、誤って")])
        self.assertEqual([(r.object, r.qualifier) for r in search("市")], [("2081", "教育漢字")])
        self.assertEqual([r.qualifier for r in search("开")], ["のち、誤って"])

    def test_short_forms(self):
        candidates = {r.number for r in self.rows
                      if re.search("省略|省いた|省く|略した", sj.split_note(r.note)[0])}
        records = sj.read_relations(self.rows)
        hits = [r for r in records if r.relation in {"省略形", "省略"}]
        self.assertEqual(len(candidates), 449)
        self.assertEqual(len({r.source_number for r in hits}), 217)
        self.assertTrue(all(r.source_number in candidates for r in hits))
        self.assertEqual(Counter(r.relation for r in hits), {"省略形": 208, "省略": 25})
        self.assertEqual([r.object_glyph for r in sj.find_relations(self.rows, hits, "𠘨")],
                         ["風", "風", "風", "鳳"])
        self.assertEqual([(r.subject, r.object) for r in sj.find_relations(self.rows, hits, "麻")],
                         [("9804", "9805")])
        self.assertEqual([r.relation for r in sj.find_relations(self.rows, records, "MJ000025")],
                         ["省略形", "変わった形"])
        self.assertEqual({r.subject for r in hits if r.source_number == "3450"}, {"3449", "3450"})
        self.assertEqual([r.page for r in hits if r.source_number == "6160"], [789])
        self.assertFalse(any(r.source_number in {"60", "904", "3782", "5280"} for r in hits))

    def test_additions_and_revisions(self):
        records = sj.read_relations(self.rows)
        candidates = {r.number for r in self.rows if re.search("加え|改め", sj.split_note(r.note)[0])}
        all_changes = [r for r in records if r.relation in {"加える", "改める"}]
        hits = [r for r in all_changes if r.source_number in candidates]
        self.assertEqual(len(candidates), 266)
        self.assertEqual(len({r.source_number for r in hits}), 203)
        self.assertEqual([(r.source_number, r.qualifier) for r in all_changes if r not in hits],
                         [("445", "上方に、一線"), ("7879", "常用漢字、一画")])
        self.assertEqual(Counter(r.relation for r in hits), {"加える": 188, "改める": 21})
        self.assertFalse(any(r.source_number in {"366", "2331", "4703", "9109"} for r in hits))
        self.assertEqual([(r.subject, r.object) for r in hits if r.source_number == "1393"],
                         [("1393", "2763")])
        self.assertEqual([r.object for r in hits if r.source_number == "2663"], ["806"])
        self.assertEqual([r.subject for r in hits if r.source_number in {"3920", "9260"}],
                         ["9233", "9233"])
        self.assertEqual([r.page for r in hits if r.source_number in {"175", "1900", "6288"}],
                         [54, 290, 801])

    def test_added_component_lookup(self):
        records = sj.read_relations(self.rows)
        def search(key, kind=None):
            return {r.source_number for r in sj.find_relations(self.rows, records, key, kind)}

        self.assertIn("168", search("+人"))
        self.assertNotIn("168", search("人"))
        self.assertEqual(search("+人"), search("+人", "加える"))
        self.assertEqual(search("+人", "改める"), set())
        self.assertEqual(search("+扌"), {"1571"})
        self.assertIn("1571", search("+手"))
        self.assertIn("5264", search("+皿") & search("+竹"))
        self.assertIn("3416", search("+口") & search("+日"))
        self.assertEqual(search("+"), set())

    def test_substitution_and_replacement(self):
        records = sj.read_relations(self.rows)
        subs = [r for r in records if r.relation == "代用"]
        self.assertEqual((len(subs), len({r[:6] for r in subs})), (44, 42))
        self.assertEqual({r.subject_glyph for r in sj.find_relations(self.rows, subs, "七")},
                         {"漆", "柒"})
        self.assertEqual([r.source_number for r in sj.find_relations(self.rows, subs, "伍")],
                         ["79", "157"])
        self.assertEqual([r.page for r in subs if r.source_number in {"3", "448", "6416"}],
                         [5, 85, 815])
        self.assertEqual({r.object for r in subs if r.subject_glyph == "捌"}, {"489"})
        self.assertEqual({r.qualifier for r in subs if r.subject_glyph == "斗"}, {"誤り"})
        self.assertEqual([r.evidence.split("】")[0] for r in subs if r.source_number == "1285"],
                         ["【厳子", "【厳粧"])
        self.assertFalse(any(r.source_number == "3374" for r in subs))
        replacements = [r for r in records if r.relation == "取り替える"]
        self.assertEqual(len(replacements), 8)
        self.assertEqual([(r.subject, r.object) for r in replacements if r.source_number == "3443"],
                         [("90", "6593")])
        self.assertEqual([r.subject for r in replacements if r.source_number == "6009"], ["541"])
        self.assertEqual({r.subject_glyph for r in replacements if r.object_glyph == "立"},
                         {"位", "苙"})

    def test_tsuji_context(self):
        notes = {r.number for r in self.rows if "通じ" in sj.split_note(r.note)[0]}
        self.assertEqual(len(notes), 127)
        records = sj.read_relations(self.rows)
        self.assertEqual([r.source_number for r in records if "通じ用いる" in r.evidence], ["83"])
        self.assertFalse(any(r.source_number in {"313", "2419", "6179"} and r.relation in
                             {"通用", "代用", "取り替える"} for r in records))

    def test_invalid_relations(self):
        header = "\t".join(sj.Relation._fields[:-1]) + "\n"
        def line(fields):
            return "\t".join(fields.split()) + "\n"

        valid = line("137 仙 俗字 380 僊 もと 137 意味 45")
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "relations.tsv"
            for invalid in [
                valid + valid, valid.replace("137", "99999"), valid.replace("仙", "僊"),
                valid.replace("俗字", "未定義"), valid.replace("もと", "不明"),
                valid.replace("45", "79"), valid.replace("意味", "参考"),
                line("1 一 代用 1528 壱 金銭証書など 1 参考 1"),
                line("1528 壱 代用 1 一 公文書など 1 参考 1"),
                line("3210 斗 代用 9497 闘 - 3210 参考 448"),
                line("6593 臣 取り替える 90 亡 音符を加える 3443 なりたち 483"),
                line("3084 撐 加える 4731 牚 手 3084 なりたち 429"),
                line("2938 𢯱 加える - 叜󠄀 のち、手 2938 なりたち 415"),
                line("4870 王 省略形 - 㞷 - 788 なりたち 134") +
                line("4870 王 省略形 - 㞷 - 8221 意味 993"),
                line("5729 立 加える 168 位 人 168 なりたち 52"),
                line("168 位 加える 5729 立 刀 168 なりたち 52"),
                line("168 位 加える 5729 立 - 168 なりたち 52"),
                line("3953 步 改める 3952 歩 常用漢字 4285 なりたち 587"),
                line("9805 麻 省略形 9804 麻 - 3071 なりたち 428"),
                line("6185 繭 省略形 6184 繭 常用漢字 6184 なりたち 791"),
                line("571 凧 省略形 9211 風 - 571 なりたち 107"),
                line("3423 月 省略形 6420 肉 - 6420 部首解説 815"),
                line("897 又 変わる 1878 寸 のち 1888 なりたち 287"),
                line("1878 寸 変わる 2263 弓 のち 1888 なりたち 287"),
                line("1878 寸 変わる 897 のち 1878 部首解説 285"),
                line("1338 𡈼 変わる - ［階段を表す形］ のち 2235 なりたち 334"),
                line("6294 羽 変わる - ［縦長の囲いを縦横に仕切った形］ のち 6306 なりたち 802"),
                line("3991 殳 変わる 3152 支 のち 6645 なりたち 838"),
                line("- 开 変わる - 幵 一説に 8801 なりたち 1057"),
                line("9892 齣 変わる - 𪗪 一説に 9892 なりたち 1173"),
                line("477 兟 変わった形 467 兓 - 477 なりたち 90"),
                line("588 刀 変わった形 767 勿 - 617 なりたち 114"),
                line("643 前 変わった形 - 歬 - 644 なりたち 117"),
                line("7856 貝 変わった形 9849 鼎 - 645 なりたち 117"),
                line("5729 立 変わった形 18 不 さらに 1044 なりたち 178"),
                line("5729 立 変わった形 - ※(⿱文丨) - 1044 なりたち 178"),
                line("39 丸 変わった形 - 𦎧 - 1793 なりたち 269"),
                line("101 享 変わった形 - 丮 - 1793 なりたち 269"),
                line("1544 夕 変わった形 3423 月 誤り 1839 なりたち 279"),
                line("1918 尸 変わった形 - 广 - 1947 なりたち 299"),
                line("1337 土 変わった形 1954 屰 - 2154 なりたち 323"),
                line("- 㝵 変わった形 - 𠭁 - 2363 なりたち 352"),
                line("- 𭥍 変わった形 - ［逆さまの酒つぼの形］ - 2373 なりたち 354"),
                line("- 𭥍 変わった形 - 畐 - 2373 なりたち 354"),
                line("5017 甲 変わった形 808 十 - 2759 なりたち 393"),
                line("- 旉 変わった形 - 尃 - 3193 なりたち 443"),
                line("- 旉󠄁 変わった形 - 旉󠄂 - 3193 なりたち 443"),
                line("5898 米 変わった形 4049 水 誤り 3382 なりたち 474"),
                line("- ［款から欠を除いた形］ 変わった形 1569 奈 - 3922 なりたち 533"),
                line("- ［乂の下に枝を重ねた木のような形］ 変わった形 2088 希 - 3997 なりたち 546"),
                line("- ［縦画の左右に斜めの画を重ねた形］ 変わった形 2300 㣇 - 3997 なりたち 546"),
                line("2300 㣇 変わった形 - ［乂の下に枝を重ねた木のような形］ - 3997 なりたち 546"),
                line("- 㐬󠄂 変わった形 - 㐬󠄁 - 4248 なりたち 581"),
                line("- ［旧字の炭から火を除いた形］ 変わった形 - 屵 - 4582 なりたち 618"),
                line("4867 玄 変わった形 - 𢆶 - 5041 なりたち 671"),
                line("890 去 変わった形 5230 皿 - 5244 なりたち 691"),
                line("6593 臣 変わった形 113 人 - 5259 なりたち 692"),
                line("889 厶 変わった形 129 㠯 - 5390 なりたち 706"),
                line("5389 矢 変わった形 1560 夫 - 5393 なりたち 706"),
                line("9805 麻 変わった形 9804 麻 - 5478 なりたち 715"),
                line("- 軎 変わった形 8108 車 - 6213 なりたち 793"),
                line("2792 戶 変わった形 2791 戸 - 6436 なりたち 816"),
                line("- ［虜から力を除いた形］ 変わった形 - 𧆨 - 7094 なりたち 882"),
                line("- 罒 変わった形 - 众 - 7316 なりたち 896"),
                line("7474 要 変わった形 - ［両手で腰を押さえる形］ - 7474 なりたち 912"),
                line("7525 觱 変わった形 - 𢨋 誤り 7525 なりたち 919"),
                line("7525 觱 変わった形 - 𧥑 - 7525 なりたち 919"),
                line("- 龰 変わった形 - 止󠄂 - 7954 部首解説 964"),
                line("- 冖 変わった形 761 勹 - 8113 なりたち 980"),
                line("- 冖 変わった形 761 勹 勹（ホウ）とは別 8113 なりたち 980"),
                line("8108 車 変わった形 9431 骨 - 8128 意味 984"),
                line("9431 骨 変わった形 8108 車 誤り 8128 意味 984"),
                line("- ［轍から車を除いた形］ 変わった形 3180 散 - 8182 なりたち 989"),
                line("3409 曲 変わった形 - ［凵の中に囟を置き、左右を横画でつないだ形］ - 8206 なりたち 991"),
                line("6669 艮 変わった形 - ［彳の右に下向きの足の形を置いた形］ - 8255 なりたち 997"),
                line("- 开 変わった形 81 井 - 8411 意味 1017"),
                line("8563 里 変わった形 3512 東 一説に 8569 なりたち 1033"),
                line("- 开 変わった形 - 幵 一説に 8801 なりたち 1057"),
                line("- 开［左の縦画がまっすぐな形］ 変わった形 - 幵 - 8801 なりたち 1057"),
                line("- 𦚏 変わった形 56 乙 誤り 9912 部首解説 1173"),
                line("- ［龍の右側の形］ 変わった形 56 乙 - 9912 部首解説 1172"),
                line("- 乚 変形 - 䇂 - 61 なりたち 28"),
                line("64 乾 変形 113 人 一説に 64 なりたち 28"),
                line("112 亹 くずれ 8557 釁 - 112 なりたち 39"),
                line("139 他 変形 1803 它 - 139 なりたち 46"),
                line("835 卞 くずれ 2244 弁 - 835 なりたち 142"),
                line("3424 月 変形 6420 肉 にくづき 3423 部首解説 479"),
                line("3423 月 変形 6641 舟 - 3423 部首解説 479"),
                line("- 甾 変形 - ［鳥のすをかたどった形］ 巣の上部 3643 なりたち 508"),
                line("5505 礼 変形 5506 禮 教育漢字 5505 なりたち 717"),
                line("6625 与 変形 6626 與 常用漢字 6625 なりたち 835"),
                line("8932 隣 もとの字 8934 鄰 熟語「騈鄰」 9386 熟語 1128"),
                line("113 人 原形 783 匕 一説に 783 部首解説 132"),
                line("827 桌 原形 826 卓 - 827 参考 139"),
                line("835 卞 古い字形 2244 弁 くずれて卞の字形となった 835 なりたち 142"),
                line("865 卸 古い字形 2366 御 - 865 なりたち 148"),
                line("- ［右の古い字形］ 古い字形 955 右 - 1893 なりたち 288"),
                line("- 㢟 原形 - 𢓊 - 2237 なりたち 334"),
                line("- 𢓊 原形 2237 延 - 2237 なりたち 334"),
                line("3295 昱 原形 6305 翌 - 3295 なりたち 464"),
                line("4248 流 原形 6431 育 - 4248 なりたち 581"),
                line("- ［のぎのある実の形］ 原形 5918 粟 - 5918 なりたち 762"),
                line("6610 臾 古い字形 - 𠀐 - 6610 なりたち 834"),
                line("6789 草 原形 5197 皁 一説に 6789 なりたち 852"),
                line("6789 草 古い字形 3271 早 もと 6789 なりたち 852"),
                line("2223 庿 異形 7846 皃 - 2223 なりたち 333"),
                line("5255 盟 異形 3291 明 - 5255 なりたち 692"),
                line("5390 矣 異形 5088 疑 一説に 5390 なりたち 706"),
                line("5390 矣 異形 - 𠤕 - 5390 なりたち 706"),
                line("510 𠕋 正字 508 冊 古くは 508 なりたち 100"),
                line("4581 炭 正字 4582 炭 - 4581 なりたち 618"),
                line("7959 起 正字 7958 起 - 7959 なりたち 966"),
                line("2070 巳 正字 2069 己 一説に、音符を巳とする形が正字 7959 なりたち 966"),
                line("- 𪓑 正字 9841 黽 - 9841 部首解説 1167"),
                line("544 冴 誤字 542 冱 - 544 意味 103"),
                line("1073 咤 誤字 - 咜 - 1073 参考 181"),
                line("7909 賓 誤字 7910 賓 もと 7909 なりたち 960"),
                line("9497 闘 誤字 9499 鬬 - 9497 なりたち 1138"),
                line("401 䑑 古字 400 僕 - 400 なりたち 80"),
                line("5507 礼 古字 5505 礼 - 5505 なりたち 717"),
                line("74 弍 古字 7879 弐 - 7879 なりたち 956"),
                line("999 呈 古字 4764 狂 もと 998 なりたち 173"),
                line("- 臤 古字 7915 賢 - 1430 なりたち 220"),
                line("- 臤 古字 1430 堅 一説に 1430 なりたち 220"),
                line("3230 𣃔 古字 6045 絶 - 3230 なりたち 451"),
                line("- ［竹の下に巫の古字を置いた形］ 古字 2066 巫 - 5803 なりたち 752"),
                line("5803 筮 古字 2066 巫 - 5803 なりたち 752"),
                line("1703 婿 別体 1704 壻 - 1703 なりたち 260"),
                line("1931 屋 異体 1830 室 - 1931 なりたち 296"),
                line("1285 厳 異体 - 吅 一説に 1285 なりたち 198"),
                line("925 最 異体 927 冣 - 925 なりたち 157"),
                line("8944 鴈 異体 8943 雁 もと同義の異体字 8944 参考 1076"),
                line("3483 邨 別体 - 杶 もと 3483 なりたち 490"),
                line("6264 羈 別体 6265 羇 - 6264 参考 797"),
                line("2301 彖 異体 7813 豕 - 2301 なりたち 343"),
                line("127 仂 略字 387 働 - 127 参考 44"),
                line("387 働 略字 127 仂 - 127 参考 44"),
                line("5084 疋 略字 8951 雅 とされている 5084 部首解説 675"),
                line("939 号 略字 940 號 - 939 なりたち 161"),
                line("6142 県 略字 6143 縣 俗に 6142 なりたち 787"),
                line("6625 与 略字 6626 與 略字として用いられていた 6625 なりたち 835"),
                line("7028 薬 略字 6909 葯 俗に 7028 参考 875"),
                line("3905 欠 略字 3906 缺 - 1016 熟語 174"),
                line("596 切 原字 3 七 - 3 なりたち 4"),
                line("4426 漆 原字 - 桼 「うるし」の意 4426 なりたち 604"),
                line("- 桼 原字 4426 漆 - 4426 なりたち 604"),
                line("- 桼 原字 4426 漆 「みなもと」の意 4426 なりたち 604"),
                line("- 膱 原字 - 戠 - 3820 なりたち 526"),
                line("- 戠 原字 - 戠 - 3820 なりたち 526"),
                line("2060 巨 原字 5393' 矩 - 2060 なりたち 309"),
                line("137 仙 俗字 137 仙 もと 137 意味 45"),
                line("54 乗 俗字 55 乘 - 54 なりたち 25"),
                line("1318 国 俗字 1321 囯 - 1318 なりたち 205"),
                line("1871 写 俗字 1873 𭂁 - 1871 なりたち 284"),
                line("380 僊 俗字 137 仙 もと 137 意味 45"),
                line("4051 氷 俗字 2426 怪 - 266 熟語 65"),
                line("4777 狭 俗字 - 陜 - 4777 なりたち 642"),
                line("6629 舌 俗字 6628 舌 楷書では 6628 部首解説 836"),
                line("629 刺 別字 - 剌 - 629 参考 116"),
                line("8882 陝 別字 - 陜 - - 参考 1068"),
                line("8882 陝 別字 - 陜 もと 8882 参考 1068"),
                line("8882 陝 別字 - 。 - 8882 参考 1068"),
                line("- 陜 別字 8882 陝 - 8882 参考 1068"),
                line("- 辧 本字 2245 辨 - 2245 なりたち 335"),
                line("- 吅 本字 - 隓 - 1285 なりたち 198"),
                line("649 剌 別字 629 刺 - 649 参考 118"),
                line("57 九 通用 4878 玖 - 4878 意味 655"),
                line("2865 招 通用 948 召 - 2865 なりたち 407"),
                line("235 併 通用 2156 幷 - 235 なりたち 61"),
                line("1544 夕 混用 3423 月 - 193 意味 55"),
                line("3947 止 混用 - 止 - 3947 部首解説 536"),
                line("380 僊 本字 137 仙 もと 380 なりたち 79"),
                line("2248 辧 本字 2244 弁 - 2245 なりたち 335"),
                line("2245 辨 本字 2248 辧 - 2245 なりたち 335"),
                line("526 宂 本字 527 冗 - 526 なりたち 101"),
                line("2938 𢯱 本字 2937 搜 - 2937 なりたち 415"),
                line("6291 羴 本字 6293 羼 とされている 6290 参考 801"),
                line("6291 羴 本字 6290 羶 とすべきもの 6290 参考 801"),
                line("7727 諡 本字 7726 謚 - 7726 なりたち 941"),
            ]:
                path.write_text(header + invalid, encoding="utf-8")
                with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "relations.tsv:"):
                    sj.read_relations(self.rows, path)

    def test_invalid_lines(self):
        for before, after in [("一", "二"), ("親字", "親字 "), ("MJ006294", "MJ1"),
                              ("親字", "別体"), ("一", "一二"), ("親字\t", "親字")]:
            text = "1\tMJ006294\tU+4E00\t一\t1\t親字\t".replace(before, after)
            with self.assertRaises(ValueError):
                sj.parse(text, {1: 1})

    def test_descriptions(self):
        records = sj.read_relations(self.rows)
        labels = sj.read_descriptions()
        sj.check_descriptions(records, labels)
        self.assertEqual(set(c for c, _ in labels.values()), sj.DESCRIPTION_CATEGORIES)
        self.assertIn("小篆とみられる", labels["［塞の土を除いた部分］"][1])
        self.assertEqual(labels["※(⿱帚又)"], ("部品の配置", "帚の下に又を置いた形"))
        index = sj.unlisted_index(records)
        self.assertEqual({r.glyph: (r.category, r.description) for r in index if r.ucs == "-"}, labels)
        self.assertFalse(any(r.category or r.description for r in index if r.ucs != "-"))
        dustpans = [r for r in index if "ちり取り" in r.description]
        self.assertEqual([r.first_page for r in dustpans], [514, 765])
        self.assertEqual(len({r.glyph for r in dustpans}), 2)
        for altered in ({}, dict(labels, 乾=("線の形", "横画一本"))):
            with self.assertRaisesRegex(ValueError, "関係との不一致"):
                sj.check_descriptions(records, altered)

    def test_find_unlisted(self):
        index = sj.unlisted_index(sj.read_relations(self.rows))
        search = sj.find_unlisted
        self.assertEqual(search(index), index)
        self.assertEqual(search(index, category="字形説明のみ"), [r for r in index if r.ucs == "-"])
        for category in sj.DESCRIPTION_CATEGORIES:
            self.assertEqual(search(index, category=category), [r for r in index if r.category == category])
        self.assertEqual([r.first_page for r in search(index, "両手　ちり取り", "象形図")], [514, 765])
        self.assertEqual([r.first_page for r in search(index, "ちりとり")], [765])
        self.assertEqual(search(index, "舟月")[0].citations, 4)
        self.assertEqual(search(index, "象形図", "線の形"), [])
        self.assertEqual(search(index, "-"), [])
        self.assertEqual(search(index, "⿰豆寸")[0].glyph, "𭔰")
        self.assertEqual(search(index, "※(⿰豆寸)"), search(index, "u+2d530"))
        self.assertEqual(search(index, "mj014838")[0].glyph, "歰")

    def test_corrected_components(self):
        records = sj.read_relations(self.rows)
        index = sj.unlisted_index(records)
        wei, = sj.find_unlisted(index, "微 山")
        self.assertIn("山とその下の一", wei.glyph)
        self.assertEqual(sj.find_unlisted(index, "山一"), [wei])
        self.assertEqual(wei.citations, 3)
        hits = sj.find_relations(self.rows, records, wei.glyph)
        self.assertEqual([(r.source_number, r.object) for r in hits],
                         [("2383", "2377"), ("6165", "2376"), ("9836", "2376")])
        self.assertEqual(len({r[:6] for r in hits}), 2)
        nang, du = sj.find_unlisted(index, "十 口 冖")
        self.assertNotIn("石", nang.glyph)
        self.assertIn("石", du.glyph)
        for row, numbers in [(nang, ["1297", "3512"]), (du, ["7306"])]:
            hits = sj.find_relations(self.rows, records, row.glyph)
            self.assertEqual([r.source_number for r in hits], numbers)
        for old, new in sj.FORMER_DESCRIPTIONS.items():
            self.assertEqual(sj.find_unlisted(index, old), sj.find_unlisted(index, new))
            self.assertEqual(sj.find_relations(self.rows, records, old),
                             sj.find_relations(self.rows, records, new))

    def test_bad_description(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "descriptions.tsv"
            header = "glyph\tcategory\tdescription\n"
            line = "［横長の日］\t細部の違い\t横長の日\n"
            for text in (line, header + line * 2, header + line.replace("細部の違い", "不明"),
                         header + line.replace("横長の日\n", "\n"), header + "一\t線の形\n"):
                path.write_text(text, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "descriptions.tsv"):
                    sj.read_descriptions(path)

    def test_unlisted_index(self):
        records = sj.read_relations(self.rows)
        index = sj.unlisted_index(records)
        by_glyph = {r.glyph: r for r in index}
        self.assertEqual(len(index), 481)
        counts = Counter(g for r in records for n, g in ((r.subject, r.subject_glyph),
                         (r.object, r.object_glyph)) if n == "-")
        self.assertEqual({g: r.citations for g, r in by_glyph.items()}, counts)
        self.assertEqual(by_glyph["𫠥"], ("𫠥", "U+2B825", "MJ056870", "⿺𠃊丙", 1, 1066, "", ""))
        self.assertEqual(by_glyph["牚󠄁"].mj, "MJ016805")
        self.assertEqual(by_glyph["㞷［上部は止の形］"].mj, "-")
        self.assertEqual(by_glyph["㞷"].mj, "MJ000836")
        self.assertEqual(by_glyph["※(⿱文丨)"].ucs, "-")
        self.assertEqual(by_glyph["［横長の日］"].ucs, "-")
        self.assertNotIn("叜", by_glyph)
        for glyph, mj in [("朁", "MJ013508"), ("羡", "MJ020618"), ("歰", "MJ014838"),
                          ("戠", "MJ012079"), ("膱", "MJ021228")]:
            self.assertEqual(by_glyph[glyph].mj, mj)
            self.assertEqual(sj.find_relations(self.rows, records, mj),
                             sj.find_relations(self.rows, records, glyph))

    def test_issue_form_links(self):
        guide = (sj.ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
        links = re.findall(r"issues/new\?template=([\w-]+\.yml)", guide)
        forms = sj.ROOT / ".github" / "ISSUE_TEMPLATE"
        self.assertTrue(links)
        self.assertCountEqual(links, [p.name for p in forms.glob("*.yml") if p.name != "config.yml"])

    def test_documentation(self):
        for name in ("README.md", "README.en.md", "SEARCH.md", "DATABASE.md", "REVIEW.md", "REUSE.md",
                     "CHANGELOG.md", "RELEASE.md", "CONTRIBUTING.md", "UPDATE.md"):
            doc = (sj.ROOT / name).read_text(encoding="utf-8")
            for link in re.findall(r"\]\(([^)]+)\)", doc):
                if link.startswith(("https://", "http://")):
                    continue
                filename, _, anchor = link.partition("#")
                target = sj.ROOT / (filename or name)
                self.assertTrue(target.is_file(), (name, link))
                if anchor:
                    headings = re.findall(r"^#+ (.+)$", target.read_text(encoding="utf-8"), re.M)
                    slugs = [re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings]
                    self.assertIn(anchor, slugs, (name, link))

        # 検索の手引きの2列は、同じ関係をまとめた件数と出典ごとの行数。
        guide = (sj.ROOT / "SEARCH.md").read_text(encoding="utf-8")
        counts = re.findall(r"^\| \[([^]]+)\]\([^)]+\) \| (\d+) \| (\d+) \|$", guide, re.M)
        records = sj.read_relations(self.rows)
        self.assertCountEqual([k for k, _, _ in counts], sj.RELATIONS)
        for kind, facts, sources in counts:
            found = [r for r in records if r.relation == kind]
            self.assertEqual((int(facts), int(sources)), (len({r[:6] for r in found}), len(found)), kind)
        self.assertIn(f"| 合計 | {len({r[:6] for r in records}):,} | {len(records):,} |", guide)

    def test_distribution_version(self):
        history = (sj.ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertEqual(re.search(r"^## ([0-9a-z.-]+)", history, re.M).group(1), sj.VERSION)
        self.assertRegex(sj.VERSION, r"^(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}(?:-rc\.[1-9][0-9]*)?$")
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            versions = []
            for reuse in (False, True):
                with ZipFile(sj.package(self.rows, directory, reuse=reuse)) as bundle:
                    self.assertEqual(bundle.read("VERSION").decode("ascii"), sj.VERSION + "\n")
                    db = bundle.extract("shinjigen-reuse.sqlite3" if reuse else "shinjigen.sqlite3", directory)
                    with closing(sqlite3.connect(db)) as con:
                        values = dict(con.execute("SELECT key, value FROM metadata"))
                    self.assertEqual(values["version"], sj.VERSION)
                    self.assertRegex(values["data_sha256"], r"^[0-9a-f]{64}$")
                    versions.append(values["data_sha256"])
                    if not reuse:
                        html = bundle.read("shinjigen.html").decode("utf-8")
                        self.assertIn(sj.VERSION, html)
                        self.assertIn(values["data_sha256"], html)
            self.assertEqual(versions[0], versions[1])
            records = sj.read_relations(self.rows)
            index = sj.unlisted_index(records)
            # 限定の文言だけが変わっても、同じ版の出典とみなさない。
            changed = [records[0]._replace(qualifier="異説"), *records[1:]]
            self.assertNotEqual(sj.data_metadata(self.rows, changed, index)["data_sha256"], versions[0])

    def test_package(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            # 既存の生成物や私用ファイルを読み込んだり上書きしたりしない。
            (directory / "source").mkdir()
            for name in ("source/test.pdf", "test.PDF", "shinjigen.html", "shinjigen.memo.tsv"):
                (directory / name).write_bytes(b"private")
            archive = sj.package(self.rows, directory)
            self.assertEqual(archive, directory / "shinjigen-glyph.zip")
            self.assertEqual((directory / "shinjigen.html").read_bytes(), b"private")
            with ZipFile(archive) as bundle:
                self.assertIsNone(bundle.testzip())
                self.assertCountEqual(bundle.namelist(), [
                    "shinjigen.html", "shinjigen.sqlite3", "shinjigen.tsv", "shinjigen.relations.tsv",
                    "shinjigen.unlisted.tsv", "DATABASE.md", "NOTICE.txt", "LICENSE",
                    "LICENSE-MIT", "LICENSE-CC-BY-4.0", "VERSION", "SHA256SUMS"])
                sums = bundle.read("SHA256SUMS").decode("ascii").splitlines()
                self.assertEqual(sums, [f"{sha256(bundle.read(name)).hexdigest()}  {name}"
                                        for name in bundle.namelist() if name != "SHA256SUMS"])
                self.assertIn("新字源字形表", bundle.read("shinjigen.html").decode("utf-8"))
                for name in (*sj.NOTICES, "DATABASE.md"):
                    self.assertEqual(bundle.read(name), (sj.ROOT / name).read_bytes())
            original = archive.read_bytes()
            self.assertEqual(sj.package(self.rows, directory).read_bytes(), original)
            with self.assertRaises(ValueError):
                sj.package(self.rows, directory, relations=[])
            self.assertEqual(archive.read_bytes(), original)

    def test_reuse_package(self):
        records = sj.read_relations(self.rows)
        columns = {
            "entries": "position number mj ucs glyph parent kind page",
            "relations": ("citation_id relation_id subject subject_glyph relation object "
                          "object_glyph has_qualifier source_number section page"),
            "unlisted": "glyph ucs mj citations first_page category",
        }
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            archive = sj.package(self.rows, directory, reuse=True)
            self.assertEqual(archive.name, "shinjigen-glyph-reuse.zip")
            with ZipFile(archive) as bundle:
                self.assertCountEqual(bundle.namelist(), [
                    "reuse.entries.tsv", "reuse.relations.tsv", "reuse.unlisted.tsv",
                    "shinjigen-reuse.sqlite3", "REUSE.md", "NOTICE.txt", "LICENSE",
                    "LICENSE-MIT", "LICENSE-CC-BY-4.0", "VERSION", "SHA256SUMS"])
                self.assertEqual(bundle.read("SHA256SUMS").decode("ascii").splitlines(),
                                 [f"{sha256(bundle.read(n)).hexdigest()}  {n}"
                                  for n in bundle.namelist() if n != "SHA256SUMS"])
                db = bundle.extract("shinjigen-reuse.sqlite3", directory)
                with closing(sqlite3.connect(db)) as con:
                    self.assertEqual(con.execute("PRAGMA foreign_key_check").fetchall(), [])
                    self.assertEqual(con.execute("PRAGMA integrity_check").fetchone(), ("ok",))
                    self.assertEqual(con.execute("SELECT value FROM metadata WHERE key='notice'").fetchone(),
                                     (bundle.read("NOTICE.txt").decode("utf-8").strip(),))
                    for table, fields in columns.items():
                        cursor = con.execute(f"SELECT * FROM {table} ORDER BY rowid")
                        self.assertEqual([c[0] for c in cursor.description], fields.split())
                        tsv = io.StringIO(bundle.read(f"reuse.{table}.tsv").decode("utf-8"))
                        reader = csv.reader(tsv, delimiter="\t")
                        self.assertEqual(next(reader), fields.split())
                        self.assertEqual(list(reader), [
                            ["" if v is None else str(v) for v in row] for row in cursor])
                    self.assertEqual([n for n, in con.execute("SELECT number FROM entries ORDER BY position")],
                                     [r.number for r in self.rows])
                    self.assertEqual(dict(con.execute("SELECT glyph, citations FROM unlisted")),
                                     {r.glyph: r.citations for r in sj.unlisted_index(records)})
                    links = con.execute("SELECT * FROM relations ORDER BY citation_id").fetchall()
                    self.assertEqual(len(links), len(records))
                    groups = {}
                    for i, (link, r) in enumerate(zip(links, records), 1):
                        self.assertEqual(link[0], i)
                        self.assertEqual(groups.setdefault(r[:6], link[1]), link[1])
                        self.assertEqual((link[2] or "-", link[3], link[4], link[5] or "-", link[6]), r[:5])
                        self.assertEqual(link[7:], (int(r.qualifier != "-"), r.source_number, r.section, r.page))
                    self.assertEqual(len(set(groups.values())), len(groups))
                    english = (sj.ROOT / "README.en.md").read_text(encoding="utf-8")
                    query, = re.findall(r"```sql\n(.*?)```", english, re.S)
                    results = con.execute(query).fetchall()
                    self.assertEqual([row[0] for row in results], ["2692", "2692'"])
                    for row in results:
                        self.assertIn("| " + " | ".join(map(str, row)) + " |", english)
                    guide = bundle.read("REUSE.md").decode("utf-8")
                    example, totals = re.findall(r"```sql\n(.*?)```", guide, re.S)
                    self.assertEqual(con.execute(example).fetchone()[1:5], ("仙", "俗字", "僊", 1))
                    self.assertEqual(con.execute(totals).fetchone(), (1668, 1563))

    def test_reuse_excludes_prose(self):
        rows = list(self.rows)
        records = list(sj.read_relations(rows))
        rows[0] = rows[0]._replace(note="備考の非収録テスト")
        records[0] = records[0]._replace(qualifier="限定の非収録テスト", evidence="根拠の非収録テスト")
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "reuse.entries.tsv").write_text("既存の非収録テスト", encoding="utf-8")
            archive = sj.package(rows, directory, records, reuse=True)
            with ZipFile(archive) as bundle:
                for name in bundle.namelist():
                    self.assertFalse("非収録テスト".encode() in bundle.read(name), name)
            original = archive.read_bytes()
            self.assertEqual(sj.package(rows, directory, records, reuse=True).read_bytes(), original)
            with self.assertRaises(ValueError):
                sj.package(rows, directory, [], reuse=True)
            self.assertEqual(archive.read_bytes(), original)

    def test_exports(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            sj.build(self.rows, directory)
            html = (directory / "shinjigen.html").read_text(encoding="utf-8")
            notice = (sj.ROOT / "NOTICE.txt").read_text(encoding="utf-8").strip()
            self.assertIn("IPAの著作物", notice)
            self.assertIn("https://creativecommons.org/licenses/by/4.0/", notice)
            self.assertIn(escape(notice), html)
            mit = (sj.ROOT / "LICENSE-MIT").read_text(encoding="utf-8").strip()
            self.assertIn(escape(mit), html)
            data = html.split("const data = ", 1)[1].split(";\n", 1)[0]
            self.assertEqual(json.loads(data), [list(r) for r in self.rows])
            with (directory / "shinjigen.tsv").open(encoding="utf-8", newline="") as f:
                reader = csv.reader(f, delimiter="\t")
                self.assertEqual(next(reader), list(sj.Entry._fields))
                self.assertEqual(list(reader), [list(map(str, r)) for r in self.rows])
            records = sj.read_relations(self.rows)
            index = sj.unlisted_index(records)
            values = html.split("const unlisted = ", 1)[1].split(";\n", 1)[0]
            self.assertEqual(json.loads(values), [list(r) for r in index])
            with (directory / "shinjigen.unlisted.tsv").open(encoding="utf-8", newline="") as f:
                reader = csv.reader(f, delimiter="\t")
                self.assertEqual(next(reader), list(sj.Unlisted._fields))
                self.assertEqual(list(reader), [list(map(str, r)) for r in index])
            components = json.loads(html.split("const components = ", 1)[1].split(";\n", 1)[0])
            expected_keys = {r.qualifier: list(sj.added_components(r.qualifier))
                             for r in records if r.relation == "加える"}
            self.assertEqual(components, expected_keys)
            linked = html.split("const relations = ", 1)[1].split(";\n", 1)[0]
            self.assertEqual(json.loads(linked), [list(r) for r in records])
            with (directory / "shinjigen.relations.tsv").open(encoding="utf-8", newline="") as f:
                reader = csv.reader(f, delimiter="\t")
                self.assertEqual(next(reader), list(sj.Relation._fields))
                self.assertEqual(list(reader), [list(map(str, r)) for r in records])
            with closing(sqlite3.connect(directory / "shinjigen.sqlite3")) as db:
                self.assertEqual(db.execute("SELECT value FROM metadata WHERE key = 'notice'").fetchone(),
                                 (notice,))
                guide = (sj.ROOT / "DATABASE.md").read_text(encoding="utf-8")
                queries = re.findall(r"```sql\n(.*?)\n```", guide, re.S)
                self.assertTrue(queries)
                db.execute("PRAGMA query_only = ON")
                for sql in queries:
                    with self.subTest(sql=sql):
                        self.assertIsNotNone(db.execute(sql).fetchone())
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchone(), ("ok",))
                self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
                data = db.execute("""
                    SELECT number, coalesce(mj,'--------'), coalesce(ucs,'-'),
                           coalesce(glyph,'-'), parent, kind, note, page
                    FROM entries ORDER BY position
                """).fetchall()
                self.assertEqual(data, self.rows)
                self.assertEqual(db.execute("SELECT count(*) FROM variants").fetchone(), (2749,))
                stored = [r._replace(subject=None if r.subject == "-" else r.subject,
                                     object=None if r.object == "-" else r.object) for r in records]
                self.assertEqual(db.execute("SELECT * FROM relations ORDER BY rowid").fetchall(), stored)
                self.assertCountEqual(db.execute("""
                    SELECT glyph, coalesce(ucs,'-'), coalesce(mj,'-'), coalesce(structure,''),
                           citations, first_page, coalesce(category,''), coalesce(description,'')
                    FROM unlisted
                """), index)
                self.assertEqual(db.execute("""
                    SELECT count(*) FROM unlisted JOIN relation_lookup USING(glyph)
                    WHERE number IS NULL
                """).fetchone(), (sum(r.citations for r in index),))
                lookup = db.execute("SELECT component, source_number, subject_glyph, object_glyph "
                                    "FROM component_lookup")
                self.assertCountEqual(lookup, [
                    (key, r.source_number, r.subject_glyph, r.object_glyph)
                    for r in records if r.relation == "加える" for key in components[r.qualifier]
                ])
                both = db.execute("SELECT number, other_number, subject, object FROM relation_lookup")
                self.assertCountEqual(both, [(a, b, r.subject, r.object) for r in stored
                                             for a, b in [(r.subject, r.object), (r.object, r.subject)]])
                self.assertCountEqual(db.execute("""
                    SELECT number, other_number, other_glyph FROM relation_lookup WHERE glyph = '陜'
                """).fetchall(), [(None, "4778", "狹"), (None, "8882", "陝")])
                parts = db.execute("SELECT number, source, comment FROM notes ORDER BY position")
                self.assertEqual(parts.fetchall(), [(r.number, *sj.split_note(r.note))
                                                    for r in self.rows if r.note])


if __name__ == "__main__":
    unittest.main()

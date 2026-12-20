"""新字源字形表の検査、検索、HTML・TSV・SQLite 出力。"""

import argparse
import csv
import json
import re
import sqlite3
import sys
from contextlib import closing
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple

ROOT = Path(__file__).resolve().parent
HEADS = {"親字", "新字"}
KINDS = HEADS | {"旧字", "本字", "古字", "別体", "俗字", "誤字"}
LAST = 9920


class Entry(NamedTuple):
    number: str
    mj: str
    ucs: str
    glyph: str
    parent: str
    kind: str
    note: str
    page: int


def read_pages(path):
    pages = {}
    previous = 0
    with path.open(encoding="utf-8") as f:
        if f.readline().rstrip("\n") != "page\tfirst\tlast":
            raise ValueError(f"{path.name}: 見出しが不正")
        for line, text in enumerate(f, 2):
            try:
                page, first, last = map(int, text.split("\t"))
            except ValueError as e:
                raise ValueError(f"{path.name}:{line}: 整数3列が必要") from e
            if not (previous < page <= 1176 and first == len(pages) + 1 and first <= last <= LAST):
                raise ValueError(f"{path.name}:{line}: ページ順または番号範囲が不正")
            pages.update(dict.fromkeys(range(first, last + 1), page))
            previous = page
    if len(pages) != LAST:
        raise ValueError(f"{path.name}: 検字番号 {LAST} までの索引が必要")
    return pages


def parse(text, pages):
    fields = text.rstrip("\n").split("\t")
    if len(fields) != 7 or any(s != s.strip() for s in fields):
        raise ValueError("タブ区切りの7列が必要。各列の前後の空白も確認してください")
    n, mj, ucs, glyph, parent, kind, _ = fields
    if not re.fullmatch("[1-9][0-9]*'?", n) or int(n.rstrip("'")) not in pages:
        raise ValueError(f"検字番号が不正 {n!r}")
    if not re.fullmatch("MJ[0-9]{6}|--------", mj):
        raise ValueError(f"{n} MJ文字図形名が不正")
    if (ucs, glyph) != ("-", "-"):
        if (not re.fullmatch(r"[^-][\U000E0100-\U000E01EF]?", glyph)
                or ucs != f"U+{ord(glyph[0]):04X}"):
            raise ValueError(f"{n} UCSと漢字が不一致、または書式が不正")
    elif mj != "--------":
        raise ValueError(f"{n} MJ文字図形名に対応するUCSと漢字が未記載")
    if kind not in KINDS or (kind in HEADS) != (parent == n):
        raise ValueError(f"{n} 種別と親字番号を確認してください")
    return Entry(*fields, pages[int(n.rstrip("'"))])


def load(root=ROOT):
    pages = read_pages(root / "pages.tsv")
    rows = []
    seen_mj = set()
    expected = 1
    head = None
    for path in sorted(root.glob("shinjigen.*.txt")):
        match = re.fullmatch(r"shinjigen\.([0-9]{4})-([0-9]{4})\.txt", path.name)
        if not match or int(match[1]) != expected or int(match[2]) < expected:
            raise ValueError(f"{path.name}: ファイル名と検字番号の範囲を確認してください")
        with path.open(encoding="utf-8") as f:
            for line, text in enumerate(f, 1):
                try:
                    r = parse(text, pages)
                    if r.number.endswith("'"):
                        if not rows or rows[-1].number != r.number[:-1]:
                            raise ValueError(f"{r.number} の直前の番号が不正")
                    elif r.number == str(expected):
                        expected += 1
                    else:
                        raise ValueError(f"{expected} の位置に {r.number}")
                    if r.mj != "--------":
                        if r.mj in seen_mj:
                            raise ValueError(f"{r.mj} が重複")
                        seen_mj.add(r.mj)
                    if r.kind in HEADS:
                        head = r
                    if not head or r.parent != head.number or r.page != head.page:
                        raise ValueError(f"{r.number} 親字番号、並び順またはページが不正")
                    rows.append(r)
                except ValueError as e:
                    raise ValueError(f"{path.name}:{line}: {e}") from e
        if expected - 1 != int(match[2]):
            raise ValueError(f"{path.name}: 末尾の検字番号が不正")
    if expected != LAST + 1 or len(rows) != 10021:
        raise ValueError("検字番号 1〜9920 と末尾に ' の付く101件が必要")
    for n, group in groupby(rows, key=lambda r: r.parent):
        first = next(group)
        old = sum(r.kind == "旧字" for r in group)
        if (first.kind == "新字") != (old > 0):
            raise ValueError(f"{n} 新字と旧字の対応が不正")
    return rows


def find(rows, key, note=False):
    if note:
        return [r for r in rows if key in r.note]
    parents = {r.parent for r in rows
               if key == r.number or key.upper() in (r.mj, r.ucs)
               or key in (r.glyph, r.glyph[0])}
    return [r for r in rows if r.parent in parents]


def write_tsv(rows, stream):
    writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
    writer.writerow(Entry._fields)
    writer.writerows(rows)


def build(rows, directory):
    directory.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=directory) as temp:
        tsv = Path(temp) / "shinjigen.tsv"
        db = Path(temp) / "shinjigen.sqlite3"
        with tsv.open("w", encoding="utf-8", newline="") as f:
            write_tsv(rows, f)
        with closing(sqlite3.connect(db)) as con:
            con.executescript("""
                PRAGMA foreign_keys = ON;
                CREATE TABLE entries (
                    position INTEGER PRIMARY KEY,
                    number TEXT NOT NULL UNIQUE,
                    mj TEXT UNIQUE, ucs TEXT, glyph TEXT,
                    parent TEXT NOT NULL REFERENCES entries(number),
                    kind TEXT NOT NULL, note TEXT NOT NULL, page INTEGER NOT NULL
                );
                CREATE INDEX by_parent ON entries(parent);
                CREATE INDEX by_ucs ON entries(ucs);
                CREATE INDEX by_glyph ON entries(glyph);
                CREATE INDEX by_kind ON entries(kind);
                CREATE INDEX by_page ON entries(page);
                CREATE VIEW variants AS
                    SELECT e.*, p.glyph AS parent_glyph, p.mj AS parent_mj
                    FROM entries AS e JOIN entries AS p ON e.parent = p.number
                    WHERE e.number <> e.parent;
            """)
            with con:
                con.executemany("INSERT INTO entries VALUES (?,?,?,?,?,?,?,?,?)", (
                    (i, r.number, None if r.mj == "--------" else r.mj,
                     None if r.ucs == "-" else r.ucs, None if r.glyph == "-" else r.glyph,
                     r.parent, r.kind, r.note, r.page) for i, r in enumerate(rows, 1)
                ))
        html = Path(temp) / "shinjigen.html"
        template = (ROOT / "util" / "viewer.html.in").read_text(encoding="utf-8")
        data = json.dumps(rows, ensure_ascii=False).replace("<", r"\u003c")
        html.write_text(template.replace("/*ENTRIES*/[]", data), encoding="utf-8")
        for path in (tsv, db, html):
            path.replace(directory / path.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="全行を検査")
    commands.add_parser("build", help="build/ に HTML、TSV と SQLite を生成")
    query = commands.add_parser("find", help="検字番号・MJ文字図形名・UCS・漢字で親字と異体字を検索")
    query.add_argument("key", help="検索する値")
    query.add_argument("--note", action="store_true", help="備考の部分一致で該当行だけを表示")
    args = parser.parse_args()
    try:
        rows = load()
        if args.command == "find":
            hits = find(rows, args.key, args.note)
            write_tsv(hits, sys.stdout)
            return 0 if hits else 1
        if args.command == "build":
            build(rows, ROOT / "build")
            print("build/ に閲覧用HTML、TSV、SQLiteを生成しました")
        print(f"{len(rows):,}件、親字・新字 {sum(r.kind in HEADS for r in rows):,}件")
    except (ValueError, OSError, sqlite3.Error) as e:
        parser.error(str(e))
    return 0


if __name__ == "__main__":
    sys.exit(main())

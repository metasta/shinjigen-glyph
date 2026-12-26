"""公式の MJ文字情報一覧表 Ver.006.02 と照合する。元データは変更しない。"""

import argparse
import re
import unicodedata
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from shinjigen import load, split_note


def read_mj(path):
    # Strict Open XML。C、D、F 列の順序が変わったら誤照合を避ける。
    with ZipFile(path) as book:
        strings = ["".join(s.itertext()) for s in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        with book.open("xl/worksheets/sheet1.xml") as sheet:
            for _, row in ET.iterparse(sheet):
                if not row.tag.endswith("}row"):
                    continue
                values = {}
                for cell in row:
                    column = cell.get("r").rstrip("0123456789")
                    if column in ("C", "D", "F"):
                        value = cell.findtext("{*}v")
                        if cell.get("t") == "s":
                            value = strings[int(value)]
                        values[column] = value or ""
                row.clear()
                yield values.get("C", ""), values.get("D", ""), values.get("F", "")


def note_references(note):
    # 抜粋では半角の開き括弧の直前の字を照合する。入力者註には別の候補や部品の番号もある。
    source, comment = split_note(note)
    for glyph, mj in re.findall(r"(.[\U000E0100-\U000E01EF]?)\((MJ[0-9]+)", source):
        yield mj, glyph
    for mj in re.findall(r"MJ[0-9]+", comment):
        yield mj, None


def note_error(mj, glyph, table):
    if mj not in table:
        return "一覧表に未収録"
    if glyph is None:
        return None
    ucs, ivs = table[mj]
    if len(glyph) == 2:
        pair = "_".join(f"{ord(c):04X}" for c in glyph)
        if pair not in re.findall(r"[0-9A-F]+_[0-9A-F]+", ivs):
            return f"{glyph} の IVS {pair} が不一致"
    elif f"U+{ord(glyph):04X}" not in re.findall(r"U\+[0-9A-F]+", ucs):
        return f"{glyph} の UCS U+{ord(glyph):04X} が不一致"
    return None


def check(path):
    records = read_mj(path)
    if next(records) != ("MJ文字図形名", "対応するUCS", "実装したMoji_JohoコレクションIVS"):
        raise ValueError("一覧表の列名が Ver.006.02 と一致しません")
    table = {mj: (ucs, ivs) for mj, ucs, ivs in records}
    count = missing = compatible = errors = selectors = 0
    annotated = comments = 0
    for r in load():
        for mj, glyph in note_references(r.note):
            if glyph is None:
                comments += 1
            else:
                annotated += 1
            error = note_error(mj, glyph, table)
            if error:
                print(r.number, "備考", mj, error)
                errors += 1

        if r.mj == "--------":
            missing += 1
            continue
        count += 1
        if r.mj not in table:
            print(r.number, r.mj, "一覧表に未収録")
            errors += 1
            continue
        ucs, ivs = table[r.mj]
        codes = re.findall(r"U\+[0-9A-F]+", ucs)
        if r.ucs not in codes:
            # 比較に限り、互換漢字を統合先の符号位置と照合する。
            base = unicodedata.normalize("NFC", r.glyph[0])
            if f"U+{ord(base):04X}" in codes:
                compatible += 1
            elif (r.number, r.mj, r.ucs, ucs) == ("860", "MJ007893", "U+5373", "U+537D"):
                print("860 MJ007893 は既知の差異（表 U+5373、MJ U+537D）")
            else:
                print(r.number, r.mj, r.ucs, "MJ の対応するUCS", ucs)
                errors += 1
        if len(r.glyph) == 2:
            selectors += 1
            pair = "_".join(f"{ord(c):04X}" for c in r.glyph)
            if pair not in re.findall(r"[0-9A-F]+_[0-9A-F]+", ivs):
                print(r.number, r.mj, pair, "MJ の IVS", ivs)
                errors += 1
    print(f"照合 {count}件、うち互換漢字 {compatible}件、IVS {selectors}件")
    print(f"備考の文字と照合 {annotated}件、入力者註の番号を照合 {comments}件")
    print(f"MJ文字図形名なし {missing}件、未確認の差異 {errors}件")
    return int(errors > 0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xlsx", help="mji.00602.xlsx のパス")
    raise SystemExit(check(parser.parse_args().xlsx))

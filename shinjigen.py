"""新字源字形表の検査、検索、HTML・TSV・SQLite 出力。"""

import argparse
import csv
import json
import re
import sqlite3
import sys
import unicodedata
from contextlib import closing
from hashlib import sha256
from html import escape
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent
VERSION = (ROOT / "VERSION").read_text(encoding="ascii").strip()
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


def split_note(note):
    source, _, comment = note.partition("入力者註：")
    return source.removesuffix(";"), comment


VARIANT_TERMS = {"別体", "異体", "異形"}
CHANGE_TERMS = {"変形", "くずれ", "もとの字", "変わった形", "変わる", "変える", "省略形", "省略",
                "加える", "改める", "代用", "取り替える"}
DIRECTED_FORMS = ({"俗字", "本字", "原字", "略字", "古字", "正字", "誤字", "原形", "古い字形"}
                  | VARIANT_TERMS | CHANGE_TERMS)
RELATIONS = {"別字", "通用", "混用"} | DIRECTED_FORMS
SECTIONS = {
    "なりたち": "なりたち：", "意味": "意味：", "参考": "（参考）",
    "部首解説": "部首解説：", "熟語": "熟語：", "国": "国：",
}
KAWARI_ALTERNATIVES = ("祟、または奈", "幺、または𢆶", "大または夫")

# 限定は原則として備考の語句を使う。離れた箇所をまとめた場合は両方を照合する。
QUALIFIERS = {
    "-": (), "もと": ("もと",), "本来": ("本来",), "のち": ("のち",),
    "誤り": ("誤り変わった形",), "さらに": ("さらに変わった形",), "＝刀": ("＝刀は変わった形",),
    "え木": ("え木（＝十。",),
    "勹（ホウ）とは別": ("勹（シュン→クン）", "勹（ホウ）とは別"),
    **{phrase: (phrase,) for phrase in KAWARI_ALTERNATIVES},
    "古い形の誤写": ("の古い形を", "くずれた字形によって誤写"),
    "もとの字形": ("がもとの字形",), "熟語「騈鄰」": ("【騈鄰】",),
    "変形したものという": ("の変形したものという",), "にくづき": ("（にくづき）",),
    "巢の上部": ("巢の上部",), "巣の上部": ("巣の上部",),
    "教育漢字": ("教育漢字は",), "常用漢字": ("常用漢字は",),
    "くずれて卞の字形となった": ("がくずれて卞の字形となった",),
    "もと、古い字形の一つ": ("もと、", "古い字形の一つ"),
    "もと、古い字形と同じだった": ("もと、", "古い字形と同じだった"),
    "古くは、正字形とされたが、むしろ𠕁・冊・册と書くべきもの": (
        "古くは", "正字形とされたが、むしろ𠕁・冊・册と書くべきもの"),
    "もと、正字形とした": ("もと、", "を正字形とした"),
    "一説に、音符を巳とする形が正字": ("一説に、音符巳", "が正字という"),
    "のち、とされた": ("のちに", "古字とされた"),
    "古くから、とされている": ("古くから", "古字とされている"),
    "熟語「刀自」": ("【刀自】",),
    "教育漢字は異体字による": ("教育漢字は", "の異体字による"),
    "一説に、同じ字の異体": ("一説に、", "同じ字の異体"),
    "もと同義の異体字": ("もと同義の異体字",),
    "もと、異体字という": ("もと、", "の異体字という"),
    "異体字を借りたもの": ("の異体字を借りて",),
    "「かんむり」の意": ("「かんむり」の意",), "「はだぬぐ」の意": ("はだぬぐ意",),
    "もと、「鐓」の音はタイ": ("もと鐓（タイ）の別体字",),
    "一説に、「鵻」の音はスイ": ("一説に、鵻", "（スイ）の別体字"),
    "もと、「䱥」の読みはせい": ("䱥(MJ005976)（せい）", "もと鰶の別体字"),
    "もと、「鯯」の読みはせい": ("鯯(MJ029226)（せい）", "もと鰶の別体字"),
    "日本では、俗に略字として誤用されている": ("日本では、俗に", "略字として誤用されている"),
    "俗に略字として用いるのは誤り": ("俗に", "略字として用いるのは誤り"),
    "俗に略字として誤用されていた": ("俗に", "略字として誤用されていた"),
    "誤って略字とされている": ("誤って", "略字とされている"),
    "略字として用いられていた": ("略字として用いられていた",),
    "俗に略字として用いられていた": ("俗に", "略字として用いられていた"),
    "俗に略字として用いていた": ("俗に", "略字として用いていた"),
    "俗に略字として用いた": ("俗に", "略字として用いた"),
    "俗に略字として用いることがある": ("俗に略字として", "を用いることがある"),
    "のち、略字と考えられている": ("のち、", "略字と考えられている"),
    "教育漢字の「欠」": ("教育漢字の欠（缺の略字）",),
    "古くから俗に": ("古くから俗に",), "日本では俗に": ("日本では俗に",),
    "古くから略字として用いられていた": ("古くから", "略字として用いられていた"),
    "「はば」の意": ("①はば。",), "年齢を示す場合、俗に": ("俗に年齢を示す",),
    "「てがみ・ふだ」の意で、俗に": ("俗に簡（てがみ・ふだ）",),
    "「ふみ板、からくり」の意": ("（ふみ板、からくり）の原字",),
    "「わざおぎ」の意": ("わざおぎの原字",), "「あやうい」の意": ("あやうい意の原字",),
    "「あきる」の意の原字とされている": ("「あきる」の意の原字とされている",),
    "一説に、「めしびつ」の意": ("一説に", "（めしびつ）の原字"),
    "「まつる」の意": ("（まつる）の原字",), "「いきつく、いこう」の意": ("（いきつく、いこう）の原字",),
    "「しかばね」の意": ("（しかばね）の原字",), "「ひざかけ」の意": ("一、巿", "「ひざかけ」"),
    "一説に、「おうち、せんだん」の意": ("一説に、楝（おうち、せんだん）の原字",),
    "「かわごろも」の意": ("（かわごろも）の原字",),
    "一説に、「よなげる」の意": ("一説に", "よなげる）の原字"),
    "「ぬらす、しめる」の意": ("ぬらす、しめるの原字",),
    "「みなもと」の意": ("みなもとの意の原字",), "「うるし」の意": ("「うるし」の原字",),
    "「かき」の意": ("（かき）の原字",), "「うたがう」の意": ("うたがう意の原字",),
    "「米倉」の意": ("米倉の原字",), "「わらう」の意": ("「わらう」の原字",),
    "「こたえる」の意": ("こたえる意の原字",),
    "「糸をつなぎ合わせる」の意": ("糸をつなぎ合わせる意の原字",),
    "「むね」の意": ("むねの原字",), "「ますめ」の意": ("ますめ）の原字",),
    "「魃」の音はバツ": ("魃（バツ）の原字",), "「虺」の音はキ": ("虺（キ）の原字",),
    "「さそり」の意": ("さそりの原字",), "一説に、「くる」の意": ("一説に", "くる（来）の意の原字"),
    "「はな」の意": ("はなの原字",),
    "「房」の「まないた」の意": ("房（まないた）",),
    "もと、「荷」の「になう」の意": ("もと、荷（になう）",),
    "「強」の「つよい」の意": ("強（つよい）",),
    "一説に": ("一説に",), "一説に、「もつれる」の意": ("一説に、もつれる意",),
    "とされている": ("とされている",), "とすべきもの": ("本字とすべきもの",),
    "熟語「俗字」の用例": ("【俗字】",), "「厘」のなりたち「二」": ("二、廛の俗字",),
    "省略形": ("省略形の俗字",), "もと、省略形": ("もと、", "省略形の俗字"),
    "古くは": ("古くは",), "古くから": ("古くから",), "楷書では": ("楷書では",),
    "教育漢字は「窻」の省略形の俗字による": ("教育漢字は窻の省略形の俗字による",),
    "俗字として用いられていた": ("俗字として用いられていた",),
    "俗字として用いられたことがある": ("俗字として用いられたことがある",),
    "「亘」の意味「二」": ("二、桓に通じ用いる",),
    "「佔」の「しめる」の意で、俗に": ("しめる。俗に",),
    "「外」の音符": ("音符夕（月が夕と混用",), "熟語「否徳」": ("【否徳】",),
    "「干」の「ふせぐ」の意": ("ふせぐ意",), "誤って": ("誤って",),
    "古くから、俗に誤って": ("古くから、俗に誤って",), "周代ごろから": ("周代ごろから",),
    "「玖」の語義②": ("②九に通用",), "俗に": ("俗に",), "転じて": ("転じて",),
    "六朝ごろ以後": ("六朝ごろ以後",), "現在": ("現在",),
    "「羡」は地名（い）": ("羡(MJ020618)（い、地名）",), "説文では": ("説文では",),
    "「咯」は言い争う、また、雉の鳴く声の意": ("咯は、言い争う、また、雉の鳴く声の意",),
    "一説に、「謚」はもと、わらうさまの意": ("一説に、諡が本字", "謚はもと、わらうさまの意"),
    "「説文」以後（六朝ごろ以後は混用）": ("「説文」", "区別して以後", "六朝ごろ以後", "混用"),
}


# 「変わる」の限定は、変化前後の字と一緒に supports_kawaru で照合する。
KAWARU_QUALIFIERS = {
    "-", "のち", "さらに", "誤り", "一説に", "一説に、誤り", "のち、誤って",
    "熟語「匹雛」での説", "楷書での例", "多くの字で", "「あさ」の意に借りたのち",
    "のち、［竈の穴を除いた形］の省略形", "教育漢字", "墮の土", "変じて",
}


# 同じ関係を表す活用形や表記をまとめる。採否は各関係の照合関数で決める。
CHANGE_MARKERS = {"変わる": ("変わ", "かわる", "かわった", "変じて"), "変える": ("変え",),
                  "省略形": ("省略形", "省略体"), "省略": ("省略", "省いた"),
                  "加える": ("加え", "増した", "一線を引き"), "改める": ("改め",),
                  "代用": ("かわり", "代わり", "かわって", "代用", "かえて", "代えて", "避けて", "用いず", "字にあてた"),
                  "取り替える": ("かわりに", "かえて", "かえた")}
CHANGE_QUALIFIERS = {
    "代用": {
        "金銭証書など", "中国の公文書・証書など", "公文書・金銭証書など", "金銭証書・公文書など",
        "元の字がすたれた", "唐代・清代、玄を避けて", "金銭証書など、用いることがある",
        "熟語「辦厳」、後漢の明帝の名を避けて", "証書・公文書など、多く", "証書・公文書など、用いることがある",
        "証書類、用いることがある", "熟語「厳子」、後漢の明帝の名を避けて",
        "熟語「厳粧」「厳妝」、後漢の明帝の名を避けて", "書類・文書など", "-", "証書類、文字の改変を防ぐため",
        "清朝、用いたことがある", "のち、元の字がすたれた", "のち、たまもの・よろこぶ意", "のち、「かける」の意",
        "たねまく意", "誤り", "のち、「うるし」の意", "公文書など", "秦の始皇帝が用いさせたという",
        "熟語「老厳」、後漢の明帝の名を避けて", "熟語「茂才」、後漢の光武帝の名を避けて", "のち、部首として",
        "のち、部首として多く用いる",
    },
    "取り替える": {
        "常用漢字の音符", "さらに、音符を叟に", "音符を加える", "音符", "のち、音符", "俗字",
    },
    "変わる": KAWARU_QUALIFIERS,
    "改める": {"のち", "のち、省略形", "旧字", "常用漢字", "楷書", "音符", "意符",
              "意符を舍に", "音符を束に", "鳳の"},
    "省略形": {
        "-", "ちゃの意", "もと", "もと、俗字", "一説に", "一説に、省略体", "俗に",
        "俗字", "古くは", "常用漢字", "常用漢字、もと別字", "常用漢字、俗字", "教育漢字",
        "教育漢字、俗字", "楷書ではおおむね", "楷書で偏になるとき", "部首として", "音符の別解",
    },
    "省略": {
        "-", "さらに", "のち", "のち、又を省く", "のち、重複の記号", "一説に、別解あり",
        "偏になるとき", "偏になるとき、俗に", "常用漢字、一点", "常用漢字ではさらに",
        "文字の一部になるとき", "楷書で偏になるとき", "水を省く", "熟語「欠画」",
        "目にあたる部分の一画", "請う意", "音符",
    },
    "変える": {"-", "少し", "一部", "一説に", "無の略字", "のち"},
}


class Relation(NamedTuple):
    subject: str
    subject_glyph: str
    relation: str
    object: str
    object_glyph: str
    qualifier: str
    source_number: str
    section: str
    page: int
    evidence: str


def supports_kawari(body, source, a, ga, gb, qualifier):
    # 「武」などの別説に先立つ説明を分ける。「開」では「一説に」の直後に読点がない。
    main, _, alternative = body.partition("一説に")
    alternative = alternative.removeprefix("、")
    if qualifier == "一説に":
        return ((a == source and alternative.startswith(f"{gb}の変わった形という"))
                or alternative.startswith(f"{gb}の変わった形の{ga}）")
                or f"{gb}（{ga}は変わった形）" in alternative
                or f"{gb}（{ga}は変わった形。" in alternative)
    body = main
    if qualifier == "勹（ホウ）とは別":
        return (gb == "勹（シュン）"
                and f"勹（シュン→クン）（勹（ホウ）とは別。{ga}は変わった形）" in body)
    if qualifier == "＝刀":
        return f"{gb}（{ga}＝刀は変わった形" in body
    # 「款」「畜」「矩」では、元の形が二通りあることを両方の行に残す。
    for candidates in KAWARI_ALTERNATIVES:
        if candidates + "（" in body:
            return (qualifier == candidates and gb in re.split("、?または", candidates)
                    and f"{candidates}（{ga}は変わった形" in body)
    if qualifier == "え木":
        return ga in {"甲", "𠂇"} and f"え木（＝{gb}。甲・𠂇は変わった形）" in body
    if qualifier not in {"-", "誤り", "さらに"}:
        return False
    # 「骨の誤り変わった形の車」など。直後の字だけを取り、「邢」の中黒は二字に分ける。
    modifier = "" if qualifier == "-" else qualifier
    prefix = re.escape(gb) + "の" + modifier + "変わった形の"
    for names in re.findall(prefix + r"([^（）。、]+?)(?:とから成る|[。）])", body):
        if ga in names.split("・"):
            return True
    if qualifier == "誤り" and f"{ga}（{gb}の誤り変わった形" in body:
        return True
    if qualifier == "-":
        # 「殺」では括弧の前の図が変化後の形。括弧内の二つ目の図が㣇に当たる。
        if re.search(re.escape(ga) + r"（＝［[^］]+］。［[^］]+］＝" + re.escape(gb) + "の変わった形）", body):
            return True
        if (f"{ga}は{gb}の変わった形" in body or f"{ga}（{gb}の変わった形" in body
                or f"{ga}はその［＝{gb}の］変わった形" in body
                or f"（＝{gb}。{ga}はその変わった形）" in body):
            return True

    # B（Aはその変わった形）。途中の説明は同じ括弧内に限る。
    # 「孰」の二組を混同せず、「咅」では中間の形を次の変化の起点にする。
    ending = "は、?(?:その)?" + modifier + "変わった形"
    # 「觱」「豋」では「その」が最初の「もと、…と書いた」を受ける。
    if a == source and body.startswith(f"もと、{gb}と書いた。"):
        return f"{ga}はその{modifier}変わった形。" in body
    # 「復」など、図と変化後の形を同じ括弧の中に並べる例。
    separator = r"（(?:[^（）。]*[。、]|［中略］(?:。彫刻刀の原字。)?)?"
    if gb.startswith("［"):
        separator = "(?:" + separator + "|。)"
    # 「敷」の「旉」二形や「盍」の「太・去」は一つずつ照合する。
    # 「肄」「肆」「袁」「轍」で元の字に添えた紙面との相違を読み飛ばす。
    pattern = re.escape(gb) + r"(?:［紙面では[^］]+］)?" + separator + r"([^（）。、]+?)" + ending
    return any(ga in names.split("・") for names in re.findall(pattern, body))


def supports_substitution(part, a, ga, gb, source, q):
    body = re.sub(r"\(MJ[0-9]{6}\)", "", part)
    # 証書の例では「十のかわりに、多く什・拾を用いる」のような列挙を分ける。
    if "証書" in body or "公文書" in body or body.startswith("書類・文書"):
        context, _, condition = q.partition("、")
        if not re.match(re.escape(context.replace("中国の", "中国で")) + "(?:に|で)", body):
            return False
        if condition != next((term for term in ("用いることがある", "文字の改変を防ぐため", "多く")
                              if term in body), ""):
            return False
        pattern = re.escape(gb) + r"の(?:かわり|代わり)に、?(?:多く)?([^、。]*?)(?:の字)?を用い"
        match = re.search(pattern, body)
        if match:
            return ga in match[1].split("・")
        return a == source and (f"{gb}にかえて用いる" in body or f"{gb}のかわりに用いる" in body)
    if q.startswith("熟語「"):
        label, _, reason = q.partition("、")
        titles = label[2:].replace("「", "【").replace("」", "】").removesuffix("】")
        if not body.startswith(titles):
            return False
        if reason == "後漢の光武帝の名を避けて":
            return f"光武帝劉秀のいみ名の{gb}を避けて{ga}才と改めた" in body
        if reason != "後漢の明帝の名を避けて" or "明帝" not in body:
            return False
        return any(s in body for s in (
            f"{gb}の字を避けて{ga}といった", f"{gb}を避けて{ga}という",
            f"{gb}、またはその同音の字を用いず、{ga}の字を用いた",
            f"名が{gb}であるので、それを避けて{ga}の字を代用"))
    if q == "のち、元の字がすたれた":
        return re.search(re.escape(gb) + "[がは]すたれ、かわりに" + re.escape(ga), body) is not None
    if q == "元の字がすたれた":
        return f"{gb}はすたれ、{ga}が" in body and "にかわって用いられ" in body
    if q == "誤り":
        return f"{gb}のかわりに{ga}を用いるのは誤り" in body
    if q == "唐代・清代、玄を避けて":
        return f"唐代、清代には、{gb}をさけて{ga}をこれに代用" in body
    if q == "秦の始皇帝が用いさせたという":
        return "秦の始皇帝" in body and f"{gb}にかえて{ga}を用いさせた" in body
    if q == "のち、部首として":
        return f"のち{gb}にかえて、{ga}を部首にして" in body
    if q == "のち、部首として多く用いる":
        return f"{gb}が鳥に関する部首" in body and f"かわって{ga}が多く用いられる" in body
    if a != source:
        return False
    if q == "のち、たまもの・よろこぶ意":
        return body.startswith(f"もと、{gb}") and "のちこれに代えて、" in body and f"{ga}で、たまもの" in body
    if q == "のち、「かける」の意":
        return f"のち、{gb}が行政区域の意" in body and f"これにかえて{ga}を「かける」意" in body
    patterns = {
        "-": (f"{gb}にかえて、里を音符とし", f"{gb}の字にあてた"),
        "清朝、用いたことがある": (f"清朝で同音の{gb}の代用字としたことがある",),
        "たねまく意": (f"{gb}にかわって、たねまく意",),
        "のち、「うるし」の意": (f"のち、{gb}に代えて、「うるし」の意",),
    }.get(q, ())
    return any(s in body for s in patterns)


def supports_replacement(part, ga, gb, q):
    body = re.sub(r"\(MJ[0-9]{6}\)", "", part)
    if q == "のち、音符":
        match = re.search(r"のち、" + re.escape(gb) + r"にかえて、?([^、。]+)を音符と", body)
        return match is not None and ga in match[1].split("または")
    return {
        "常用漢字の音符": f"常用漢字は{gb}のかわりに{ga}を音符と",
        "さらに、音符を叟に": f"さらに［本字{gb}の］音符を叟にかえて{ga}とした",
        "音符を加える": f"{gb}にかえて音符{ga}を加えた",
        "音符": f"{gb}にかえて{ga}を音符とし",
        "俗字": f"俗字で、{gb}を{ga}にかえた",
    }[q] in body


def supports_addition(part, source, a, ga, b, gb, qualifier, index):
    body = re.sub(r"\(MJ[0-9]{6}\)", "", part)
    if "一画を増した" in body:
        return (a == source and qualifier == "常用漢字、一画"
                and f"常用漢字は古字{gb}に一画を増した" in body)
    if "一線を引き" in body:
        return a == source and qualifier == "上方に、一線" and f"{gb}の上方に一線を引き" in body
    position, _, component = qualifier.rpartition("、")
    if (ga == gb or not re.fullmatch(r".[\U000E0100-\U000E01EF]?", component) and component not in {
            "一線", "二線", "一点", "点二つ", "手（扌）", "子と止", "皿と竹", "口または日",
            "「今」の省略形", "田のくぎりの意の画", "［從から从を除いた形］"}):
        return False
    if position not in {"", "のち", "さらに", "のちさらに", "さらに誤って", "俗に", "上部に", "足に"}:
        return False
    if position and position not in body.replace("、", ""):
        if position != "さらに誤って" or "さらに音符井を誤って" not in body:
            return False
    # 「耜」と「藝」では、加える部品によって結果も変わる。
    if "耒（または木）を増し加え" in body:
        return gb == "㠯" and (ga, qualifier) in {("耜", "耒"), ("㭒", "木")}
    if "艸または芸（くさぎる）を増し加え" in body:
        return gb == "埶" and (ga, qualifier) in {("藝", "のち、芸"), ("蓺", "のち、艸")}

    # 元の形は「加え」の前にある。見出し自体を指す「帀」などもある。
    phrase = {"点二つ": "点を二つ", "皿と竹": "皿と竹とを",
              "「今」の省略形": "「今」の省略形を音符として"}.get(component)
    pattern = re.escape(phrase) if phrase else re.escape(component) + r"」?(?:（[^（）]*）)?を(?:誤って)?"
    match = re.search(pattern + "(?:増し)?加え", body)
    if not match:
        return False
    if b == source:
        return body[match.end():].startswith((f"て{ga}とした", f"て{ga}の字ができた", f"た{ga}が、"))
    if gb not in body[:match.start()]:
        return False
    if a == source:
        if index[a].kind == "新字" and (body.startswith("旧字は") or gb in {"兌", "彔", "𣏟"}):
            return False
        return True
    if a != "-" and index[a].parent == index[source].parent and index[a].kind == "旧字":
        return ("旧字は" in body or (gb == "兌" and ga in {"悅", "說"})
                or (gb == "彔" and ga == "祿") or (gb == "𣏟" and "常用漢字麻" in body))
    return (body[match.end():].startswith(("て" + ga, "た" + ga))
            or body.startswith((f"{ga}が本字。", f"もと、{ga}と書いた")))


def supports_revision(part, source, ga, gb, q, index):
    body = re.sub(r"\(MJ[0-9]{6}\)", "", part)
    if q == "意符を舍に":
        return f"{ga}は、{gb}の意符を舍（家屋）に改め" in body
    if q == "音符を束に":
        return ga == index[source].glyph and f"{gb}の俗字。{gb}の音符を束に改め" in body
    if q in {"音符", "意符"}:
        return f"{q}{gb}" in body and f"{q}を{ga}に改め" in body
    if q == "常用漢字":
        return "常用漢字" in body and (
            f"{gb}を{ga}に改め" in body or f"{gb}を{ga}の形に改め" in body
            or f"{gb}（常用漢字は{ga}の形に改め" in body
            or (f"意符を{gb}（家屋）" in body and f"さらに{ga}の字形に改め" in body))
    if q == "のち、省略形":
        return f"{gb}を追（［追の古い形］）、またその省略形の{ga}に改め" in body
    if q == "のち":
        return "のち" in body and (
            f"{gb}を{ga}に改め" in body or f"{gb}を{ga}（［追の古い形］）" in body
            or f"もと{gb}と書き、のちに{ga}に改め" in body
            or (ga == index[source].glyph and f"もと、{gb}と書いた。のち、韋と、音符犮" in body))
    return q in body and f"{gb}を{ga}に改め" in body


def supports_short_form(part, source, a, ga, b, gb, q, index):
    # 同形の「麻」「繭」、一つの説明に新旧が並ぶ「朝」を先に区別する。
    if ga == gb:
        if a == "-" or b == "-":
            return False
        if q == "常用漢字":
            return (a == source == index[b].parent and index[b].kind == "旧字"
                    and f"常用漢字はその［＝旧字{gb}の］省略形" in part)
        return q == "-" and f"{gb}({index[b].mj})（{ga}({index[a].mj})は省略形" in part
    body = re.sub(r"\(MJ[0-9]{6}\)", "", part)
    x, y = re.sub(r"\(MJ[0-9]{6}\)", "", ga), gb
    if "はともにその" in body:
        return (q == "-" and a != "-" and f"{ga}({index[a].mj})" in part
                and f"はともにその［＝{y}の］省略形" in body)
    if q == "古くは":
        return ("古くは" in body and
                ((a == "3423" and f"{y}の省略形月［内側の横画二本は右の縦画に接する］" in body)
                 or (x == "［月の内側を二点にした形］" and f"{y}の省略形月［内側は右下がりの二画］" in body)))
    if q == "楷書で偏になるとき":
        return b == source and "楷書" in body and f"偏になると、省略形{x}" in body.replace("省略形の", "省略形")
    if q == "楷書ではおおむね":
        return f"［{y}部］" in body and f"楷書ではおおむね省略形の{x}" in body
    if q == "部首として":
        return f"部首としての{x}は{y}の省略形" in body
    if q == "ちゃの意":
        return f"{y}と区別して、ちゃにはもっぱら省略形の{x}" in body
    if q == "一説に、省略体":
        return f"一説に、{y}の省略体の{x}" in body
    if q == "音符の別解":
        return f"音符は{x}、または{y}の省略形の{x}" in body or f"音符は{y}の省略形の{x}、または{x}" in body
    if q == "もと":
        return f"もと{y}の省略形であった{x}" in body or (a == source and f"もと、{y}の省略形。" in body)
    if q == "俗に":
        return f"俗にその［＝{y}の］省略形として{x}" in body
    if q == "常用漢字、もと別字":
        return a == source and f"常用漢字は、もと別字であるが、{y}の省略形として" in body
    if q in {"俗字", "もと、俗字"}:
        return a == source and (body.startswith("もと、") == q.startswith("もと")) and (
            f"{y}の省略形の俗字" in body or f"{x}はその［＝{y}の］省略形の俗字" in body)
    if q.startswith(("教育漢字", "常用漢字")):
        label, _, suffix = q.partition("、")
        return (a == index[source].parent and label + "は" in body
                and (f"{y}の省略形" in body or f"その［＝旧字{y}の］省略形" in body)
                and ("省略形の俗字" in body) == bool(suffix))

    # 一説に続く説と、その手前の説明を分ける。「耿」は前後に一組ずつある。
    if q == "一説に":
        body = body.partition("一説に")[2]
    elif q == "-":
        body = body.partition("一説に")[0]
    else:
        return False
    if x == "［月の内側を二点にした形］":
        return f"「月」は意符「{y}」の省略形" in body
    label = index[source].glyph
    if x == f"［{label}の上部］" and f"「{label}」の上部は" in body:
        return f"{y}の省略形" in body
    if body.startswith(f"{x}は、帚（ほうき）を手に持つさまを示す{y}の省略形"):
        return True
    if ("古くは肉の省略形" in body or "部首としての" in body or "省略形の俗字" in body
            or (body.startswith("（形声。音符は") and "または" in body)):
        return False
    # Bの省略形のA、A（Bの省略形）、B（Aはその省略形）。
    if any(s in body for s in (f"{y}の省略形の{x}", f"{y}の省略形{x}", f"{x}は{y}の省略形",
                               f"{x}（{y}の省略形", f"{x}、{y}の省略形", f"{x}はその［＝{y}の］省略形")):
        return True
    for clause in re.findall(re.escape(y) + r"(?:［[^］]+］)?（([^（）]*)", body):
        if x.startswith("［") and f"{x}は省略形" in clause:
            return True
        if any(x in group.split("・") for group in re.findall(r"([^。、]+?)は(?:その)?省略形", clause)):
            return True
    if a == source and (f"天まどの象形。{y}の省略形" in body
                        or body.startswith(y) and f"{x}󠄂はその省略形" in body):
        return True
    if b == source and f"。{x}はその省略形。これを部首" in body:
        return True
    # 二つの元の形、または二つの省略形を中黒で列挙した例。
    if f"{x}（流・汓の省略形" in body and y in ("流", "汓"):
        return True
    if f"もと、{y}と書いた" in body and "衞・衛はその省略形" in body and x in ("衞", "衛"):
        return True
    return any(s in body for s in (
        f"{x}（［中略］{y}の省略形", f"{x}（のむ。{y}の省略形", f"{x}は音符で、{y}の省略形",
        f"{y}（［追の古い形］）、またその省略形の{x}", f"{y}＝散の省略形の{x}", f"{y}＝票の省略形の{x}",
        f"{y}（もと、入と工とから成る。会意。よくできている意）の省略形の{x}",
        f"{y}、またその省略形{x}", f"{y}。会意。二つの糸により、糸をつむぐ、ふやす意。{x}は省略形",
        f"{y}（ヒ→キ）［中略］の省略形の{x}", f"{x}（{y}（カウ→リュウ）の省略形",
    )) or (body.startswith(f"もと、{y}と書いた") and f"{x}（［もとの字］の省略形" in body)


def supports_omission(part, source, a, ga, b, gb, q, index):
    body = re.sub(r"\(MJ[0-9]{6}\)", "", part)
    if q == "常用漢字、一点":
        return (b != "-" and source == a == index[b].parent and index[b].kind == "旧字" and "常用漢字は旧字の一点を省いた" in body)
    if q == "のち、重複の記号":
        return f"重複の記号の{gb}（のち省略して、{ga}となる" in body
    if q == "熟語「欠画」":
        return body.startswith("【欠（缺）画（畫）】") and f"{gb}は{ga}" in body and "字画を省略" in body
    if q == "さらに":
        return f"省略されて{gb}、さらに{ga}となった" in body
    if q == "のち":
        return (f"{gb}と書き、のち、省略して{ga}と書く" in body
                or f"{gb}と書き、" in body and f"のち省略して{ga}と書く" in body)
    if q == "のち、又を省く":
        return a == source and f"{gb}と書いた" in body and "のち、又を省いた" in body
    if q == "目にあたる部分の一画":
        return a == source and f"{gb}の字の目にあたる部分の一画を省いた" in body
    if q == "音符":
        return f"音符［{gb}］を{ga}に省略した" in body
    if q == "一説に、別解あり":
        return "一説に" in body and f"{ga}は{gb}の省略、または" in body
    if q == "常用漢字ではさらに":
        return f"省略形の{gb}を用い、常用漢字ではさらに省略して{ga}" in body
    if b != source:
        return q == "-" and f"加えた{gb}ができ、それが省略されて{ga}" in body
    if q == "-":
        return ((a != "-" and f"{ga}({index[a].mj})" in part and "省略して月・月と書く" in body)
                or f"{gb}にかわった。また、省略して{ga}とも書く" in body)
    if q == "文字の一部になるとき":
        return ga == "［月の内側を二点にした形］" and f"{gb}は、文字の一部になると省略して月" in body
    return any(s in body for s in {
        "楷書で偏になるとき": [f"偏になると楷書きでは、省略して、{ga}の形"],
        "偏になるとき": [f"文字の偏になると、省略して{ga}"],
        "偏になるとき、俗に": [f"偏になると、俗に省略して{ga}"],
        "水を省く": [f"水を省略した{ga}と区別"],
        "請う意": [f"請う意に用い、省略して{ga}と書く"],
    }.get(q, ()))


def supports_kawaru(body, source, a, ga, b, gb, qualifier):
    if qualifier == "変じて":
        return b == source and body.startswith(f"変じて{ga}の字形になり")
    if qualifier == "のち" and f"もと、{gb}（" in body and f"とから成る{ga}にかわった" in body:
        return True
    if qualifier == "-" and f"{gb}（{ga}の形にかわる）" in body:
        return True
    # 変化後がA、変化前がB。「変わった形」は supports_kawari で別に扱う。
    if qualifier == "-":
        return f"{gb}が、ものみ、諸侯の意を表わした。この字形が変わって{ga}となり" in body
    if qualifier == "一説に":
        return a == source and f"一説に{gb}の字形の変わったものという" in body
    if qualifier == "一説に、誤り":
        return a == source and f"一説に、{gb}（はき出してまたかむ）の誤り変わった字という" in body
    if qualifier == "誤り":
        return f"{gb}の字形が誤り変わった{ga}（" in body
    if qualifier == "さらに":
        return (f"音符{gb}を加え、さらにそれが一線{ga}に変わって" in body
                or f"{gb}に変わり、さらに{ga}の字形となった" in body
                or f"さらに音符{gb}が{ga}に変わった" in body)
    if qualifier == "熟語「匹雛」での説":
        return body.startswith("【匹雛】") and f"{gb}に誤られ、また{ga}に変わったものという" in body
    if qualifier == "楷書での例":
        return f"楷書には、{gb}が{ga}の字形に変わったものが少なくない" in body
    if qualifier == "多くの字で":
        return f"{gb}の字形が{ga}（人体、尻）に変わっているものが多い" in body
    if qualifier == "「あさ」の意に借りたのち":
        return (f"のち{gb}（" in body and "を借りて、「あさ」の意に用い、さらにまた、" in body
                and f"とから成る{ga}に変わった" in body)
    if qualifier == "教育漢字":
        return f"音符{gb}（" in body and f"教育漢字は音符が{ga}の形に変わった" in body
    if qualifier == "墮の土":
        return f"墮（堕の旧字体）の{gb}が{ga}に変わった俗字" in body
    if qualifier == "のち、［竈の穴を除いた形］の省略形":
        return f"{gb}（のち、［竈の穴を除いた形］、またその省略形{ga}に変わる" in body

    # 「射」「廷」「般」では末尾の「変わった」が二組にかかる。
    if qualifier in {"のち", "のち、誤って"}:
        prefix = "のち、誤って、" if qualifier == "のち、誤って" else "のち、?"
        for pairs in re.findall(prefix + r"([^、。]+に、[^、。]+に)変わった", body):
            if any(pair in (f"{gb}が{ga}に", f"{gb}が{ga}の字形に", f"{gb}が音符の{ga}に")
                   for pair in pairs.split("、")):
                return True
    if qualifier == "のち、誤って":
        return (f"のち、{gb}が{ga}に誤り変わった" in body
                or (f"もと、{gb}が本字" in body
                    and f"のちに誤って、糸と、音符敏とから成る{ga}の字形に変わった" in body))
    if qualifier != "のち":
        return False

    # 「倉」「竈」「盡」の変化後の二形をそれぞれ照合する。
    if f"のちに{gb}が戸（戶）に変わった" in body:
        return ga in ("戸", "戶")
    if f"{gb}（のち、［竈の穴を除いた形］、またその省略形" in body:
        return ga == "［竈の穴を除いた形］"
    for names in re.findall(re.escape(gb) + r"（のち、音符([^（）]+)に変わる）", body):
        if ga in names.split("・"):
            return True
    if ((f"もと、{gb}と書いた。" in body and f"のち、{ga}の字形に変わった" in body)
            or f"{gb}（会意。欠と水とから成る）と書いたが、のち、形声の{ga}に変わった" in body
            or (f"会意の{gb}で、" in body and f"とから成る形声字の{ga}に変わった" in body)
            or f"のち［齅の］{gb}が{ga}に変わった" in body):
        return True
    # B（説明。のち、Aに変わる）。ほかの部品の括弧にまたがらない。
    return bool(re.search(re.escape(gb) + r"（(?:[^（）]*。)?のち、?" + re.escape(ga)
                          + r"(?:の形)?に変わ(?:る|った)[。）]", body))


def supports_change(part, source, a, ga, kind, b, gb, qualifier):
    body = re.sub(r"\(MJ[0-9]{6}\)", "", part)
    if kind == "変わる":
        return supports_kawaru(body, source, a, ga, b, gb, qualifier)
    if kind == "変える":
        if qualifier == "のち":
            return f"のちに{gb}を音符{ga}に変えた" in body
        if a != source:
            return False
        return any(phrase in body for phrase in {
            "-": [f"省略形{gb}の字形を変えたもの"],
            "少し": [f"{gb}から字形を少し変えて、{ga}の字", f"{gb}（まつ）の字形を少し変えて"],
            "一部": [f"{gb}の字形の一部を変え", f"{gb}の字の一部を変え"],
            "一説に": [f"一説に、{gb}の字形を変えて転用したものという"],
            "無の略字": [f"{gb}の字形を変えて無の略字とした"],
        }[qualifier])
    if kind == "変わった形":
        return supports_kawari(body, source, a, ga, gb, qualifier)
    if kind == "もとの字":
        if qualifier == "もとの字形":
            return b == source and ga + "がもとの字形" in body
        return qualifier == "熟語「騈鄰」" and f"{ga}は、{gb}のもとの字。" in body
    if kind == "くずれ":
        if qualifier == "古い形の誤写":
            return a == source and f"{gb}の古い形を、くずれた字形によって誤写" in body
        return qualifier == "-" and f"{gb}がくずれて{ga}の字形となった" in body

    # 「亂」の右側に関する二説。「乾」の別説にある「人の変形」は相手が明記されない。
    if qualifier == "一説に":
        return (f"右側の「{ga}」は" in body
                and (f"一説に、{gb}の変形" in body or f"一説に、{gb}（つみ）の変形" in body))
    if qualifier in {"巢の上部", "巣の上部"}:
        return f"{ga}は{qualifier}" in body and f"甾・畄は{gb}の変形" in body
    if qualifier == "にくづき":
        return a == source and f"{gb}の変形{ga}（にくづき）" in body
    if qualifier == "変形したものという":
        return a == source and f"{gb}（国訓、さて）の字形の変形したものという" in body
    if qualifier in {"教育漢字", "常用漢字"}:
        return a == source and body.startswith(qualifier + "は") and gb + "の変形による" in body
    if qualifier != "-":
        return False
    return ((a == source and f"象形{gb}の変形。" in body)
            or f"{gb}（{ga}はその変形" in body
            or f"{gb}（＝矩。さしがね）の変形{ga}" in body
            or f"{gb}の変形は{ga}と書いて" in body)


def supports_genkei(part, source, a, ga, b, gb, qualifier):
    body = re.sub(r"\(MJ[0-9]{6}\)", "", part)
    if qualifier != ("一説に" if "一説に" in body else "-"):
        return False
    # 「匕」では、底本の説明そのものを角括弧で囲んで字形の代わりに使う。
    if b == source and ga.startswith("［"):
        return f"原形は{ga[1:-1]}で" in body
    if b == source and ga + "が原形" in body:
        return True
    if a == source and f"{ga}は一説に、{gb}の原形" in body:
        return True
    # 「延」の意符は㢟で、その原形が𢓊。「延」自体の原形ではない。
    if f"{gb}（原形は{ga}。" in body:
        return True
    # 「翊・翌の原形」のように相手を列挙した場合。単なる「原形参照」は除く。
    for names in re.findall(re.escape(ga) + r"（([^（）]+?)の原形[。）]", body):
        if gb in names.split("・"):
            return True
    return False


def supports_old_form(part, source, a, ga, gb, qualifier):
    if qualifier == "くずれて卞の字形となった":
        return ga.startswith("［") and f"{gb}の古い字形{ga}がくずれて" in part
    # 「臾」のように誤って同じ字形とした例や、図の補足だけの例は含めない。
    return (a == source and qualifier in {"もと、古い字形の一つ", "もと、古い字形と同じだった"}
            and part.startswith(qualifier.replace("古い字形", gb + "の古い字形")))


def supports_seiji(part, source, a, ga, b, qualifier, index):
    # 「正字形」は見出しに対する従来の扱い。底本が推す書き方とは区別する。
    body = re.sub(r"\(MJ[0-9]{6}\)", "", part)
    if "正字形" in body:
        return b == source and (
            (f"古くは{ga}が正字形とされたが" in body and qualifier.startswith("古くは、正字形"))
            or (f"もと、{ga}を正字形とした" in body and qualifier == "もと、正字形とした"))
    return (qualifier == "一説に、音符を巳とする形が正字" and a == source and index[a].kind == "旧字"
            and b == index[a].parent and "音符己" in split_note(index[b].note)[0])


def supports_goji(part, source, a, ga, b, gb, qualifier):
    body = re.sub(r"\(MJ[0-9]{6}\)", "", part)
    # 参考欄の「咜は誤字」は見出しの「咤」を相手に取る。
    if ga + "は誤字" in body:
        return b == source and qualifier == "-"
    # 「常用漢字は誤字による」だけでは相手を特定できない。
    return (a == source and gb + "の誤字" in body
            and qualifier == ("もと" if "もと、" + gb + "の誤字" in body else "-"))


def supports_koji(part, source, a, ga, b, gb, qualifier, index):
    # 「筮」の角括弧には字形の説明が二つある。「巫」の古字は後者だけ。
    if f"{gb}（{ga}は古字" in part:
        return qualifier == "-"
    body = re.sub(r"\(MJ[0-9]{6}\)|［[^］]*］", "", part)
    if body.startswith(f"古字{ga}は"):
        # 「古字庿は」の相手は、見出しで庿を古字として掲げる親字「廟」。
        return (a == source and index[a].kind == "古字" and b == index[a].parent
                and qualifier == "-")
    if gb + "の古字" not in body:
        return False
    if "の古字である" in body:
        return qualifier == "熟語「刀自」" and f"{gb}の古字である{ga}" in body
    if "が独立して" in body:
        return qualifier == "のち、とされた" and f"{ga}が独立して{gb}の古字" in body
    if "古字とされている" in body:
        return qualifier == "古くから、とされている" and f"{ga}が{gb}の古字" in body
    # 「臤（堅の原字。一説に賢の古字とも…）」などは括弧の直前の部品が主語。
    if "一説に" in body:
        return qualifier == "一説に" and f"{ga}（" in body and f"一説に{gb}の古字" in body
    if f"（{gb}の古字" in body:
        return qualifier == "-" and f"{ga}（{gb}の古字" in body
    return a == source and qualifier == ("もと" if "もと、" in body else "-")


def supports_honji(part, source, a, ga, b, gb, qualifier, index):
    # ［本字の左側］など、入力者が補った語は底本の根拠にしない。
    body = re.sub(r"［[^］]*］", "", part)
    if "本字" not in body:
        return False
    # 「羴」のように、同じ欄で従来の扱いと底本の提案を対比する場合。
    if "本字とすべきもの" in body:
        return (qualifier in {"とされている", "とすべきもの"}
                and ga in body and gb + "の本字" + qualifier in body)
    if "本字とされている" in body and qualifier != "とされている":
        return False
    if "一説に" in body and not qualifier.startswith("一説に"):
        return False
    if a == source and index[a].kind == "本字":
        # 「宂が本字」など、対象の字を省いた記述。新旧の区別があれば旧字を取る。
        return (ga in body and b != "-" and index[b].parent == index[a].parent
                and index[b].kind in {"親字", "旧字"})
    if a == source:
        return gb in body and "の本字" in body
    if ga not in body:
        return False
    if b == source:
        return any(word in body for word in ("が本字", "本字は", "本字" + ga))
    # 新字の備考に旧字の本字を挙げる場合（「厳」「堕」「艶」「闘」）。
    return (b != "-" and index[b].kind == "旧字" and index[b].parent == source
            and (gb in body or "旧字" in body or "省略形" in body))


def supports_zokuji(part, source, a, ga, b, gb, index):
    # 「教育漢字は俗字による」だけでは、旧字との関係を推定しない。
    if "俗字による" in part:
        return a == source and gb + "の省略形の俗字による" in part
    if "の省略形による" in part and "の俗字" not in part:
        return False
    if part.startswith("【俗字】"):
        # 「冰・怪・鄰を氷・恠・隣と書く」では、列挙順を対応させる。
        example = re.search(r"([^。］]+)を([^。]+)と書く", part)
        if not example:
            return False
        originals, variants = (group.split("・") for group in example.groups())
        return len(originals) == len(variants) and (gb, ga) in zip(originals, variants)
    if part.startswith("旧字は") and index[source].kind == "新字":
        if a == "-" or index[a].parent != source or index[a].kind != "旧字":
            return False
        source = a
    if source not in (a, b) and gb + "の俗字" not in part:
        return False
    # 「俗字の囯に点を加えた」などの説明は、国を囯の俗字とはしていない。
    if a == source and "俗字の" + gb in part:
        return False
    if b == source and re.search(re.escape(ga) + r"(?:\(MJ[0-9]{6}\))?の俗字", part):
        return False
    if a != source and ga not in part:
        return False
    if b != source and gb not in part:
        return False
    if ga == gb:
        # 「呈」「舌」は同じ文字の別の字形。俗字の直前のMJ番号で区別する。
        return b != "-" and f"({index[b].mj})の俗字" in part
    return True


def supports_variant(part, source, a, ga, kind, b, gb, qualifier):
    # 用語の定義や、入力者が補った［村は、もと、杶の別体字…］は出典にしない。
    if part.startswith("【") or kind not in re.sub(r"［[^］]*］", "", part):
        return False
    body = re.sub(r"\(MJ[0-9]{6}\)", "", part)
    before = body.split(kind, 1)[0]
    if ("一説に" in before.rsplit("。", 1)[-1]) != qualifier.startswith("一説に"):
        return False
    if kind == "異形" and qualifier not in {"-", "一説に"}:
        return False
    if "同じ字の異体" in body or "同義の異体" in body:
        # 二字を対等に述べる「最と冣」「雁と鴈」は紙面の順に置く。
        return (kind == "異体" and ga + "と" + gb + "とは" in body
                and qualifier in {"一説に、同じ字の異体", "もと同義の異体字"})
    if "その異体字" in body:
        return (kind == "異体" and gb + "（" in body
                and "が本字、" + ga + "はその異体字" in body)
    if "の異体字による" in body and qualifier != "教育漢字は異体字による":
        return False
    if "の異体字を借りて" in body and qualifier != "異体字を借りたもの":
        return False
    # 「厔（室の異体字）」などの主語は見出しではなく括弧の直前の部品。
    if "（" + gb + "の" + kind in body:
        return ga + "（" + gb + "の" + kind in body
    if b == source:
        # 参考欄の「羇は、羈の別体字」「䱥（せい）・鯯（せい）はもと鰶の別体字」。
        return (ga + "は、" + gb + "の" + kind in body
                or (ga + "（せい）" in body and "はもと" + gb + "の" + kind in body
                    and ga in qualifier))
    return a == source and bool(re.search(re.escape(gb) + r"(?:（[^）]*）)?の" + kind, body))


def supports_ryakuji(part, source, a, ga, b, gb, qualifier):
    # 誤用や誤認を、無条件の略字として表示しない。
    if any(term in part and term not in qualifier for term in ("誤用", "誤り", "誤って")):
        return False
    if "略字と考えられている" in part and "略字と考えられている" not in qualifier:
        return False
    if "の変形による" in part:
        # 6625「与」の見出しは略字を変形したもの。変形前の字形を使う。
        return a == "-" and gb + "の略字として用いられていた" + ga + "の変形" in part
    if part.startswith("【"):
        # 「伸欠」の本文で略字と明記されたのは教育漢字の「欠」。
        return qualifier == "教育漢字の「欠」" and f"教育漢字の{ga}（{gb}の略字）" in part
    if b == source:
        # 「葯を略字として」「略字として貢を」や、相手の項目での誤用の指摘。
        return (ga + "を略字として" in part or "略字として" + ga + "を" in part
                or ga + "は別字。俗に" + gb + "の略字" in part)
    # 「雁・鴈・歴・暦の略字」「簡（てがみ・ふだ）の略字」など。
    return a == source and bool(re.search(re.escape(gb) + r"(?:・.)*(?:（[^）]*）)?の略字", part))


def supports_genji(part, source, a, ga, b, gb, qualifier, index):
    # 「旧字は」で始まる新字の備考では、原字に当たるのは旧字。
    if part.startswith("旧字は") and index[source].kind == "新字":
        if a == "-" or index[a].kind != "旧字" or index[a].parent != source:
            return False
        source = a
    # 「戠（膱の原字）」など、見出し以外の二字を挙げることもある。
    if (a != source and ga not in part) or (b != source and gb not in part):
        return False
    body = re.sub(r"\(MJ[0-9]{6}\)", "", part)
    if ga + "の原字" in body or "原字は" + gb in body or gb + "が原字" in body:
        return False
    # 「杓・酌・汋の原字」「圧（壓）の原字」では、列挙された各字をBに置く。
    if re.search(re.escape(gb) + r"(?:（[^）]*）|・.|）)*の原字", body):
        return True
    # 「没」のなりたちでは、原字に水を加えた字は旧字の「沒」。
    old = b != "-" and index[b].parent == source and index[b].kind == "旧字" and "旧字は" in body
    if "原字は" + ga in body:
        # 「原字は𦥯」と「『うるし』の原字は桼」を区別する。
        return "の原字は" + ga not in body or ("の意" in qualifier and b == source)
    if (b == source or old) and "が原字" in body:
        return ga in body.split("が原字", 1)[0]
    # 「みなもとの意の原字」「くる（来）の意の原字」など。
    return "の意" in qualifier and (b == source or (a == source and f"（{gb}）の意の原字" in body))


def supports_pair(part, source, kind, entries):
    numbers = {entry.number for entry in entries}
    if kind == "通用" and part.startswith("旧字は"):
        # 新字の備考でも「旧字は」と明記した説明は旧字に結び付ける。
        old = [e for e in entries if e.kind == "旧字" and e.parent == source]
        if old:
            source = old[0].number
        elif any(e.number == source and e.kind == "新字" for e in entries):
            return False
    if source not in numbers:
        # 「外」の音符のように、見出しとは別の二字の混用を説明する場合。
        if kind != "混用" or len(entries) != 2:
            return False
    return all(e.number == source or e.glyph in part for e in entries)


def valid_unlisted(glyph, listed):
    if glyph in listed:
        return False
    # Python 3.9の文字データにはUnicode 15.0の拡張Hがない。
    if glyph in {"𱔞", "𱰭", "𱼭"}:
        return True
    if glyph in {"ㄊ", "［横長の日］", "［㠭の下に衣の下部に似た形を置く］", "［こざとへんに左］",
                 "良［右下の左払いを省いた形］", "重［初画が横画］", "▽", "勹（シュン）", "［左右に向かい合う二つの形の下に廾を置いた字］",
                 "𮅕［篡から厶を除いた形］", "𮅕［算の下の廾を大に替えた形］",
                 "㞷［中央の縦画は上下に続く］", "㞷［上部は止の形］",
                 "开［左の縦画がまっすぐな形］",
                 "与［下の横画が右の縦画を突き抜けない形］",
                 "［家の古い字形の下部］", "［イ。上から横画、中央に縦画のある「口」、「冖」、「又」］"}:
        return True
    if re.fullmatch(r"※\([^)]+\)|［[^］]+(?:形|上部|下部|部分|左側|右側)］", glyph):
        return True
    return bool(re.fullmatch(r".[\U000E0100-\U000E01EF]?", glyph)
                and unicodedata.name(glyph[0], "").startswith(
                    ("CJK UNIFIED IDEOGRAPH-", "CJK COMPATIBILITY IDEOGRAPH-")))


def glyph_mjs(glyph, evidence, *, include_variants=False):
    # 「流」の二つの㐬など、原則として異体字セレクタまで一致するものを拾う。
    return {mj for char, mj in re.findall(r"(.[\U000E0100-\U000E01EF]?)\((MJ[0-9]{6})[ )]", evidence)
            if char == glyph or (include_variants and char[0] == glyph)}


# 文字を補う前に使っていた字形説明。関係の根拠からは外し、検索語には残す。
STRUCTURE = re.compile(r"(.[\U000E0100-\U000E01EF]?)(\(MJ[0-9]{6}\))?［構成：([^］]+)］")


def structure(glyph, evidence):
    if "［構成：" in evidence:
        for char, _, description in STRUCTURE.findall(evidence):
            if char == glyph:
                return description
    return ""


def read_relations(rows, path=ROOT / "relations.tsv"):
    index = {r.number: r for r in rows}
    position = {r.number: i for i, r in enumerate(rows)}
    listed = {g for r in rows for g in (r.glyph, r.glyph[0])}
    headings = {(r.glyph[0], r.mj): r.number for r in rows if r.mj != "--------"}
    unlisted_mjs = {}
    # 本文が次のページに続く場合は、次の親字が始まるページまでを許す。
    last_page = {}
    end = 1176
    for r in reversed(rows):
        last_page[r.number] = end
        if r.number == r.parent:
            end = r.page

    result = []
    seen = set()
    with path.open(encoding="utf-8") as f:
        if f.readline().rstrip("\n").split("\t") != list(Relation._fields[:-1]):
            raise ValueError(f"{path.name}: 見出しが不正")
        for line, text in enumerate(f, 2):
            fields = text.rstrip("\n").split("\t")
            at = f"{path.name}:{line}"
            if len(fields) != len(Relation._fields) - 1:
                raise ValueError(f"{at}: タブ区切りの9列が必要")
            a, ga, kind, b, gb, qualifier, source, section, page = fields
            # 「AはBの略字」などでは、Aにも見出しのない字が来る。
            endpoints = [(a, ga), (b, gb)]
            for number, glyph in endpoints:
                if number == "-":
                    if (a == "-" and kind not in DIRECTED_FORMS) or not valid_unlisted(glyph, listed):
                        raise ValueError(f"{at}: 見出しのない字が不正 {glyph}")
                elif number not in index or index[number].glyph != glyph or glyph == "-":
                    raise ValueError(f"{at}: 検字番号と漢字を確認してください {number} {glyph}")
            both_unlisted = a == b == "-" and kind in {"原字", "原形", "変形", "変わった形", "変わる", "省略形", "省略", "加える"} and ga != gb
            qualifiers = CHANGE_QUALIFIERS.get(kind, QUALIFIERS)
            if (a == b and not both_unlisted) or kind not in RELATIONS or (
                    kind != "加える" and qualifier not in qualifiers):
                raise ValueError(f"{at}: 二字の関係または限定が不正")
            if source not in index or section not in SECTIONS:
                raise ValueError(f"{at}: 出典の検字番号または欄が不正")
            first_page = index[source].page
            if section == "部首解説" and source in {"4717", "5196", "7954", "9912"}:
                # 「爿」「白」「走」「竜」の部首解説は見出しの前のページから始まる。
                first_page -= 1
            if not page.isdecimal() or not first_page <= int(page) <= last_page[source]:
                raise ValueError(f"{at}: 出典の本文ページが範囲外")
            body, _ = split_note(index[source].note)
            prefix = SECTIONS[section]
            entries = [index[n] for n, _ in endpoints if n != "-"]
            excerpts = []
            for text in body.split(";"):
                if not text.startswith(prefix):
                    continue
                excerpt = text[len(prefix):]
                part = STRUCTURE.sub(r"\1\2", excerpt)
                markers = CHANGE_MARKERS.get(kind, (kind,))
                if not any(term in part for term in markers) and not (kind == "通用" and "に通じ用いる" in part):
                    continue
                if kind == "原形":
                    if not supports_genkei(part, source, a, ga, b, gb, qualifier):
                        continue
                elif kind == "代用":
                    if not supports_substitution(part, a, ga, gb, source, qualifier):
                        continue
                elif kind == "取り替える":
                    if not supports_replacement(part, ga, gb, qualifier):
                        continue
                elif kind == "加える":
                    if not supports_addition(part, source, a, ga, b, gb, qualifier, index):
                        continue
                elif kind == "改める":
                    if not supports_revision(part, source, ga, gb, qualifier, index):
                        continue
                elif kind == "省略形":
                    if not supports_short_form(part, source, a, ga, b, gb, qualifier, index):
                        continue
                elif kind == "省略":
                    if not supports_omission(part, source, a, ga, b, gb, qualifier, index):
                        continue
                elif any(n == "-" and glyph not in part
                         and not (glyph == "勹（シュン）" and qualifier == "勹（ホウ）とは別")
                         for n, glyph in endpoints):
                    continue
                elif kind == "変わった形" and source == "7474":
                    # 「要」の新字の欄に記した変化後の形は、旧字のMJ文字図形名で照合する。
                    if (qualifier != "-" or a == "-" or index[a].parent != source or index[a].kind != "旧字"
                            or not part.startswith(f"もと、{gb}と書いた。")
                            or f"({index[a].mj})は変わった形。" not in part):
                        continue
                elif kind == "変わった形" and ga == gb:
                    # 「磨」の新旧の麻は同じ文字。MJ文字図形名を除く前に向きを確かめる。
                    if qualifier != "-" or f"{gb}({index[b].mj})（{ga}({index[a].mj})は変わった形" not in part:
                        continue
                elif kind in CHANGE_TERMS:
                    if not supports_change(part, source, a, ga, kind, b, gb, qualifier):
                        continue
                elif kind == "古い字形":
                    if not supports_old_form(part, source, a, ga, gb, qualifier):
                        continue
                elif kind == "正字":
                    if not supports_seiji(part, source, a, ga, b, qualifier, index):
                        continue
                elif kind == "誤字":
                    if not supports_goji(part, source, a, ga, b, gb, qualifier):
                        continue
                elif kind == "古字":
                    if not supports_koji(part, source, a, ga, b, gb, qualifier, index):
                        continue
                elif kind == "本字":
                    if not supports_honji(part, source, a, ga, b, gb, qualifier, index):
                        continue
                elif kind == "俗字":
                    if not supports_zokuji(part, source, a, ga, b, gb, index):
                        continue
                elif kind in VARIANT_TERMS:
                    if not supports_variant(part, source, a, ga, kind, b, gb, qualifier):
                        continue
                elif kind == "略字":
                    if not supports_ryakuji(part, source, a, ga, b, gb, qualifier):
                        continue
                elif kind == "原字":
                    if not supports_genji(part, source, a, ga, b, gb, qualifier, index):
                        continue
                elif not supports_pair(part, source, kind, entries):
                    continue
                if kind == "加える" or kind in CHANGE_QUALIFIERS or all(word in part for word in QUALIFIERS[qualifier]):
                    excerpts.append(excerpt)
            if len(excerpts) != 1:
                raise ValueError(f"{at}: 底本の記述から根拠を一つに特定できません")
            for number, glyph in endpoints:
                if number == "-":
                    names = glyph_mjs(glyph, excerpts[0])
                    for name in names:
                        heading = headings.get((glyph[0], name))
                        if heading:
                            raise ValueError(f"{at}: {glyph}({name}) は見出し {heading} と同じ字形")
                    # HTMLで出典をまとめたとき、一部だけが別の字形にならないようにする。
                    key = (*fields[:6], glyph)
                    if len(names) > 1 or unlisted_mjs.setdefault(key, names) != names:
                        raise ValueError(f"{at}: {glyph} のMJ文字図形名を出典間で確認してください")
                elif number != source:
                    # 見出し自身の説明では「呈」のように同じ文字で旧字だけを挙げることがある。
                    # A・Bが同じ基底文字のときは、もう一方のIVSを拾わない。
                    names = glyph_mjs(glyph, excerpts[0], include_variants=ga[0] != gb[0])
                    if names and index[number].mj not in names:
                        raise ValueError(f"{at}: {number} {glyph} と出典のMJ文字図形名が不一致")
            # 「AはBに通用する」では、掲載順によらずAを先に置く。
            if kind == "通用" and re.search("に通用|に通じ用いる", excerpts[0]):
                if source != a:
                    raise ValueError(f"{at}: 通用の向きを確認してください")
            elif b != "-" and kind in {"別字", "通用", "混用"} and position[a] > position[b]:
                raise ValueError(f"{at}: {kind}の二字は掲載順に指定してください")
            # 「厳子」と「厳粧」のように、同じ項目の別の熟語で同じ二字に言及する場合がある。
            key = (a, ga, kind, b, gb, source, section, excerpts[0] if section == "熟語" else "")
            if key in seen:
                raise ValueError(f"{at}: 同じ関係と出典が重複")
            seen.add(key)
            result.append(Relation(*fields[:-1], int(page), excerpts[0]))
    return result


def matches(row, key, mode, terms):
    if mode == "key":
        return (key == row.number or key.upper() in (row.mj, row.ucs)
                or key in (row.glyph, row.glyph[0]))
    if mode == "page":
        return str(row.page) == key
    if mode == "note":
        return key in row.note
    source, comment = split_note(row.note)
    if mode == "related":
        return any(not key or key == glyph
                   for glyph in re.findall(r"関連字「([^」]+)」", comment))
    if mode in ("source", "comment"):
        text = source if mode == "source" else comment
        return bool(text) and all(term in text for term in terms)
    raise ValueError(f"検索対象が不正 {mode!r}")


def find(rows, key, note=False, *, mode="key", kind=None, group=False):
    # 従来の find(rows, key, note=True) は空白も含めて部分一致で検索する。
    if note:
        mode = "note"
    terms = key.split()
    hits = [r for r in rows if (not kind or kind == r.kind) and matches(r, key, mode, terms)]
    if mode != "key" and not group:
        return hits
    parents = {r.parent for r in hits}
    return [r for r in rows if r.parent in parents]


def matches_unlisted(glyph, evidence, key):
    if glyph.startswith(("※(", "［")):
        return key == glyph or glyph == f"※({key})"
    if glyph[1:].startswith("［") and key == glyph[1:]:
        return True
    description = structure(glyph, evidence)
    if description and key in (description, f"※({description})", f"［{description}］"):
        return True
    code = key.upper()
    if re.fullmatch("MJ[0-9]{6}", code):
        return code in glyph_mjs(glyph, evidence)
    return key in (glyph, glyph[0]) or code == f"U+{ord(glyph[0]):04X}"


def added_components(qualifier):
    # 最後の読点より前は時期や位置。部品の別表記と、併記された各部品を個別に引く。
    part = qualifier.rsplit("、", 1)[-1]
    parts = {"手（扌）": ("手", "扌"), "子と止": ("子", "止"), "皿と竹": ("皿", "竹"),
             "口または日": ("口", "日"), "止󠄂": ("止",), "「今」の省略形": ("今",)}
    return (part, *parts.get(part, ()))


# 校訂前の字形説明を含む検索リンクも、訂正後の字形に案内する。
FORMER_DESCRIPTIONS = {
    "［微の中央の山より下を除いた形］": "［微の中央に山とその下の一だけを残した形］",
    "［微の中央の山のすぐ下に横画がない形］": "［微の中央に山とその下の一だけを残した形］",
    "［微の中央の山の下を省いた形］": "［微の中央に山とその下の一だけを残した形］",
    "［囊の上部］": "［囊の上部。上から十、口、冖を重ねた形］",
    "［「囊」の上部。十の下に口、さらにその下に冖を置いた形］": "［囊の上部。上から十、口、冖を重ねた形］",
    "［蠹の上部］": "［蠹の上部。上から十、口、冖、石を重ねた形］",
}


def find_relations(rows, relations, key=None, relation=None):
    # 親字の組には広げず、指定した字形に直接関わる出典だけを返す。
    if key is None:
        return [r for r in relations if relation is None or r.relation == relation]
    key = FORMER_DESCRIPTIONS.get(key, key)
    if key.startswith("+"):
        return [r for r in relations if relation in (None, "加える") and r.relation == "加える"
                and key[1:] in added_components(r.qualifier)]
    numbers = {r.number for r in rows if matches(r, key, "key", ())}
    # 見出しが基底文字だけでも、出典で同じMJ文字図形に付したIVSから引ける。
    variants = {}
    if re.fullmatch(r".[\U000E0100-\U000E01EF]", key):
        variants = {r.number: f"{key}({r.mj})" for r in rows if r.glyph == key[0]}

    def endpoint(number, glyph, evidence):
        if number == "-":
            return matches_unlisted(glyph, evidence, key)
        return number in numbers or (number in variants and variants[number] in evidence)

    return [r for r in relations if (relation is None or r.relation == relation)
            and (endpoint(r.subject, r.subject_glyph, r.evidence)
                 or endpoint(r.object, r.object_glyph, r.evidence))]


def write_tsv(rows, stream, columns=Entry._fields):
    writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
    writer.writerow(columns)
    writer.writerows(rows)


DESCRIPTION_CATEGORIES = {"古い字形", "象形図", "字の一部", "細部の違い", "部品の配置", "線の形"}


def read_descriptions(path=ROOT / "descriptions.tsv"):
    result = {}
    with path.open(encoding="utf-8") as f:
        if f.readline().rstrip("\n") != "glyph\tcategory\tdescription":
            raise ValueError(f"{path.name}: 見出しが不正")
        for line, text in enumerate(f, 2):
            at = f"{path.name}:{line}"
            fields = text.rstrip("\n").split("\t")
            if len(fields) != 3 or not all(v and v == v.strip() for v in fields):
                raise ValueError(f"{at}: 字形・分類・説明の3列が必要")
            glyph, category, description = fields
            if category not in DESCRIPTION_CATEGORIES:
                raise ValueError(f"{at}: 未定義の分類 {category}")
            if glyph in result:
                raise ValueError(f"{at}: 字形説明が重複 {glyph}")
            result[glyph] = (category, description)
    return result


def check_descriptions(relations, descriptions):
    glyphs = {g for r in relations for g in (r.subject_glyph, r.object_glyph)
              if g.startswith(("［", "※("))}
    if glyphs.intersection(FORMER_DESCRIPTIONS) or not glyphs.issuperset(FORMER_DESCRIPTIONS.values()):
        raise ValueError("旧表記と現行の字形説明の対応を確認してください")
    if glyphs != descriptions.keys():
        missing = sorted(glyphs - descriptions.keys())
        extra = sorted(descriptions.keys() - glyphs)
        raise ValueError(f"descriptions.tsv: 関係との不一致（不足 {missing}、余分 {extra}）")


class Unlisted(NamedTuple):
    glyph: str
    ucs: str
    mj: str
    structure: str
    citations: int
    first_page: int
    category: str
    description: str


def unlisted_index(relations):
    labels = read_descriptions()
    check_descriptions(relations, labels)
    # 同じ形を別の関係でも使う。出典によって番号や説明が違えば一括して示さない。
    groups = {}
    for r in relations:
        for n, glyph in ((r.subject, r.subject_glyph), (r.object, r.object_glyph)):
            if n == "-":
                groups.setdefault(glyph, []).append(r)
    result = []
    for glyph, sources in groups.items():
        ucs = "-" if glyph.startswith(("※(", "［")) else f"U+{ord(glyph[0]):04X}"
        names = {next(iter(glyph_mjs(glyph, r.evidence)), "-") for r in sources}
        descriptions = {structure(glyph, r.evidence) for r in sources}
        result.append(Unlisted(glyph, ucs, names.pop() if len(names) == 1 else "-",
                               descriptions.pop() if len(descriptions) == 1 else "",
                               len(sources), min(r.page for r in sources),
                               *labels.get(glyph, ("", ""))))
    return sorted(result, key=lambda row: row.first_page)


def find_unlisted(index, key="", category=None):
    terms = FORMER_DESCRIPTIONS.get(key.strip(), key).split()
    result = []
    for row in index:
        if category == "字形説明のみ":
            if not row.category:
                continue
        elif category and category != row.category:
            continue
        fields = [row.glyph, row.category, row.description]
        if row.structure:
            fields.extend((f"※({row.structure})", f"［{row.structure}］"))
        if all(any(term in field for field in fields)
               or (term != "-" and term.upper() in (row.ucs, row.mj)) for term in terms):
            result.append(row)
    return result


def data_metadata(rows, relations, unlisted):
    # 同じ版番号で作業中のデータも区別する。GitやSQLiteのバージョンに依存しない。
    data = json.dumps([rows, relations, unlisted], ensure_ascii=False, separators=(",", ":"))
    return {
        "version": VERSION,
        "data_sha256": sha256(data.encode("utf-8")).hexdigest(),
        "notice": (ROOT / "NOTICE.txt").read_text(encoding="utf-8").strip(),
    }


def build(rows, directory, relations=None):
    if relations is None:
        relations = read_relations(rows)
    unlisted = unlisted_index(relations)
    metadata = data_metadata(rows, relations, unlisted)
    components = {r.qualifier: added_components(r.qualifier)
                  for r in relations if r.relation == "加える"}
    directory.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=directory) as temp:
        tsv = Path(temp) / "shinjigen.tsv"
        links = Path(temp) / "shinjigen.relations.tsv"
        with links.open("w", encoding="utf-8", newline="") as f:
            write_tsv(relations, f, Relation._fields)
        index = Path(temp) / "shinjigen.unlisted.tsv"
        with index.open("w", encoding="utf-8", newline="") as f:
            write_tsv(unlisted, f, Unlisted._fields)
        db = Path(temp) / "shinjigen.sqlite3"
        with tsv.open("w", encoding="utf-8", newline="") as f:
            write_tsv(rows, f)
        with closing(sqlite3.connect(db)) as con:
            con.executescript("""
                PRAGMA foreign_keys = ON;
                CREATE TABLE metadata (key TEXT PRIMARY KEY NOT NULL, value TEXT NOT NULL);
                CREATE TABLE entries (
                    position INTEGER PRIMARY KEY,
                    number TEXT NOT NULL UNIQUE,
                    mj TEXT UNIQUE, ucs TEXT, glyph TEXT,
                    parent TEXT NOT NULL REFERENCES entries(number),
                    kind TEXT NOT NULL, note TEXT NOT NULL, page INTEGER NOT NULL
                );
                CREATE TABLE relations (
                    subject TEXT REFERENCES entries(number),
                    subject_glyph TEXT NOT NULL, relation TEXT NOT NULL,
                    object TEXT REFERENCES entries(number),
                    object_glyph TEXT NOT NULL, qualifier TEXT NOT NULL,
                    source_number TEXT NOT NULL REFERENCES entries(number),
                    section TEXT NOT NULL, page INTEGER NOT NULL, evidence TEXT NOT NULL,
                    CHECK (subject IS NOT NULL OR object IS NOT NULL
                           OR (relation IN ('原字', '原形', '変形', '変わった形', '変わる', '省略形', '省略', '加える') AND subject_glyph <> object_glyph))
                );
                CREATE INDEX by_subject ON relations(subject);
                CREATE UNIQUE INDEX by_relation ON relations(
                    coalesce(subject, subject_glyph), relation, coalesce(object, object_glyph),
                    source_number, section, CASE WHEN section = '熟語' THEN evidence ELSE '' END
                );
                CREATE INDEX by_object ON relations(object);
                CREATE VIEW relation_lookup AS
                    SELECT subject AS number, object AS other_number, relations.*,
                           subject_glyph AS glyph, object_glyph AS other_glyph FROM relations
                    UNION ALL
                    SELECT object AS number, subject AS other_number, relations.*,
                           object_glyph AS glyph, subject_glyph AS other_glyph FROM relations;
                CREATE TABLE unlisted (
                    glyph TEXT PRIMARY KEY NOT NULL, ucs TEXT, mj TEXT, structure TEXT,
                    citations INTEGER NOT NULL, first_page INTEGER NOT NULL,
                    category TEXT, description TEXT
                );
                CREATE TABLE component_keys (
                    component TEXT NOT NULL, qualifier TEXT NOT NULL,
                    PRIMARY KEY (component, qualifier)
                );
                CREATE VIEW component_lookup AS
                    SELECT k.component, r.* FROM component_keys AS k
                    JOIN relations AS r ON r.qualifier = k.qualifier AND r.relation = '加える';
                CREATE INDEX by_parent ON entries(parent);
                CREATE INDEX by_ucs ON entries(ucs);
                CREATE INDEX by_glyph ON entries(glyph);
                CREATE INDEX by_kind ON entries(kind);
                CREATE INDEX by_page ON entries(page);
                CREATE VIEW variants AS
                    SELECT e.*, p.glyph AS parent_glyph, p.mj AS parent_mj
                    FROM entries AS e JOIN entries AS p ON e.parent = p.number
                    WHERE e.number <> e.parent;
                CREATE VIEW notes AS
                    SELECT entries.*,
                        CASE WHEN instr(note, '入力者註：') = 0 THEN note
                             ELSE substr(note, 1, max(0, instr(note, '入力者註：') - 2))
                        END AS source,
                        CASE WHEN instr(note, '入力者註：') = 0 THEN ''
                             ELSE substr(note, instr(note, '入力者註：') + length('入力者註：'))
                        END AS comment
                    FROM entries WHERE note <> '';
            """)
            with con:
                con.executemany("INSERT INTO metadata VALUES (?, ?)", metadata.items())
                con.executemany("INSERT INTO entries VALUES (?,?,?,?,?,?,?,?,?)", (
                    (i, r.number, None if r.mj == "--------" else r.mj,
                     None if r.ucs == "-" else r.ucs, None if r.glyph == "-" else r.glyph,
                     r.parent, r.kind, r.note, r.page) for i, r in enumerate(rows, 1)
                ))
                con.executemany("INSERT INTO relations VALUES (?,?,?,?,?,?,?,?,?,?)", (
                    r._replace(subject=None if r.subject == "-" else r.subject,
                               object=None if r.object == "-" else r.object) for r in relations
                ))
                con.executemany("INSERT INTO unlisted VALUES (?,?,?,?,?,?,?,?)", (
                    (r.glyph, None if r.ucs == "-" else r.ucs, None if r.mj == "-" else r.mj,
                     r.structure or None, r.citations, r.first_page,
                     r.category or None, r.description or None) for r in unlisted
                ))
                con.executemany("INSERT INTO component_keys VALUES (?,?)", (
                    (key, qualifier) for qualifier, keys in components.items() for key in keys
                ))
        html = Path(temp) / "shinjigen.html"
        template = (ROOT / "util" / "viewer.html.in").read_text(encoding="utf-8")
        mit = (ROOT / "LICENSE-MIT").read_text(encoding="utf-8").strip()
        version = f"新字源字形表 {VERSION}　研究版\nデータのSHA-256　{metadata['data_sha256']}"
        template = template.replace("<!--NOTICE-->", escape("\n\n".join((version, metadata["notice"], mit))))
        for marker, records in (("/*ENTRIES*/[]", rows), ("/*RELATIONS*/[]", relations),
                                ("/*COMPONENTS*/{}", components), ("/*UNLISTED*/[]", unlisted),
                                ("/*FORMER*/{}", FORMER_DESCRIPTIONS)):
            data = json.dumps(records, ensure_ascii=False).replace("<", r"\u003c")
            template = template.replace(marker, data)
        html.write_text(template, encoding="utf-8")
        for path in (tsv, links, index, db, html):
            path.replace(directory / path.name)


# build/ には手元の作業ファイルも置ける。新しく生成した5ファイルだけを採る。
EXPORTS = ("shinjigen.html", "shinjigen.tsv", "shinjigen.relations.tsv",
           "shinjigen.unlisted.tsv", "shinjigen.sqlite3")


NOTICES = ("VERSION", "NOTICE.txt", "LICENSE", "LICENSE-MIT", "LICENSE-CC-BY-4.0")


REUSE_EXPORTS = ("reuse.entries.tsv", "reuse.relations.tsv", "reuse.unlisted.tsv",
                 "shinjigen-reuse.sqlite3")


def reuse_relations(relations):
    # 限定文は出力しない。限定だけが異なる関係も別の番号で区別する。
    ids = {}
    for citation_id, r in enumerate(relations, 1):
        relation_id = ids.setdefault(r[:6], len(ids) + 1)
        yield (citation_id, relation_id, None if r.subject == "-" else r.subject,
               r.subject_glyph, r.relation, None if r.object == "-" else r.object,
               r.object_glyph, int(r.qualifier != "-"), r.source_number, r.section, r.page)


def build_reuse(rows, directory, relations):
    # 研究版から列を削除すると、空き領域に元の文章が残り得る。
    # 新しいDBに必要な値だけを入れ、その内容からTSVも作る。
    unlisted = unlisted_index(relations)
    with closing(sqlite3.connect(directory / "shinjigen-reuse.sqlite3")) as con:
        con.executescript("""
            PRAGMA foreign_keys = ON;
            CREATE TABLE metadata (key TEXT PRIMARY KEY NOT NULL, value TEXT NOT NULL);
            CREATE TABLE entries (
                position INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE,
                mj TEXT UNIQUE, ucs TEXT, glyph TEXT, parent TEXT NOT NULL REFERENCES entries(number),
                kind TEXT NOT NULL, page INTEGER NOT NULL
            );
            CREATE INDEX by_parent ON entries(parent);
            CREATE INDEX by_glyph ON entries(glyph);
            CREATE TABLE relations (
                citation_id INTEGER PRIMARY KEY, relation_id INTEGER NOT NULL,
                subject TEXT REFERENCES entries(number), subject_glyph TEXT NOT NULL,
                relation TEXT NOT NULL, object TEXT REFERENCES entries(number),
                object_glyph TEXT NOT NULL, has_qualifier INTEGER NOT NULL,
                source_number TEXT NOT NULL REFERENCES entries(number),
                section TEXT NOT NULL, page INTEGER NOT NULL
            );
            CREATE INDEX by_subject ON relations(subject);
            CREATE INDEX by_object ON relations(object);
            CREATE INDEX by_relation ON relations(relation_id);
            CREATE TABLE unlisted (
                glyph TEXT PRIMARY KEY NOT NULL, ucs TEXT, mj TEXT,
                citations INTEGER NOT NULL, first_page INTEGER NOT NULL, category TEXT
            );
        """)
        with con:
            metadata = data_metadata(rows, relations, unlisted)
            con.executemany("INSERT INTO metadata VALUES (?, ?)", metadata.items())
            con.executemany("INSERT INTO entries VALUES (?,?,?,?,?,?,?,?)", (
                (i, r.number, None if r.mj == "--------" else r.mj,
                 None if r.ucs == "-" else r.ucs, None if r.glyph == "-" else r.glyph,
                 r.parent, r.kind, r.page) for i, r in enumerate(rows, 1)
            ))
            con.executemany("INSERT INTO relations VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                            reuse_relations(relations))
            con.executemany("INSERT INTO unlisted VALUES (?,?,?,?,?,?)", (
                (r.glyph, None if r.ucs == "-" else r.ucs, None if r.mj == "-" else r.mj,
                 r.citations, r.first_page, r.category or None) for r in unlisted
            ))
        for table in ("entries", "relations", "unlisted"):
            cursor = con.execute(f"SELECT * FROM {table} ORDER BY rowid")
            with (directory / f"reuse.{table}.tsv").open("w", encoding="utf-8", newline="") as f:
                write_tsv(cursor, f, [col[0] for col in cursor.description])


def package(rows, directory, relations=None, *, reuse=False):
    if relations is None:
        relations = read_relations(rows)
    directory.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=directory) as temp:
        stage = Path(temp)
        if reuse:
            build_reuse(rows, stage, relations)
            exports, guide = REUSE_EXPORTS, "REUSE.md"
            archive = stage / "shinjigen-glyph-reuse.zip"
        else:
            build(rows, stage, relations)
            exports, guide = EXPORTS, "DATABASE.md"
            archive = stage / "shinjigen-glyph.zip"
        sums = []
        with ZipFile(archive, "w") as bundle:
            for name in (*exports, guide, *NOTICES):
                path = (stage if name in exports else ROOT) / name
                data = path.read_bytes()
                sums.append(f"{sha256(data).hexdigest()}  {name}\n")
                # ファイルの更新日時や絶対パスをZIPに持ち込まない。
                bundle.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
            bundle.writestr(ZipInfo("SHA256SUMS"), "".join(sums), compress_type=ZIP_DEFLATED)
        return archive.replace(directory / archive.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"新字源字形表 {VERSION}")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="全行を検査")
    commands.add_parser("build", help="build/ に HTML、TSV と SQLite を生成")
    commands.add_parser("package", help="閲覧用HTMLとデータを作り直して配布用ZIPにまとめる")
    commands.add_parser("reuse", help="備考・根拠文・限定文を除いた再利用版ZIPを生成")
    query = commands.add_parser("find", help="検字番号・MJ文字図形名・UCS・漢字で親字と異体字を検索")
    query.add_argument("key", nargs="?", help="検索語。底本の記述・入力者註・関連字は省略すると一覧")
    target = query.add_mutually_exclusive_group()
    target.add_argument("--note", dest="mode", action="store_const", const="note",
                        help="備考全体から文字列を検索")
    target.add_argument("--source", dest="mode", action="store_const", const="source",
                        help="底本の記述を検索（空白区切りで全語一致）")
    target.add_argument("--comment", dest="mode", action="store_const", const="comment",
                        help="入力者註を検索（空白区切りで全語一致）")
    target.add_argument("--related", dest="mode", action="store_const", const="related",
                        help="入力者註に明記した関連字で検索")
    target.add_argument("--page", dest="mode", action="store_const", const="page",
                        help="本文ページで検索")
    query.set_defaults(mode="key")
    query.add_argument("--kind", choices=sorted(KINDS), help="一致する行を種別で絞り込む")
    query.add_argument("--group", action="store_true", help="同じ親字の行も表示（漢字・番号では常に表示）")
    links = commands.add_parser("relations", help="二字のどちらからでも関係と出典を検索")
    links.add_argument("key", nargs="?", help="漢字・検字番号・MJ文字図形名・UCS・+部品。省略で全件")
    links.add_argument("--type", choices=sorted(RELATIONS), help="関係の種類で絞り込む")
    unlisted = commands.add_parser("unlisted", help="見出しのない字形を検索")
    unlisted.add_argument("key", nargs="?", default="", help="字形・説明・MJ文字図形名・UCS（空白区切りで全語一致）")
    unlisted.add_argument("--category", choices=sorted(DESCRIPTION_CATEGORIES | {"字形説明のみ"}),
                          help="字形説明の分類で絞り込む")
    args = parser.parse_args()
    try:
        rows = load()
        if args.command == "find":
            if args.key is None and args.mode in ("key", "note", "page"):
                query.error("検索語を指定してください")
            hits = find(rows, args.key or "", mode=args.mode, kind=args.kind, group=args.group)
            write_tsv(hits, sys.stdout)
            return 0 if hits else 1
        relations = read_relations(rows)
        if args.command == "unlisted":
            hits = find_unlisted(unlisted_index(relations), args.key, args.category)
            write_tsv(hits, sys.stdout, Unlisted._fields)
            return 0 if hits else 1
        if args.command == "relations":
            hits = find_relations(rows, relations, args.key, args.type)
            write_tsv(hits, sys.stdout, Relation._fields)
            return 0 if hits else 1
        if args.command == "check":
            check_descriptions(relations, read_descriptions())
        if args.command in ("package", "reuse"):
            path = package(rows, ROOT / "build", relations, reuse=args.command == "reuse")
            print(f"配布用ZIPを生成しました　{path.name}")
        if args.command == "build":
            build(rows, ROOT / "build", relations)
            print("build/ に閲覧用HTML、TSV、SQLiteを生成しました")
        print(f"{len(rows):,}件、親字・新字 {sum(r.kind in HEADS for r in rows):,}件")
        print(f"字形間の関係 出典別に{len(relations)}件")
    except (ValueError, OSError, sqlite3.Error) as e:
        parser.error(str(e))
    return 0


if __name__ == "__main__":
    sys.exit(main())

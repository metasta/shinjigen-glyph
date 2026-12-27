# 新字源字形表のデータ仕様とSQLの例

研究版の `shinjigen-glyph.zip` を展開した場合は `shinjigen.sqlite3` をSQLiteで開くか、目的に合ったTSVを読み込みます。リポジトリから使う場合は `python3 shinjigen.py build` で同じファイルを `build/` に生成します。原典PDFは不要です。

| TSV | SQLiteの表 | 1行の単位 | データ行数 |
| --- | --- | --- | ---: |
| `shinjigen.tsv` | `entries` | 検字番号ごとの見出し | 10,021 |
| `shinjigen.relations.tsv` | `relations` | 関係とその出典 | 1,668 |
| `shinjigen.unlisted.tsv` | `unlisted` | 見出しのない字形 | 481 |

出力TSVはUTF-8、タブ区切り、先頭行は列名です。二重引用符の処理にはPythonの `csv.reader(f, delimiter="\t")` などを使えます。検字番号、UCS、MJ文字図形名は文字列として読み込みます。SQLiteの `position`、`page`、`citations`、`first_page` は整数です。

SQLiteの `metadata` 表には、版番号（`version`）、両版の元データの照合値（`data_sha256`）、出典と利用条件（`notice`）があります。

`data_sha256` は、研究版の3表をもとに次の手順で計算します。

1. 見出し、関係、見出しのない字形の索引の順に、各表の全行を配列にまとめます。研究版TSVと同じ行順・列順で、列名を除き、整数値は数値のままにします。
2. 三つの配列を一つの配列に入れ、Pythonの `json.dumps(..., ensure_ascii=False, separators=(",", ":"))` で出力します。
3. 出力を末尾に改行を加えずにUTF-8に変換し、そのバイト列のSHA-256を求めます。

出典と利用条件は次のSQLで確認できます。

```sql
SELECT value FROM metadata WHERE key = 'notice';
```

## 見出しとページ

字形表の元データはリポジトリのルートにある `shinjigen.*.txt` 10ファイルです。各ファイルはUTF-8のタブ区切りで、見出し行はありません。ファイル名は収録範囲を示します。1行が1件です。

| 列 | 出力列名 | 内容 |
| --- | --- | --- |
| 1 | `number` | 検字番号。末尾の `'` も含めて一意の文字列 |
| 2 | `mj` | MJ文字図形名。未記載は `--------` |
| 3 | `ucs` | 基底文字の符号位置。未記載は `-` |
| 4 | `glyph` | 漢字。異体字セレクタが続く場合がある。未記載は `-` |
| 5 | `parent` | 親字の検字番号。親字・新字では第1列と同じ |
| 6 | `kind` | 親字、新字、旧字、本字、古字、別体、俗字、誤字のいずれか |
| 7 | `note` | 字形についての記述や入力者の註。記述がない場合は空欄 |

検字番号は1〜9920に加え、末尾に `'` が付くものが101件あります。`4956'`「璃」と `6508'`「脖」は独立した親字です。異体字をまとめるときは第5列を使ってください。互換漢字や異体字セレクタを保持するため、読み込み時に文字を正規化しないでください。

出力の第8列 `page` は、見出しのある本文ページです。元データの `pages.tsv` は `page`（本文ページ）、`first`（最初の番号）、`last`（最後の番号）の3列です。番号の範囲は両端を含み、末尾に `'` が付いた見出しには、同じ数字の見出しと同じページを割り当てます。

`build/shinjigen.sqlite3` の `entries` テーブルは先頭に掲載順（`position`）を加えた9列です。元の表の第2〜4列（`mj`、`ucs`、`glyph`）の未記載値はSQLの `NULL` に変換し、空の備考は空文字列のまま残します。`variants` ビューでは、異体字の各行に親字の漢字とMJ文字図形名を付けています。

たとえば次のSQLで、旧字の一覧を新字と対にして掲載順に取得できます。

```sql
SELECT parent, parent_glyph, number, glyph, mj, page
FROM variants
WHERE kind = '旧字'
ORDER BY position;
```

### SQLiteで備考を検索する

`notes` ビューには備考のある2,602行を収めました。`entries` の全列に加え、底本の記述を `source`、入力者註を `comment` から取得できます。両者の区切りの `;` と「入力者註：」は除き、それぞれ記述のない列は空文字列です。次のSQLは `find --comment '酉 はね'` と同じ6件を返します。

```sql
SELECT number, glyph, page, comment
FROM notes
WHERE instr(comment, '酉') > 0 AND instr(comment, 'はね') > 0
ORDER BY position;
```

## 関係と出典

元データの `relations.tsv` は次の第1〜9列を収めています。出力TSVとSQLiteでは備考から第10列を補います。

| 列 | 名前 | 内容 |
| --- | --- | --- |
| 1・2 | `subject`・`subject_glyph` | Aの検字番号と字形 |
| 3 | `relation` | 関係の種類 |
| 4・5 | `object`・`object_glyph` | Bの検字番号と字形 |
| 6 | `qualifier` | 語義・時代・異説・加えた部品などの限定。限定がなければSQLiteでも `-` |
| 7 | `source_number` | 根拠となる備考の検字番号。A・B以外の項目の場合もある |
| 8・9 | `section`・`page` | 説明を掲載した欄と本文ページ。見出しのページと異なる場合がある |
| 10 | `evidence` | 該当欄の抜粋・要約。入力者による字形の補足を含み、入力者註を除く |

たとえば「省略形」は「AはBの省略形」、「加える」は「Bに部品を加えてAとした」と読みます。出典の異なる同じ関係を一つに数えるには、最初の6列でまとめます。限定の違いは区別します。次のSQLは1,563を返します。

```sql
SELECT count(*) FROM (
  SELECT DISTINCT subject, subject_glyph, relation, object, object_glyph, qualifier
  FROM relations
);
```

### SQLiteで二字の関係を調べる

`relations` テーブルは出典別の1,668行です。`relation_lookup` ビューでは、二字のどちらの検字番号でも `number` に指定でき、相手の番号を `other_number` から取得できます。次の例では380「僊」から137「仙」を引きます。検索の向きによらず、`subject_glyph` は「仙」、`object_glyph` は「僊」のままです。「仙」はもと「僊」の俗字と読めます。

```sql
SELECT other_number, subject_glyph, qualifier, relation, object_glyph,
       source_number, section, page, evidence
FROM relation_lookup
WHERE number = '380' AND relation = '俗字'
ORDER BY page;
```

「吅」は「嚴」の本字とする説がありますが、「吅」に独立した見出しはありません。このように `subject` と `object` のどちらにも見出しのない字が来ます。その検字番号はTSVでは `-`、SQLiteでは `NULL` です。文字を指定するには、`glyph` と `other_glyph` を使います。次の例では、`number` が `NULL`、`other_number` が `8882` になります。

```sql
SELECT number, glyph, other_number, other_glyph, page, evidence
FROM relation_lookup
WHERE relation = '別字' AND glyph = '陜';
```

「戠」は「膱」の原字です。どちらにも見出しがないため、次の例では両方の番号が `NULL` になります。説明の載る項目は `source_number` で分かります。この例では3820「樴」です。

```sql
SELECT number, glyph, other_number, other_glyph, source_number, page, evidence
FROM relation_lookup
WHERE relation = '原字' AND glyph = '膱';
```

`relation_lookup` には一つの出典行が二字の側から1回ずつ現れます。出典数の集計には `relations` を使ってください。

## 見出しのない字形

元データの `descriptions.tsv` は、文字を特定せずに記録した180種類の `glyph`、`category`、`description` を収めています。出力索引にはこれに加え、文字や異体字セレクタを使って記録した字形も含めます。TSVの列順は `glyph`、`ucs`、`mj`、`structure`、`citations`、`first_page`、`category`、`description` です。TSVの未記載値は `ucs` と `mj` では `-`、残りの列では空欄です。

`unlisted` テーブルの `glyph` は字形の表記、`ucs` は基底文字の符号位置、`mj` は出典に添えたMJ文字図形名、`structure` は構成の説明です。`ucs`、`mj`、`structure` は記載がなければ `NULL` です。`citations` はその字形が関わる出典行数、`first_page` はその中で最も小さい本文ページです。二字とも見出しのない関係は、両方の字形の行数に含まれます。

索引の末尾2列には、字形説明のみの行に限り、検索用の分類 `category` と表記をそろえた説明 `description` を収めました。他の行ではこの2列は `NULL` です。同じ語で探せても、図が同じとは限りません。関係の表とは `glyph` で結びます。

```sql
SELECT u.description, r.source_number, r.page, r.evidence
FROM unlisted AS u
JOIN relation_lookup AS r ON r.number IS NULL AND r.glyph = u.glyph
WHERE u.category = '象形図' AND u.description LIKE '%ちり取り%'
ORDER BY r.page;
```

たとえば、字形の構成から「豆寸」を探して、その形が現れる出典を読むには、`glyph` で二つの表を結びます。

```sql
SELECT u.glyph, u.ucs, u.structure, r.source_number, r.page, r.evidence
FROM unlisted AS u
JOIN relation_lookup AS r ON r.glyph = u.glyph AND r.number IS NULL
WHERE u.structure LIKE '%豆寸%';
```

## 加えた部品と変化の向き

`component_keys` は検索語 `component` と限定 `qualifier` の対応表です。`component_lookup` はこの対応表を「加える」の各出典に結び付けたビューです。

加えた部品から調べるには、`component_lookup` ビューの `component` を指定します。次の例はHTMLで `+人` を検索したときと同じ26件を返します。元の字を左、結果を右に並べます。

```sql
SELECT object_glyph, subject_glyph, qualifier, source_number, page, evidence
FROM component_lookup
WHERE component = '人'
ORDER BY page, source_number;
```

「手（扌）」を「手」と「扌」のどちらでも引けるように、一つの出典に複数の検索語が付くことがあります。部品を加えた説明の総数を数えるときは、`relations` で `relation = '加える'` に絞ります。

「原形」がどの字の説明に出てくるかを調べるには、出典の検字番号で見出しを引きます。たとえば「𢓊」は「㢟」の原形です。どちらにも独立した見出しはありません。次のSQLで出典を調べると、334ページの2237「延」のなりたちに、意符「㢟」についての説明が見つかります。

```sql
SELECT r.subject_glyph, r.object_glyph, r.qualifier,
       r.source_number, e.glyph AS source_glyph, r.page, r.evidence
FROM relations AS r
JOIN entries AS e ON e.number = r.source_number
WHERE r.relation = '原形'
ORDER BY r.page, r.object_glyph;
```

次のSQLでは、変化の前後の字形がどちらも出典の見出しと異なる「変形」8件を引けます。たとえば「他」のなりたちには、「也」は「它」の変形とあります。見出しのない部品の検字番号は `NULL` なので、比較にはSQLiteの `IS NOT` を使います。

```sql
SELECT r.object_glyph AS before_glyph, r.subject_glyph AS after_glyph,
       r.qualifier, r.source_number, e.glyph AS source_glyph, r.page
FROM relations AS r
JOIN entries AS e ON e.number = r.source_number
WHERE r.relation = '変形'
  AND r.source_number IS NOT r.subject
  AND r.source_number IS NOT r.object
ORDER BY r.page, r.subject_glyph;
```

同じ二字でも、出典によって変化の向きや「誤り」の有無が異なります。次のSQLは「夕」に関わる変化を、左から変化前、変化後の順に並べます。出典の見出しとページも表示します。

```sql
SELECT r.object_glyph AS before_glyph, r.subject_glyph AS after_glyph,
       r.qualifier, e.glyph AS source_glyph, r.page
FROM relations AS r
JOIN entries AS e ON e.number = r.source_number
WHERE r.relation = '変わった形'
  AND '夕' IN (r.subject_glyph, r.object_glyph)
ORDER BY r.page;
```

## 本文の用語と見出しの種別

本文の「別体」と「異体」をまとめて調べるには、次のSQLを使います。見出しの種別を左右に添えています。独立した見出しがない字も結果に残すため、`LEFT JOIN` を使います。

```sql
SELECT r.subject_glyph, a.kind AS subject_kind, r.relation,
       r.object_glyph, b.kind AS object_kind, r.qualifier, r.source_number, r.page
FROM relations AS r
LEFT JOIN entries AS a ON a.number = r.subject
LEFT JOIN entries AS b ON b.number = r.object
WHERE r.relation IN ('別体', '異体')
ORDER BY r.page, r.source_number, r.subject_glyph;
```

見出しで「古字」と表示された95件を調べるには、`variants` の `kind` で絞ります。次の例では、本文でも同じ二字の関係を確認できた行に出典を添えます。該当するのは2223「庿」と2222「廟」の1組です。本文から採録した古字12件の一覧は、`relations` の `relation` を「古字」に絞ると得られます。

```sql
SELECT v.number, v.glyph, v.parent, v.parent_glyph, r.source_number, r.page
FROM variants AS v
LEFT JOIN relations AS r
  ON r.subject = v.number AND r.object = v.parent AND r.relation = '古字'
WHERE v.kind = '古字'
ORDER BY v.position;
```

「誤字」を含む備考9行のうち、二字の関係を採録していない行は次のSQLで調べられます。「賓」「髪」「闘」の3行は常用漢字の採用について述べています。

```sql
SELECT n.number, n.glyph, n.page, n.source
FROM notes AS n
WHERE instr(n.source, '誤字') > 0
  AND NOT EXISTS (
    SELECT 1 FROM relations AS r
    WHERE r.source_number = n.number AND r.relation = '誤字'
  )
ORDER BY n.position;
```

「AはBに通用する」と説明されている15件を調べるには、出典の言い回しで絞ります。「亘」の「桓に通じ用いる」も含みます。

```sql
SELECT subject_glyph, object_glyph, qualifier, page, evidence
FROM relations
WHERE relation = '通用'
  AND (instr(evidence, 'に通用') > 0 OR instr(evidence, 'に通じ用いる') > 0)
ORDER BY page;
```

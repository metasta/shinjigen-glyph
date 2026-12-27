# 新字源字形表の再利用版

字形の照合や集計に使えるよう、見出し、字形間の関係、見出しのない字形の索引を収めました。底本の抜粋・要約を含む備考と根拠文、語義や異説などを記した限定文は収録していません。**関係の解釈には、同じコミットから作った研究版で限定や根拠を確認してください。**

[ライセンスの適用範囲](LICENSE)と[出典・表示例](NOTICE.txt)は再利用版にも適用されます。独自の調査データのうち、metasta が権利を持つ部分には [CC BY 4.0](LICENSE-CC-BY-4.0) を適用します。底本や照合資料について第三者が持つ権利は許諾の対象外です。

## 研究版と対応を確かめる

ZIP内の `VERSION` に版番号があります。両版のSQLiteで `SELECT key, value FROM metadata WHERE key IN ('version', 'data_sha256');` を実行し、両方の値が一致することを確かめてから `citation_id` を使います。`data_sha256` は限定文を含む元のデータから計算するため、再利用版だけでは再計算できません。展開したファイルの破損は同梱の `SHA256SUMS` で検査できます。

## ファイルを選ぶ

`shinjigen-reuse.sqlite3` の次の3表を、同じ列順でTSVにも収めています。TSVはUTF-8のタブ区切りで、先頭行は列名です。未記載の値はTSVでは空欄、SQLiteでは `NULL` です。SQLiteの `metadata` 表には `key = 'notice'` で出典と利用条件を記録しています。

| TSV | SQLiteの表 | 1行の単位 | データ行数 |
| --- | --- | --- | ---: |
| `reuse.entries.tsv` | `entries` | 検字番号ごとの見出し | 10,021 |
| `reuse.relations.tsv` | `relations` | 関係とその出典 | 1,668 |
| `reuse.unlisted.tsv` | `unlisted` | 見出しのない字形 | 481 |

検字番号は末尾の `'` も含めて文字列として読み込みます。互換漢字や異体字セレクタを保つため、取り込み時の文字の正規化は避けてください。

## 親字と異体字をまとめる

`entries` の `number` は検字番号、`parent` は親字または新字の検字番号です。同じ `parent` の行を集め、`position` で並べると掲載順になります。`kind` は底本での種別、`page` は見出しの本文ページです。`glyph` は字形を表す文字列、`ucs` は基底文字の符号位置、`mj` は対応するMJ文字図形名です。

## 関係の数え方と出典

`relations` の `subject_glyph` をA、`object_glyph` をBとします。`relation` が「省略形」なら「AはBの省略形」、「加える」なら「Bに部品を加えてAとした」と読みます。`subject` と `object` はそれぞれの検字番号です。見出しがない場合は番号を空け、字形を残します。

`source_number` は説明がある項目の検字番号です。AやBとは別の項目の場合もあります。`section` と `page` はその説明の欄と本文ページです。

- `citation_id` は研究版の `shinjigen.relations.tsv` で、列名の次の行を1としたデータ行の番号です。
- `relation_id` は研究版のA・関係の種類・B・限定が同じなら、出典が違っても同じ番号です。限定だけが違う関係も区別します。両方の番号とも版をまたいでの照合には使えません。
- `has_qualifier` は研究版に限定文があれば1、なければ0です。0でも、あらゆる文脈で両字を置き換えられることを意味しません。

次の例では、137「仙」と380「僊」の関係に限定があることが分かります。研究版の対応する行で、どの時代についての説明かを確認できます。

```sql
SELECT citation_id, subject_glyph, relation, object_glyph, has_qualifier,
       source_number, section, page
FROM relations
WHERE subject = '137' AND object = '380';
```

出典別の1,668件を、限定の違いを残してまとめると1,563件になります。

```sql
SELECT count(*), count(DISTINCT relation_id) FROM relations;
```

## 見出しのない字形を引く

`unlisted` の `glyph` を、番号のない側の `subject_glyph` または `object_glyph` と照合します。`［…］` は入力者による字形説明、`※(…)` は部品の配置などを示す表記です。文字だけに切り詰めると異なる形が混ざることがあります。

`ucs` と `mj` は見出しと同じ意味です。`citations` は出典別の出現回数、`first_page` は最初の本文ページ、`category` は字形説明の分類です。詳しい字形説明や入力者註は研究版で確認できます。

リポジトリから作る場合は、同じコミットで `python3 shinjigen.py reuse` と `python3 shinjigen.py package` を実行します。出力先はそれぞれ `build/shinjigen-glyph-reuse.zip` と `build/shinjigen-glyph.zip` です。

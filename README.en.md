# Shinjigen Glyph Table · 新字源字形表

[日本語](README.md) · [Download the latest dataset (ZIP)](https://github.com/metasta/shinjigen-glyph/releases/latest/download/shinjigen-glyph-reuse.zip) · [All releases](https://github.com/metasta/shinjigen-glyph/releases)

This dataset records how 10,021 kanji headwords and variants appear in a Japanese dictionary. You can look up a printed form by its dictionary entry number, compare it with a glyph in the Japanese MJ character database, or trace a relationship between two forms to a page in the dictionary.

**Source dictionary.** 小川環樹, 西田太一郎 and 赤塚忠 (eds.), 『角川 新字源 改訂版』 (*Kadokawa Shinjigen*, revised edition, 改訂版二四版). Kadokawa Shoten, 20 January 1997. ISBN 4-04-010804-3. Page numbers refer to the printed pages 1–1,176. Classifications such as 新字 and 旧字 follow this edition.

## Choose a download

- **For data analysis**, download `shinjigen-glyph-reuse.zip` from [Releases](https://github.com/metasta/shinjigen-glyph/releases). Extract it and open `shinjigen-reuse.sqlite3` or import the three UTF-8 TSV files. Each TSV starts with column names. Missing values are blank in TSV and `NULL` in SQLite.
- **For the searchable research edition**, download **Source code (zip)** from the same release and [build the offline viewer](#build-the-offline-viewer). The source includes Japanese excerpts and summaries, editorial notes and qualifications omitted from the reuse ZIP. The viewer and the source descriptions are in Japanese.

| File in the reuse ZIP | SQLite table | What each row represents |
| --- | --- | --- |
| `reuse.entries.tsv` | `entries` | One numbered form (10,021 rows) |
| `reuse.relations.tsv` | `relations` | One source for a relationship (1,668 rows) |
| `reuse.unlisted.tsv` | `unlisted` | A form mentioned in a relationship without its own entry number (481 rows) |

## Look up a printed form

Run this query in `shinjigen-reuse.sqlite3` to see why a Unicode code point alone can be ambiguous.

```sql
SELECT number, glyph, kind, mj, ucs, page
FROM entries
WHERE ucs = 'U+61A7'
ORDER BY position;
```

| number | glyph | kind | mj | ucs | page |
| --- | --- | --- | --- | --- | --- |
| 2692 | 憧 | 新字 | MJ011935 | U+61A7 | 388 |
| 2692' | 憧 | 旧字 | MJ011936 | U+61A7 | 388 |

Both rows may look identical in your font. The dictionary distinguishes the newer form (新字) from the older form (旧字).

- Keep `number` and `parent` as **text**. A trailing apostrophe is part of the entry number. Group by `parent` to find the headword and its variants.
- `mj` identifies the closest recorded match in the [MJ character information table](https://moji.or.jp/mojikiban/mjlist/). Fine details can differ from the print.
- `ucs` gives the base Unicode code point used for lookup. The `glyph` string may also contain a variation selector as part of an ideographic variation sequence (IVS). Preserve the original strings, including compatibility ideographs and variation selectors.

The `relations` table records 1,563 distinct relationships. Count distinct `relation_id` values to group repeated sources. A `has_qualifier` value of 1 means that the research edition specifies a condition, such as a historical period or a particular sense. Check that context before interpreting a relationship.

To locate the corresponding record, use `citation_id` as the one-based data row number in `shinjigen.relations.tsv`, skipping the header. First check that `version` and `data_sha256` in the two SQLite `metadata` tables match. Both IDs can change between versions.

## Build the offline viewer

From the directory containing `shinjigen.py`, run the following command with Python 3.9 or later. Only the standard library is needed. You can build the viewer without the dictionary PDF, which is not included.

```sh
python3 shinjigen.py build
```

Open `build/shinjigen.html` in a browser. Try `瓣` in the default search to see the group under 弁. The research TSVs and `shinjigen.sqlite3` are in the same directory.

More detail in Japanese is available in the [search guide](SEARCH.md), [research schema](DATABASE.md), [reuse schema](REUSE.md) and [editorial record](REVIEW.md).

## Citation and reuse

Cite the version you used. The following example cites the first release.

> metasta (2026). *新字源字形表* [Shinjigen Glyph Table] (Version 1.0.0) [Data set]. https://github.com/metasta/shinjigen-glyph/releases/tag/v1.0.0

For an individual form, include the entry number, printed page and MJ identifier where available. See [CITATION.cff](CITATION.cff) for machine-readable metadata.

The code uses the [MIT License](LICENSE-MIT). Contributions to the data and documentation owned by metasta are available under [CC BY 4.0](LICENSE-CC-BY-4.0). These grants exclude third-party rights in the dictionary and reference materials. The MJ character information table is a work of IPA provided under [CC BY-SA 2.1 Japan](https://creativecommons.org/licenses/by-sa/2.1/jp/). See [license scope](LICENSE) and [credits](NOTICE.txt).

To [report an issue](https://github.com/metasta/shinjigen-glyph/issues/new/choose), include the version, entry number or character, and a description of the discrepancy. Please keep scans and long excerpts out of public reports. [Contribution guide in Japanese](CONTRIBUTING.md).

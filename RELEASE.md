# 新字源字形表の版管理と公開手順

[日常の訂正](UPDATE.md)は、変更をコミットしてpushすれば完了です。新しいZIPを配布するときだけ、次の手順に進みます。

## 公開前の確認

個別の訂正をまとめて `1.0.1` として公開する例です。版番号は[変更内容](#版番号の付け方)に合わせて読み替えます。

1. **版を決める。** [VERSION](VERSION) を `1.0.1` にし、[CHANGELOG.md](CHANGELOG.md) の先頭の版見出しも `1.0.1` にそろえます。確定日と前版からの変更を書き、旧版の記録は残します。
2. **検査してpushする。** [通常の検査と表示確認](UPDATE.md#2-検査して表示を確かめる)を行い、`python3 shinjigen.py --version` で版番号を確認します。正式版の変更をコミットし、`master` にpushします。
3. **タグを付ける。** [検査と生成](https://github.com/metasta/shinjigen-glyph/actions/workflows/check.yml)で両方のPython環境の検査が通ったら、`git log -1 --oneline` で手元の最新コミットが検査済みのものと一致することを確認します。その状態で次を実行します。

```sh
git tag -a v1.0.1 -m '新字源字形表 1.0.1'
git push origin v1.0.1
```

4. **配布物を確認する。** `git status --short` が空で、手元がタグを付けたコミットのままであれば、`python3 shinjigen.py reuse` を実行します。できた `build/shinjigen-glyph-reuse.zip` を使います。[GitHub Actionsで取得する方法](#githubでの検査と配布)もあります。ZIPを空のフォルダに展開し、`VERSION` が `1.0.1` であることと、[収録ファイル](REUSE.md#ファイルを選ぶ)を確認します。
5. **公開する。** 下の表に従って照合し、[リリース](https://github.com/metasta/shinjigen-glyph/releases)の下書きで既存のタグ `v1.0.1` を選びます。[配布範囲](#配布範囲)を確認し、再利用版ZIPだけを添付します。変更点、除外した列、利用条件、添付ZIPのSHA-256を本文に記載して公開します。

| 実行する場所 | コマンド（macOS） | 確認すること |
| --- | --- | --- |
| 展開先の `SHA256SUMS` があるフォルダ | `shasum -a 256 -c SHA256SUMS` | 全ファイルが `OK` |
| 添付するZIPを置いたフォルダ | `shasum -a 256 shinjigen-glyph-reuse.zip` | 表示された値をリリース本文に転記 |

Linuxでは `shasum -a 256` を `sha256sum` に置き換えます。SQLiteのバージョンなどでZIPのバイト列が変わる場合があるため、実際に添付するZIPで計算します。

## 公開後の確認

公開ページから再利用版ZIPをダウンロードし、SHA-256がリリース本文と一致することを確認します。

次に `master` の [CITATION.cff](CITATION.cff) で `version`、`date-released`（公開日）、`url`（その版のリリースページ）を更新し、[日本語](README.md#データを引用する)と[英語](README.en.md#citation-and-reuse)の引用例も確認します。この変更をコミットしてpushします。

候補版の作業中は直近の正式版の引用情報を残します。公開済みのタグと添付ファイルはそのまま残し、追加の訂正は次の版にまとめます。

利用したデータを特定するには、リポジトリのURLとタグまたはコミットIDを記録します。個々の字形に言及するときは、検字番号と底本の本文ページも添えてください。版ごとの修正は[変更履歴](CHANGELOG.md)で確認できます。

## 版番号の付け方

[VERSION](VERSION) の番号は調査データとプログラムに共通です。底本の版とは別に付けます。正式版のタグは版番号の前に `v` を付けます。たとえば初回の正式版 `1.0.0` に対応するタグは `v1.0.0` です。候補には `1.0.0-rc.1` のように候補番号を付けます。

| 変更内容 | 1.0.0 の次の例 |
| --- | --- |
| 既存の列の削除、意味の変更、検字番号の振り直しなど、従来の読み込み方法や照合方法を変更する必要がある | 2.0.0 |
| 既存の使い方を保ったまま、関係の種類、新しい索引、検索機能などを追加する | 1.1.0 |
| 個別の字形・出典の校訂、不具合の修正、説明の訂正 | 1.0.1 |

複数の変更がある場合は、表で最も上にある該当行に従います。校訂によって検索結果や件数は変わります。`citation_id` と `relation_id` は同じデータ内でのみ使える番号です。研究版と再利用版の対応は[版番号と照合値](REUSE.md#研究版と対応を確かめる)で確認してください。

## 配布範囲

添付するのは再利用版の `shinjigen-glyph-reuse.zip` だけです。研究版のZIP、閲覧用HTML、底本PDF、照合用の一覧表やフォントは添付しません。

[GitHubがタグから自動生成するソースアーカイブ](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases)には、公開リポジトリの元データ、文書、テストも含まれます。そこには底本の抜粋・要約が残ります。公開前には添付ファイルとソースの両方について[点検結果](REVIEW.md#初回配布に向けた備考の点検)と[第三者の資料の扱い](LICENSE)を確認します。

## GitHubでの検査と配布

[検査と生成](.github/workflows/check.yml)は、`master` へのpushとプルリクエストで動きます。Python 3.9と3.15でデータを検査し、テスト、生成、ZIPの展開と照合を行います。原典の目視確認と[MJ文字情報一覧表との再照合](REVIEW.md#再検査と今後の校訂)はローカルで行います。

タグを指定して実行する場合は、[GitHub CLI](https://cli.github.com/manual/gh_workflow_run) で `gh workflow run check.yml --ref v1.0.1` を実行します。[ブラウザから実行](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow)する場合は、タグと同じコミットを指すブランチを選びます。

[Actionsの「検査と生成」](https://github.com/metasta/shinjigen-glyph/actions/workflows/check.yml)を手動で実行すると、Python 3.15で生成した再利用版 `shinjigen-glyph-reuse.zip` だけを7日間保存します。両方のPython環境で検査が通ったら、実行結果の「Artifacts」から取得できます。[ダウンロード](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/download-workflow-artifacts)にはGitHubへのサインインが必要です。研究版も検査しますが、成果物として保存しません。手元で `python3 shinjigen.py package` を実行すると作成できます。

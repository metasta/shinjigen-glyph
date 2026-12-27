# 新字源字形表の版管理と公開手順

利用したデータを特定するには、リポジトリのURLとタグまたはコミットIDを記録します。個々の字形に言及するときは、検字番号と底本の本文ページも添えてください。版ごとの修正は[変更履歴](CHANGELOG.md)で確認できます。

## 版番号の付け方

[VERSION](VERSION) の番号は調査データとプログラムに共通です。底本の版とは別に付けます。正式版のタグは版番号の前に `v` を付けます。たとえば初回の正式版 `1.0.0` に対応するタグは `v1.0.0` です。候補には `1.0.0-rc.1` のように候補番号を付けます。

| 変更内容 | 1.0.0 の次の例 |
| --- | --- |
| 既存の列の削除、意味の変更、検字番号の振り直しなど、従来の読み込み方法や照合方法を変更する必要がある | 2.0.0 |
| 既存の使い方を保ったまま、関係の種類、新しい索引、検索機能などを追加する | 1.1.0 |
| 個別の字形・出典の校訂、不具合の修正、説明の訂正 | 1.0.1 |

複数の変更がある場合は、表で最も上にある該当行に従います。校訂によって検索結果や件数は変わります。`citation_id` と `relation_id` は同じデータ内でのみ使える番号です。研究版と再利用版の対応は[版番号と照合値](REUSE.md#研究版と対応を確かめる)で確認してください。

## 初回の配布範囲

添付するのは再利用版の `shinjigen-glyph-reuse.zip` だけです。研究版のZIP、閲覧用HTML、底本PDF、照合用の一覧表やフォントは添付しません。

[GitHubがタグから自動生成するソースアーカイブ](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases)には、公開リポジトリの元データ、文書、テストも含まれます。そこには底本の抜粋・要約が残ります。公開前には添付ファイルとソースの両方について[点検結果](REVIEW.md#初回配布に向けた備考の点検)と[第三者の資料の扱い](LICENSE)を確認します。

## GitHubでの検査と配布

[検査と生成](.github/workflows/check.yml)は、`master` へのpushとプルリクエストで動きます。Python 3.9と3.15でデータを検査し、テスト、生成、ZIPの展開と照合を行います。原典の目視確認と[MJ文字情報一覧表との再照合](REVIEW.md#再検査と今後の校訂)はローカルで行います。

[Actionsの「検査と生成」](https://github.com/metasta/shinjigen-glyph/actions/workflows/check.yml)を手動で実行すると、Python 3.15で生成した再利用版 `shinjigen-glyph-reuse.zip` だけを7日間保存します。両方のPython環境で検査が通ったら、実行結果の「Artifacts」から取得できます。[ダウンロード](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/download-workflow-artifacts)にはGitHubへのサインインが必要です。研究版も検査しますが、成果物として保存しません。手元で `python3 shinjigen.py package` を実行すると作成できます。

## 公開前の確認

1. [変更履歴](CHANGELOG.md)と `VERSION` をそろえます。正式版にする際は候補の接尾辞を外し、履歴に正式版の確定日と候補からの変更を記録します。
2. 下記のコマンドでその状態を検査し、両版を作り直します。展開先は版ごとに新しい空のディレクトリを使います。
3. 再利用版を展開し、`VERSION` と、[再利用版の仕様](REUSE.md)にあるTSV 3点・SQLite、仕様書、出典、ライセンス、`SHA256SUMS` を確認します。展開先で `shasum -a 256 -c SHA256SUMS`（macOS）または `sha256sum -c SHA256SUMS`（Linux）を実行します。
4. 正式版のコミットを `master` にpushし、[GitHub Actions](.github/workflows/check.yml)で両方のPython環境の検査結果を確認します。そのコミットに公開用のタグを付け、タグをpushします。そのタグで「検査と生成」を手動実行し、取得した再利用版でも手順3を繰り返します。
5. [GitHub Releases](https://docs.github.com/ja/repositories/releasing-projects-on-github/managing-releases-in-a-repository)の下書きでタグと対象コミットを確認します。再利用版だけを添付し、変更内容、対象外の列、利用条件、添付したZIPのSHA-256を本文に記載してから公開します。

```sh
python3 shinjigen.py --version
python3 shinjigen.py check
python3 -m unittest -q
python3 shinjigen.py package
python3 shinjigen.py reuse
```

ZIP自体のSHA-256は、実際に添付するファイルに対して `shasum -a 256 shinjigen-glyph-reuse.zip` などで求めます。SQLiteのバージョンなどによって、格納した値が同じでもZIPのバイト列は異なる場合があります。

公開後は `master` の [CITATION.cff](CITATION.cff) で `version`、`date-released`（公開日）、`url`（その版のリリースページ）を更新し、[日本語](README.md#データを引用する)と[英語](README.en.md#citation-and-reuse)の引用例も確認します。候補版の作業中は直近の正式版の引用情報を残します。

公開後に修正するときは、新しい版番号で変更履歴を追加します。公開済みのタグと添付ファイルはそのまま残します。

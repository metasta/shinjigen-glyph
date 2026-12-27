# 新字源字形表

『角川 新字源 改訂版』（小川環樹・西田太一郎・赤塚忠編、角川書店、1997年1月20日発行の改訂版二四版）に掲げられた字形を、検字番号順にまとめた表です。親字とその異体字の関係、対応するMJ文字図形名、字形についての記述を調べられます。

全10,021件のうち、親字と新字が合わせて7,272件、これらに付く旧字・本字・古字・別体・俗字・誤字が2,749件です。「誤字」も辞書での分類です。新字・旧字の区別は底本に従っており、2010年の常用漢字表改定後の扱いと異なる場合があります。

## 字形を引く

リポジトリのルートで次のコマンドを実行し、生成した `build/shinjigen.html` をブラウザで開きます。生成には Python 3.9 以降の標準ライブラリを使います。閲覧時はこのHTMLファイルだけで検索できます。

```sh
python3 shinjigen.py build
```

たとえば「瓣」で検索すると、新字「弁」、旧字「辨」「瓣」「辯」、本字「辧」が一緒に表示されます。左端の朱色の線は検索条件に合う行を示します。「本字」がどの字に対する本字なのかは、備考も参照してください。この例の「辧」は「辨」の本字です。

小さな画面では、検索欄の下の「検索例」を開くと、検索語と検索対象をまとめて指定できます。

### 備考から字形を探す

検索対象を「入力者註」に切り替え、`酉 はね` と入力すると、二つの語を註に含む「酉」「酖」「酥」「醯」「醨」「醜」の6件が見つかります。一致した語は黄色で示します。検索結果には「はねずに」のような表現も含まれるので、見出しとMJ文字図形のどちらを説明しているか、前後の文も確認してください。

同じ語を別の範囲で探すには、検索語を残したまま検索対象を切り替えます。たとえば `兔` は「関連字」で引くと468「兔」が、「底本の記述」で引くと8300「逸」が見つかります。「備考全体」では両方が見つかります。

| 検索対象 | コマンドの指定 | 検索方法 |
| --- | --- | --- |
| 漢字・番号 | 指定なし | 漢字・検字番号・MJ文字図形名・UCSの完全一致。漢字1字で検索すると、その字に異体字セレクタを付けた行も対象 |
| 底本の記述 | `--source` | 抜粋・要約とそれに添えた補足の中に、空白で区切った語がすべてある行 |
| 入力者註 | `--comment` | 「入力者註：」以降に、空白で区切った語がすべてある行 |
| 関連字 | `--related` | 入力者註で「関連字」と明記した字の完全一致。現在は「兔」「叱」の2字 |
| 備考全体 | `--note` | 「入力者註：」や区切り記号を含む備考の部分一致。空白も検索語に含める |
| 本文ページ | `--page` | 底本の見出しがあるページの番号に一致する行 |

HTMLでは、ページ番号を選ぶと同じページの見出しを一覧できます。備考の検字番号やMJ文字図形名に下線が付いていれば、選ぶと参照先の見出しに移れます。たとえば7473「西」の註で `7478'` を選ぶと、旧字の「覆」と同じ親字の行が表示されます。ブラウザの「戻る」で元の検索結果に戻れます。検索条件と表示中の組の範囲はURLに残るので、ブックマークもできます。

### コマンドラインで検索する

`build` を実行せず、元の表から直接検索できます。

```sh
python3 shinjigen.py find 瓣
python3 shinjigen.py find "2692'"
python3 shinjigen.py find MJ011936
python3 shinjigen.py find U+61A7
python3 shinjigen.py find --source '陜 別字'
python3 shinjigen.py find --comment '酉 はね'
python3 shinjigen.py find --related 兔
python3 shinjigen.py find --note '豨の別体字'
python3 shinjigen.py find --page 643
```

`--source`、`--comment`、`--related` は、検索語を省くとその記述がある行をすべて返します。`--source` と `--comment` に複数の語を渡すときは、例のようにまとめて引用符で囲みます。

漢字・番号での検索は同じ親字に属する全行を返します。ほかの検索は一致した行だけを返し、`--group` を付けるとHTMLと同じく親字ごとに全行を表示します。`--kind` で種別を指定すると、まずその種別の行から一致するものを探します。たとえば次のコマンドは、俗字の註から4385「遡」を見つけ、親字4382「溯」などと一緒に表示します。

```sh
python3 shinjigen.py find --comment '「月」 二本とも 離れている' --kind 俗字 --group
```

## 二字の関係を引く

HTMLの検索例で「字形間の関係」を選ぶと、1,563件の関係を30件ずつ読めます。二字のどちらからでも検索でき、下表の27種類で絞り込めます。見出しや出典にある下線付きの番号と字を選ぶと、親字と異体字の表示に移ります。通常の検索結果からも「〜との関係を見る」で出典を読めます。

たとえば「汩」と「汨」は、もとは別字で、混用されているとあります。「汩」「汨」のどちらで検索しても、「もと別字」と「混用」の両方が見つかります。どちらの関係も559ページと563ページの説明を読み比べられます。「汨」からはさらに、意味欄の「㵋の異体字」という説明も引けます。

「通用」では「AはBに通用する」と「AとBは通用する」を区別しています。たとえば「九」から引いても「玖は九に通用する」と表示します。この説明は「玖」の語義②に限られます。一方、公文書などで「九」の代わりに「玖」を用いるという参考欄の説明は、「代用」で引けます。

「代用」では、ある字の代わりに使う字を調べられます。たとえば「七」を引くと、公文書などで用いる「漆」「柒」が見つかります。字の中の部品を別の部品に替えた例は「取り替える」で引けます。語義や音が通じる例を探すときは「底本の記述」で `通じ` を検索してください。

検字番号1〜9920の備考から、底本の抜粋・要約に二字の関係が読み取れるものを採りました。同じ二字でも、時代や語義などの限定が異なるときは別々に数えています。

| 関係 | HTMLでまとめた件数 | 出典別の行数 |
| --- | ---: | ---: |
| [別字](REVIEW.md#別字の全件調査) | 181 | 245 |
| [通用](REVIEW.md#通用と混用の全件調査) | 39 | 39 |
| [混用](REVIEW.md#通用と混用の全件調査) | 16 | 18 |
| [本字](REVIEW.md#本字の全件調査) | 49 | 49 |
| [俗字](REVIEW.md#俗字の全件調査) | 67 | 69 |
| [原字](REVIEW.md#原字の全件調査) | 308 | 311 |
| [略字](REVIEW.md#略字の全件調査) | 35 | 35 |
| [別体](REVIEW.md#別体と異体の全件調査) | 23 | 23 |
| [異体](REVIEW.md#別体と異体の全件調査) | 18 | 18 |
| [古字](REVIEW.md#古字の全件調査) | 12 | 12 |
| [異形](REVIEW.md#異形正字誤字の全件調査) | 3 | 3 |
| [正字](REVIEW.md#異形正字誤字の全件調査) | 3 | 3 |
| [誤字](REVIEW.md#異形正字誤字の全件調査) | 6 | 6 |
| [原形](REVIEW.md#原形と古い字形の全件調査) | 11 | 11 |
| [古い字形](REVIEW.md#原形と古い字形の全件調査) | 3 | 3 |
| [変形](REVIEW.md#変形くずれもとの字の全件調査) | 13 | 13 |
| [くずれ](REVIEW.md#変形くずれもとの字の全件調査) | 2 | 2 |
| [もとの字](REVIEW.md#変形くずれもとの字の全件調査) | 2 | 2 |
| [変わった形](REVIEW.md#変わった形の調査) | 252 | 261 |
| [変わる](REVIEW.md#変わるの調査) | 41 | 41 |
| [変える](REVIEW.md#変えるの調査) | 8 | 8 |
| [省略形](REVIEW.md#省略形の調査) | 188 | 208 |
| [省略](REVIEW.md#省略の調査) | 22 | 25 |
| [加える](REVIEW.md#加えるの調査) | 190 | 190 |
| [改める](REVIEW.md#改めるの調査) | 21 | 21 |
| [代用](REVIEW.md#代用の調査) | 42 | 44 |
| [取り替える](REVIEW.md#取り替えるの調査) | 8 | 8 |
| 合計 | 1,563 | 1,668 |

「別体」と「異体」は、底本で同義語として挙げられています。本文の用語を調べられるよう、「別体字」は「別体」、「異体字」は「異体」に含めて別々に記録しました。

検索例の「『窗』の別体」を選ぶと、5699「牕」と5701「窻」が見つかります。どちらも本文では「窗」の別体字ですが、見出しの種別は「牕」が別体、「窻」が俗字です。

検索例の「『賢』の原字と古字」を選ぶと、220ページの「堅」のなりたちにある二つの説を読めます。「臤」を「賢」の原字とする説と、古字とする説です。どちらにも「一説に」と表示します。

「𠤕」（MJ031651）を引くと、「疑」の原字が「𠤕」であるという説明と、「矣」は「𠤕」の異形だとする説を読み比べられます。「異形字」は「異形」に、「正字形」は「正字」に含めました。

「原字」と「原形」は底本の用語に従って区別します。検索例の「『磬』の原字と原形」を選ぶと、715ページで「磬」の原字とする「殸」と、811ページで「磬」の原形とする「声」を見比べられます。後者の出典は「聲」のなりたちです。

「変形」には、字の一部分が変わった例もあります。「乚」で引くと、「亂」の右側を「司」の変形とする説と、「䇂」の変形とする説が見つかります。それぞれの出典にある61「亂」を選ぶと、ほかの説も含めて「亂」のなりたちを読めます。

「変形」「変わった形」「変わる」は、底本の言い回しに合わせて別々に検索できます。「変わった形」に絞って「夕」を引くと、「夜」では「月」が「夕」に変わり、「宵」では「夕」が誤って「月」に変わったと分かります。「誤り」は底本の説明にある場合だけ付けています。

部品を加えてできた字を探すときは、「字形間の関係」で半角の `+` に続けて部品を入力します。たとえば `+人` で、立に人を加えた「位」など26件を引けます。`人` だけなら、元の字か結果が「人」である関係を探します。奉に手（扌）を加えた説明は `+手` と `+扌` のどちらでも見つかります。検索の対象は、底本が加えたと説明している部品です。

「変わる」には「変わった」「変わって」「変わり」などの用例をまとめました。「又」で引くと、「寸」の部首解説と「射」のなりたちに「又 → 寸」、「羞」のなりたちに「又 → 丑」が見つかります。検字番号897で引くと前の2件、898で引くと最後の1件だけを読めます。

検索例の「『网』が変わった三つの形」では、「罕」の㓁、「罔」の𦉰、「買」の罒を見比べられます。このうち「誤り」とあるのは「罕」だけです。

検索例の「『辵』の元の形を比べる」では、「邊」「退」「逌」「道」のなりたちを読めます。どの項目でも変化後の形は「辵」（MJ025752）ですが、元の形はそれぞれ異なります。

検索例の「『不』から『立』へ」では、178ページの「咅」にある二段階の変化をたどれます。途中の字形は、形の近い「文」と縦画を上下に並べて `※(⿱文丨)` と表しました。

「原字」に絞って「漆」を引くと、「うるし」の意では「桼」が「漆」の原字だと分かります。604ページの説明には、「漆」はもと川の名を表したとあります。字の対応が分からない例も含めて探すには、「底本の記述」で「原字」を検索してください。

「略字」に絞って「厂」を引くと、日本で俗に「雁」「鴈」「歴」「暦」の略字として用いるという説明が見つかります。底本が誤用とする例も含むので、検索結果の見出しや `qualifier` 列も確認してください。たとえば「仂」を「働」の略字として用いるのは誤りとあります。

「教育漢字は俗字による」のように相手を示していない説明は「底本の記述」で探せます。HTMLの検索例で「底本で『俗字による』」を選ぶと、この表現を含む138行が見つかります。

見出しの種別と、本文が述べる二字の関係は別々に調べられます。たとえば「羴」は見出しでは「羶」の本字です。「字形間の関係」で「羴」を引くと、この扱いに加え、「羼」の本字とすべきだという底本の提案も読めます。

「誤字」を探すときは、調べたい内容に合わせて検索対象を選びます。

| 調べたい内容 | HTMLでの操作 | 件数 |
| --- | --- | ---: |
| 見出しに「誤字」とある字 | 「漢字・番号」で検索欄を空にし、種別で「誤字」を選ぶ | 34件 |
| 本文で何の誤字かが分かる字 | 「字形間の関係」で検索欄を空にし、関係の種類で「誤字」を選ぶ | 6件 |
| 「常用漢字は誤字による」などの説明も含む備考 | 「底本の記述」で「誤字」を検索する | 9行 |

見出しのない字からも引けます。たとえば「陜」（U+965C）で「字形間の関係」を検索すると、4778「狹」は「陜」の俗字だという説明と、8882「陝」（U+965D）とは別字だという説明が見つかります。入力者註で検索の手がかりとして挙げた「兔」「叱」は「関連字」で引けます。

```sh
python3 shinjigen.py relations 汨
python3 shinjigen.py relations --type 別字 陜
python3 shinjigen.py relations --type 通用 九
python3 shinjigen.py relations --type 代用 七
python3 shinjigen.py relations --type 取り替える 立
python3 shinjigen.py relations --type 混用 MJ014824
python3 shinjigen.py relations --type 本字 2245
python3 shinjigen.py relations --type 本字 羴
python3 shinjigen.py relations --type 俗字 陜
python3 shinjigen.py relations --type 原字 漆
python3 shinjigen.py relations --type 原字 膱
python3 shinjigen.py relations --type 略字 厂
python3 shinjigen.py relations --type 略字 働
python3 shinjigen.py relations --type 別体 窗
python3 shinjigen.py relations --type 異体 汨
python3 shinjigen.py relations 賢
python3 shinjigen.py relations --type 古字 巫
python3 shinjigen.py relations MJ031651
python3 shinjigen.py relations --type 異形 明
python3 shinjigen.py relations --type 正字 起
python3 shinjigen.py relations 磬
python3 shinjigen.py relations --type 原形 㢟
python3 shinjigen.py relations --type 古い字形 御
python3 shinjigen.py relations --type 変形 乚
python3 shinjigen.py relations --type くずれ 卞
python3 shinjigen.py relations --type もとの字 隣
python3 shinjigen.py relations --type 変わった形 夕
python3 shinjigen.py relations --type 変わった形 网
python3 shinjigen.py relations --type 変わった形 辵
python3 shinjigen.py relations --type 変わる 又
python3 shinjigen.py relations +人
python3 shinjigen.py relations --type 改める 歩
python3 shinjigen.py relations ⿱文丨
python3 shinjigen.py relations 旉
python3 shinjigen.py relations MJ013116
python3 shinjigen.py relations MJ057397
python3 shinjigen.py relations MJ000025
python3 shinjigen.py find --source 変わった形
python3 shinjigen.py relations --type 誤字
python3 shinjigen.py find --source 誤字
python3 shinjigen.py find --source 古字
python3 shinjigen.py find --source '別体 異体'
python3 shinjigen.py find --source 略字
python3 shinjigen.py find --source 原字
python3 shinjigen.py find --source 俗字による
```

HTMLの検索例「『敷』の二つの『旉』」では、「尃」が変わった二つの形を比べられます。`旉` または `U+65C9` で両方を、`MJ013115` と `MJ013116` でそれぞれの形を引けます。フォントによっては同じ形に見えるため、検索結果に添えたMJ文字図形名でも区別できます。

HTMLの検索例「『流』の二つの『㐬』」では、同じ文字の字形を区別すると、検索結果がどう変わるかを確かめられます。「流」のなりたちでは、最初の㐬󠄂（MJ057397）が「育」の原形で、それが次の㐬󠄁（MJ000025）に変わったとあります。

| 「字形間の関係」の検索語 | 「流」を出典とする検索結果 |
|---|---|
| `㐬` または `MJ057397` | 「育」の原形と、二つの「㐬」の間の変化 |
| `MJ000025` | 二つの「㐬」の間の変化のみ |

「㐬」と「MJ000025」では、表のほかに3615「梳」の説明も見つかります。

検索語には漢字・検字番号・MJ文字図形名・UCSを指定できます。見出しのない字も、漢字（異体字セレクタを含む）や基底文字のUCS、備考でその字に添えたMJ文字図形名で引けます。字形説明だけで表した字は、`［こえだのある木の形］` のように角括弧を含めて指定してください。`※(广＋敝)` や `※(⿱文丨)` の形式では、HTMLとコマンドラインで括弧の中身だけを指定しても引けます。

一つの文字に複数の字形がある場合、漢字に説明を添えて形を指定できるものもあります。たとえば `㞷` で引くと、次の3件が見つかります。

| 1件に絞る検索語 | 出典 | 説明 |
|---|---|---|
| `㞷［中央の縦画は上下に続く］` | 788「匡」 | 王はこの形の省略形 |
| `㞷［上部は止の形］` | 2331「往」 | この形が往の原字 |
| `MJ000836` | 8221「迋」 | 王はこの形の省略形 |

見出し922の `叜` は、番号 `922` でもMJ文字図形名 `MJ008013` でも引けます。異体字セレクタを付けた `叜󠄀`（U+53DC U+E0100）を指定すると、抜粋でこの組み合わせに同じMJ文字図形名を添えた2938「𢯱」の説明に絞れます。

HTMLの検索例「『與』から『与』へ」では、835ページの説明を二段階に分けて読めます。「與」の略字として使われた「与」は、下の横画が右の縦画を突き抜けません。この形が変形して、常用漢字の「与」になったとあります。

「与」または `U+4E0E` で検索すると両方の字形に関わる説明を引けます。検字番号 `6625` やMJ文字図形名 `MJ006310` で検索すると、見出しの字形に関わる説明だけが見つかります。

指定した字形に直接関わる行を、出典ごとに返します。たとえば2248「辧」は2245「辨」の本字なので、どちらの番号でも引けます。同じ親字に属する2244「弁」を指定しても、この関係は検索結果に入りません。

## 見出しのない字形を探す

「字形間の関係」に現れる字や部品のうち、対応する見出しがない481種類を索引にまとめました。漢字で表せない図や、見出しと細部が異なる形も含みます。備考だけにある字は「底本の記述」や「入力者註」で探してください。

HTMLの検索対象を「見出しのない字形」に切り替えると、検索欄が空なら採録した出典のページ順に一覧が出ます。字形や説明の一部、MJ文字図形名、UCSで絞り込めます。たとえば `豆寸` を入力すると、`𭔰`（U+2D530）が見つかります。字形を選ぶと、9497「闘」で旧字の音符を「斲」からこの形に変えたという説明に移ります。

手元のフォントで字が表示されない場合にも調べられるように、字形説明から文字を特定した箇所には、元の説明を `［構成：⿰豆寸］` のように残しました。「字形間の関係」では、次の検索語で同じ出典を引けます。

```sh
python3 shinjigen.py relations 𭔰
python3 shinjigen.py relations U+2D530
python3 shinjigen.py relations ⿰豆寸
```

同じ文字に複数の字形が対応することもあります。たとえば「字形間の関係」で `𮅕`（U+2E155）を引くと、895「篡」と6205「纂」が見つかります。どちらも「算」が変わった形ですが、細部が異なります。`［篡から厶を除いた形］` で引くと、895だけが見つかります。

[字形と出典の対応表](REVIEW.md#見出しのない字形の照合)には、文字を特定した根拠と、字形説明を残した例があります。

### 図や部品を説明から探す

「見出しのない字形」で「字形説明のみ」を選ぶと、文字を特定せずに記録した180種類を一覧できます。さらに絞るには、同じ選択欄で「字の一部」「部品の配置」「象形図」「細部の違い」「線の形」「古い字形」のいずれかを選びます。[分類の基準と例](REVIEW.md#字形説明の分類)も参照してください。

たとえば「象形図」を選び、`ちり取り 両手` と入力すると、514ページの「棄」と765ページの「糞」の図が見つかります。空白で区切った語は順不同です。リンクを選ぶと、その形を使った関係と出典を読めます。関係の表と索引で表記が異なる場合は、リンクの下に元の表記も示します。

コマンドラインでは `unlisted` で同じ索引を検索できます。検索語を省くと、指定した分類の全件を表示します。

```sh
python3 shinjigen.py unlisted --category 象形図 'ちり取り 両手'
python3 shinjigen.py unlisted --category 古い字形
python3 shinjigen.py unlisted --category 字形説明のみ
python3 shinjigen.py unlisted '微 山'
```

`微 山` または `山一` で引ける字形は1種類で、関係は2件、出典は3行です。「徵」「徽」「黴」に共通する省略形は、中央に山とその下の一だけを残しています。省略前の「微」は「徵」では2377、「徽」「黴」では2376なので、二つの関係に分けています。

`十 口 冖` で検索すると、「囊」「東」にある形と、さらにその下に石を置いた「蠹」の形が見つかります。`十 口 冖 石` と入力すれば、「蠹」の形だけに絞れます。

出典を読むには、検索結果の先頭列 `glyph` をそのまま `relations` に渡します。たとえば `python3 shinjigen.py relations '［ちりとりを両手でもった形］'` で「糞」の説明を読めます。

## 同じ字に見えるとき

たとえば「憧」は、検字番号 `2692` と `2692'` のどちらも `U+61A7` です。字形はMJ文字図形名で区別できます。

| 検字番号 | 種別 | MJ文字図形名 | 親字番号 | 本文ページ |
| --- | --- | --- | --- | --- |
| 2692 | 新字 | MJ011935 | 2692 | 388 |
| 2692' | 旧字 | MJ011936 | 2692 | 388 |

表示される形はフォントによって変わります。MJ文字図形と紙面に細部の違いがある場合は、備考の「入力者註」も参照してください。UCSは検索用に便宜的に対応づけており、[MJ文字情報一覧表](https://moji.or.jp/mojikiban/mjlist/)の「対応するUCS」と異なる場合があります。

## データを利用する

字形表の元データはルートにある `shinjigen.*.txt` 10ファイルです。各ファイルはUTF-8のタブ区切りで、見出し行はありません。ファイル名は収録範囲を示します。1行が1件です。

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

`build` コマンドは閲覧用HTMLのほか、次の4ファイルを生成します。字形表の本文ページ（`page`）は [pages.tsv](pages.tsv) から補います。

- `build/shinjigen.tsv` は見出し付きの全8列です。第1〜7列と欠損値の表記は元の表と同じです。
- `build/shinjigen.relations.tsv` は[関係の元データ](relations.tsv)に根拠となる備考の記述を加えた表です。列の読み方は[校訂記録](REVIEW.md#関係の表の読み方と検査)を参照してください。
- `build/shinjigen.unlisted.tsv` は見出しのない字形の索引です。列の意味は下の `unlisted` テーブルと同じです。UCSとMJ文字図形名の未記載は `-`、`structure`、`category`、`description` の未記載は空欄です。
- `build/shinjigen.sqlite3` の `entries` テーブルは先頭に掲載順（`position`）を加えた9列です。第2〜4列の未記載値はSQLの `NULL` に変換し、空の備考は空文字列のまま残します。`variants` ビューでは、異体字の各行に親字の漢字とMJ文字図形名を付けています。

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

### 備考の読み方

備考には、底本からの抜粋や要約のほか、入力者の観察や意見を収めています。「なりたち」「意味」「（参考）」などは紙面での記載箇所を示します。「教育漢字」「人名用漢字」などの扱いは底本の刊行当時のものです。

たとえば544「冴」の備考は、前半が「意味」欄の「（形声。音符牙。もと、冱の誤字）」、後半が「参考」にある新字体の使い方です。この二つの記述の区切りには `;` を使います。「入力者註：」以降は入力者の記述です。抜粋に添えたMJ文字図形名や［＝処］のような補足、途中の省略を示す［中略］も入力者が加えたものです。

字の一部の変化も調べられます。`python3 shinjigen.py relations --type 省略形 𠘨` で、「凧」「凩」「凪」の外側を「風」、「凰」の外側を「鳳」の省略形とする説明を読み比べられます。画や部品を省く過程は「省略」で引けます。省略形を採用したとだけ述べる例も探すには `python3 shinjigen.py find --note 省略形` を使います。

本文1〜1,176ページの親字・新字7,272項目を調べ、1,845項目の2,234行に底本の記述を収めました。旧字や別体に関する説明は、その字形の行に記録している場合があります。備考が空のときや入力者註だけのときは、同じ親字に属するほかの行も確認してください。底本の説明は抜粋しているため、検索で見つからない記述もあります。

### 入力者註を読む

入力者註は426件あります。字形を比べるときは、註で挙げた部品と画に注目してください。たとえば8502「醉」と8540「醯」はどちらも「酉」の内側に註があります。「醉」では「儿」の下の横画が右の縦画から離れること、「醯」では「儿」の右脚が上にはねることを記しています。註にない部分まで形が一致するとは限りません。

「旧註」は校訂前の入力者註を指します。`python3 shinjigen.py find --comment '？'` で、旧註の提案を引用した22件を読めます。提案された字形と、第2列に登録した字形が違う場合があります。[記述基準と再点検の結果](REVIEW.md#入力者註の記述基準と再点検)に具体例を挙げました。

### 備考から参照先を探す

- 見出しにない「叱」から947「𠮟」を引くには、`python3 shinjigen.py find --related 叱` を使います。
- 底本からの抜粋にある `→` は縦組みの矢印を横書きにしたものです。音を示す場合や、見出しにない字を示す場合もあります。たとえば4777「狭」の備考にある「陜」は、`python3 shinjigen.py find --note 陜` で検索すると、8882「陝」の参考欄にも見つかります。
- 熟語の表記には旧字を併記することがあります。8396「避」の「避諱」にある「→欠画」をたどるには、`python3 shinjigen.py find 欠` で同じ親字の行をまとめて表示します。3906「缺」の備考に「欠（缺）画（畫）」の説明があります。
- `国：` は紙面で「国」を四角で囲んだ箇所を示します。たとえば `python3 shinjigen.py find --note '国：'` で、5898「米」の「アメリカ」の語義と、熟語「米寿」の説明を同じ行で読めます。

校訂記録には[既存の備考と本文の照合結果](REVIEW.md#備考と本文の照合)、[採録基準と全巻の調査結果](REVIEW.md#字形に関する記述の採録漏れ調査)、[備考の表記と参照先の点検結果](REVIEW.md#備考の表記と参照先の点検)をまとめました。矢印が指す熟語の掲載ページも確認できます。

## 修正と再検査

修正の根拠、ページ索引の作り方、今後の照合手順は[校訂記録](REVIEW.md)にまとめました。備考が空でも第6列の後ろのタブを残します。関係の表で字形説明を追加・変更・削除したときは、[字形説明の分類表](descriptions.tsv)の対応する行も更新します。編集後は以下を実行してください。

```sh
python3 shinjigen.py check
python3 -m unittest -v
python3 shinjigen.py build
```

原典や照合用の資料はローカルの `source/` に置きます。`source/`、PDF、生成先の `build/` はGitの管理対象外です。検査・検索・生成に原典PDFは不要です。

MJ文字図形名を指定して組版する場合は、従来の `cat shinjigen.*.txt | sh util/shinjigen2tex.sh > build/shinjigen.tex` も使えます。事前に `build/` を作成してください。TeXの組版には `ipamjm` パッケージが必要です。

# Changelog

## Unreleased

### 変更（スキル名の統一）
- スキル名の規則を「単語の区切りは `-`、末尾は `-skill`、名前から用途が分かること」に統一した。`name`・ディレクトリ名・参照を次のとおり改名。
  - `easy_i18n` → `app-i18n-localization-skill`
- 導入済みの旧名フォルダは残るため、手動で削除するか skills-updater（旧名の自動削除に対応）で更新する。

## 0.2.0 - 2026-12-05

0.1.1 の再レビューで見つけた欠陥を、共通の ICU 構文解析器を土台に直した版。

### 変更（互換性に注意）

- convert: 変換できない文（Chrome の複数形、Android の完全一致・select・offset・入れ子）を、壊れた生の ICU として書かずに `SKIPPED` と表示して終了コード 1 で止まるようにした。承知の上で進める場合は `--allow-unconverted`。
- validate: 厳格モードの既定は維持しつつ、部分訳のための `--allow-missing --min-coverage` を追加。正本が読めない場合は終了コード 2。
- テンプレートの `home.items` から `=0` を外し、0 件の文を別キー `home.items_empty` に分けた。

### 修正

- convert（Android）: 単純な複数形を `<plurals>` に変換。`zh-Hans-CN` と `zh-Hant` が同じ `values-zh` に潰れる問題を修正（`values-b+zh+Hans+CN` 形式）。変数の位置番号を正本ロケールの登場順に固定（従来は訳文の語順で番号が変わり、コードの引数順とずれた）。ICU の引用（`''` と `'{x}'`）を解釈し、アポストロフィの二重エスケープを解消。数値・配列など文字列でない値、リソース名の衝突、Java 予約語を検出。`%` は引数のある文だけ `%%`、ない文は `formatted="false"`。
- convert（Chrome）: ロケールを Chrome の対応集合に写像（`zh_CN` `zh_TW` `pt_BR` など）。リテラルの `$` を `$$` に。プレースホルダの位置番号を正本順に固定。キー名の衝突とプレースホルダ名の大文字小文字衝突を検出。`_notes.json` を `description` に反映。
- convert: 擬似ロケール（en-XA、ar-XB）を出力から除外。
- validate: ICU の引用規則を解釈（誤検知の解消）。入れ子の plural/select ごとに `other` を検査。HTML タグと printf トークンの一致を検査。言語ごとの複数形カテゴリを検査。配列・数値などの値とキーの衝突を検出。
- pseudo: HTML タグ（属性込み）、URL、printf、Chrome プレースホルダを保護（従来はタグと URL を壊していた）。不正な ICU はエラーにする。

### 追加

- `scripts/translate_diff.py`: サービスに依存しない差分翻訳（status / export / import / review / adopt / prune）。
- `scripts/_icu.py` と `scripts/_catalog.py`: 共通の ICU 構文解析器とカタログ読み込み。
- `tests/`（44 件）と GitHub Actions の CI（Python 3.9 / 3.11 / 3.13）。
- `references/retrofit.md`（既存コードの移行手順）と `references/sources.md`（出典と確認先）。
- `templates/messages/_notes.json`（文脈メモ）。

### 文書

- `description` に発動語（i18n、ローカライズ、翻訳追加ほか、英語併記）を追加。
- 特定の実行環境に依存した記述（外部コネクタ、tracked item）と、存在しない他スキルへの参照を削除。
- 「対応率9割で公開」と「検証失敗で公開しない」の矛盾を、部分訳モードの条件つき運用に整理。
- 第一候補だった外部 CLI の断定をやめ、同梱の差分管理を既定にした。
- README の「動作検証済み」を、テストと CI の実態に合わせて書き直し、既知の制限を明記。

## 0.1.1 - 2026-11-16

厳格レビューによる修正版。境界ケースの実テストで見つけた欠陥を修正した。

- convert（Android）：地域つきロケールのフォルダを `values-pt-rBR` 形式に修正（従来の `values-pt-BR` は誤り）。リテラルの `%` を `%%` に、アポストロフィと引用符をエスケープするよう修正。リソース名を小文字化。
- convert（Chrome）：ロケールフォルダを `pt_BR` 形式に修正。`{name}` を `$NAME$` と placeholders 定義へ変換するよう修正（従来は未変換で置換されなかった）。
- validate：波括弧の不均衡と ICU の `other` 欠落を検出するよう追加。正本側の空訳も検査対象に追加。
- pseudo：ICU の複数形分岐の中の文もアクセント変換するよう修正（従来は分岐内が素通り）。末尾パディングの仕様を明記。
- 内容：iOS / macOS（String Catalogs）の判断とガイドを追加。翻訳道具の第一候補（Lingo.dev CLI）を明名。Android の LocaleConfig 自動生成と Chrome のロケール表記ルールを追記。


## 0.1.0 - 2026-11-16

初版。

- 2025〜2026年の i18n 手法を横断調査し、既定方式を「意味キー＋ICU の中央 JSON カタログ1つを正本とし、LLM の差分翻訳とプラットフォーム標準ランタイムで回す」に固定。
- Web は Next.js は next-intl、Vite 新規は Paraglide JS、汎用は react-i18next、翻訳者連携は Lingui という判断表を同梱。
- Android は標準リソース、Chrome 拡張は chrome.i18n を既定とし、単一プラットフォームでは中央カタログを作らない例外も明記。
- スクリプト3点（検証、擬似ロケール、変換）を同梱し、サンプルカタログで動作検証済み。
- ストア掲載文はアプリ内翻訳と別作業として扱う節とテンプレートを用意。
- 実アプリでの適用実走はまだ行っていない。

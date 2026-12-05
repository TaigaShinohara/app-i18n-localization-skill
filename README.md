# Easy i18n Skill — らくに多言語対応

多言語対応を「最もらくに、効果的に、効率よく」行うための AI エージェント向けスキルです。2025〜2026年のライブラリと翻訳道具を横断調査した結論をもとに設計しています。

> **The one default:** Keep ONE semantic-key, ICU-MessageFormat catalog in git (`messages/en.json` as the source of truth), translate only the diff with an LLM CLI, and let each platform's native, type-safe runtime consume a generated copy. No paid TMS by default. Typical solo cost: $0–$5 per language, $0/month tooling.

## 結論（このスキルが教える方法）

| 場面 | 既定の方法 |
|---|---|
| 正本 | 意味キー＋ICU の中央 JSON カタログ1つ（単一プラットフォームならその標準ファイル自体が正本） |
| Next.js | next-intl（ICU 内蔵） |
| Vite + React（新規） | Paraglide JS（コンパイラ方式、型安全）／ 汎用性重視なら react-i18next + i18next-cli |
| Android | 標準リソース `strings.xml` + `stringResource()`（サードパーティ不要） |
| Chrome 拡張 | `chrome.i18n` + `_locales`（マニフェスト翻訳に必須） |
| 翻訳 | LLM の CLI で差分だけ翻訳＋用語集＋文脈メモ。大事な約20文だけ人が確認 |
| 検証 | キー・プレースホルダ一致の機械検証＋擬似ロケール＋プラットフォーム標準の厳格チェック |

やらないこと：文字列の連結、コードでの複数形判定、日付・金額の手整形、MessageFormat 2 の先行採用、個人開発での有料 TMS 前提。

## スキル構成

`skills/app-i18n-localization-skill/`

- `SKILL.md` — 本体（進め方、絶対のルール、方式判定、カタログ、翻訳、配布、移行、検証、ストア掲載文）
- `references/` — 判断表、ICU チートシート、プラットフォーム別ガイド、翻訳ワークフロー、既存コードの移行手順、落とし穴と確認リスト、ストア掲載文、出典と確認先
- `scripts/` — Python 3.9 以上の標準ライブラリだけで動く道具（テストあり）
  - `validate_locales.py` — ICU 構文、`other` 分岐、言語ごとの複数形カテゴリ、キー集合、プレースホルダ名、HTML タグ、printf 形式、空訳を検証。部分訳モード（`--allow-missing --min-coverage`）あり。失敗で exit 1
  - `translate_diff.py` — 翻訳サービスに依存しない差分翻訳の管理（`status` / `export` / `import` / `review` / `adopt` / `prune`）。取り込み時に1件ずつ検証し、機械翻訳と確認済みを記録
  - `pseudo_localize.py` — 擬似ロケール生成（長さ +35%、アクセント付き）。ICU 変数、タグ、URL、printf は保護
  - `convert_catalog.py` — 中央 JSON → Android `strings.xml`（単純な複数形は `<plurals>`）/ Chrome `_locales`。表せない文は壊さずスキップして exit 1
  - `_icu.py` / `_catalog.py` — 上の4つが共有する ICU 構文解析器とカタログ読み込み
- `templates/` — カタログ雛形（en / ja / 文脈メモ）、用語集、ストア掲載文

## 既知の制限

- 変換できる複数形は、Android では `zero/one/two/few/many/other` だけの単純な1つの `plural` に限る。Chrome は複数形を持たないため変換できない。どちらも表せない文はカタログで別キーに分ける（SKILL.md 参照）。
- 数値と日付の書式指定（`{n, number, percent}` など）は Android と Chrome の文字列に持ち込めない（警告が出る）。
- 複数形カテゴリの検査表は CLDR 44 の一部の言語だけを持つ。表にない言語は検査されない。
- iOS / macOS の `.xcstrings` への変換は未対応（方針のみ記載）。

## インストール

このリポジトリを取得し、`skills/app-i18n-localization-skill/` フォルダを使うエージェントのスキルディレクトリへコピーします。`SKILL.md` 冒頭の frontmatter（name / description）が登録情報です。

- Claude Code: `~/.claude/skills/` またはプロジェクトの `.claude/skills/`
- Codex: `~/.codex/skills/`
- その他の Agent Skills 対応環境: その環境のスキルディレクトリ

スクリプトを単体で使う場合は Python 3.9 以上があれば足ります。

## 使い方

対象アプリとプラットフォーム、追加したい言語を添えて依頼します。

> `$app-i18n-localization-skill` を使って、このアプリを英語とスペイン語に対応させて。

> この Chrome 拡張の多言語対応を点検して。未訳とプレースホルダ崩れがないか検証して。

スクリプトの例:

```bash
python3 skills/app-i18n-localization-skill/scripts/validate_locales.py messages
python3 skills/app-i18n-localization-skill/scripts/translate_diff.py status
python3 skills/app-i18n-localization-skill/scripts/translate_diff.py export --locale ja --out work-ja.json
python3 skills/app-i18n-localization-skill/scripts/translate_diff.py import ja-result.json
```

## テスト

```bash
python3 -m unittest discover -s tests -v
```

## 調査について

方式選定は 2026-11-16 時点の公開資料に基づきます。確認先は `skills/app-i18n-localization-skill/references/sources.md` にまとめています。ライブラリの版、価格、対応ロケールは変わるため、採用前に公式で現行を確認してください。費用や膨張率の数値は目安です。

## 状態

- 現在の版は 0.2.0 です。0.1.x のレビューで見つかった欠陥（ロケール変換の衝突、複数形の素通し、ICU 引用の誤解釈、擬似ロケールによるタグ破損など）を修正し、再発防止のテストを追加しました。
- 自動テストと CI（Python 3.9 / 3.11 / 3.13）で検証しています。**実アプリへの適用実走はまだ行っていません。** 詰まった点はスキルへ還元します。

## ライセンス

MIT License

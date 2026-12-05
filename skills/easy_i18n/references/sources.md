# 出典と確認先

このスキルの方式選定は、2026年11月時点の公開資料の調査に基づく。ここには、判断の根拠にした公式資料を載せる。**版、価格、対応ロケールの一覧は変わるため、採用前に必ず公式で現行を確認する。** 当スキルの数値（費用の目安、文字の膨張率など）は目安であり、出典のある確定値ではない。

## 仕様（確定情報）

- Unicode CLDR の複数形規則: https://cldr.unicode.org/index/cldr-spec/plural-rules
  言語ごとの必要カテゴリ（`validate_locales.py` の表はこの一部を写したもの）。表にない言語は検査されない。
- ICU MessageFormat（引用規則、plural、select）: https://unicode-org.github.io/icu/userguide/format_parse/messages/
- Android の文字列リソース（`<plurals>`、エスケープ、書式）: https://developer.android.com/guide/topics/resources/string-resource
- Android のロケールとフォルダ名（`values-b+zh+Hans+CN` 形式）: https://developer.android.com/guide/topics/resources/providing-resources#AlternateResources
- Android のアプリ別言語設定: https://developer.android.com/guide/topics/resources/app-languages
- Chrome 拡張の i18n（メッセージ形式、`$` の扱い、対応ロケール一覧）: https://developer.chrome.com/docs/extensions/reference/api/i18n
- Apple の String Catalogs: https://developer.apple.com/documentation/xcode/localizing-and-varying-text-with-a-string-catalog
- Google Play の掲載情報の翻訳: https://support.google.com/googleplay/android-developer/answer/9844778
- App Store Connect の多言語メタデータ: https://developer.apple.com/help/app-store-connect/manage-app-information/localize-app-information

## 推測または変動する情報（採用前に確認する）

- 各ライブラリの推奨度（next-intl、Paraglide JS、react-i18next、Lingui）: 各リポジトリの README と最終更新日で現状を確認する。
- 翻訳道具と TMS の価格や無料枠: 各社の料金ページで確認する。
- 費用の目安（1言語あたり0〜5ドル）: 文字数とモデルの単価から自分で再計算する。
- 文字の膨張率（ドイツ語は約3割増しなど）: 一般的な経験則。実画面で確認する。
- ストアの文字数制限: 提出前に各ストアの現行ルールで確認する。

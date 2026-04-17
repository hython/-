# StatementAnlysis（完全版）

ベース株式会社（4481）を基準に、指定企業の決算資料（PDF）を収集・分析し、
1ページで可視化し、PDF/PPTXへ出力する Streamlit アプリです。

## 主な機能

- 会社名入力（1行1社、証券コード/IR URLは任意）
- デフォルト分析軸の選択
- 追加分析軸の自由入力（`軸名:キーワード1|キーワード2` 形式対応）
- IRページ自動探索（URL未入力時）
- PDFリンク抽出・本文解析（pdfplumber）
- 軸別スコアリング、ベース株式会社基準の示唆生成
- 可視化（比較棒グラフ＋レーダーチャート）
- レポート出力（PDF / PPTX）

## セットアップ

```bash
cd hython/StatementAnlysis
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## 入力フォーマット

```text
会社名
会社名,証券コード
会社名,証券コード,IRページURL
会社名,証券コード,IRページURL,PDF_URL1|PDF_URL2
```

例:

```text
ベース株式会社,4481,https://www.base.co.jp/ir/library/
富士通,6702
TIS,3626,https://www.tis.co.jp/ir/library/
NEC,6701,https://jpn.nec.com/ir/library/,https://example.com/1.pdf|https://example.com/2.pdf
```

## 注意事項

- IRサイト構造やアクセス制御により資料取得に失敗する場合があります。
- 自動分析はキーワードベースのため、意思決定時は必ず原文確認してください。
- 取得精度を上げるには IRページURL を明示入力してください。

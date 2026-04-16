# StatementAnlysis

東証プライム上場のベース株式会社（4481）を基準に、指定企業の決算資料（PDF）を収集・分析し、
1ページで可視化し、PDF/PPTXへ出力する Streamlit アプリです。

## セットアップ

```bash
cd hython/StatementAnlysis
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## 使い方

1. 企業一覧を1行1社で入力（例: `富士通,6702,https://global.fujitsu/ja-jp/ir/library/results`）
2. 必要に応じて追加分析軸を入力
3. 「資料取得と分析を実行」を押下
4. 画面下部から PDF / PPTX をダウンロード

## 注意

- IRサイトの構造や CORS / robots 制約により、資料取得に失敗する場合があります。
- 取得できない場合は、企業のIRページURLを3列目に明示してください。
- 自動分析はキーワードベースのため、最終判断は必ず原文資料で確認してください。

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Tuple

import pandas as pd
import pdfplumber
import plotly.express as px
import requests
import streamlit as st
from bs4 import BeautifulSoup
from pptx import Presentation
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas


USER_AGENT = "Mozilla/5.0 (compatible; StatementAnlysis/1.0)"
PDF_PATTERN = re.compile(r"(決算|短信|説明資料|financial|results|presentation)", re.IGNORECASE)

BASE_PROFILE = {
    "company": "ベース株式会社",
    "code": "4481",
    "industry": "SI・システム開発",
    "business_model": "受託開発/準委任を中心に、顧客密着で継続案件を拡大",
    "strategy": [
        "高付加価値案件の獲得",
        "既存顧客深耕",
        "上流工程比率の引き上げ",
        "人材採用/育成強化",
    ],
}

DEFAULT_AXES = {
    "成長性": ["増収", "売上高", "受注", "成長", "拡大"],
    "収益性": ["営業利益", "利益率", "粗利", "採算", "収益"],
    "顧客・案件の質": ["大型案件", "継続案件", "上流", "プライム", "高付加価値"],
    "人材戦略": ["採用", "育成", "離職", "エンジニア", "体制"],
    "差別化・競争優位": ["強み", "差別化", "ノウハウ", "技術", "競争"],
}


@dataclass
class CompanyInput:
    name: str
    code: str = ""
    ir_url: str = ""


def parse_company_input(text: str) -> List[CompanyInput]:
    companies: List[CompanyInput] = []
    for raw in [x.strip() for x in text.splitlines() if x.strip()]:
        cols = [c.strip() for c in raw.split(",")]
        if len(cols) == 1:
            companies.append(CompanyInput(name=cols[0]))
        elif len(cols) == 2:
            companies.append(CompanyInput(name=cols[0], code=cols[1]))
        else:
            companies.append(CompanyInput(name=cols[0], code=cols[1], ir_url=cols[2]))
    return companies


def find_pdf_links(ir_url: str, max_links: int = 3) -> List[str]:
    headers = {"User-Agent": USER_AGENT}
    res = requests.get(ir_url, headers=headers, timeout=20)
    res.raise_for_status()
    soup = BeautifulSoup(res.text, "html.parser")
    links = []

    for a in soup.find_all("a", href=True):
        href = a.get("href", "")
        text = (a.get_text() or "") + href
        if ".pdf" not in href.lower():
            continue
        if not PDF_PATTERN.search(text):
            continue

        url = requests.compat.urljoin(ir_url, href)
        links.append(url)

    uniq = []
    seen = set()
    for u in links:
        if u not in seen:
            seen.add(u)
            uniq.append(u)
    return uniq[:max_links]


def extract_pdf_text(url: str, max_pages: int = 20) -> str:
    headers = {"User-Agent": USER_AGENT}
    res = requests.get(url, headers=headers, timeout=30)
    res.raise_for_status()

    with pdfplumber.open(io.BytesIO(res.content)) as pdf:
        texts = []
        for page in pdf.pages[:max_pages]:
            t = page.extract_text() or ""
            texts.append(t)
    return "\n".join(texts)


def score_axis(text: str, keywords: List[str]) -> int:
    hit = sum(text.count(k) for k in keywords)
    return min(5, max(1, hit // 4 + 1))


def analyze_company(text: str, axes: Dict[str, List[str]]) -> Dict[str, int]:
    return {axis: score_axis(text, kws) for axis, kws in axes.items()}


def make_insight(name: str, score_map: Dict[str, int]) -> str:
    top = sorted(score_map.items(), key=lambda x: x[1], reverse=True)
    low = sorted(score_map.items(), key=lambda x: x[1])
    return (
        f"{name}: 強みは『{top[0][0]}』、課題は『{low[0][0]}』。"
        f"ベース株式会社（4481）の受託開発戦略では、課題軸の改善施策を短期戦術として優先。"
    )


def render_pdf(summary_text: str, table: pd.DataFrame) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4

    c.setFont("Helvetica-Bold", 14)
    c.drawString(40, height - 40, "Financial Statement Analysis Report")
    c.setFont("Helvetica", 10)
    c.drawString(40, height - 58, datetime.now().strftime("Generated: %Y-%m-%d %H:%M"))

    y = height - 90
    for line in simpleSplit(summary_text, "Helvetica", 10, width - 80):
        c.drawString(40, y, line[:120])
        y -= 14
        if y < 120:
            c.showPage()
            y = height - 40

    c.setFont("Helvetica-Bold", 11)
    c.drawString(40, y - 10, "Axis Scores")
    y -= 28
    c.setFont("Helvetica", 9)

    headers = list(table.columns)
    c.drawString(40, y, " | ".join(headers)[:130])
    y -= 12
    for _, row in table.iterrows():
        c.drawString(40, y, " | ".join(str(row[h]) for h in headers)[:130])
        y -= 12
        if y < 60:
            c.showPage()
            y = height - 40

    c.save()
    return buf.getvalue()


def render_pptx(summary_text: str, table: pd.DataFrame) -> bytes:
    prs = Presentation()

    s1 = prs.slides.add_slide(prs.slide_layouts[1])
    s1.shapes.title.text = "決算資料比較分析"
    s1.placeholders[1].text = summary_text[:700]

    s2 = prs.slides.add_slide(prs.slide_layouts[5])
    s2.shapes.title.text = "軸別スコア"
    rows, cols = table.shape[0] + 1, table.shape[1]
    shp = s2.shapes.add_table(rows, cols, left=400000, top=1300000, width=8200000, height=3500000)
    tbl = shp.table

    for c, col in enumerate(table.columns):
        tbl.cell(0, c).text = str(col)
    for r, (_, row) in enumerate(table.iterrows(), start=1):
        for c, col in enumerate(table.columns):
            tbl.cell(r, c).text = str(row[col])

    out = io.BytesIO()
    prs.save(out)
    return out.getvalue()


def main() -> None:
    st.set_page_config(page_title="StatementAnlysis", layout="wide")
    st.title("決算資料分析ダッシュボード（ベース株式会社 4481 基準）")
    st.caption("1ページスクロールで、資料取得→分析→可視化→PDF/PPTX出力まで実行")

    st.subheader("1) 企業指定")
    companies_raw = st.text_area(
        "企業一覧（1行1社: 会社名,証券コード,IRページURL）",
        value="ベース株式会社,4481,https://www.base.co.jp/ir/library/\n富士通,6702,https://global.fujitsu/ja-jp/ir/library/results",
        height=120,
    )

    st.subheader("2) 分析軸")
    st.markdown("**デフォルト分析軸**")
    for ax in DEFAULT_AXES.keys():
        st.write(f"- {ax}")

    add_axes = st.text_area(
        "追加分析軸（1行1軸。例: 生成AI活用, 海外展開, M&A）",
        value="",
        height=80,
    )

    run = st.button("3) 資料取得と分析を実行", type="primary")

    if not run:
        return

    companies = parse_company_input(companies_raw)
    if not companies:
        st.error("企業を最低1社入力してください。")
        return

    axes = DEFAULT_AXES.copy()
    for a in [x.strip() for x in add_axes.splitlines() if x.strip()]:
        axes[a] = [a, "戦略", "投資", "拡大", "計画"]

    results = []
    raw_logs = []

    with st.spinner("資料取得と分析を実行中..."):
        for cp in companies:
            if not cp.ir_url:
                raw_logs.append(f"{cp.name}: IR URL未指定のためスキップ")
                continue
            try:
                links = find_pdf_links(cp.ir_url)
                if not links:
                    raw_logs.append(f"{cp.name}: PDFリンク未検出")
                    continue

                all_text = []
                for link in links:
                    try:
                        txt = extract_pdf_text(link)
                        all_text.append(txt)
                    except Exception as e:
                        raw_logs.append(f"{cp.name}: PDF解析失敗 {link} ({e})")

                merged = "\n".join(all_text)
                if not merged.strip():
                    raw_logs.append(f"{cp.name}: 解析可能テキストなし")
                    continue

                score_map = analyze_company(merged, axes)
                insight = make_insight(cp.name, score_map)
                results.append({"Company": cp.name, **score_map, "Insight": insight})
                raw_logs.append(f"{cp.name}: 分析完了 (資料{len(links)}件)")
            except Exception as e:
                raw_logs.append(f"{cp.name}: 取得失敗 ({e})")

    st.subheader("4) 実行ログ")
    for l in raw_logs:
        st.write(f"- {l}")

    if not results:
        st.warning("分析結果がありません。IR URLを明示して再実行してください。")
        return

    df = pd.DataFrame(results)

    st.subheader("5) 軸別比較")
    score_cols = [c for c in df.columns if c not in {"Company", "Insight"}]
    st.dataframe(df[["Company", *score_cols]], use_container_width=True)

    long_df = df[["Company", *score_cols]].melt(id_vars="Company", var_name="Axis", value_name="Score")
    fig = px.bar(long_df, x="Axis", y="Score", color="Company", barmode="group", title="軸別スコア比較")
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("6) 当社戦略（ベース株式会社 4481）への示唆")
    for _, r in df.iterrows():
        st.info(r["Insight"])

    summary = (
        f"基準企業: {BASE_PROFILE['company']}({BASE_PROFILE['code']})。"
        f"業態: {BASE_PROFILE['industry']}。"
        "本レポートは受託開発戦略に資する示唆抽出を目的とする。"
    )

    st.subheader("7) エクスポート")
    pdf_bytes = render_pdf(summary, df[["Company", *score_cols]])
    pptx_bytes = render_pptx(summary, df[["Company", *score_cols]])

    ts = datetime.now().strftime("%Y%m%d_%H%M")
    st.download_button(
        "PDF出力",
        data=pdf_bytes,
        file_name=f"statement_analysis_{ts}.pdf",
        mime="application/pdf",
    )
    st.download_button(
        "PPTX出力",
        data=pptx_bytes,
        file_name=f"statement_analysis_{ts}.pptx",
        mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
    )


if __name__ == "__main__":
    main()

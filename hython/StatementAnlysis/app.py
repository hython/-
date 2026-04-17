from __future__ import annotations

import io
import re
from dataclasses import dataclass
from datetime import datetime
from statistics import mean
from typing import Dict, List, Tuple

import pandas as pd
import pdfplumber
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st
from bs4 import BeautifulSoup
from pptx import Presentation
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas


USER_AGENT = "Mozilla/5.0 (compatible; StatementAnlysis/2.0)"
REQUEST_HEADERS = {"User-Agent": USER_AGENT}
PDF_HINT_PATTERN = re.compile(r"(決算|短信|説明資料|financial|results|presentation|earnings)", re.IGNORECASE)
YEAR_PATTERN = re.compile(r"(20\d{2})")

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
    "成長性": ["増収", "売上高", "受注", "成長", "拡大", "過去最高"],
    "収益性": ["営業利益", "利益率", "粗利", "採算", "収益", "増益"],
    "顧客・案件の質": ["大型案件", "継続案件", "上流", "プライム", "高付加価値", "戦略案件"],
    "人材戦略": ["採用", "育成", "離職", "エンジニア", "体制", "教育"],
    "差別化・競争優位": ["強み", "差別化", "ノウハウ", "技術", "競争", "優位性"],
    "受託開発適合性": ["請負", "準委任", "内製", "パートナー", "開発体制", "品質"],
}


@dataclass
class CompanyInput:
    name: str
    code: str = ""
    ir_url: str = ""


@dataclass
class CompanyAnalysis:
    name: str
    code: str
    ir_url: str
    used_pdfs: List[str]
    axis_scores: Dict[str, int]
    insight: str
    tactics: List[str]


def parse_company_input(text: str) -> List[CompanyInput]:
    companies: List[CompanyInput] = []
    for raw in [line.strip() for line in text.splitlines() if line.strip()]:
        cols = [c.strip() for c in raw.split(",")]
        if len(cols) == 1:
            companies.append(CompanyInput(name=cols[0]))
        elif len(cols) == 2:
            companies.append(CompanyInput(name=cols[0], code=cols[1]))
        else:
            companies.append(CompanyInput(name=cols[0], code=cols[1], ir_url=cols[2]))
    return companies


def parse_extra_axes(text: str) -> Dict[str, List[str]]:
    """入力形式:
    - 軸名
    - 軸名:キーワード1|キーワード2|キーワード3
    """
    extra: Dict[str, List[str]] = {}
    for row in [x.strip() for x in text.splitlines() if x.strip()]:
        if ":" in row:
            axis, kw_str = row.split(":", 1)
            keywords = [k.strip() for k in kw_str.split("|") if k.strip()]
            if keywords:
                extra[axis.strip()] = keywords
            else:
                extra[axis.strip()] = [axis.strip(), "戦略", "投資", "計画"]
        else:
            extra[row] = [row, "戦略", "投資", "計画", "推進"]
    return extra


def discover_ir_url(company: CompanyInput) -> str:
    if company.ir_url:
        return company.ir_url

    # DuckDuckGo HTML版でIRページ候補を探索
    query = f"{company.name} IR 決算説明資料"
    url = "https://duckduckgo.com/html/"
    resp = requests.get(url, params={"q": query}, headers=REQUEST_HEADERS, timeout=20)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    for a in soup.select("a.result__a"):
        href = a.get("href", "")
        if any(tok in href.lower() for tok in ["/ir", "investor", "finance", "library", "results"]):
            return href

    # フォールバック: 検索1件目
    first = soup.select_one("a.result__a")
    return first.get("href", "") if first else ""


def find_pdf_links(ir_url: str, max_links: int = 5) -> List[str]:
    if not ir_url:
        return []

    res = requests.get(ir_url, headers=REQUEST_HEADERS, timeout=20)
    res.raise_for_status()
    soup = BeautifulSoup(res.text, "html.parser")

    candidates: List[Tuple[int, str]] = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        text = ((a.get_text() or "") + " " + href).strip()
        if ".pdf" not in href.lower():
            continue
        if not PDF_HINT_PATTERN.search(text):
            continue

        full_url = requests.compat.urljoin(ir_url, href)
        score = 0
        if "決算" in text:
            score += 3
        if "説明資料" in text:
            score += 2
        years = YEAR_PATTERN.findall(text)
        if years:
            score += int(max(years)) - 2015
        candidates.append((score, full_url))

    candidates.sort(key=lambda x: x[0], reverse=True)
    uniq: List[str] = []
    seen = set()
    for _, link in candidates:
        if link not in seen:
            seen.add(link)
            uniq.append(link)
    return uniq[:max_links]


def extract_pdf_text(url: str, max_pages: int = 30) -> str:
    res = requests.get(url, headers=REQUEST_HEADERS, timeout=40)
    res.raise_for_status()
    with pdfplumber.open(io.BytesIO(res.content)) as pdf:
        txt = []
        for p in pdf.pages[:max_pages]:
            txt.append(p.extract_text() or "")
    return "\n".join(txt)


def score_axis(text: str, keywords: List[str]) -> int:
    text_len = max(1, len(text))
    hit = sum(text.count(k) for k in keywords)
    density = hit / text_len * 10000  # 文字1万あたりヒット
    if density < 1:
        return 1
    if density < 3:
        return 2
    if density < 6:
        return 3
    if density < 10:
        return 4
    return 5


def analyze_text(text: str, axes: Dict[str, List[str]]) -> Dict[str, int]:
    return {axis: score_axis(text, kws) for axis, kws in axes.items()}


def compare_to_base(company_scores: Dict[str, int], base_scores: Dict[str, int]) -> Tuple[str, List[str]]:
    gaps = {k: company_scores[k] - base_scores.get(k, 3) for k in company_scores}
    strengths = sorted(gaps.items(), key=lambda x: x[1], reverse=True)
    weaknesses = sorted(gaps.items(), key=lambda x: x[1])

    top = strengths[0][0]
    low = weaknesses[0][0]
    insight = (
        f"強みは『{top}』、弱みは『{low}』。"
        f"ベース株式会社(4481)の受託開発戦略と比較し、弱み軸を改善する施策の優先度が高い。"
    )

    tactics = [
        f"{low}に関するIR開示を定点観測し、勝ち筋パターンを提案書テンプレに反映する",
        f"{top}で優位な企業の提案/体制の記述を抽出し、当社の案件提案フレームに取り込む",
        "上流工程比率・顧客深耕・人材育成の3テーマで四半期KPIを設計する",
    ]
    return insight, tactics


def render_pdf(summary: str, table: pd.DataFrame, tactics_block: str) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4

    y = height - 40
    c.setFont("Helvetica-Bold", 14)
    c.drawString(40, y, "Statement Analysis Report")
    y -= 18
    c.setFont("Helvetica", 10)
    c.drawString(40, y, datetime.now().strftime("Generated: %Y-%m-%d %H:%M"))

    y -= 24
    for line in simpleSplit(summary, "Helvetica", 10, width - 80):
        c.drawString(40, y, line[:130])
        y -= 14

    y -= 8
    c.setFont("Helvetica-Bold", 11)
    c.drawString(40, y, "Axis Scores")
    y -= 16
    c.setFont("Helvetica", 9)
    header = " | ".join(table.columns)
    c.drawString(40, y, header[:130])
    y -= 12

    for _, row in table.iterrows():
        c.drawString(40, y, " | ".join(map(str, row.values))[:130])
        y -= 12
        if y < 120:
            c.showPage()
            y = height - 40

    y -= 8
    c.setFont("Helvetica-Bold", 11)
    c.drawString(40, y, "Tactical Actions")
    y -= 16
    c.setFont("Helvetica", 9)
    for line in simpleSplit(tactics_block, "Helvetica", 9, width - 80):
        c.drawString(40, y, line[:130])
        y -= 12
        if y < 60:
            c.showPage()
            y = height - 40

    c.save()
    return buf.getvalue()


def render_pptx(summary: str, table: pd.DataFrame, tactics_block: str) -> bytes:
    prs = Presentation()

    s1 = prs.slides.add_slide(prs.slide_layouts[1])
    s1.shapes.title.text = "決算資料分析（ベース株式会社 4481 基準）"
    s1.placeholders[1].text = summary[:900]

    s2 = prs.slides.add_slide(prs.slide_layouts[5])
    s2.shapes.title.text = "軸別比較"
    rows, cols = table.shape[0] + 1, table.shape[1]
    shp = s2.shapes.add_table(rows, cols, left=350000, top=1200000, width=8600000, height=3200000)
    tbl = shp.table
    for c, col in enumerate(table.columns):
        tbl.cell(0, c).text = str(col)
    for r, (_, row) in enumerate(table.iterrows(), start=1):
        for c, col in enumerate(table.columns):
            tbl.cell(r, c).text = str(row[col])

    s3 = prs.slides.add_slide(prs.slide_layouts[1])
    s3.shapes.title.text = "当社戦術アクション"
    s3.placeholders[1].text = tactics_block[:1200]

    out = io.BytesIO()
    prs.save(out)
    return out.getvalue()


def run_analysis(companies: List[CompanyInput], axes: Dict[str, List[str]], max_pdfs: int) -> Tuple[List[CompanyAnalysis], List[str]]:
    logs: List[str] = []
    analyses: List[CompanyAnalysis] = []

    base_scores = {k: 3 for k in axes.keys()}  # ベーススコア（将来は実資料分析へ拡張可）

    for cp in companies:
        try:
            ir_url = discover_ir_url(cp)
            if not ir_url:
                logs.append(f"{cp.name}: IRページが見つかりません")
                continue

            pdfs = find_pdf_links(ir_url, max_links=max_pdfs)
            if not pdfs:
                logs.append(f"{cp.name}: PDFリンク未検出 ({ir_url})")
                continue

            texts = []
            for pdf in pdfs:
                try:
                    texts.append(extract_pdf_text(pdf))
                except Exception as e:
                    logs.append(f"{cp.name}: PDF解析失敗 {pdf} ({e})")

            merged = "\n".join(texts)
            if not merged.strip():
                logs.append(f"{cp.name}: 解析可能テキストなし")
                continue

            scores = analyze_text(merged, axes)
            insight, tactics = compare_to_base(scores, base_scores)
            analyses.append(
                CompanyAnalysis(
                    name=cp.name,
                    code=cp.code,
                    ir_url=ir_url,
                    used_pdfs=pdfs,
                    axis_scores=scores,
                    insight=insight,
                    tactics=tactics,
                )
            )
            logs.append(f"{cp.name}: 分析完了 (PDF {len(pdfs)}件)")
        except Exception as e:
            logs.append(f"{cp.name}: 取得・分析失敗 ({e})")

    return analyses, logs


def main() -> None:
    st.set_page_config(page_title="StatementAnlysis", layout="wide")

    st.title("決算資料分析ダッシュボード（完全版）")
    st.caption("ベース株式会社（4481）の業種業態・戦略を基準に、競合各社の決算資料を比較分析")

    with st.container():
        st.subheader("1. 企業入力")
        companies_text = st.text_area(
            "1行1社: 会社名,証券コード(任意),IRページURL(任意)",
            value=(
                "ベース株式会社,4481,https://www.base.co.jp/ir/library/\n"
                "富士通,6702,https://global.fujitsu/ja-jp/ir/library/results\n"
                "TIS,3626,https://www.tis.co.jp/ir/library/"
            ),
            height=120,
        )

        st.subheader("2. 分析軸")
        selected_default_axes = st.multiselect(
            "デフォルト分析軸（必要な軸を選択）",
            options=list(DEFAULT_AXES.keys()),
            default=list(DEFAULT_AXES.keys()),
        )

        extra_axes_text = st.text_area(
            "追加分析軸（例: 生成AI活用:AI|生成AI|自動化）\n未指定時は軸名ベースで自動キーワード生成",
            value="海外展開:海外|グローバル|現地法人\nM&A:買収|M&A|PMI",
            height=90,
        )

        max_pdfs = st.slider("企業あたり取得するPDF上限", min_value=1, max_value=8, value=4)

    run_btn = st.button("3. 資料取得・分析実行", type="primary", use_container_width=True)

    if not run_btn:
        st.info("上記条件を設定してから実行してください。")
        return

    companies = parse_company_input(companies_text)
    if not companies:
        st.error("企業情報を1社以上入力してください。")
        return

    axes: Dict[str, List[str]] = {k: DEFAULT_AXES[k] for k in selected_default_axes}
    axes.update(parse_extra_axes(extra_axes_text))

    with st.spinner("IR資料の探索・取得・分析を実行中..."):
        analyses, logs = run_analysis(companies, axes, max_pdfs=max_pdfs)

    st.subheader("4. 実行ログ")
    for log in logs:
        st.write(f"- {log}")

    if not analyses:
        st.warning("分析結果がありません。企業名またはIRページURLを見直してください。")
        return

    records = []
    for a in analyses:
        records.append({"Company": a.name, "Code": a.code or "-", **a.axis_scores, "Insight": a.insight})
    df = pd.DataFrame(records)
    score_cols = [c for c in df.columns if c not in {"Company", "Code", "Insight"}]

    st.subheader("5. 分析結果（表）")
    st.dataframe(df[["Company", "Code", *score_cols, "Insight"]], use_container_width=True)

    st.subheader("6. 可視化")
    long_df = df[["Company", *score_cols]].melt(id_vars="Company", var_name="Axis", value_name="Score")

    fig_bar = px.bar(long_df, x="Axis", y="Score", color="Company", barmode="group", title="軸別スコア比較")
    st.plotly_chart(fig_bar, use_container_width=True)

    radar_fig = go.Figure()
    for company in df["Company"].unique():
        cdf = long_df[long_df["Company"] == company]
        radar_fig.add_trace(
            go.Scatterpolar(
                r=cdf["Score"].tolist(),
                theta=cdf["Axis"].tolist(),
                fill="toself",
                name=company,
            )
        )
    radar_fig.update_layout(polar=dict(radialaxis=dict(visible=True, range=[0, 5])), title="レーダーチャート比較")
    st.plotly_chart(radar_fig, use_container_width=True)

    st.subheader("7. 当社（ベース株式会社 4481）向け戦術提言")
    all_tactics: List[str] = []
    for a in analyses:
        st.markdown(f"**{a.name}**")
        st.write(a.insight)
        for t in a.tactics:
            st.write(f"- {t}")
            all_tactics.append(f"[{a.name}] {t}")
        with st.expander(f"参照PDF: {a.name}"):
            for p in a.used_pdfs:
                st.write(f"- {p}")

    avg_scores = {axis: round(mean([a.axis_scores[axis] for a in analyses]), 2) for axis in score_cols}
    summary = (
        f"対象企業数: {len(analyses)}。"
        f"基準企業: {BASE_PROFILE['company']}({BASE_PROFILE['code']})。"
        f"平均スコア: {avg_scores}。"
        "受託開発戦略では、弱い軸の改善施策を優先し、強い軸は提案差別化に活用する。"
    )

    st.subheader("8. エクスポート")
    tactics_block = "\n".join(all_tactics)
    pdf_bytes = render_pdf(summary, df[["Company", *score_cols]], tactics_block)
    pptx_bytes = render_pptx(summary, df[["Company", *score_cols]], tactics_block)

    ts = datetime.now().strftime("%Y%m%d_%H%M")
    col1, col2 = st.columns(2)
    with col1:
        st.download_button(
            "PDF出力",
            data=pdf_bytes,
            file_name=f"statement_analysis_{ts}.pdf",
            mime="application/pdf",
            use_container_width=True,
        )
    with col2:
        st.download_button(
            "PPTX出力",
            data=pptx_bytes,
            file_name=f"statement_analysis_{ts}.pptx",
            mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            use_container_width=True,
        )


if __name__ == "__main__":
    main()

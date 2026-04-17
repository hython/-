from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List


@dataclass
class CompanyInput:
    name: str
    code: str = ""
    ir_url: str = ""
    manual_pdf_urls: List[str] | None = None


def parse_company_input(text: str) -> List[CompanyInput]:
    """入力形式:
    - 会社名
    - 会社名,証券コード
    - 会社名,証券コード,IR URL
    - 会社名,証券コード,IR URL,PDF_URL1|PDF_URL2
    """
    companies: List[CompanyInput] = []
    for raw in [line.strip() for line in text.splitlines() if line.strip()]:
        cols = [c.strip() for c in raw.split(",")]
        if len(cols) == 1:
            companies.append(CompanyInput(name=cols[0]))
        elif len(cols) == 2:
            companies.append(CompanyInput(name=cols[0], code=cols[1]))
        elif len(cols) == 3:
            companies.append(CompanyInput(name=cols[0], code=cols[1], ir_url=cols[2]))
        else:
            manual_pdf_urls = [u.strip() for u in cols[3].split("|") if u.strip()]
            companies.append(
                CompanyInput(
                    name=cols[0],
                    code=cols[1],
                    ir_url=cols[2],
                    manual_pdf_urls=manual_pdf_urls or None,
                )
            )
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


def score_axis(text: str, keywords: List[str]) -> int:
    text_len = max(1, len(text))
    hit = sum(text.count(k) for k in keywords)
    density = hit / text_len * 10000
    if density < 1:
        return 1
    if density < 3:
        return 2
    if density < 6:
        return 3
    if density < 10:
        return 4
    return 5

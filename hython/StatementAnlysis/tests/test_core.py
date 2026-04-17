import unittest

from hython.StatementAnlysis.core import parse_company_input, parse_extra_axes, score_axis


class CoreFunctionTests(unittest.TestCase):
    def test_parse_company_input_with_manual_pdfs(self):
        text = "A社,1111,https://example.com,https://a.pdf|https://b.pdf"
        data = parse_company_input(text)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0].name, "A社")
        self.assertEqual(data[0].code, "1111")
        self.assertEqual(data[0].ir_url, "https://example.com")
        self.assertEqual(data[0].manual_pdf_urls, ["https://a.pdf", "https://b.pdf"])

    def test_parse_extra_axes(self):
        text = "生成AI活用:AI|生成AI\n海外展開"
        axes = parse_extra_axes(text)
        self.assertEqual(axes["生成AI活用"], ["AI", "生成AI"])
        self.assertIn("海外展開", axes)

    def test_score_axis_range(self):
        text = "採用 育成 採用 採用 育成 利益率 売上高"
        score = score_axis(text, ["採用", "育成"])
        self.assertTrue(1 <= score <= 5)


if __name__ == "__main__":
    unittest.main()

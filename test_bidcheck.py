import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from bidcheck import load_manifest, render_markdown, scan_directory


def write_docx(path, paragraphs):
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body>"
        + "".join(
            "<w:p><w:r><w:t>"
            + text
            + "</w:t></w:r></w:p>"
            for text in paragraphs
        )
        + "</w:body></w:document>"
    )
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", document)


class BidCheckTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.manifest_path = self.root / "manifest.json"

    def tearDown(self):
        self.temp.cleanup()

    def test_detects_missing_material_and_field_conflict(self):
        write_docx(
            self.root / "投标函.docx",
            ["项目名称：正确项目", "投标人名称：甲公司"],
        )
        write_docx(
            self.root / "报价文件.docx",
            ["项目名称：错误项目", "投标人名称：甲公司"],
        )
        self.manifest_path.write_text(
            json.dumps({
                "required_files": ["营业执照"],
                "required_terms": ["项目名称：正确项目"],
                "consistency_checks": [
                    {"label": "项目名称", "expected": "正确项目"}
                ],
            }),
            encoding="utf-8",
        )
        report = scan_directory(
            self.root, load_manifest(self.manifest_path)
        )
        self.assertEqual(report["results"][0]["status"], "fail")
        self.assertEqual(report["results"][1]["status"], "pass")
        self.assertEqual(report["results"][2]["status"], "fail")
        rendered = render_markdown(report)
        self.assertIn("需处理", rendered)
        self.assertIn("错误项目", rendered)

    def test_reads_text_and_reports_unsupported_file(self):
        (self.root / "报价.txt").write_text("总价：100", encoding="utf-8")
        (self.root / "附件.pdf").write_bytes(b"%PDF")
        self.manifest_path.write_text(
            json.dumps({"required_terms": ["总价：100"]}), encoding="utf-8"
        )
        report = scan_directory(self.root, load_manifest(self.manifest_path))
        self.assertEqual(report["results"][0]["status"], "pass")
        self.assertIn("附件.pdf", report["unsupported_files"])

    def test_rejects_invalid_manifest_shape(self):
        self.manifest_path.write_text('{"required_terms": "not a list"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "必须是数组"):
            load_manifest(self.manifest_path)


if __name__ == "__main__":
    unittest.main()

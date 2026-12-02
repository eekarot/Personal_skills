import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from generate_resume import build_resume
from parse_resume import extract_file


class ResumeToolTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_generate_docx(self):
        sample = json.loads((ROOT / "tests" / "sample_resume.json").read_text(encoding="utf-8"))
        output = self.temp_path / "resume.docx"
        build_resume(sample, output, "ats")
        self.assertTrue(output.exists())
        self.assertGreater(output.stat().st_size, 500)

    def test_parse_generated_docx(self):
        sample = json.loads((ROOT / "tests" / "sample_resume.json").read_text(encoding="utf-8"))
        output = self.temp_path / "resume.docx"
        build_resume(sample, output, "ats")
        parsed = extract_file(output)
        self.assertIn("张三", parsed["text"])
        self.assertIn("企业知识检索平台", parsed["text"])


if __name__ == "__main__":
    unittest.main()

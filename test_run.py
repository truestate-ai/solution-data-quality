import hashlib
import json
import tempfile
import unittest
from pathlib import Path
import run

class SolutionTests(unittest.TestCase):
    def test_docker_build_context_excludes_private_outputs(self):
        import io, runpy, shutil, sys, tarfile
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "package"
            target.mkdir()
            source = Path(__file__).resolve().parent
            manifest = json.loads((source / "manifest.json").read_text())
            names = ["manifest.json", *manifest["files"]]
            for name in names:
                shutil.copyfile(source / name, target / name)
            (target / "private.csv").write_text("Private fixture; excluded from image context")
            (target / "output").mkdir()
            (target / "output" / "report.md").write_text("Private generated result")
            calls = []
            def capture(command, **kwargs):
                calls.append((command, kwargs))
            with patch.object(sys, "argv", ["deploy.py", "--execute"]), patch("subprocess.run", side_effect=capture):
                runpy.run_path(str(target / "deploy.py"), run_name="__main__")
            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[0][0][:2], ["docker", "build"])
            with tarfile.open(fileobj=io.BytesIO(calls[0][1]["input"])) as archive:
                self.assertEqual(set(archive.getnames()), set(names))
                self.assertNotIn("private.csv", archive.getnames())
                self.assertNotIn("output/report.md", archive.getnames())

    def test_input_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            input_file = Path(tmp) / "report.md"
            source = Path(__file__).with_name("sample.csv").read_bytes()
            input_file.write_bytes(source)
            with self.assertRaisesRegex(ValueError, "overwrite"):
                run.execute(input_file, Path(tmp))
            self.assertEqual(input_file.read_bytes(), source)

    def test_user_input_origin_and_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            input_file = Path(tmp) / "customer.csv"
            source = Path(__file__).with_name("sample.csv").read_bytes()
            input_file.write_bytes(source)
            run.execute(input_file, Path(tmp) / "results")
            receipt = json.loads((Path(tmp) / "results/provenance.json").read_text())
            self.assertEqual(receipt["data_origin"], "user_supplied_not_verified")
            self.assertEqual(receipt["input"]["sha256"], hashlib.sha256(source).hexdigest())

    def test_sample_and_hash_receipts(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            result = run.execute(Path(__file__).with_name("sample.csv"), output)
            self.assertTrue(result["metrics"])
            receipt = json.loads((output / "provenance.json").read_text())
            self.assertEqual(receipt["solution_id"], run.SOLUTION_ID)
            self.assertEqual(receipt["data_origin"], "bundled_synthetic")
            for name, digest in receipt["outputs"].items():
                self.assertEqual(hashlib.sha256((output / name).read_bytes()).hexdigest(), digest)
            self.assertTrue(receipt["source_files"]["run.py"])

    def test_known_quality_findings(self):
        result = run.analyze([{"id":"a","segment":"x","amount":"10","quantity":"1","event_date":"2026-01-01"},{"id":"a","segment":"","amount":"-2","quantity":"","event_date":"2026-01-02"}])
        self.assertEqual(result["metrics"]["duplicate_id_rows"], 1)
        self.assertEqual(result["metrics"]["missing_cells"], 2)
        self.assertEqual(result["metrics"]["negative_values"], 1)

    def test_nonfinite_numbers_are_findings(self):
        result = run.analyze([{"id":"a","segment":"x","amount":"nan","quantity":"1","event_date":"2026-01-01"}])
        self.assertEqual(result["metrics"]["invalid_numeric_cells"], 1)

if __name__ == "__main__":
    unittest.main()

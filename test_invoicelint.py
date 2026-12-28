import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from invoicelint import audit, main, report


def invoice(**changes):
    return dict(issuer="ACME", invoice_number="007", amount="0.30",
                currency="USD", lines=[{"amount": "0.10"}, {"amount": "0.20"}]) | changes


class AuditTests(unittest.TestCase):
    def issues(self, **changes):
        return audit(invoice(**changes))[0]["issues"]

    def test_exact_sum(self):
        self.assertFalse(self.issues())

    def test_adjustments(self):
        self.assertFalse(self.issues(tax="0.05", discount="0.03", amount="0.32"))

    def test_round_per_line(self):
        self.assertFalse(self.issues(amount="2.02", lines=[dict(quantity=1, unit_price="1.005")] * 2))

    def test_credit(self):
        self.assertFalse(self.issues(lines=[dict(amount=-3)], amount=-3))

    def test_disagreement(self):
        errors = self.issues(lines=[dict(amount=4, quantity=2, unit_price=3)])
        self.assertEqual(len(errors), 2)
        self.assertIn("expected 6.00", errors[0])

    def test_empty_lines(self):
        for lines in ([], None, "bad", {}):
            self.assertIn("Missing or empty line items", self.issues(lines=lines))

    def test_malformed_line(self):
        for line in (None, {}, dict(quantity=4), dict(amount=True)):
            self.assertTrue(self.issues(lines=[line]))

    def test_invalid_amount(self):
        for amount in (False, "NaN", "1,200", None, "0.301", "1e12"):
            self.assertTrue(self.issues(amount=amount))

    def test_duplicate_scope(self):
        rows = audit([invoice(), invoice(issuer=" acme "), invoice(issuer="Beta"),
                      invoice(invoice_number="7")])
        self.assertEqual([bool(x["issues"]) for x in rows], [True, True, False, False])

    def test_labels(self):
        self.assertTrue(self.issues(issuer=" "))
        self.assertTrue(self.issues(currency="us"))

    def test_html_escape(self):
        page = report(audit(invoice(issuer="<script>")))
        self.assertIn("&lt;script&gt;", page)
        self.assertNotIn("<script>", page)

    def test_invalid_batch(self):
        for obj in ([], None, [1]):
            with self.assertRaises(ValueError):
                audit(obj)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            path = Path(folder) / "data.json"
            output = Path(folder) / "review.html"
            path.write_text(json.dumps(invoice()), encoding="utf-8")
            args = [str(path), "--html", str(output)]
            self.assertEqual(main(args), 0)
            self.assertIn("0 of 1", output.read_text(encoding="utf-8"))
            self.assertEqual(main(args), 2)
            path.write_text('{"amount":1,"amount":2}', encoding="utf-8")
            self.assertEqual(main(args[:1]), 2)
            path.write_text(json.dumps(invoice(lines=[])), encoding="utf-8")
            self.assertEqual(main(args[:1]), 1)

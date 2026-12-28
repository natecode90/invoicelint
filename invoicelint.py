"""Check invoice JSON locally before importing it into a ledger."""
import argparse
import json
import re
import sys
from decimal import Decimal, ROUND_HALF_UP, localcontext
from html import escape
from pathlib import Path

CENT = Decimal("0.01")


def number(value):
    """Bound precision and reject ambiguous separators and non-finite values."""
    text = str(value).strip()
    if not re.fullmatch(r"-?[0-9]{1,16}(?:\.[0-9]{1,6})?", text):
        raise ValueError("expected a plain decimal")
    return Decimal(text)


def money(value):
    amount = number(value)
    if amount != amount.quantize(CENT):
        raise ValueError("fraction of a cent")
    return amount


def line_amount(line, index, issues):
    if not isinstance(line, dict):
        issues.append(f"Line {index} must be an object")
        return None
    try:
        computed = None
        if "quantity" in line or "unit_price" in line:
            computed = (number(line["quantity"]) * number(line["unit_price"])).quantize(
                CENT, rounding=ROUND_HALF_UP
            )
        if "amount" in line:
            stated = money(line["amount"])
            if computed is not None and stated != computed:
                issues.append(f"Line {index} states {stated:.2f}, expected {computed:.2f}")
            return stated
        if computed is not None:
            return computed
    except (KeyError, ValueError):
        pass
    issues.append(f"Line {index} has missing or invalid amounts")
    return None


def label(value):
    if isinstance(value, (str, int)) and not isinstance(value, bool):
        return " ".join(str(value).split())
    return ""


def audit(data):
    rows = data if isinstance(data, list) else [data]
    if not rows:
        raise ValueError("empty invoice batch")
    results, seen = [], {}
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f"record {index} must be an object")
        issuer = label(row.get("issuer"))
        ref = label(row.get("invoice_number"))
        issues = []
        results.append(dict(record=index, issuer=issuer, invoice_number=ref, issues=issues))
        if not issuer or not ref:
            issues.append("Missing issuer or invoice number")
        else:
            key = (issuer.casefold(), ref.casefold())
            if key in seen:
                first = seen[key]
                issues.append(f"Duplicate of record {first}")
                if "Repeated invoice" not in results[first - 1]["issues"]:
                    results[first - 1]["issues"].append("Repeated invoice")
            else:
                seen[key] = index
        if not re.fullmatch("[A-Z]{3}", str(row.get("currency", ""))):
            issues.append("Expected a three-letter uppercase currency")
        with localcontext() as ctx:
            ctx.prec = 64
            try:
                total = money(row.get("amount"))
                tax = money(row.get("tax", 0))
                discount = money(row.get("discount", 0))
            except ValueError:
                issues.append("Invalid amount, tax or discount")
                total = None
            lines = row.get("lines")
            if not isinstance(lines, list) or not lines:
                issues.append("Missing or empty line items")
                continue
            amounts = [line_amount(line, i, issues) for i, line in enumerate(lines, 1)]
            if total is not None and None not in amounts:
                expected = sum(amounts) + tax - discount
                if total != expected:
                    issues.append(f"Total states {total:.2f}, expected {expected:.2f}")
    return results


def report(results):
    count = sum(bool(r["issues"]) for r in results)
    cards = []
    for row in sorted(results, key=lambda r: not r["issues"]):
        issues = row["issues"]
        status = "Review" if issues else "Passed"
        details = "".join(f"<li>{escape(x)}</li>" for x in issues)
        cards.append(f"""<article class="{status}">
        <b>{status}</b><small>RECORD {row['record']}</small>
        <h2>{escape(row['issuer'] or 'Unknown issuer')} · {escape(row['invoice_number'] or 'No ID')}</h2>
        <ul>{details}</ul></article>""")
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>InvoiceLint review</title><style>
    body{{background:#f1f5f5;color:#183246;font:16px/1.55 system-ui;margin:5% auto;padding:0 5%;max-width:760px}}
    article{{background:white;border-left:5px solid #167666;border-radius:8px;padding:20px;margin:16px 0;overflow-wrap:anywhere}}
    .Review{{border-color:#c76a20}}.Review b{{color:#994000}}b{{float:right;color:#167666}}
    small{{letter-spacing:2px}}h2{{font-size:19px;margin:6px 0}}ul{{margin:0;padding-left:20px}}
    </style><main><small>INVOICELINT / LOCAL REPORT</small><h1>{count} of {len(results)} need review</h1>
    <p>Check flagged records against the original documents before import.</p>
    {''.join(cards)}</main></html>"""


def unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--html", type=Path, help="write a new offline report")
    args = parser.parse_args(argv)
    try:
        data = json.loads(args.input.read_text(encoding="utf-8-sig"),
                          parse_float=Decimal, object_pairs_hook=unique_keys)
        results = audit(data)
        if args.html:
            with args.html.open("x", encoding="utf-8") as output:
                output.write(report(results))
    except (ValueError, OSError, ArithmeticError, RecursionError) as exc:
        print(f"invoicelint: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(results, indent=2))
    return int(any(row["issues"] for row in results))


if __name__ == "__main__":
    sys.exit(main())

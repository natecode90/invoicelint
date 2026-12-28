# InvoiceLint

Check an extracted invoice batch before importing it into a ledger. InvoiceLint catches empty line items, repeated invoice numbers and arithmetic mismatches. It works offline with Python 3.10+ and the standard library.

## Try the sample

From the project directory, run these commands.

```sh
python invoicelint.py sample.json --html review.html
python -m unittest -v
```

Open **review.html** in a browser. The synthetic batch intentionally exits with code 1 and flags three of four records.

| Record | Result | Reason |
| --- | --- | --- |
| RS-071 | Pass | Four units at 25 plus 15 tax matches 115 |
| NT-102 | Review | Missing items and repeated invoice |
| LP-403 | Review | Three units at 30 were recorded as 100, while the header claims 120 |
| NT-102 | Review | Another record uses the same issuer and number |

## Input contract

Supply one JSON object or a nonempty array. Map your extractor's fields to this shape before running. Use decimal strings when precision matters.

```json
{
  "issuer": "Rift Stationery",
  "invoice_number": "RS-071",
  "currency": "ETB",
  "amount": "115.00",
  "tax": "15.00",
  "discount": "0.00",
  "lines": [{"quantity": 4, "unit_price": "25.00"}]
}
```

- Each line needs an amount or both quantity and unit_price. When all three are supplied, the product is checked against the stated amount. The stated amount feeds the header check so you can distinguish line errors from header errors.
- The total equals the sum of lines plus tax minus discount. Both adjustments default to zero. Use signed amounts for credits. Include freight as a separate line.
- Products round half up to cents per line. Money must be cent-exact. Inputs support up to 16 integer and six fractional digits, with a decimal point and no grouping separators. The currency check only validates three uppercase letters. Use this tool for two-decimal currencies.
- Duplicate detection compares issuer and invoice number within the batch, ignoring case and extra whitespace. String IDs retain leading zeros. Review credit notes, reused IDs and multi-year batches manually.

## Automation

```sh
python invoicelint.py sample.json > findings.json
```

| Exit code | Meaning |
| --- | --- |
| 0 | All configured checks passed |
| 1 | Inspect the issues arrays in the JSON output |
| 2 | Invalid input, unreadable file or report path already in use |

The HTML report is optional and never overwrites an existing file. Reports contain issuer names and invoice numbers. Keep real files out of public repositories. InvoiceLint does not read PDFs, verify supplier identities or authorize payments.

## Contributing

Include a small synthetic example and a regression test with any proposed rule. Run the test command above before opening a pull request.

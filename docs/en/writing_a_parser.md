# Writing (or configuring) a parser

*Translation of [ecrire_un_parser.md](../ecrire_un_parser.md). If the two differ, the French version is authoritative.*

## The contract

A parser is a module in `scripts/` that exposes:

```python
def convert(source: Path, sortie: Path, profil: dict) -> int
#           input file    output journal  profile from config.json
```

| Return | Meaning | `import.py` does |
|---|---|---|
| `> 0` | n transactions written to `sortie` | logs it, adds the include |
| `0` | file read, no activity (empty month) | logs it (will not retry) |
| `< 0` | file **rejected** (unreadable, does not reconcile) | does **not** log it: retried at the next import |

You don't have to write `convert()` yourself: the **common framework**
(`commun.executer`) does it for every parser. A parser only provides

```python
def analyser(source: Path, profil: dict) -> Releve
```

and the framework takes care of the rest: rejection if `analyser()` raises
an error, reconciliation if the `Releve` (statement) carries its balances,
categorization, raw description kept as a comment (`; brut:`), closing
balance assertion, return code. Amounts follow the single convention
described at the top of `commun.py` (hledger sign of the source account).
The full diagram is in [architecture.md](architecture.md).

To see what a parser reads, without writing anything:

```bash
python3 scripts/essayer_parser.py path/to/statement.pdf
```

## Case 1: CSV export (`parser_csv_banque`)

No code: a profile is enough. Useful keys: `encodage` (`utf-8-sig` for CSVs
with a BOM, `latin-1` for older exports), `delimiteur`, `lignes_a_sauter`
(preamble before the header), `entete: false` + columns by index,
`colonnes.montant` (one signed column) **or** `colonnes.retrait`/`colonnes.depot`
(withdrawal/deposit), and `inverser_signe`. See the
[glossary](setup.md#glossary-of-configuration-keys).

## Case 2: credit card PDF statement (`parser_pdf_carte`)

Four regexes in the profile: `date_releve` (statement date),
`solde_precedent` (previous balance), `nouveau_solde` (new balance),
`transaction` (named groups `jour`, `mois`, `description`, `montant`, and
optionally `annee` — day, month, description, amount, year).

How to tune them:

```bash
python3 scripts/parser_pdf_carte.py statement.pdf my_profile
```

The script prints every extracted text line, prefixed with `TX` if the
`transaction` regex recognizes it, then the reconciliation calculation.
Adjust until you get `→ OK` on **several** statements: a month with a
refund, a month with a foreign-currency purchase, a December/January statement.

Test your regexes on [regex101.com](https://regex101.com) (choose "Python")
with **made-up** lines in the same format, never your real statement lines.

### Common pitfalls

- **Amounts with a thousands space** (`1 203,47`): a regex like
  `[\d\s]+,\d{2}` can swallow a number at the end of the description
  (`BOUTIQUE 12 41,00` → amount `12 41,00`). If this happens, require a
  wider separator (`\s{2,}`) or anchor the amount column.
- **Transaction spread over two lines** (long description, exchange rate of
  a foreign purchase on the next line): reconciliation fails. You then need
  a dedicated parser that joins the lines (see Case 3).
- **Missing year**: the January statement contains December purchases.
  `parser_pdf_carte` infers the year: a month later than the statement's
  month belongs to the previous year.
- **Several physical cards on one statement** (primary and additional card,
  or two cards from the same program): one `Liabilities:` account per
  **statement**, not per physical card, otherwise balances no longer compare
  to the statement.
- **Sections to ignore**: the points summary, the interest table and the
  minimum payment schedule contain lines that look like transactions. Make
  the regex stricter (date at the start of the line) or cut the text between
  two markers.
- **Text extracted out of order**: try `page.extract_text(layout=True)` or
  `page.extract_words()` sorted by vertical position.

## Case 3: a dedicated parser

When the format resists profiles (investment statements, pay stubs, complex
tables, transactions spanning two lines), start from the template:

```bash
cp modeles/parser_modele.py scripts/parser_<institution>.py
```

It contains three « À ADAPTER » (to adapt) blocks (the patterns, text
extraction, reading the balances and movements) and nothing else:
reconciliation, assertion, writing and rejection come from the framework.
Raise `Refus("reason")` at the slightest doubt. Add the route in
`config.json` and the profile (at least `compte` and `regles`), then iterate
with `essayer_parser.py` until `→ OK` on several statements.

Pass the printed balances up into the `Releve` whenever the document has
them: that is what turns "looks right" into "verified to the cent".

Some ideas by document type:

- **Pay stub**: one transaction per pay, with gross pay in
  `Revenues:Salaire`, each deduction (taxes, contributions, insurance,
  pension) in its own account, and net pay to the chequing account. The
  check: `gross − Σ deductions = net deposited`.
- **Broker / investments**: deposits and withdrawals are enough for the
  flows. For security purchases, hledger handles costs
  (`10 XEQT @@ 312.50 CAD`). Market values stay off-ledger (principle no. 9).
- **Annual statement** (employer pension plan): one transaction per
  contribution if the detail exists, otherwise a documented annual adjustment.

## Testing a parser after changing it

```bash
python3 scripts/essayer_parser.py a_tricky_statement.pdf   # writes nothing
git add -A && git commit -m "before parser change"
python3 scripts/import.py --force
python3 scripts/invariants.py
git diff --stat imported/      # only the expected files should change
```

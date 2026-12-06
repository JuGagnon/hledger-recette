# Code structure: two frameworks to extend

*Translation of [architecture.md](../architecture.md). If the two differ, the French version is authoritative.*

The code is built so you **add** without **modifying**: a new bank is a
profile or a small module; a new dashboard view is a function. What keeps
the books correct (reconciliation, assertions, rejection, de-duplication) is
written once and shared.

## Overview

| Layer | File | Role | Do you touch it? |
|---|---|---|---|
| Orchestration | `scripts/import.py` | finds files, routes, de-duplicates, includes | no |
| Parser framework | `scripts/commun.py` (`Releve`, `Refus`, `executer`) | reconciles, rejects, writes, categorizes | no |
| Reading | `scripts/parser_*.py` → `analyser()` | reads ONE statement format | **yes**: a profile, or a new module |
| Rules | `regles/*.csv` | description → account | **yes** |
| Checks | `scripts/invariants.py` | verifies the books after an import | rarely |
| Dashboard data | `scripts/tableau_de_bord.py` → `calculer()` | monthly series, cards, transactions | no |
| Views | sections (`SECTIONS`) | one HTML block each | **yes**: your own modules |

(`Releve` = statement, `Refus` = rejection, `executer` = run,
`analyser` = parse, `calculer` = compute.)

## The parser framework

```mermaid
flowchart LR
    F[source file] --> A["analyser(source, profil)<br/><b>your code</b>"]
    A -->|Releve| E[executer — commun.py]
    A -.->|exception / Refus| R1[rejected −1]
    E --> C{balances given?}
    C -->|yes, Σ ≠| R2[rejected −1<br/>calculation shown]
    C -->|yes, Σ =| W[journal + assertion]
    C -->|no| W2[journal without assertion]
    W --> I[import.py: log + include]
    W2 --> I
```

A parser exposes two functions, always the same:

```python
def analyser(source: Path, profil: dict) -> Releve:   # your code: READ
    ...
def convert(source, sortie, profil) -> int:           # import.py's contract
    return executer(analyser, source, sortie, profil)
```

`Releve` holds the `Mouvement`s (date, description, amount in ledger sign)
and, if the statement prints them, `date_fin` (period end), `solde_debut`
(opening balance) and `solde_fin` (closing balance). Providing the balances
is what makes a parser **safe**: without them, a missed line goes unnoticed;
with them, the file is rejected and the closing balance becomes an
assertion checked by `hledger check` on every run.

In `analyser()`, at the slightest doubt, raise `Refus("reason")` (or let a
`ValueError` through): the file is not logged and will be retried at the
next import.

Three ways to add a source, from simplest to most flexible:

1. **A profile** for `parser_csv_banque` (CSV) or `parser_pdf_carte` (card
   PDF, regexes). No code. See [writing_a_parser.md](writing_a_parser.md).
2. **Copy `modeles/parser_modele.py`** into `scripts/` and fill in its three
   « À ADAPTER » (to adapt) blocks: patterns, text extraction, parsing.
3. **A module from scratch**, as long as it exposes `analyser()` and `convert()`.

In every case, tuning happens without writing anything:

```bash
python3 scripts/essayer_parser.py path/to/statement.pdf
```

This script shows each movement read, the account the rules give it
(`?` = no rule), the reconciliation and the assertion that would be written.

## The dashboard framework

```mermaid
flowchart LR
    L[books<br/>main.journal] --> C["calculer(cfg) → d"]
    C --> S1[tuiles] & S2[mois] & S3[cartes] & S4["your own section<br/><b>your code</b>"]
    S1 & S2 & S3 & S4 --> P["page(d, corps)"] --> H[tableau_de_bord.html]
```

- `calculer()` reads the books **once** and prepares `d`: months shown,
  income and expenses per month, categories, cards, and every transaction
  (`d["txs"]`) for whatever the built-in views don't compute.
- A **section** is a function `d → HTML`. Built-in ones: `tuiles` (tiles),
  `valeur_nette` (net worth), `mois` (month by month), `categories`,
  `cartes` (cards).
- `page()` wraps everything (title, styles, light or dark mode).

Adding a view:

1. Copy `modeles/section_modele.py` (two working examples: `a_classer`,
   still to categorize, and `plus_grosses_depenses`, largest expenses).
2. Write a function that returns `bloc("Title", html)`. The building blocks
   `tuile()`, `barre()`, `argent()`, `pct()` and `svg_ligne()` keep the
   common style.
3. Register it in the module's `SECTIONS` dict.
4. In `config.json` → `tableau_de_bord`: the module path in `modules`, the
   section name in `sections` (which is also the display order).

```json
"tableau_de_bord": {
  "modules":  ["scripts/mes_sections.py"],
  "sections": ["tuiles", "mois", "ma_vue", "cartes"]
}
```

A section only **reads** `d`: the dashboard never writes to the books. For
data the books don't know (a house's value, a savings target), add your own
key to `config.json` and read it through `d["cfg"]`.

### Complete example: recurring payments

`scripts/abonnements.py` ("subscriptions") is a custom section plugged into
the demo (`"modules"`, `"sections": [… "abonnements" …]`). It groups the
expenses in `d["txs"]` by description and keeps those that come back every
month, quarter or year: amount, next charge, yearly cost, price increase,
"variable" payments (electricity) or "stopped" ones (a cancelled
subscription that no longer comes back, worth checking). The same file runs
on its own for a text report: `python3 scripts/abonnements.py`.

Optional settings in `config.json`:

```json
"abonnements": {
  "ignorer": ["^RETRAIT GAB"],
  "min_occurrences": 3
}
```

`ignorer` ("ignore") drops descriptions by regex (a monthly ATM withdrawal
is not a subscription). The reference date is the last transaction in the
books, never the clock.

What it recognizes:

- software billed in a foreign currency, whose CAD amount moves a little
  with the exchange rate (neither "variable" nor a false price increase);
- a plan change (the new price becomes the yearly cost), with the old plan
  shown separately as stopped; a one-off usage charge billed under the same
  name does not break the series;
- two subscriptions billed under the same name on different dates;
- a description that changes slightly ("Software", then "Software
  (Publisher Inc)"): text in parentheses is ignored;
- a gap in the history: only the most recent regular run counts.

"Stopped" is judged against the last date of the paying account: a card
whose statement for the month is not imported yet does not cause false
stops. What it needs: three payments for a monthly or quarterly charge, two
for a yearly one (within a few days of the same date, amounts within 10%;
two purchases at the same shop a year apart are not enough). A yearly
insurance premium therefore only shows up after a year of books.

## What doesn't move

Whatever you add, these guarantees hold because they live outside your
code: a rejected file is never logged, an already imported file is not
re-imported, a generated journal carries the do-not-edit warning, and
`invariants.py` checks everything after each import. See
[principles.md](principles.md).

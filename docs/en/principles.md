# Principles

*Translation of [principes.md](../principes.md). If the two differ, the French version is authoritative.*

Every one of these rules comes from a mistake that actually happened, and
each one took hours to diagnose. They are worth more than the code.

## 1. Back up before any re-import: `git commit`

The private repository is a git repository. **The ledger files must be
committed before an import** (`import.py` refuses otherwise). If the
invariants fail afterwards, run `git restore .` and start over. No
`backups/` folder: git history plays that role.

`journal/imports.journal`, `import_log.json` and `imported/` are **coupled**:
`import_log.json` records which statements produced which journals and how
many transactions each one contains. They are committed and restored
**together**, never one file on its own.

## 2. Card payments: one clearing account on both sides

A credit card payment shows up **twice**: on the chequing account statement
(money leaves) and on the card statement (the debt goes down). If each
parser interprets it its own way, you count the expense twice, or "pay off"
the card twice.

The solution: both sides go to `Equity:PaiementsCartes` (card payments).

```
; chequing account statement
2026-02-05 Paiement carte Exemple
    Equity:PaiementsCartes           479.44 CAD
    Assets:Banque:Exemple:Cheque    -479.44 CAD

; card statement
2026-02-06 Paiement reçu — carte Exemple
    Equity:PaiementsCartes          -479.44 CAD
    Liabilities:CarteCredit:Exemple  479.44 CAD
```

The clearing account returns to zero once both statements are imported. A
balance left in it reveals a payment recorded on one side only.

- **Never** `Liabilities:` directly from the chequing account: the card
  would be paid off twice.
- **Never** `Expenses:` for a card payment: the purchases are already
  counted, line by line, on the card statement.

## 3. Reconciliation is mandatory

Every card statement must satisfy, to the cent:

    previous balance + Σ (signed amounts) = new balance

Otherwise the parser **rejects** the file. A misread line (a transaction
spread over two lines, an amount with a thousands space, a lost "CR") shows
up immediately. A wrong journal is worse than a missing one. A ⚠️ at import
time is **never** ignored.

## 4. Card balances equal the statements: this is the invariant

The parser writes the statement's new balance as an hledger assertion:

```
2026-02-20 Solde du relevé releve_2026-02
    Liabilities:CarteCredit:Exemple     0.00 CAD = -237.69 CAD
```

`hledger check` and `invariants.py` fail as soon as the books drift from it.
**Categorization never moves a card balance**: it only changes the
counterpart (which `Expenses:` account receives the amount). If a balance
moves after re-categorizing, roll back.

## 5. Generated journals are never edited by hand

`imported/` is **output**. A hand edit disappears at the next
`import.py --force`, and `invariants.py` detects it (the transaction count no
longer matches `import_log.json`). Fix the parser or the rule, then re-import.

What comes from no statement at all (opening balances, a lost statement, a
cash expense, a cost shared with a partner) goes into a **manual** journal
in `journal/`, with a comment explaining why.

## 6. Missing statement: a documented adjustment, never a gap

If a statement is missing, the next one's assertion fails, and that is
intended. Add a dated adjustment entry in
`journal/ouvertures_ajustements.journal`, with the source of the amount in a
comment. The gap is then visible and explained.

## 7. Accents: normalize to NFC

macOS returns file names in **NFD** (`é` = `e` + combining accent), while
what you type is **NFC**. Both look the same but are not equal. Every
comparison of paths or text goes through `unicodedata.normalize("NFC", …)`
(`commun.nfc`).

In categorization regexes, remember that statements often print without
accents: write `CAF[EÉ]`, `[EÉ]PICERIE`.

**Git corollary**: on macOS, `git config core.precomposeUnicode true` (the
default). Never `git add` the same repository from Linux (VM, container, AI
sandbox): Linux records accented names in NFD, the Mac in NFC, and every
such file ends up tracked twice.

## 8. "CR" credits and sign conventions

Many Canadian card statements print credits with a `CR` suffix
(`612,40 CR`) rather than a minus sign. `commun.parse_montant` turns them
negative. In the books, hledger counts a liability as negative: a purchase
makes the card more negative, a payment brings it back toward zero. See the
header of `scripts/commun.py` for the single sign convention all parsers use.

## 9. What the books don't know stays in the config

The books know flows (income, expenses, payments). They do not know the
market value of a portfolio or a house, nor an employer pension plan for
which you only get an annual statement. That net worth goes into
`config.json → valeur_nette`, one line per month. It is not fabricated in
the books.

## 10. End of session: changelog and dashboard

Keep a `CHANGELOG.md` in your private copy: date, what changed and why
("rule X moved before Y: Z purchases were landing in Restaurants"). Six
months from now it is the only memory of the *why*. Then regenerate the
dashboard.

## 11. Taxes: a doubtful number is blocked, not displayed

A wrong capital gain is invisible: it looks just as tidy as a right one. The
[tax module](tax.md) therefore applies three rules.

- **Every number carries a status** (`bloque` < `provisoire` < `estime` <
  `confirme` < `rapproche`), and a total takes the weakest of its parts.
- **Block rather than guess.** A quantity that does not match the
  statement, a missing rate, a consolidation without a ratio: the security
  produces no figure, only the reason. The year's total is flagged
  incomplete.
- **What changes every year is reviewed by a human.** Holidays, the
  inclusion rate: every value carries its source and `verifie_par_humain`.
  While it is false, the results that depend on it stay drafts.

And the calculation never reads the clock (`--au` is required): rerun a year
later on the same files, it gives the same bytes.

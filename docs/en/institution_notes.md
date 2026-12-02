# Notes by institution (Canada)

*Translation of [notes_institutions.md](../notes_institutions.md). If the two differ, the French version is authoritative.*

These are observations made on real statements. Templates change without
notice, so always check against your own statements. If you write a profile
or parser that works for an institution, a contribution (with **fictional**
examples) is welcome.

## General

- Card statements often print credits with a **`CR`** suffix rather than a
  minus sign. `parse_montant` handles it.
- French-language statements use a decimal comma and thousands spaces (often
  non-breaking); the same bank's "English" CSV exports use a decimal point.
  Set both in the profile, not in the code.
- Downloaded files sometimes have a **name unrelated to their content**
  (UUID, `releve(3).pdf`): that is why `classer.py` exists, recognizing files
  by content.
- Finder duplicates (`file (1).pdf`) are caught by the SHA-256 in
  `import_log.json`, whatever their name.

## Desjardins

- **Chequing account**: CSV export available from AccèsD. The monthly PDF
  statements also contain the detail, if you prefer a single source.
- **Credit cards**: PDF statement with transaction date, posting date,
  description, rewards rate and amount. Credits carry a `CR` suffix. A
  foreign-currency purchase adds a conversion line (original amount and
  rate), which breaks a line-by-line regex: plan to join that line or to
  ignore it explicitly.
- If you hold two Desjardins cards, each has its own statement. You can
  group them in a single `Liabilities:` account only if the assertion
  compares the **sum** of the balances, or keep one account per card (simpler).

## TD, Amex, other card issuers

Monthly PDF statements, generally readable with `parser_pdf_carte` once the
regexes are tuned. Watch out for summary sections (points, interest,
minimum payment) that look like transactions.

## Online brokers (e.g. Wealthsimple)

- Monthly CSV exports of transactions per account (TFSA, RRSP,
  non-registered…). Fractional purchases may appear as several lines for a
  single order.
- A broker's "chequing" or "Cash" account often has its own PDF statement,
  separate from the investment accounts.
- Market values do not go in the books: `valeur_nette` in the config.

## Employer group plans (group RRSP, DPSP)

Quarterly or annual PDF statements. You can record contributions (employee
and employer) in the books and keep the plan's value in `valeur_nette`.

## Pay stubs (payroll providers)

One PDF per pay period. A dedicated parser (see
[writing_a_parser.md](writing_a_parser.md#case-3-a-dedicated-parser)) can
split out gross pay, federal/provincial income tax, QPP/CPP, EI, QPIP,
insurance, pension contributions and net pay. The check: gross − deductions
= net, and net must equal the deposit on the same day in the chequing
account. **Reject** the stub (return `-1`) if an earning or deduction line is
unknown, rather than guessing.

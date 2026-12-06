# hledger-recette

🇫🇷 [Version française](README.fr.md)

**A recipe for keeping your personal finances in plain text.** PDF/CSV
statements from your banks are converted by small Python parsers into
[hledger](https://hledger.org) journals, checked by invariants, and
summarized in a self-contained HTML dashboard.

This repository is not turnkey software. It is a **method**, tested on
several years of real statements. It ships working code and a complete demo
on fictional data, which you adapt to your own banks.

> **Language note.** The documentation is available in English
> ([docs/en/](docs/en/)) and French ([docs/](docs/), the reference version).
> The code, comments, configuration keys and demo data are in French
> (*recette* = recipe, *relevé* = statement, *compte* = account). A glossary
> of configuration keys is in [docs/en/setup.md](docs/en/setup.md#glossary-of-configuration-keys).

```mermaid
flowchart LR
    A[PDF / CSV statements<br/>downloaded] -->|classer.py| B[sources/YYYY/type/institution]
    B -->|import.py<br/>+ parsers| C[imported/*.journal<br/>one per statement]
    C --> D[journal/main.journal]
    M[manual journals<br/>openings, adjustments] --> D
    D -->|invariants.py<br/>hledger check| E{OK?}
    E -->|yes| F[tableau_de_bord.py] --> G[tableau_de_bord.html]
    E -->|no| H[git restore<br/>fix the parser]
```

## Why this approach

- **Your data stays with you.** No aggregator, no bank password handed to a
  third party: you download your statements, and everything else is local.
- **Plain text + git.** Every change shows up in a diff and can be undone.
  A categorization mistake is fixed with `git restore`.
- **The statement is the authority.** Every credit card statement is
  reconciled to the cent, and its closing balance is written as an hledger
  *balance assertion*. If the books drift from the statement, `hledger check` fails.
- **Generated journals are never edited by hand.** You fix the parser or a
  rule, then re-import. The books can always be rebuilt from the statements.

## Quick start (5 minutes, fictional data)

Requirements: Python ≥ 3.8 and, optionally, [hledger](https://hledger.org/install.html).

```bash
git clone <this-repo> my-finances && cd my-finances
python3 -m pip install -r requirements.txt     # pdfplumber
cp config.example.json config.json
python3 scripts/import.py                      # 6 fictional statements → 50 transactions
python3 scripts/invariants.py                  # ✅ Tous les invariants tiennent. (all invariants hold)
python3 scripts/tableau_de_bord.py && open tableau_de_bord.html
hledger -f journal/main.journal bal -M --depth 2   # if hledger is installed
```

Then:

```bash
python3 scripts/verifier_regles.py             # what still lands in Divers (uncategorized)
python3 scripts/abonnements.py                 # recurring payments, yearly cost, price increases
python3 exemples/generer_exemples.py --inbox   # 2 badly named "downloads"
python3 scripts/classer.py --import            # filed by their content, then imported
git clean -fdX && git clean -fd exemples/      # reset the demo
```

And for your investments, the tax module (capital gains, superficial losses,
what to sell before December 31):

```bash
python3 scripts/fiscal_calculer.py --dossier exemples/fiscal --annee 2026 --au 2026-12-07 --brouillon
python3 -m unittest discover -s tests -t .     # unit tests
```

## Layout

```
├── config.example.json      paths, file → parser routes, bank profiles,
│                            filing rules, net worth (off-ledger)
├── regles/categorisation.csv   regex pattern → account (first match wins)
├── journal/
│   ├── main.journal         commodities, chart of accounts, includes
│   ├── ouvertures_ajustements.journal   opening balances, missing statements
│   └── imports.journal      GENERATED: one include per imported statement
├── imported/                GENERATED: one .journal per statement (never edit)
├── import_log.json          GENERATED: de-duplication (SHA-256 of each statement)
├── scripts/
│   ├── commun.py            amounts, categorization, journal writing/reading
│   ├── parser_csv_banque.py bank account CSV export (profile-driven)
│   ├── parser_pdf_carte.py  credit card PDF statement: regex + reconciliation + assertion
│   ├── essayer_parser.py    try a parser on one file, without writing anything
│   ├── import.py            main script (routing, de-duplication, includes)
│   ├── classer.py           files _INBOX/ by recognizing each file's CONTENT
│   ├── invariants.py        checks to run after every import
│   ├── verifier_regles.py   helps empty Expenses:Divers
│   ├── tableau_de_bord.py   self-contained HTML dashboard
│   ├── abonnements.py       recurring payments (dashboard section + text report)
│   ├── fiscal/              tax module: ACB, superficial losses, triggers (pure functions)
│   ├── fiscal_calculer.py   the year's capital gains + what to do before December 31
│   └── fiscal_taux.py       Bank of Canada exchange rates (the only network access)
├── fiscal/parametres/       market calendars, inclusion rate (to review every year)
├── modeles/                 templates to copy: parser_modele.py, section_modele.py
├── exemples/                generator + fictional statements (Banque Exemple, Carte Exemple),
│                            exemples/fiscal/: fictional investments (Courtier Exemple)
├── tests/                   unit tests: python3 -m unittest discover -s tests -t .
├── docs/                    the method in detail (French; English in docs/en/)
└── CLAUDE.md.example        instructions for working with an AI assistant
```

## Documentation

| Document | For |
|---|---|
| [docs/en/principles.md](docs/en/principles.md) | **Read first.** The rules that prevent double counting and wrong books. |
| [docs/en/setup.md](docs/en/setup.md) | Moving from the demo to your own accounts, step by step. |
| [docs/en/architecture.md](docs/en/architecture.md) | How the code is structured: add a bank or a dashboard view without breaking anything. |
| [docs/en/writing_a_parser.md](docs/en/writing_a_parser.md) | CSV/PDF profiles, the parser contract, tuning the regexes. |
| [docs/en/categorization.md](docs/en/categorization.md) | Writing rules, emptying Divers, re-categorizing without breaking anything. |
| [docs/en/monthly_routine.md](docs/en/monthly_routine.md) | The 10 minutes a month once everything is in place. |
| [docs/en/institution_notes.md](docs/en/institution_notes.md) | Known pitfalls of Canadian bank statements. |
| [docs/en/tax.md](docs/en/tax.md) | Tax module: ACB, capital gains, superficial losses, year-end triggers. |
| [docs/en/working_with_ai.md](docs/en/working_with_ai.md) | Having an assistant (Claude Code, etc.) write parsers and rules. |

## ⚠️ Your data does NOT go in this public repository

This repository is a **template**. Your real books live in a **private**
copy with no public remote. The provided `.gitignore` excludes statements,
generated journals and `config.json`. See
[docs/en/setup.md](docs/en/setup.md#1-create-your-private-copy).

## License

MIT — see [LICENSE](LICENSE). No warranty: this is not financial advice,
and checking your numbers is up to you (which is exactly what the method
helps you do).

# Setup: from the demo to your own accounts

*Translation of [mise_en_place.md](../mise_en_place.md). If the two differ, the French version is authoritative.*

Plan an evening for the first account, then about an hour per institution.

## 1. Create your private copy

Do not fork this repository on GitHub to put your data in it: a fork of a
public repository is public. Make a local copy with no public remote:

```bash
git clone <this-repo> ~/finances && cd ~/finances
git remote remove origin             # no more link to the public repository
```

Then open `.gitignore` and **remove the "DONNÉES PERSONNELLES" (personal
data) block**. In your private copy you **want** to version `imported/`,
`import_log.json`, `journal/imports.journal`, `config.json` and your
journals. Git history is your backup (principle no. 1).

If you want an off-site backup, use a **private** repository (GitHub,
GitLab, self-hosted Gitea) or an encrypted disk. The PDF statements
themselves can stay outside the repository (`chemins.sources` can point
anywhere).

Delete the demo data:

```bash
rm -rf exemples/sources imported import_log.json journal/imports.journal tableau_de_bord.html
```

## 2. Organize the source statements

```
sources/
├── _INBOX/                          raw downloads, to be filed
└── 2026/
    ├── Comptes/MaBanque/            cheque_2026-01.csv …   (bank accounts)
    ├── Cartes/MaCarte/              releve_2026-01.pdf …   (credit cards)
    └── Placements/MonCourtier/                             (investments)
```

Sources are **read-only**: a statement is never modified. In `config.json`,
`chemins.sources` points to this folder.

## 3. Chart of accounts

Edit `journal/main.journal`. Keep a 2- or 3-level hierarchy
(`Expenses:Alimentation:Epicerie`, i.e. food:groceries). The dashboard groups at
level 2. Declare every account with `account`: `hledger check --strict` will
then catch a typo in a rule.

You are free to use English account names (`Expenses:Food:Groceries`):
nothing in the code depends on them, except the names you set in
`config.json` (`compte`, `compte_tampon`, `comptes_exclus`,
`prefixe_cartes`) and in the rules.

## 4. First account: the chequing account (CSV)

1. Download one month as CSV. Open it in a text editor (not a spreadsheet):
   note the encoding, delimiter, column names, date format and decimal separator.
2. Add a profile in `config.json → profils`, modeled on `banque_exemple_cheque`.
3. Add a route in `config.json → sources` (a glob pattern relative to the sources folder).
4. Test without writing anything into the books:
   ```bash
   python3 scripts/parser_csv_banque.py sources/2026/Comptes/MaBanque/cheque_2026-01.csv my_profile
   ```
5. Compare the total with the statement.

## 5. Credit cards (PDF)

See [writing_a_parser.md](writing_a_parser.md). In short: run
`parser_pdf_carte.py statement.pdf my_profile`, which prints the extracted
text and marks recognized lines with `TX`, and adjust the regex until "OK".

## 6. Opening balances

For each account, on the day before the first imported statement, add to
`journal/ouvertures_ajustements.journal` the balance read on that first
statement (the previous balance, for a card). Without it, the balance
assertions fail, and they should.

## 7. First import

```bash
git add -A && git commit -m "Initial configuration"
python3 scripts/import.py
python3 scripts/invariants.py
git add -A && git commit -m "Initial import"
```

## 8. Categorize

Start with card payments and internal transfers. Then do the rest in
decreasing order of amount. See [categorization.md](categorization.md). Aim
for "Divers below 5% of expenses", not zero.

## 9. The rest, at your own pace

- pay stubs (gross pay, taxes, contributions: for a true savings rate);
- investment accounts (incoming and outgoing transfers; market values go in `valeur_nette`);
- `classer.py` once downloads start piling up;
- recurring payments (`python3 scripts/abonnements.py`); drop false positives with `abonnements.ignorer` in `config.json`;
- the [tax module](tax.md) for your investments: ACB, capital gains, what to sell before December 31;
- your own dashboard views, and parsers for stubborn formats: see [architecture.md](architecture.md).

Every new source follows the same cycle: profile → isolated test → route →
commit → import → invariants → commit.

## Glossary of configuration keys

The code and `config.json` use French names. Here is what they mean.

| Key | Meaning |
|---|---|
| `chemins.sources` | path of the folder holding the source statements |
| `sources` | list of routes: which parser handles which files |
| `motif` | in a route: glob pattern relative to the sources folder; in a rule: regex |
| `parser` | Python module in `scripts/` (`parser_csv_banque`, `parser_pdf_carte`, …) |
| `profil` / `profils` | profile(s): per-bank settings passed to the parser |
| `compte` | hledger account (the source account in a profile, the counterpart in a rule) |
| `devise` | currency (commodity), e.g. `CAD` |
| `encodage`, `delimiteur` | CSV file encoding and delimiter |
| `entete`, `lignes_a_sauter` | CSV has a header row; preamble lines to skip |
| `format_date` | `strptime` date format |
| `colonnes` | CSV column mapping: `date`, `description`, `montant` (signed amount) or `retrait`/`depot` (withdrawal/deposit) |
| `inverser_signe` | flip the sign of amounts |
| `regles` | list of categorization rule files |
| `defaut_sortie`, `defaut_entree` | fallback accounts for money out / money in (default `Expenses:Divers`, `Revenues:Divers`) |
| `date_releve`, `solde_precedent`, `nouveau_solde`, `transaction` | PDF card profile regexes: statement date, previous balance, new balance, transaction line. Named groups `jour` (day), `mois` (month), `annee` (year), `description`, `montant` (amount) |
| `classement` | filing rules for `classer.py`: `nom` (name), `extensions`, `contient` (strings that must all appear), `date` (regex with `annee`/`mois`), `destination`, `nom_fichier` (file name) |
| `invariants` | `compte_tampon` (card-payment clearing account), `seuil_tampon` (tolerance), `transactions_manuelles` (expected number of manual transactions, or `null`) |
| `tableau_de_bord` | dashboard: `titre` (title), `mois` (months shown), `debut` (first full month), `niveau_categories` (grouping depth), `prefixe_cartes` (credit card account prefix), `comptes_exclus` (accounts excluded from income/expense views), `inclure_mois_courant` (include current month), `modules` (files providing your own sections), `sections` (which sections to show, in order), `comptes_a_classer` (accounts the `a_classer` example section lists; default `Expenses:Divers`, `Revenues:Divers`) |
| `soldes_en_dette` | in a profile for a parser built from `modeles/parser_modele.py`: the statement prints balances as a positive debt (credit cards), so they are flipped |
| `valeur_nette` | net worth history: `{ "mois": "YYYY-MM", "valeur": … }` |
| `abonnements` | recurring-payments section and report (`scripts/abonnements.py`): `ignorer` (regexes of descriptions to ignore), `min_occurrences` (minimum number of monthly payments, default 3) |
| rule columns `description`, `sens` | clean label to write; direction filter `sortie` (money out) / `entree` (money in) |

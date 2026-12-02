# Categorization

*Translation of [categorisation.md](../categorisation.md). If the two differ, the French version is authoritative.*

## The rules

`regles/categorisation.csv`, one rule per line:

```csv
motif,compte,description,sens
CAF[EÉ] LUNE,Expenses:Alimentation:Cafes,Café Lune,
^PAIEMENT\b.*MERCI,Equity:PaiementsCartes,Paiement reçu — carte Exemple,entree
```

- `motif` (pattern): Python regex, case-insensitive, searched in the **raw**
  statement description.
- `compte` (account): counterpart account.
- `description` (optional): clean label for the books. The raw description
  is kept as a `; brut:` comment.
- `sens` (direction, optional): `sortie` (money out) or `entree` (money in).
  Useful when the same label occurs in both directions (a purchase and its refund).

**The first matching rule wins.** Put specific cases before generic ones. A
conference hotel reimbursed by your employer must come *before* the rule
`\bHOTEL\b → Expenses:Voyage:Hebergement`.

A profile can load several files (`"regles": ["regles/commun.csv",
"regles/carte_travail.csv"]`). This is handy for a card whose rules differ,
for example a card used only for business expenses.

## Emptying Divers, methodically

`Divers` means "miscellaneous": where everything without a rule lands.

```bash
python3 scripts/verifier_regles.py               # Divers, sorted by amount
python3 scripts/verifier_regles.py --tester "UBER CANADA/UBEREATS"
python3 scripts/verifier_regles.py --inutilisees # rules that never match
```

The cycle:

1. Take the 5 most expensive descriptions in Divers.
2. Write the rules and check with `--tester` which one wins.
3. `git commit` (the ledger files must be committed).
4. `python3 scripts/import.py --force`
5. `python3 scripts/invariants.py`. **Balance assertions and transaction
   counts must not move.** Only the split between `Expenses:` accounts changes.
6. `git diff --stat` then `git commit -m "Rules: …"`.

## Cases a regex cannot settle

Some transactions cannot be categorized from their label:

- a **shared** expense (you pay, someone pays you back half);
- a purchase whose nature depends on context (same merchant, personal or business);
- an employer reimbursement covering several expenses.

For these, leave the generated journal as is and add a **manual**
reclassification journal in `journal/`, which moves the amount from one
expense account to another, with a comment:

```
; Team dinner on January 9: reimbursed by the employer on February 20.
2026-01-09 Reclassement — Bistro du Port (pro)
    Expenses:Travail:Remboursable           58.40 CAD
    Expenses:Alimentation:Restaurants      -58.40 CAD
```

The statement remains the source of truth, the decision is recorded, and a
re-import does not erase it. If you set `invariants.transactions_manuelles`
in the config, update that number with each addition.

## Expenses reimbursed by your employer

If you pay business expenses up front:

- expenses → `Expenses:Travail:Remboursable` (work, reimbursable);
- reimbursement received → `Revenues:Remboursements`;
- both accounts in `tableau_de_bord.comptes_exclus`, so your real expenses
  and savings rate are not inflated;
- `hledger bal Expenses:Travail:Remboursable Revenues:Remboursements`
  shows what you are still owed.

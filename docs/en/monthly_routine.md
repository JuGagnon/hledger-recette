# Monthly routine (≈ 10 minutes)

*Translation of [routine_mensuelle.md](../routine_mensuelle.md). If the two differ, the French version is authoritative.*

At the start of the month, once all of last month's statements are available:

```bash
cd ~/finances
git status                                  # 1. ledger files committed?
# 2. download the statements into sources/_INBOX/
python3 scripts/classer.py --dry-run        # 3. what will it file?
python3 scripts/classer.py --import         # 4. file + import
python3 scripts/invariants.py               # 5. ✅ mandatory
python3 scripts/verifier_regles.py          # 6. new merchants in Divers?
#    → rules, git commit, import.py --force, invariants.py
# 7. config.json → valeur_nette: add this month's line
python3 scripts/tableau_de_bord.py          # 8.
# 9. CHANGELOG.md: 2-3 lines on what changed
git add -A && git commit -m "Statements for <month>"   # 10.
```

## When something is off

Messages printed by the scripts are in French; the original text is shown in quotes.

| Symptom | Likely cause | Action |
|---|---|---|
| `⚠️ NE RÉCONCILIE PAS` (does not reconcile) | misread line, statement layout changed | `parser_pdf_carte.py statement.pdf profile`, adjust the regex |
| `INCONNU` (unknown) in classer | new document type, or the bank changed its template | add or adjust a `classement` rule |
| `DÉJÀ RANGÉ` (already filed) | statement downloaded twice | delete the copy in `_INBOX` |
| failed assertion | statement missing or imported twice | `import.py --status`, then a documented adjustment (principle no. 6) |
| clearing account ≠ 0 | card payment seen on one side only | look at `hledger reg Equity:PaiementsCartes`. A payment made on the 30th and credited on the next statement is normal until the next import |
| generated journal ≠ import_log | journal edited by hand | `git restore imported/` |

## Once a year

- Reconcile investment accounts against their annual statements.
- Review `regles/` with `verifier_regles.py --inutilisees`.
- Prepare taxes: `hledger bal Expenses:Sante Expenses:Dons -Y` etc.
- Review subscriptions: `python3 scripts/abonnements.py`. A price increase or
  a forgotten subscription shows up there; a cancelled one should appear as
  « ARRÊTÉ ? » (stopped?) one period later.

# Routine mensuelle (≈ 10 minutes)

Au début du mois, quand tous les relevés du mois précédent sont disponibles :

```bash
cd ~/finances
git status                                  # 1. arbre propre ?
# 2. télécharger les relevés dans sources/_INBOX/
python3 scripts/classer.py --dry-run        # 3. que va-t-il ranger ?
python3 scripts/classer.py --import         # 4. ranger + importer
python3 scripts/invariants.py               # 5. ✅ obligatoire
python3 scripts/verifier_regles.py          # 6. nouveaux commerces dans Divers ?
#    → règles, git commit, import.py --force, invariants.py
# 7. config.json → valeur_nette : ajouter la ligne du mois
python3 scripts/tableau_de_bord.py          # 8.
# 9. CHANGELOG.md : 2-3 lignes sur ce qui a changé
git add -A && git commit -m "Relevés de <mois>"   # 10.
```

## Quand quelque chose cloche

| Symptôme | Cause probable | Action |
|---|---|---|
| `⚠️ NE RÉCONCILIE PAS` | ligne mal lue, format du relevé modifié | `parser_pdf_carte.py relevé.pdf profil`, ajuster la regex |
| `INCONNU` dans classer | nouveau type de document, ou la banque a changé son gabarit | ajouter ou ajuster une règle `classement` |
| `DÉJÀ RANGÉ` | relevé téléchargé deux fois | supprimer la copie de `_INBOX` |
| assertion fausse | relevé manquant ou importé deux fois | `import.py --status`, puis ajustement documenté (principe n° 6) |
| tampon ≠ 0 | paiement de carte vu d'un seul côté | regarder `hledger reg Equity:PaiementsCartes`. Un paiement fait le 30 et crédité sur le relevé suivant est normal jusqu'au prochain import |
| journal généré ≠ import_log | journal retouché à la main | `git restore imported/` |

## Une fois par an

- Réconcilier les comptes de placement avec les relevés annuels.
- Revoir `regles/` avec `verifier_regles.py --inutilisees`.
- Préparer les impôts : `hledger bal Expenses:Sante Expenses:Dons -Y` etc.
- Passer en revue les abonnements : `python3 scripts/abonnements.py`. Une
  hausse de prix ou un abonnement oublié se voit là ; un abonnement résilié
  doit apparaître comme « ARRÊTÉ ? » une période plus tard.

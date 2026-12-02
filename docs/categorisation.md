# Catégorisation

## Les règles

`regles/categorisation.csv`, une règle par ligne :

```csv
motif,compte,description,sens
CAF[EÉ] LUNE,Expenses:Alimentation:Cafes,Café Lune,
^PAIEMENT\b.*MERCI,Equity:PaiementsCartes,Paiement reçu — carte Exemple,entree
```

- `motif` : regex Python, insensible à la casse, cherchée dans la
  description **brute** du relevé.
- `compte` : compte de contrepartie.
- `description` (optionnelle) : libellé propre dans les livres. La
  description brute reste en commentaire `; brut:`.
- `sens` (optionnel) : `sortie` ou `entree`. Utile quand le même libellé
  existe dans les deux sens (un achat et son remboursement).

**La première règle qui correspond gagne.** Mettez donc les cas spécifiques
avant les génériques. Un hôtel de congrès remboursé par l'employeur doit
passer *avant* la règle `\bHOTEL\b → Expenses:Voyage:Hebergement`.

Un profil peut charger plusieurs fichiers (`"regles": ["regles/commun.csv",
"regles/carte_travail.csv"]`). C'est pratique pour une carte dont les règles
diffèrent, par exemple une carte réservée aux dépenses professionnelles.

## Vider Divers, méthodiquement

```bash
python3 scripts/verifier_regles.py               # Divers trié par montant
python3 scripts/verifier_regles.py --tester "UBER CANADA/UBEREATS"
python3 scripts/verifier_regles.py --inutilisees # règles mortes
```

Le cycle :

1. Prendre les 5 descriptions les plus coûteuses de Divers.
2. Écrire les règles et vérifier avec `--tester` laquelle gagne.
3. `git commit` (l'arbre doit être propre).
4. `python3 scripts/import.py --force`
5. `python3 scripts/invariants.py`. **Les assertions de solde et les
   comptes de transactions ne doivent pas bouger.** Seule la répartition
   entre comptes `Expenses:` change.
6. `git diff --stat` puis `git commit -m "Règles : …"`.

## Cas qui ne se règlent pas par une regex

Certaines transactions ne se catégorisent pas d'après leur libellé :

- une dépense **partagée** (vous payez, quelqu'un vous rembourse la moitié) ;
- un achat dont la nature dépend du contexte (même commerce, perso ou pro) ;
- un remboursement d'employeur qui couvre plusieurs dépenses.

Pour celles-là, gardez le journal généré tel quel et ajoutez dans
`journal/` un journal **manuel** de reclassement, qui déplace le montant
d'un compte de dépenses à un autre, avec un commentaire :

```
; Souper d'équipe du 9 janvier : remboursé par l'employeur le 20 février.
2026-01-09 Reclassement — Bistro du Port (pro)
    Expenses:Travail:Remboursable           58.40 CAD
    Expenses:Alimentation:Restaurants      -58.40 CAD
```

Le relevé reste la source de vérité, la décision est tracée, et un réimport
ne l'efface pas. Si vous fixez `invariants.transactions_manuelles` dans la
config, mettez ce nombre à jour à chaque ajout.

## Dépenses remboursées par l'employeur

Si vous avancez des frais professionnels :

- dépenses → `Expenses:Travail:Remboursable` ;
- remboursement reçu → `Revenues:Remboursements` ;
- les deux comptes dans `tableau_de_bord.comptes_exclus`, pour que vos
  vraies dépenses et votre taux d'épargne ne soient pas gonflés ;
- `hledger bal Expenses:Travail:Remboursable Revenues:Remboursements`
  montre ce qu'on vous doit encore.

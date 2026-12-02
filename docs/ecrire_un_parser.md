# Écrire (ou configurer) un parser

## Le contrat

Un parser est un module de `scripts/` qui expose :

```python
def convert(source: Path, sortie: Path, profil: dict) -> int
```

| Retour | Sens | `import.py` fait |
|---|---|---|
| `> 0` | n transactions écrites dans `sortie` | journalise, ajoute l'include |
| `0` | fichier lu, aucun mouvement (mois vide) | journalise (ne réessaiera pas) |
| `< 0` | fichier **refusé** (illisible, ne réconcilie pas) | ne journalise **pas** : réessai au prochain import |

Pour écrire, utilisez `commun.ecrire_journal(...)`. Il applique les règles
de catégorisation, garde la description brute en commentaire (`; brut:`) et
écrit les assertions de solde. Les montants suivent la convention unique
décrite en tête de `commun.py` (signe hledger du compte source).

## Cas 1 : export CSV (`parser_csv_banque`)

Aucun code : un profil suffit. Les clés utiles sont `encodage` (`utf-8-sig`
pour les CSV avec BOM, `latin-1` pour les vieux exports), `delimiteur`,
`lignes_a_sauter` (préambule avant l'en-tête), `entete: false` + colonnes
par index, `colonnes.montant` (une colonne signée) **ou**
`colonnes.retrait`/`colonnes.depot`, et `inverser_signe`.

## Cas 2 : relevé PDF de carte (`parser_pdf_carte`)

Quatre regex dans le profil : `date_releve`, `solde_precedent`,
`nouveau_solde`, `transaction` (groupes nommés `jour`, `mois`,
`description`, `montant`, et `annee` en option).

Méthode de mise au point :

```bash
python3 scripts/parser_pdf_carte.py releve.pdf mon_profil
```

Le script affiche chaque ligne de texte extraite, préfixée `TX` si la regex
`transaction` la reconnaît, puis le calcul de réconciliation. Ajustez
jusqu'à `→ OK` sur **plusieurs** relevés : un mois avec un remboursement, un
mois avec un achat en devise, un relevé de décembre/janvier.

Testez vos regex sur [regex101.com](https://regex101.com) (choisir « Python »)
avec des lignes **inventées** du même format, jamais vos vraies lignes de
relevé.

### Pièges fréquents

- **Montants avec espace de milliers** (`1 203,47`) : une regex
  `[\d\s]+,\d{2}` peut avaler un nombre en fin de description
  (`BOUTIQUE 12 41,00` → montant `12 41,00`). Si ça arrive, exigez un
  séparateur plus large (`\s{2,}`) ou ancrez la colonne montant.
- **Transaction sur deux lignes** (description longue, taux de change
  d'un achat en devise sur la ligne suivante) : la réconciliation échoue.
  Il faut alors un parser dédié qui recolle les lignes (voir Cas 3).
- **Année absente** : le relevé de janvier contient des achats de décembre.
  `parser_pdf_carte` déduit l'année : un mois supérieur au mois du relevé
  appartient à l'année précédente.
- **Plusieurs cartes physiques sur un même relevé** (carte principale et
  carte additionnelle, ou deux cartes d'un même programme) : un seul compte
  `Liabilities:` par **relevé**, pas par carte physique, sinon les soldes
  ne se comparent plus au relevé.
- **Sections à ignorer** : le récapitulatif des points, le tableau des
  intérêts, l'échéancier de paiement minimum contiennent des lignes qui
  ressemblent à des transactions. Rendez la regex plus stricte (date au
  début de ligne) ou découpez le texte entre deux marqueurs.
- **Texte extrait dans le désordre** : essayez
  `page.extract_text(layout=True)` ou `page.extract_words()` avec un tri par
  position verticale.

## Cas 3 : un parser dédié

Quand le format résiste aux regex (relevé de placements, talon de paie,
tableaux complexes), copiez `parser_pdf_carte.py` en
`parser_<institution>.py` et remplacez `analyser()`. Gardez le reste :
réconciliation, assertion, `ecrire_journal`, retour `-1` en cas de doute.
Ajoutez la route dans `config.json` et le profil (même vide) qui porte le
compte et les règles.

Quelques idées par type de document :

- **Talon de paie** : une transaction par paie, avec le brut en
  `Revenues:Salaire`, chaque retenue (impôts, cotisations, assurance,
  retraite) dans son compte, et le net vers le compte chèque. La
  vérification : `brut − Σ retenues = net déposé`.
- **Courtier / placements** : les dépôts et retraits suffisent pour les flux.
  Pour les achats de titres, hledger gère les coûts (`10 XEQT @@ 312.50 CAD`).
  Les valeurs de marché restent hors-livres (principe n° 9).
- **Relevé annuel** (régime de retraite d'employeur) : une transaction par
  cotisation si le détail existe, sinon un ajustement annuel documenté.

## Tester un parser après modification

```bash
git add -A && git commit -m "avant modif parser"
python3 scripts/import.py --force
python3 scripts/invariants.py
git diff --stat imported/      # seuls les fichiers attendus doivent bouger
```

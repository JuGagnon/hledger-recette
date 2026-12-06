# Principes

Ces règles viennent toutes d'erreurs réellement commises. Chacune a coûté
des heures à diagnostiquer. Elles valent plus que le code.

## 1. Sauvegarde avant tout réimport : `git commit`

Le dépôt privé est un dépôt git. **L'arbre doit être propre avant un import**
(`import.py` refuse sinon). Si les invariants échouent après, `git restore .`
et on recommence. Pas de dossier `backups/` : l'historique git en tient lieu.

`journal/imports.journal`, `import_log.json` et `imported/` sont **couplés** :
`import_log.json` dit quels relevés ont produit quels journaux, et combien de
transactions chacun contient. Ils se committent et se restaurent **ensemble**,
jamais un fichier seul.

## 2. Paiements de cartes : un compte tampon des deux côtés

Un paiement de carte apparaît **deux fois** : sur le relevé du compte chèque
(l'argent sort) et sur le relevé de la carte (la dette baisse). Si chaque
parser l'interprète à sa façon, on compte la dépense deux fois, ou on
« rembourse » la carte deux fois.

La solution : les deux côtés vont dans `Equity:PaiementsCartes`.

```
; relevé du compte chèque
2026-02-05 Paiement carte Exemple
    Equity:PaiementsCartes           479.44 CAD
    Assets:Banque:Exemple:Cheque    -479.44 CAD

; relevé de la carte
2026-02-06 Paiement reçu — carte Exemple
    Equity:PaiementsCartes          -479.44 CAD
    Liabilities:CarteCredit:Exemple  479.44 CAD
```

Le tampon revient à zéro quand les deux relevés sont importés. Un solde qui
reste dans le tampon révèle un paiement enregistré d'un seul côté.

- **Jamais** `Liabilities:` directement depuis le compte chèque : la carte
  serait remboursée deux fois.
- **Jamais** `Expenses:` pour un paiement de carte : les achats sont déjà
  comptés, ligne par ligne, sur le relevé de la carte.

## 3. Réconciliation obligatoire

Chaque relevé de carte doit vérifier, au cent près :

    solde précédent + Σ (montants signés) = nouveau solde

Sinon le parser **refuse** le fichier. Une ligne mal lue (une transaction
sur deux lignes, un montant avec espace de milliers, un « CR » perdu) se voit
tout de suite. Un journal faux est pire qu'un journal absent. Un ⚠️ à
l'import n'est **jamais** ignoré.

## 4. Les soldes de cartes égalent les relevés : c'est l'invariant

Le parser écrit le nouveau solde du relevé comme une assertion hledger :

```
2026-02-20 Solde du relevé releve_2026-02
    Liabilities:CarteCredit:Exemple     0.00 CAD = -237.69 CAD
```

`hledger check` et `invariants.py` échouent dès que les livres s'en
écartent. **La catégorisation ne fait jamais bouger un solde de carte** : elle
ne change que la contrepartie (quel `Expenses:` reçoit le montant). Si un
solde bouge après une recatégorisation, revenez en arrière.

## 5. Les journaux générés ne s'éditent jamais à la main

`imported/` est une **sortie**. Une correction faite à la main disparaît au
prochain `import.py --force`, et `invariants.py` la détecte (le nombre de
transactions ne correspond plus à `import_log.json`). On corrige le parser
ou la règle, puis on réimporte.

Ce qui ne vient d'aucun relevé (soldes d'ouverture, relevé perdu, dépense
payée en liquide, partage avec un conjoint) va dans un journal **manuel**
de `journal/`, avec un commentaire qui dit pourquoi.

## 6. Relevé manquant : un ajustement documenté, jamais un trou

S'il manque un relevé, l'assertion du suivant échoue, et c'est voulu. On
ajoute une écriture d'ajustement datée dans
`journal/ouvertures_ajustements.journal`, avec la source du montant en
commentaire. Le trou est alors visible et expliqué.

## 7. Accents : normaliser en NFC

macOS renvoie les noms de fichiers en **NFD** (`é` = `e` + accent combinant),
alors que ce que vous tapez est en **NFC**. Les deux s'affichent pareil mais
ne sont pas égaux. Toute comparaison de chemins ou de textes passe par
`unicodedata.normalize("NFC", …)` (`commun.nfc`).

Dans les regex de catégorisation, les relevés impriment souvent sans
accents : écrivez `CAF[EÉ]`, `[EÉ]PICERIE`.

**Corollaire git** : sur macOS, `git config core.precomposeUnicode true`
(c'est la valeur par défaut). Ne faites jamais `git add` du même dépôt depuis
Linux (VM, conteneur, sandbox d'IA) : Linux enregistre les noms accentués en
NFD, le Mac en NFC, et chaque fichier finit suivi deux fois.

## 8. Crédits « CR » et conventions de signe

Beaucoup de relevés canadiens impriment les crédits avec un suffixe `CR`
(`612,40 CR`) plutôt qu'un signe moins. `commun.parse_montant` les rend
négatifs. Dans les livres, hledger compte un passif en négatif : un achat
rend la carte plus négative, un paiement la ramène vers zéro. Voir l'en-tête
de `scripts/commun.py` pour la convention unique des parsers.

## 9. Ce que les livres ne savent pas reste dans la config

Les livres connaissent les flux (revenus, dépenses, paiements). Ils ne
connaissent pas la valeur de marché d'un portefeuille, d'une maison, ni un
régime de retraite d'employeur dont vous ne recevez qu'un relevé annuel.
Cette valeur nette va dans `config.json → valeur_nette`, une ligne par mois.
On ne la fabrique pas dans les livres.

## 10. Fin de session : journal de bord et tableau de bord

Tenez un `CHANGELOG.md` dans votre copie privée : date, ce qui a changé et
pourquoi (« règle X déplacée avant Y : les achats Z tombaient dans
Restaurants »). Dans six mois, c'est la seule mémoire du *pourquoi*.
Régénérez ensuite le tableau de bord.

## 11. Fiscalité : un chiffre douteux se bloque, il ne s'affiche pas

Un gain en capital faux ne se voit pas : il a l'air aussi propre qu'un juste.
Le [module fiscal](fiscal.md) applique donc trois règles.

- **Chaque nombre porte un statut** (`bloque` < `provisoire` < `estime` <
  `confirme` < `rapproche`) et un total prend le plus faible de ses parties.
- **Plutôt bloquer que deviner.** Une quantité qui ne concorde pas avec le
  relevé, un taux manquant, un regroupement sans ratio : le titre ne produit
  aucun chiffre, seulement la raison. Le total de l'année est marqué
  incomplet.
- **Ce qui change chaque année est relu par un humain.** Jours fériés,
  taux d'inclusion : chaque valeur porte sa source et
  `verifie_par_humain`. Tant qu'il est faux, les résultats qui en dépendent
  restent en brouillon.

Et le calcul ne lit jamais l'horloge (`--au` obligatoire) : refait dans un
an sur les mêmes fichiers, il donne les mêmes octets.

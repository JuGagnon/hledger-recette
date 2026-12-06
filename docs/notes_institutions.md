# Notes par institution (Canada)

Ce sont des observations faites sur des relevés réels. Les gabarits changent
sans préavis, alors vérifiez toujours sur vos propres relevés. Si vous
écrivez un profil ou un parser qui marche pour une institution, une
contribution (avec des exemples **fictifs**) est bienvenue.

## Généralités

- Les relevés de cartes impriment souvent les crédits avec un suffixe
  **`CR`** plutôt qu'un signe moins. `parse_montant` le gère.
- Décimales à la virgule et espaces de milliers (souvent insécables) dans
  les relevés en français ; point décimal dans les exports CSV « anglais »
  de la même banque. Fixez les deux dans le profil, pas dans le code.
- Les fichiers téléchargés portent parfois un **nom sans rapport avec le
  contenu** (UUID, `releve(3).pdf`) : c'est la raison d'être de `classer.py`,
  qui reconnaît le contenu.
- Les doublons du Finder (`fichier (1).pdf`) sont attrapés par le SHA-256 de
  `import_log.json`, quel que soit leur nom.

## Desjardins

- **Compte chèque** : export CSV disponible depuis AccèsD. Les relevés PDF
  mensuels contiennent aussi le détail, si vous préférez une source unique.
- **Cartes de crédit** : relevé PDF avec date de transaction, date
  d'inscription, description, taux de remise et montant. Les crédits sont
  suffixés `CR`. Un achat en devise ajoute une ligne de conversion (montant
  d'origine et taux), ce qui casse une regex ligne par ligne : prévoyez de
  recoller la ligne ou de l'ignorer explicitement.
- Si vous détenez deux cartes Desjardins, chacune a son propre relevé.
  Vous pouvez les regrouper dans un seul compte `Liabilities:` à condition
  que l'assertion compare la **somme** des soldes, ou garder un compte par
  carte (plus simple).

## TD, Amex, autres émetteurs de cartes

Relevés PDF mensuels, généralement lisibles avec `parser_pdf_carte` après
mise au point des regex. Surveillez les sections récapitulatives (points,
intérêts, paiement minimum) qui ressemblent à des transactions.

## Courtiers en ligne (ex. Wealthsimple)

- Exports CSV mensuels des transactions par compte (CELI, REER, non
  enregistré…). Les achats fractionnés peuvent apparaître en plusieurs lignes
  pour un même ordre.
- Le compte « chèque » ou « Cash » d'un courtier a souvent son propre relevé
  PDF, distinct des comptes de placement.
- Les valeurs de marché ne vont pas dans les livres : `valeur_nette` dans
  la config.

Pour le [module fiscal](fiscal.md), le parser d'un courtier traduit ses
relevés en `operations.csv` et `avoirs.csv`. Points à vérifier sur chaque
nouveau courtier (et à noter dans son profil) :

- **Montants nets ou bruts.** Le montant d'une opération sur option est
  souvent NET des frais (achat : prime + frais ; vente : prime − frais). Le
  fichier canonique veut le brut et les frais à part.
- **Date de règlement.** Certains relevés ne donnent que la date
  d'opération : laissez `date_reglement` vide, elle sera calculée. S'il donne
  les deux, recopiez-les : un écart avec le calendrier révèle un férié oublié.
- **Symboles d'options.** Un relevé peut écrire une option en symbole OCC
  (`EXU 260717C00055000` : échéance 2026-07-17, call, exercice 55). Convertissez
  en `EXU|C|55|2026-07-17`, la même forme partout.
- **Décimales.** Fractions achetées à 4 décimales, vente totale affichée à
  3 : un résidu reste. Le module l'ignore en compte enregistré sous
  0,001 part.
- **Positions.** Le relevé mensuel liste les avoirs par compte, titres
  prêtés compris : c'est `avoirs.csv`, qui sert au rapprochement. Un écart
  de quantité bloque le titre jusqu'à ce que l'opération manquante soit
  trouvée.

## Régimes collectifs d'employeur (REER collectif, RPDB)

Relevés PDF trimestriels ou annuels. Vous pouvez inscrire les cotisations
(salarié et employeur) dans les livres et laisser la valeur du régime dans
`valeur_nette`.

## Talons de paie (fournisseurs de paie)

PDF par période de paie. Un parser dédié (voir
[ecrire_un_parser.md](ecrire_un_parser.md#cas-3--un-parser-dédié)) peut
ventiler brut, impôts fédéral/provincial, RRQ/RPC, AE, RQAP, assurances,
cotisations de retraite et net. Vérification : brut − retenues = net, et le
net doit égaler le dépôt du même jour dans le compte chèque. **Refusez** le
talon (retour `-1`) si une ligne de gain ou de retenue est inconnue, plutôt
que de la deviner.

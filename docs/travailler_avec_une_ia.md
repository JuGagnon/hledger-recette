# Travailler avec un assistant IA

Ce système a été largement construit avec un assistant de code (Claude
Code). C'est un bon terrain pour une IA : beaucoup de petits parsers, des
regex, des règles, et surtout des **invariants vérifiables** qui disent
objectivement si une modification a cassé quelque chose.

## Le fichier de consignes

Copiez `CLAUDE.md.example` en `CLAUDE.md` (ou `AGENTS.md`, selon votre outil)
à la racine de votre copie privée, et adaptez-le. Il contient :

- les règles non négociables (les principes, en version courte) ;
- la structure du dépôt et ce qui est généré ou manuel ;
- votre **contexte métier** : quelle carte sert à quoi, quelles dépenses
  sont remboursables, quels comptes sont partagés. C'est ce que l'IA ne
  peut pas deviner, et c'est là que vont les exceptions (« les repas pris en
  voyage sur la carte pro restent personnels »).

Mettez-le à jour chaque fois que vous expliquez deux fois la même chose.

## Ce qui marche bien

- « Voici un relevé PDF de ma nouvelle carte, écris le profil. »
  L'assistant lance `parser_pdf_carte.py relevé.pdf profil` et itère jusqu'à
  la réconciliation. Pour un format plus coriace : « copie
  `modeles/parser_modele.py` et adapte-le », avec `essayer_parser.py` comme
  juge. Le cadre commun garde la réconciliation hors de sa portée. Les fichiers restent sur votre disque, mais ce que
  l'assistant lit est transmis au modèle (voir Garde-fous).
- « Vide Divers. » Avec la procédure de `categorisation.md` et l'obligation de
  lancer `invariants.py`, les erreurs sont attrapées.
- « Pourquoi mon taux d'épargne de ce mois-ci est-il anormalement élevé ? »
  Il peut lire les livres et trouver un relevé importé deux fois.

## Garde-fous

- **Exigez `invariants.py` après chaque modification** et un `git commit`
  avant chaque réimport. Écrivez-le dans `CLAUDE.md`.
- **Un journal de bord** (`CHANGELOG.md`, entrée la plus récente en tête) :
  l'assistant n'a pas de mémoire d'une session à l'autre, ce fichier en tient lieu.
- **Pas de git depuis un sandbox Linux** si votre assistant tourne dans une
  VM ou un conteneur sur un Mac (principe n° 7, corollaire git). Éditer des
  fichiers y est sans danger, mais `git add` et `git commit` se font depuis le Mac.
- **Confidentialité** : vos relevés sont envoyés au fournisseur du modèle
  quand l'assistant les lit. Lisez sa politique de données et décidez
  vous-même ce que vous lui montrez.
- **Publication** : ne demandez jamais à un assistant de pousser votre copie
  privée vers un remote. Ce dépôt public a été préparé à part, à partir
  d'une copie nettoyée, sans historique.

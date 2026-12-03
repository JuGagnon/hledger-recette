# Working with an AI assistant

*Translation of [travailler_avec_une_ia.md](../travailler_avec_une_ia.md). If the two differ, the French version is authoritative.*

This system was largely built with a coding assistant (Claude Code). It is
good ground for an AI: many small parsers, regexes, rules, and above all
**verifiable invariants** that say objectively whether a change broke something.

## The instructions file

Copy [CLAUDE.md.example](CLAUDE.md.example) (English) or
[../../CLAUDE.md.example](../../CLAUDE.md.example) (French) to `CLAUDE.md` (or
`AGENTS.md`, depending on your tool) at the root of your private copy, and
adapt it. It contains:

- the non-negotiable rules (the principles, short version);
- the repository layout and what is generated versus manual;
- your **business context**: which card is used for what, which expenses
  are reimbursable, which accounts are shared. This is what the AI cannot
  guess, and where the exceptions go ("meals during trips on the work card
  stay personal").

Update it every time you find yourself explaining the same thing twice.

## What works well

- "Here is a PDF statement from my new card, write the profile." The
  assistant runs `parser_pdf_carte.py statement.pdf profile` and iterates
  until it reconciles. For a tougher format: "copy
  `modeles/parser_modele.py` and adapt it", with `essayer_parser.py` as the
  judge. The common framework keeps reconciliation out of its reach.
  The files stay on your disk, but what the assistant
  reads is sent to the model (see Safeguards).
- "Empty Divers." With the procedure in `categorization.md` and the
  requirement to run `invariants.py`, mistakes get caught.
- "Why is my savings rate unusually high this month?" It can read the books
  and find a statement imported twice.

## Safeguards

- **Require `invariants.py` after every change** and a `git commit` before
  every re-import. Write it into `CLAUDE.md`.
- **A changelog** (`CHANGELOG.md`, most recent entry first): the assistant
  has no memory from one session to the next, and this file stands in for it.
- **No git from a Linux sandbox** if your assistant runs in a VM or
  container on a Mac (principle no. 7, git corollary). Editing files there
  is safe, but `git add` and `git commit` are done from the Mac.
- **Privacy**: your statements are sent to the model provider when the
  assistant reads them. Read its data policy and decide for yourself what
  you show it.
- **Publishing**: never ask an assistant to push your private copy to a
  remote. This public repository was prepared separately, from a cleaned
  copy, with no history.

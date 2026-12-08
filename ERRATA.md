# Errata

## First edition

No corrections yet.

## How to report an error

Email hassan.mansour@sanovinci.com or open an issue on this repository. Name
the chapter and the number or sentence, say what you ran, and paste what you
got. If your result disagrees with a run record here, the disagreement is the
useful part, so include it as printed.

Confirmed corrections are listed here with the chapter, the printed text, the
corrected text and how it was found. The run records are not edited; see
`CONTRIBUTING.md`.

## Changes made before publication that the book refers to

Two passages in the book point to this file.

**Chapter 15, the count of cross-document hits at `fixed_1000`.** A draft of
Chapter 5 said five of the seven `fixed_1000` hits were chunks belonging to
another document. The record gives four of the seven: Q3, Q4, Q5 and Q6.
Chapter 15's recomputation is checked against four.

**Appendix D, `ch7_state_transcript.py`.** The fixture's docstring was
rewritten and its lines were wrapped to fit the page. The Chapter 7 run's
environment record, `ch07-conversation-state/env-2026-09-14.txt`, gives the
sha256 of the file the run used:

    e8d9d5ca351bd36ebacbeca7bfecc0e35627bd5adf5b55b184303b21f8249408

An earlier edit, with the lines wrapped and the docstring changed, had:

    7cf39de59e1a7d6098b567722930153f5431592a246c64bea760daa2fc8b3d92

The file shipped in `ch07-conversation-state/`, and printed in Appendix D,
has its docstring rewritten again on 2026-12-08 to say only what the fixture
is:

    d398e85af7283c3b2ecc8b06dc05ffa0bca5920bdf6b8e306cba014065da2124

The syntax tree below the docstring is identical across all three, and they
load the same turns, tools, devices and tool outputs. The run records are not
edited.

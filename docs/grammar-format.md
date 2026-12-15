# Grammar chapters: format and Claude-project prompt

The grammar book (Grammatik tab) is written by the Claude project through the
connector tool `save_grammar_chapter`. Saving the same `slug` again replaces the
chapter, so a chapter can be improved over time. `list_grammar_chapters` shows
what exists. REST equivalents: `GET /api/grammar`, `GET /api/grammar/{slug}`,
`PUT /api/grammar/{slug}`.

A complete example is `data/grammar-sample-akkusativ.json`. It is an unverified
AI draft meant as a format reference; it is not loaded into the live database.

## Chapter

| Field | Rules |
|---|---|
| `slug` | lowercase words joined by `-`, 3-80 chars, unique |
| `lesson` | course lesson number (1-200) or null; matches the `Lesson N:` topic of words |
| `title`, `summary` | summary at most 400 chars |
| `when_to_use` | required, at least 20 chars: how to decide *when* this case/rule applies |
| `blocks` | 1-60 typed blocks, at least one `example` |

## Blocks

- `decision`: `steps[]` of `{ask, answer, case?, example?}`, the question flow answering "when do I use it?"
- `rule`: `{title?, text}`; a blank line starts a paragraph
- `table`: `{title?, columns[], column_cases?[], rows[][], note?}`; every row must have as many cells as columns
- `cue`: `{kind: mnemonic|warning|tip, text}`
- `example`: `{de, en, highlight?}`; `highlight` must appear in `de`

`case` is one of `nom`, `akk`, `dat`, `gen`. Each has its own colour (different
from the der/die/das colours) and is always shown with its name too.

## Linking mistakes

Give a mistake a `chapter` slug in `save_session`. It then shows under that
chapter, can be practised from it, and a wrong answer in a session shows a
"Read: <chapter>" link. An unknown slug does not fail the save: the mistake is
saved unlinked and the result's `warnings` says so.

## Prompt to paste into the Claude project

> You write chapters for my grammar book through the `save_grammar_chapter` tool.
> Call `list_grammar_chapters` first so you update rather than duplicate.
> Cover only grammar my course has already taught; do not introduce cases or
> rules I have not met. For each chapter:
> 1. Start with a `decision` block that tells me how to decide when to use it (for
>    example how to tell Akkusativ from Dativ), as questions to ask about a sentence.
> 2. Add a short `rule`, then `table` blocks (articles, pronouns) with `column_cases`.
> 3. Add `cue` blocks: a memory trick and a warning about the usual mistake.
> 4. Add at least 6 `example` blocks using words I know, with `highlight` on the
>    ending or word that shows the rule.
> 5. Put the course lesson number in `lesson`.
> When you log a mistake in `save_session`, set `chapter` to the slug of the
> chapter that explains it.

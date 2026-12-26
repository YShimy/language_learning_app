# Letting the Deutsch chat prepare lessons

The app holds the course plan (Pre-A1 to A2.2, lessons 1-74) and shows it in the
**Kurs** tab. New lessons are written by the Deutsch chat (the Claude project)
through the connector, at no cost beyond the Claude subscription. Nothing is
pasted by hand: the chat writes straight into the app.

A lesson moves through three states:

| State | Meaning | In the app |
|---|---|---|
| planned | in the course plan, not written yet | "Not written yet" |
| ready | the chat saved its words (and grammar chapter) | "New", Learn button, Home card |
| learned | you learned it in the app (or in the chat, lessons 1-23) | Revise button |

Checkpoints (9, 21, then the last lesson of each A2 unit) and the final
assessments (35, 74) have no new words: their
Revise button practises their whole lesson range.

The A2 lessons (36-74) were written in one go and loaded by migration `0013`, so
they start as "ready" and `next_to_prepare` is empty. To change one before you
learn it, ask the chat to re-save it: same position for the words, same slug for
the chapter, practice topic, mission or dialogue.

## One-time setup: add this to the Claude project's instructions

```text
My study app holds my course plan and is the place where I learn new lessons.

When I say "prepare my next lesson" (or at the end of any study session):
1. Call get_today_plan and read `next_to_prepare` (lesson number, title, grammar, goals).
2. If the lesson has grammar, write its chapter with save_grammar_chapter, with
   lesson = that number. Start with a decision block that tells me how to decide
   WHEN to use it; include tables, a memory trick, a warning about the usual
   mistake, and at least 6 examples with the key word highlighted. Use only
   grammar the course has taught up to that lesson.
   Then call save_grammar_practice for the same grammar (same lesson number): the
   rule in brief plus 12 exercises from easy to hard, mixing all five types.
   Put every other correct answer in `accept`, because endings are judged strictly.
3. Call search_words to avoid words I already know, then call save_unit with
   position = the lesson number, chapter = the chapter's slug, and 12-20 new
   words. Give each an article and plural for nouns, a translation, an example
   sentence using only grammar I know, its English translation, and `cloze` =
   the exact form of the word in the example.
4. Call save_mission and save_dialogue for the same lesson number: a role-play in an
   everyday situation that needs the new grammar, and an 8-14 line dialogue with
   3-4 questions. Use only grammar the course has taught up to that lesson.
5. Tell me in one line that the lesson is ready in the app.

When I say "fill the grammar book": call get_course, and for each learned lesson
whose `chapter` is null and whose grammar is not "none", write its chapter as in
step 2, three lessons per reply, oldest first.

When I ask for a conversation mission, call get_mission and follow its prompt. When
the role-play ends, call finish_mission once with my mistakes.

When you log my mistakes with save_session, set each mistake's `chapter` to the
slug of the chapter that explains it.
```

## Every time

- **New lesson:** say "prepare my next lesson" in the Deutsch chat, then open the
  app: Home shows "New: Lesson N", or open it from Kurs.
- **Grammar book for lessons 1-23:** say "fill the grammar book" and repeat until
  it says there is nothing left.

## Once: complete lessons 1-23 for new learners

Lessons 1-23 were taught in chats, so the app has their words but few of their
explanations. Someone who signs up and starts at lesson 1 needs those. Paste this
into the Deutsch chat; it works in batches, so answer "next" until it is done.

```text
Other people now learn from my app starting at lesson 1. Lessons 1-23 were taught
in our chats, so many have no grammar chapter, few exercises or too few words.
Complete them, oldest first, two lessons per reply. After each reply I say "next".

Start with get_course, list_grammar_chapters and list what is missing for lessons
1-20, then 22 and 23 (9 and 21 are checkpoints: skip them). A lesson is complete when it has:
1. A grammar chapter, if its `grammar` is not empty: save_grammar_chapter with
   lesson = its number. Write for a total beginner. Start with a decision block
   (when do I use this?), then tables, a memory trick, the usual mistake, and at
   least 6 examples with the key word highlighted. Don't rewrite chapters that exist.
2. 12 exercises for that grammar: save_grammar_practice with the same lesson number.
   Lessons 5, 7, 8, 10, 11, 13, 14, 15, 17 and 23 already have them: skip those.
   Put every other correct answer in `accept`, because endings are judged strictly.
3. At least 8 words. Lessons 5, 7, 8, 14 and 16 have the fewest. Call save_unit with
   position = the lesson number, chapter = the chapter's slug, and ONLY the words to
   add: words already in the lesson stay. Each needs an article and plural if it is a
   noun, a translation, an example sentence with its translation, and `cloze` = the
   exact form used in the example. Don't repeat a word from an earlier lesson.
   I have learned these lessons, so a lesson's size is `words` + `new_words`: the words
   you add are counted in `new_words`, and `words` stays the same.

Rules: use only grammar and words taught up to that lesson. Never call save_session
for this: that would put the content into my own reviews. Double-check every article,
plural and verb form before saving. End each reply with one line per lesson: what you
saved and what is still missing.
```

Lessons you have already learned then show "Learn N new words" in Kurs if words were
added. They join your own reviews only if you tap it.

The generated German is not checked by a teacher. If something looks wrong, tell
the chat; it can re-save the chapter (same slug) or the lesson's words (same
position; once somebody has learned the lesson, saving adds and corrects words but
never removes one).

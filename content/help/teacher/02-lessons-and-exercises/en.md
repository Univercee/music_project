# A lesson, its exercises and its test

A lesson is steps and a test.

## Steps

- **Theory** is made of blocks: text (Markdown), a callout, notation, sound, a keyboard. Blocks can be added, removed and reordered.
- **Practice** is a set of exercises checked at once. It is not graded.

## Exercises

An exercise is one of two kinds:

- **fixed**: you write the question and the right answer yourself;
- **a generator**: you give the rules (a range of notes, a set of intervals, a time signature), and the actual exercise is made anew for each student and each attempt.

Kinds of exercises: a question with options, reading and writing notes, recognising intervals and chords by ear, melodic and rhythmic dictation, tapping a rhythm. Listening exercises can limit the number of listens.

## The exercise editor

An exercise is set up in a form that follows its type.

- **Notes** are chosen by name, accidental and octave; a **range** is two notes, "from" and "to".
- A **melody** or a notated example is written on a staff: choose a note value and click the staff. A click on the empty place at the end adds a note; a click on a note already there moves it. "Chord" lets you add notes to the selected one. The key, the time signature and the clef are chosen above the staff; bar lines place themselves, and a measure that is not full can be filled with rests. The staff also works from the keyboard: the arrows change the pitch and move between notes, keys 1 to 5 choose the note value, the full stop adds a dot, R makes a rest, Delete removes.
- A **rhythm** is put together from note values: press one and it goes to the end.
- The **intervals, chords and scales** a generator draws from are ticked in a list.
- In a **question with options** the options are added one by one, and the right ones are ticked among them. A notated or a sounding example can go with the question.

**"Preview"** shows the exercise as a student will see it, without saving anything. For a generator it is a few examples; "Other examples" deals new ones. "Show the answer" marks the right answer.

**JSON** opens the same data as text: for those who prefer it, and for the rare setting a form does not have.

## The lesson test and the topic check

For a test you choose the exercises, how many of them, and the **pass score**. A test can show what is right at once or only after it is finished. A topic check works the same way and opens to a student after every lesson of the topic.

## Texts and terms

- Every text is entered in all languages of the material. It can be saved without a translation into a language other than the main one (the student sees the main language), but not without the text in the main one.
- Write notes and terms as **tokens**: `{{note:C4}}`, `{{interval:M3}}`, `{{chord:maj}}`, `{{term:treble-clef}}`. They are shown in the student's language and in the note naming the student chose.
- Glossary terms and the signs ♯ ♭ ♮ are marked in a text by themselves. In theory they get a hint with the definition; in exercises they do not, so as not to give the answer away.

Before saving, use "Check": it points out missing texts, unknown terms and exercises that cannot be solved.

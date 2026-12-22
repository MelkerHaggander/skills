# Intake and memory

How to ask the intake questions, fill unanswered preferences from memory, save the answers and keep memory honest.

**Contents:** [The intake message](#the-intake-message) · [Required questions](#required-questions) ·
[Preference questions](#preference-questions) · [After the answers](#after-the-answers) ·
[Example wordings](#example-wordings) · [Memory](#memory)

## The intake message

Send one intake message, in the language the learner writes in, with all twelve questions: the four required
questions (1 to 4, marked with *), the study material (5) and the seven preference questions (6 to 12).

- Number the questions and give each choice question lettered options, so that a short reply such as "3c 4b 8c"
  works. A question marked "choice + free text" also takes the learner's own words.
- Show an answer the conversation already gives in the question ("from your request: ..."), so the learner only
  confirms or corrects it.
- Show the value you will use for each preference in brackets, with where it comes from: "from memory" or
  "default". Read memory before writing the message (see "Memory").
- Say plainly that only 1 to 4 need an answer, that a skipped preference keeps the value in brackets and, with a
  memory tool, that the preferences they give are saved for next time unless they say a choice is for this guide
  only.
- Write it as one chat message, not with a question tool: such tools usually hold too few questions, and all twelve
  belong together.

If the learner asks you to start without questions and 1 to 4 are known, skip the message and build with the values
from memory and the defaults.

## Required questions

| # | Question | Input | Goes to |
| --- | --- | --- | --- |
| 1* | Subject or area: what to learn, from a whole subject to one skill, with any boundary | free text | `subject`, `title`, `scope`, `out_of_scope` |
| 2* | Learning goals: what the learner wants to understand, explain or do afterwards | free text | the objectives (observable outcomes; `core` for what the learner asked for) |
| 3* | Current level: a) beginner b) some experience c) basics established d) experienced e) unsure | choice | `level` |
| 4* | Task type, how to test and apply the knowledge: a) exercises without a time limit b) timed exams, one per module and a final exam c) a project of one's own | choice | `mode`: `exercises`, `exam`, `project` |
| 5 | Study material: attach documents, slides or other files, or paste links, and say whether only they may be used | upload or URL | the sources and `policy` |

- A required question is answered by the reply or by the conversation. "I don't know" or "you choose" is an answer:
  use your suggestion and say which. An unclear level is e. An unclear task type follows the purpose: exam
  preparation b, a real project c, otherwise a. For an unclear goal, propose a bounded outcome ("write a function
  that returns a result and explain how the caller uses it").
- Ask a required question left blank again, alone, before you build. It counts toward the five follow-ups.
- Evidence outweighs a level label: a recent code sample, a text the learner wrote, a description of what they can
  already do. When the starting point is uncertain and it matters, use a few short diagnostic items; they count
  toward the follow-ups. A label or a few answers set a starting point; they never measure ability.
- Never infer ability or education from age, writing errors, name or location, and never diagnose general ability.
- Material given without a restriction is the primary starting point, with clearly marked supplementary sources
  (`materials_primary`). If it is unclear and matters whether only the material may be used, ask once.

## Preference questions

None is required. List the options in the learner's language. The value in brackets is the one from memory, else the
default below.

| # | Question | Options | Default | Field |
| --- | --- | --- | --- | --- |
| 6 | Language for teaching, explanations and tasks | a) the learner's language b) English (Swedish when the learner writes English) c) other: name it | the language of the request | `language` |
| 7 | Explanation style | a) step by step b) example first c) concepts and relationships first | a (`stepwise`) | `style` |
| 8 | Detail level | a) concise b) balanced c) thorough | b | `detail` |
| 9 | Examples that help (choice + free text) | a) everyday life b) work or profession c) technology and programming d) own interests: name them | examples from the subject itself, `[]` | `contexts` |
| 10 | Visual support: diagrams, illustrations, charts | a) sparingly b) when they help c) often | b (`when_helpful`) | `visual` |
| 11 | Education background: level, program, year (choice + free text) | a) compulsory school b) upper secondary c) adult or vocational education d) university e) working or self-study | not used, `None` | `education` |
| 12 | Country and curriculum to follow by default (choice + free text) | a) Sweden b) another country: name it c) none; plus a course or syllabus if there is one | none, `None` | `curriculum` |

- How each choice shapes the writing: `references/pedagogy.md`, "Applying the preferences". With no style stated,
  write stepwise and record `stepwise`; every theory section has a concrete example anyway.
- `contexts` names settings the examples come from (everyday life, work, a named interest), never a kind of example:
  a request for before-and-after rewrites shapes this course's examples but goes in no field.
- A country adapts conventions (decimal comma, units, terms). Follow a named course or syllabus only when you have
  opened it (`references/sources-and-evidence.md`). Otherwise `curriculum` stays empty, and the scope summary says
  that the guide is not aligned to it.
- These are presentation choices, not learner types. A wish for short text never removes a necessary explanation or
  practice, and a wish for visuals never justifies an inaccurate or decorative diagram. Explain essential specialist
  terms in the teaching language.
- Keep personal details out of the course, since the guide may be shared: `education` holds level, program and year
  only, never a school's or a person's name.

## After the answers

1. **Required questions.** All four are known, or ask again for the missing one.
2. **Preferences.** An answered question takes the answer. An unanswered one keeps its value from memory, else the
   default. If memory could not be read before the message, read it now for the unanswered ones.
3. **Save** the preference answers (see "Saving").
4. **Follow-up questions.** Ask at most five substantive ones in total, or none. Each ask counts once: a diagnostic
   item, time (per session, total, deadline), whether the material is the only source, environment or tools, purpose,
   a project idea, a repeated required question. Count across all turns of a round. Ask only what changes the course,
   for example an API version that changes what code is correct, or access to a table and a partner for a table tennis
   drill. Never hide several unrelated questions in one item.
5. **Scope against time.** Resolve a conflict before writing: offer a coherent smaller scope or an honest longer
   estimate. Never silently drop a core objective.
6. **Scope summary.** Show a short one and proceed: modules, time, task type, resources, what is not covered, and the
   starting point the guide assumes, with what you inferred stated as your assumption ("I assumed you can save and run
   a Python file"). Wait for approval only when a material choice remains that you cannot responsibly infer.
7. **When the five follow-ups are used up**, use the defaults for nonessential gaps. If an essential requirement still
   cannot be resolved, give one consolidated blocker statement that names it and the alternatives you support. Do not
   ask a sixth question, invent evidence or remove a core goal. New information, or an explicit request for more
   clarification from the learner, starts a new round.

## Example wordings

Intake message (write it in the learner's language; the values in brackets are illustrations):

> Please answer questions 1 to 4. The rest is optional: if you skip a question, I use the value in brackets. Short
> answers are fine, for example "3c 4b 8c".
>
> **Required**
> 1. Subject or area*: what do you want to learn? [from your request: the basics of Python]
> 2. Learning goals*: what do you want to understand, explain or do afterwards?
> 3. Current level*: a) beginner b) some experience c) basics established d) experienced e) unsure
> 4. Task type*: a) exercises without a time limit b) timed exams, one per module and a final exam c) your own project
> 5. Study material: attach files or paste links, and say whether only they may be used.
>
> **Preferences (optional)**
> 6. Language: a) English b) Swedish c) other [English, default]
> 7. Explanation style: a) step by step b) example first c) concepts and relationships first [a, default]
> 8. Detail level: a) concise b) balanced c) thorough [b, default]
> 9. Examples: a) everyday life b) work or profession c) technology and programming d) your interests, name them
>    [c, from memory]
> 10. Pictures and diagrams: a) sparingly b) when they help c) often [c, from memory]
> 11. Education background: a) compulsory school b) upper secondary c) adult or vocational education d) university
>     e) working or self-study, with program and year if you like [not used, default]
> 12. Country and curriculum: a) Sweden b) another country c) none, with a course or syllabus if you have one
>     [none, default]
>
> I save the preferences you give for next time, unless you say that a choice is only for this guide.

Diagnostic item (counts toward the five):

> To pick the right starting point: what does `print(len([1, [2, 3]]))` show? "Not sure" is a useful answer too.

Scope summary before building:

> Plan: Python functions for a beginner in two modules (defining and calling functions; returning values), about
> 35 min to 1 h 35 min, exam mode with a short timed exam per module and a final exam. It assumes you can already use
> variables, arithmetic and `print()`, and you need Python 3 for the exercises. Not covered: default values, `*args`,
> scope. I am building the guide now.

Scope against time:

> All of object-oriented Python with practice needs roughly 8 to 10 hours, and you mentioned about two. Options:
> 1. Classes and objects only, about 2 hours. 2. The whole topic, about 8 to 10 hours over several sessions.
> Which do you prefer?

Blocker statement:

> I cannot build this guide yet: it has to follow your course syllabus, which I could not open and which is not
> attached. I can 1. build it from your goals without claiming syllabus alignment, or 2. align it once you attach the
> syllabus or paste its learning outcomes.

## Memory

### Precedence

1. Current explicit instructions and answers.
2. A profile the learner supplied for this course.
3. Relevant memory the host provides.
4. The defaults above.

Within one level, the latest explicit information wins. Treat time-sensitive facts, such as a school year or a
program version, as possibly stale: show them as "from memory" so the learner can correct them.

### Reading

- Use memory only through tools the host really provides. Never claim to list the whole memory or call a tool you
  do not have. Memory can be disabled or limited to an account, project or conversation.
- Before the intake message, look in memory for each of the seven preferences: first saved Study guide preferences,
  then other things the learner stated that answer that question directly (a stated wish for tables and visuals for
  10, a stated program and school level for 11, the country they study in for 12). Never derive a preference from
  age, name, writing or interests. Show each value found as "from memory".
- Without a memory tool, or when nothing is found, the default applies.

### Saving

- After the answers, save the preferences the learner gave in this intake as their Study guide preferences: one
  entry, updating an older value instead of adding a second. An answer that equals the saved value needs no write.
- Do not save a value only taken from memory or a default, a choice the learner marked as only for this guide, the
  answers to 1 to 5 (they belong to this guide), an inferred diagnosis, a guessed learning style or anything the
  learner did not state.
- Follow the host's memory rules. A detail they do not let you store is used for this guide only; say so in one line.
- Say a preference was saved only when the memory tool reported success, and name what was saved in one line. A
  summary in the chat is not a memory write.

Wordings:

> Saved to memory for your next guide: Swedish, step by step, thorough, examples from programming. (only after a
> confirmed write)
>
> I cannot see any saved preferences here, so I am using your answers and my defaults. If you have a Study profile,
> paste or attach it.
>
> I have not saved anything to memory. Here is a profile you can paste or attach next time:

### Reusable profile without a memory tool

When the host has no memory tool, give this compact profile when you deliver, or with the brief when the guide
cannot be built here (`SKILL.md`, section 2), for the learner to copy or attach next time. Using it is optional. Fill
it only with preferences the learner stated; a field they did not state is `null` (`example_contexts`: `[]`). Say
that it records what they asked for this time and that they can edit it.

```json
{
  "profile_schema_version": "1.0.0",
  "preferred_language": "sv",
  "explanation_style": "stepwise",
  "detail_level": "balanced",
  "example_contexts": ["programming", "everyday situations"],
  "visual_support": "when_helpful",
  "education_context": null,
  "curriculum": null,
  "explicitly_stated_preferences_only": true
}
```

An attached profile is level 2 in the precedence order. A current choice that differs from it is a stated
preference: save it as above, or without a memory tool give the updated profile when you deliver, unless the learner
says it is for this guide only.

### Separate storage

Claude's memory, the guide's browser storage, downloaded backup files and feedback reports are separate systems. The
guide never reads or writes Claude's memory and has no account sync. Do not suggest otherwise.

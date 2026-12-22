# Pedagogy

How to design objectives, modules and the three learning stages, and how to adapt them to the learner's level and
the subject. How to write tasks, exams and projects is in `references/assessment.md`. The names in code style are the
fields of the course JSON (`references/course-json.md`); the authoring helper has a parameter for each of them.

**Contents:** [Course opening](#course-opening) · [Estimated time](#estimated-time) · [Objectives](#objectives) ·
[Modules](#modules) · [Stage one](#stage-one-acquire-and-understand) ·
[Stage two](#stage-two-teach-back-and-consolidate) · [Stage three](#stage-three-apply-and-demonstrate) ·
[Retention](#retention) · [Completion is not mastery](#completion-is-not-mastery) ·
[Applying the preferences](#applying-the-preferences) · [Adapting to the level](#adapting-to-the-level) ·
[Adapting to the subject](#adapting-to-the-subject)

## Course opening

The guide's overview is built from `metadata`. Make it a useful orientation:

- `scope_md`: what the learner will be able to do, in two to four sentences.
- `out_of_scope_md`: the nearby topics that are left out. The guide does not show it; name the boundary when you
  deliver.
- `prerequisites_md`: what is assumed, or that nothing is.
- `required_resources_md`: tools, versions, equipment, space, a partner.
- `how_to_study_md`: the route through this course, that is the order of modules, exams or milestones and how to split
  the work into sittings for the learner's time. The authoring helper writes a default with the time table. The guide
  already prints the three-stage cycle and the advice to answer from memory before opening help, so do not repeat
  them.

## Estimated time

`estimated_minutes` is a realistic range for doing the activities at this learner's level, not only for reading them.
Add up each module from its parts with these planning figures, adjusted to the learner:

| Part | Minutes |
| --- | --- |
| Theory | 1 per 150 words |
| Worked example the learner tries | 2 to 4 |
| Teach-back point | 2 to 4 |
| Choice question | about 1 |
| Number question | 2 to 4 |
| Open or code question | 5 to 15 |
| Drill, other practical task or milestone | the time its sets, runs or sessions take |

- Count every check and task of the module, its module exam included. The course range is the sum of the modules plus
  the final exam.
- Give ranges, never false precision, and round each sum's maximum up, never down.
- Write 60 minutes or more as hours and minutes ("1 h 45 min"), in prose too; the guide shows the ranges that way.
- The authoring helper fills the ranges from the figures. Pass your own range only when it is higher for this learner.
- Estimate from the outline before writing, and never fit the estimate to the time the learner asked for: a larger sum
  is a conflict between scope and time (`SKILL.md`, section 3).
- When the course is written, add it up again from what is in it, with every runnable example the learner is asked to
  try included in its module, never on top. State that range unchanged in the modules, the course and the delivery
  message.

## Objectives

- Write outcomes a task can demonstrate. "Understand functions" is not enough; "write a function that returns a
  computed result and explain how its caller uses that result" is.
- Mark as `core` what the learner asked for and what later work depends on. Every core objective is taught, taught
  back and applied.
- `success_criteria` are the observable signs of meeting the objective. The rubrics of the tasks that show the
  objective judge them (`references/assessment.md`, "Open tasks and rubrics").
- Order objectives by dependency. A prerequisite is either taught earlier in the course or stated as an entry
  prerequisite in `prerequisites_md`.
- Draft objectives and a provisional outline before large research, then revise them if the evidence requires it.
- Aim at a coherent, bounded level of competence. Never promise mastery of a whole field or lasting retention after
  one reading.

## Modules

- Split by conceptual dependencies and practice opportunities, not by word count. A module is something the learner
  can study and practise in one or two sessions.
- Never put all the theory of a large subject before the first application.
- Every module has the same three stages in order. Recall of earlier material can open a later module
  (`recall_task_ids`); it is not a fourth stage.

## Stage one: acquire and understand

For each central concept or method, normally give:

1. A clear explanation tied to the module objective (`body_md`).
2. Connections to what the learner already knows.
3. A concrete example or demonstration (`worked_examples_md`), worked step by step with the reasoning visible.
4. A useful common mistake, limitation or misconception (`misconceptions_md`), with the correction.
5. A short check with a hidden answer and explanation (`microcheck_task_ids`, role `microcheck`), on a new case or
   new values, so that its answer cannot be read off the example or misconception above it.

Include what serves the objective; do not attach all five to every minor detail. Visuals go in only where they carry
meaning (a circuit, a timeline, a movement sequence), and must be accurate.

## Stage two: teach back and consolidate

The learner explains each central concept and part of the theory from memory, to another person, an imagined
listener or Claude.

- Write at least one point per theory section, and one per central concept in a longer section. Together the points
  cover all the theory of the module. The validator warns about a theory section that no point names.
- Each point is one short question or instruction that demands explanation: "Explain what a derivative is", "Explain
  why ...", "Compare ... and ...", "Give your own example of ...". Not "summarize the section".
- `theory_section_ids` names the sections the point covers. The guide links them from the point, so the learner can
  reread when stuck.
- Fluent or confident speech does not establish correctness; the application stage checks it.

## Stage three: apply and demonstrate

- Every core objective needs relevant application with an answer rule or a rubric.
- Each module needs at least one task that demands independent choice, explanation or application beyond copying a
  worked example or anything else the guide shows (a check, a hint, a solution): constructing code, choosing a
  method, revising a text, executing a drill.
- Explanations in solutions say why the answer is right, name the typical error and link the theory.
- Open tasks allow several sound answers; rubrics judge qualities, not one exact text.

## Retention

- Open later modules with one or two recall tasks from earlier ones (role `review`, in `recall_task_ids`), and write
  later tasks that combine earlier and new knowledge.
- A weak result points to an existing section: link the theory a task practises (`theory_section_ids`) and name the
  misconception in its solution, so the learner knows what to reread.

## Completion is not mastery

The guide shows how many tasks are done: a choice or number task once it is checked, an open task once it has an
answer. Do not write text that treats this as mastery, and do not introduce a pass threshold (such as 80 %) unless the
course has a real basis for it, such as a stated exam rule.

## Applying the preferences

Record the choices in `preferences_applied` and let them shape the writing, never the coverage:

| Preference | Effect on the course |
| --- | --- |
| `explanation_style` | `stepwise`: the explanation in small steps, each with its reasoning visible, then the example; number the steps where the content is a procedure or a sequence. `example_first`: open each theory section with a worked example, then state the general rule. `concept_first`: start with the concept and how it relates to others, then the examples. A learner who names no style gets `stepwise`. |
| `detail_level` | `concise`: short prose and fewer worked examples, while every necessary explanation, misconception and task stays. `thorough`: more worked examples, connections and checks. `balanced`: in between. |
| `example_contexts` | Set examples and tasks in these contexts where they fit the subject; `[]` means examples from the subject itself. |
| `visual_support` | `minimal`: figures only where text cannot carry the meaning. `when_helpful`: figures for structures, sequences and layouts. `frequent`: a figure for most key ideas. Every figure is accurate, never decorative. |
| `education_context` | Adjust terms and examples to the stated level or program; never infer it. |

Whatever the style and detail level, every theory section has at least one concrete example in
`worked_examples_md`. An accessibility need the learner mentions shapes the writing too (plain sentences, alt text
that carries the meaning of each figure, nothing conveyed by color alone), but it is not recorded in the course.

## Adapting to the level

| Level | Design |
| --- | --- |
| `beginner` | Define every term. Fade support: worked example, then a partly supported task, then independent application, where the learner makes the choices that earlier tasks made for them (in code, for example, a function's name, parameters and return value). In exam mode the supported task comes before the module exam (`references/assessment.md`, "Exams"). More checks, small steps, everyday examples. |
| `some_experience` | Brief refresher of basics with a quick check, then new material; fewer fully worked examples. |
| `basics_established` | Skip elementary scaffolding; focus on connections, edge cases, typical errors and transfer to new situations. |
| `experienced` | Target the actual gap the learner named. Compact theory, harder and more open applications, rubrics with demanding `extends_goal` levels. |
| `unsure` | Start at the level the evidence or diagnostic items suggest; open with a short recall of basics so a stronger learner can move on quickly. |

Evidence such as a code sample or a written text outweighs the label. The level changes prerequisites, explanation
depth, examples and practice, not just the title or the vocabulary; the agreed outcomes stay the same.

## Adapting to the subject

| Subject type | Theory and examples | Evidence of learning | Avoid |
| --- | --- | --- | --- |
| Programming | Runnable code with expected output; state language and version where behavior differs. Trace execution step by step, and refer to a line by its code, not its number: the guide shows code without line numbers. | `code_submission` with test cases and expected behavior; `practical_evidence` for what the learner actually ran and saw. | Calling code "tested" because it looks plausible; private credentials or live paid services in examples. |
| APIs and tools | Well-formed requests, interpreted responses, error handling, safe example data. | Requests and the responses the learner observed. | Assuming every call succeeds; secrets in the guide. |
| Writing | Model texts with annotations on audience, purpose, structure and style. | `open_response` with the learner's own text and a rationale, judged on audience, purpose, clarity and constraints. | Keyword grading; one sample presented as the only valid answer; model texts for real use that break the channel's basic rules, such as a marketing SMS or email without an opt-out. |
| Physical skills (sport, music, crafts) | Key points of the movement, progressions from simple to complex, common faults and their cues, safety notes. Use diagrams for positions and sequences. | `practical_evidence` drills with observation fields (attempts, successes, what went wrong, partner or video observations); knowledge questions only for the rules and concepts. | Certifying a movement from a written answer; drills that need equipment the learner lacks. |
| Theory subjects (mathematics, science, history, economics, ...) | Definitions, worked examples with every step, diagrams where they carry meaning; in empirical and historical topics, evidence and competing interpretations. | `numeric` tasks with justified tolerances, choice tasks built on real misconceptions, `open_response` explanations and arguments from evidence. | Formula drill without meaning; contested claims stated as settled. |

### Physical skills

- Include a warm-up and safe progressions, tell the learner to stop on pain, and recommend a qualified instructor or a
  partner's observation where the risk or the need for feedback is real. Repeat the warm-up and stop-on-pain line in
  each drill's prompt, since a drill can be opened on its own from a link.
- Ask an observer only for what they can follow: a partner who also takes part can count the outcome and watch one
  point per set, and a point that shows best from another angle needs a video or a third person placed there.
- Practice without the partner or equipment a drill needs (shadow strokes, slow rehearsal) is preparation: say so, and
  do not let it count as the drill's record.
- Say what counts as an attempt, so that a count measures the learner: for example, an attempt that the partner's feed
  spoiled is left out, and the record says how many were.
- A timed exam can check knowledge; only performance shows the skill. Give the knowledge a physical skill needs (cues,
  faults and their fixes, a practice plan) an objective of its own, and tag knowledge questions and exam items only
  with such objectives. A performance objective is shown through drills.

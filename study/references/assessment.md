# Assessment

How to write tasks, answer rules, rubrics, exams and projects. Field shapes are in `references/course-json.md`; how to
give feedback on a learner's work is in `references/feedback-reports.md`.

**Contents:** [Choose the task kind](#choose-the-task-kind) · [Automatic tasks](#automatic-tasks) ·
[Open tasks and rubrics](#open-tasks-and-rubrics) · [Exercises](#exercises) · [Exams](#exams) · [Projects](#projects)

## Choose the task kind

| The objective needs | Kind | Checked by |
| --- | --- | --- |
| Recognizing the right concept, rule or diagnosis among alternatives | `single_choice` | the guide, automatically |
| Identifying every item that meets a condition | `multiple_choice` | the guide, exact set |
| A computed quantity | `numeric` | the guide, with tolerance |
| An explanation, argument or written text | `open_response` | rubric |
| Code | `code_submission` | rubric |
| Something done or observed outside the guide: running code, a measurement, a drill | `practical_evidence` | rubric |
| A project deliverable (project mode only) | `project_milestone` | rubric |

The guide checks only the three automatic kinds. An open answer (the other four kinds) is never handed in or
self-assessed there: it stays editable, is saved as the learner writes and counts as done once something is written.
The learner compares it with the solution and the rubric, or gets it assessed against the rubric from a feedback
report. Do not write tasks or instructions that tell the learner to submit an answer for review or to record an
assessment.

## Automatic tasks

The guide shows the answer key (the correct option or options, or the expected number and the accepted range) above
`solution_md`, so the solution starts with why, not with the key again. It also labels the options of a choice task
"Choose one answer" or "Select all that apply", so `response_instructions_md` does not repeat that label: say how to
answer instead, for example "Answer from memory, without running the code." or "Use the case in the prompt."

The guide shows each automatic answer as right or wrong and an exam as the number right. It shows no points, and there
is no partial credit. In the JSON, write `max_points: 1`.

### Single choice

- Exactly one correct option, usually three or four options in total. No wrong option may also answer the prompt,
  read literally or by the rules the course teaches: a program that displays the asked value and then fails does
  display it, so ask for the output "without an error".
- Build each wrong option from a real misconception, so that choosing it reveals something. In `solution_md`, give
  every wrong option a short reason in the course's terms (the error it shows), never a bare "wrong". Name an option
  by its content, for example a short quote in italics, never by a letter or number: the guide shows no letters, and
  it numbers the options only in print and without JavaScript, never beside the answer buttons.
- Keep options similar in length, detail and form: the key must not stand out as the longest or the only qualified
  option, so give each wrong option the same precision. No "all of the above" or "none of the above". Mark a negation
  in the prompt: "Which is **not** ...".
- The guide shows the options in the order you write them and never shuffles them. Spread the keys evenly over the
  positions, with no pattern a learner could notice. The validator warns when one position holds the key in more
  than half of the single-choice tasks, or when the key is usually the longest option.

### Multiple choice

- At least one option is correct. Grading is an exact set match: one missing or extra selection makes the answer
  incorrect.
- Keep options few (three to six) and each one decidable on its own, and explain every option in `solution_md` as for
  single choice.
- Vary which positions are correct from task to task, as for single choice.

### Number

- The learner types a number. The guide accepts a decimal point or a decimal comma and an optional sign; scientific
  notation only when `allow_scientific_notation` is true. It rejects thousands separators, expressions, units and
  any other text in the field. It never converts units: ask for the number in the unit named by `unit_label`, which
  is shown next to the field.
- An answer is correct when `abs(answer - expected) <= max(absolute_tolerance, relative_tolerance * abs(expected))`,
  with a tiny guard for binary rounding. With both tolerances 0 the parsed numbers must be equal.
- State rounding and unit in `response_instructions_md` ("Give the answer in ohms, rounded to one decimal.").

| Situation | Tolerance |
| --- | --- |
| Exact count or exact value (7, 12, 0.25) | absolute 0, relative 0 |
| "Round to d decimal places" | absolute = half a unit in the last place: 0.5 for whole numbers, 0.05 for one decimal, 0.005 for two |
| "Give s significant figures" | absolute = half a unit in the last significant place of the expected value (expected 0.0472 to 3 figures: 0.00005) |
| Measured or estimated quantity with a stated accuracy ("within 2 %") | relative 0.02, absolute 0 |
| Expected value at or near zero | absolute tolerance only; a relative tolerance shrinks to nothing near zero |
| Learners may round intermediate results | widen the absolute tolerance to cover reasonable rounding paths, still excluding the typical wrong answers |

Check every number task: the accepted window contains the correctly rounded answer and excludes the typical wrong ones
(forgotten factor, wrong prefix, sign error, wrong formula). Compute `expected` with code when you can. Example:
expected 98.6, "round to one decimal", absolute 0.05 accepts 98.55 to 98.65.

## Open tasks and rubrics

### The task

- The prompt and `response_instructions_md` state the format and expected length. Set `max_characters` generously
  (about three times the expected answer, at most 50,000).
- The prompt, the response instructions, the response fields and the rubric ask for the same things: each demand of
  the task (an audience, a limit the text must keep, a correction between sets, a marked line) is judged by a
  criterion, and a criterion judges only what the task asks for and the response records.

### The rubric

- Write 1 to 12 criteria, usually 1 to 4: one per distinct quality (correctness, reasoning, use of evidence, clarity
  for the audience, safety). Do not count the same quality twice.
- Each criterion has three observable levels:
  - `needs_work`: the specific shortfalls you expect to see, such as "prints instead of returning" or "no units".
    An answer that the solution calls wrong, such as a half-fix, belongs here.
  - `meets_goal`: what this criterion judges, at the level the task asks for, described as features of the work.
    Together, the criteria's `meets_goal` levels cover every demand of the task and every success criterion of its
    objectives that the task can show (in a drill, the points its prompt names). If the prompt asks for less than
    such a criterion, for example "at least two test calls" where the criterion says each function is tested, change
    the prompt, not the rubric.
  - `extends_goal`: beyond what the task asks and beyond its objectives' success criteria, still observable: transfer
    to a new case, a justification, an extra test.
- Try each criterion on three likely answers: a strong one, a typical weak one and, where the instructions allow it,
  one that says the work could not be run or done. Each fits exactly one level, judged from what the response
  contains.
- Avoid bare adjectives ("good", "clear"). Anchor them: "each step names the rule it uses".
- Never give the answer away. The guide keeps the rubric closed until the learner opens it, and hides it while a timed
  attempt runs, but learners may still open it before they answer. Describe the quality the work shows, not this
  task's model answer, expected value, wording, label or code, and not the fact or option that answers another question
  of the same exam: "Returns the computed total and the caller uses it", not "returns `price * quantity`". In a task
  that asks the learner to find mistakes, diagnose a case or explain something, the mistakes, the diagnosis and the
  explanation are the answer: a level says whether they are found, fixed or explained correctly, never what they are.
  Case-specific answers and examples belong in `solution_md`.

### The solution

`solution_md` gives a model or example answer, labeled as one possible answer, and says which other approaches are also
fine. Learners compare their work with it, so it meets its own task: it does what the prompt asks, has every
deliverable, keeps to stated lengths and counts (count them with code), uses only the facts the task gives and reaches
`meets_goal` on every criterion. Run code solutions when you can.

### Fields of each kind

- `code_submission`: `execution_environment_md` says where and how to run the code (the guide stores code as text and
  never runs it). Put test cases or expected behavior in the prompt, and ask for the output the learner observed. The
  guide shows two answer fields, labeled with the `ui_labels` texts `your_code` and `execution_notes` ("Your code"
  and "What you ran and what happened" in English); instructions that name a field use its label.
- `practical_evidence`: `observation_fields` name what to record, for example "Date", "Successful attempts out of
  10", "Main fault", "Partner's observation". The guide shows them under "Observations".
  - The prompt names the points the learner or an observer watches, each point has a field, and the rubric judges
    exactly those points. Ask for own impressions, feelings and the comparison with an earlier session in the main
    answer, not in an observation field.
  - The instructions ask for what actually happened, and to say so when the task could not be done.
  - For a movement or another physical performance, add a field for who observed it (the learner, a partner, a coach or
    a video), and make the instructions and the rubric say that a record the learner made alone is self-reported.
  - The rubric judges the record and the described execution; it cannot verify them.
  - The solution gives an example record labeled as an example, with one value per observation field, or the expected
    observations field by field. Never present it as an observation.
- `project_milestone`: `deliverables` lists concrete outputs (a plan, code, a measurement table, a short report),
  each judged by the milestone's rubric.

## Exercises

- Arrange applications from supported to independent. Each has instructions, a response format, its objectives,
  theory links, optional hints and a solution or rubric.
- Outside project mode, larger application work is an `open_response`, `code_submission` or `practical_evidence` task
  with a rubric.
- The guide records when hints or solutions are opened and keeps the earlier attempts of a choice or number task on
  retry. Do not present a repeated task as a fresh independent assessment.
- Write all hints, solutions, model answers and criteria in advance, in every practice mode.

## Exams

The guide shows an exam's scope, duration, allowed aids and grading approach before the start and lets the learner
change the duration. The questions show once an attempt starts, hints and answers stay hidden during a timed attempt,
and there is no pause. Untimed practice uses the same questions. It is a self-study tool, not a supervised exam: never
promise integrity enforcement.

- **Which exams.** One exam per module, plus a short final exam when the course has two or more modules. A one-module
  course has no final exam.
- **Module exam.** It covers the module's core objectives that a written answer can show, with questions answerable
  without hints. Mix automatic and rubric questions when the objectives need both.
- **Final exam.** It is short and integrative: questions that combine objectives from several modules, with automatic
  and rubric questions mixed when those objectives need both.
- **New cases.** An exam question built on a case (a brief, a text, code, data, a situation) uses a new one or new
  values, never one the learner has seen solved in the theory, a check, another task or another exam, so no answer can
  be recalled from a solution already shown. Questions of one exam may share a case.
- **Never the first try.** For a beginner, a learner with some experience or one who is unsure, each module's
  application stage first has an untimed task of its own on another case: a numeric, open, code or practical task with
  hints, a solution and a rubric or answer rule, listed in `application_task_ids` before the exam tasks. The untimed
  practice attempt reuses the exam questions, so it does not replace that task. Whatever a module exam or the final
  exam asks these learners to produce, such as a revision of a given draft with one line per change, is also asked of
  them untimed before that exam.
- **Duration.** `default_duration_minutes` is a realistic working time plus a margin, from the planning figures in
  `references/pedagogy.md` ("Estimated time").
- **Aids.** `allowed_aids_md` states exactly what is allowed: notes, a calculator, a Python interpreter, nothing.
- **Instructions.** `instructions_md` says which questions are checked automatically and that open answers are compared
  with the solution and the rubric afterwards, and for a physical skill that the exam checks knowledge, not the
  performance.
- **Shared material.** The aids and instructions are shown before the attempt starts, so neither may hold a case, text,
  data or code that the questions use. Put shared material in the prompt of the first question that uses it, and let
  later questions name that question by the number the guide gives it ("the case in Question 1"); each exam numbers its
  questions in `task_ids` order.
- **Physical skills.** A timed exam checks knowledge. Keep drills in the application stage with observation logs, and
  time a drill only when timing is meaningful; the browser cannot see the drill.

## Projects

- **The brief** states objectives, constraints, deliverables, milestones, resources and rubric.
- **Known project:** tailor the brief, constraints, deliverables and criteria to it. **Unknown project:** give two to
  four concrete proposals and a `selection_template_md` with the questions for choosing one (goal, constraints,
  resources, which objectives it will show).
- **Milestones.** Each is a `project_milestone` task with deliverables and a rubric, sized for one or two sessions. This
  kind exists only in project mode, and every milestone is listed in `project_brief.milestone_task_ids`.
- **Placement.** Link each milestone to the application stage of the module that teaches what it needs: give it that
  `module_id` and list it in that module's `application_task_ids`. It appears there as "Milestone n", and the brief
  links to it. A project over several modules gets separate milestones in them, without repeating the whole prompt.
- **Names.** Milestones have no titles of their own, so `context_md` says what each one delivers ("Milestone 1: your
  plan").
- **Coverage.** Every core objective is covered by a milestone or a supplemental task, and the guide shows a coverage
  list from the objective IDs. Write supplemental tasks (any other kind, role `application`) for the objectives a chosen
  project might not show; a free project choice never certifies coverage by itself.
- **Options.** Check every proposed option against every milestone: each option can meet the milestone's prompt and
  `meets_goal`, or the milestone's prompt and criterion name the supplemental task that covers what that option cannot
  show.
- **Submission.** `submission_instructions_md` says that real files are attached in a Claude chat for feedback, and what
  the guide can store: text, notes, pasted code and references to evidence.

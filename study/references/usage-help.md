# Usage help

Facts for questions about using a guide or starting this skill. Answer briefly from them, without generating anything.
Name buttons as the guide shows them in its language.

## Using a guide

- **The file.** The guide is one HTML file that runs offline in a current browser. It makes no network requests, never
  contacts Claude and has no account or sync. Claude's memory, browser storage, backup files and feedback reports are
  separate things.
- **Saving.** Progress is saved automatically per browser and device; the status line at the top shows whether saving
  works. If storage is blocked or full, work stays only while the page is open, so save a backup.
- **Backups** are under "Saving, feedback and printing". "Save backup" downloads a JSON file. Under "Import backup",
  "Choose a backup file" shows what the backup holds. "Replace progress" then replaces all progress of this guide in
  this browser, and "Save a backup of current progress first" is offered. A backup of another guide or another version
  is rejected and changes nothing.
- **Exams** show what they cover, allowed aids, grading and a suggested duration; the questions appear when an attempt
  starts. Set "Duration in minutes", then "Start timed exam", or "Start practice (untimed)" for the same questions
  without a time limit. A timed attempt cannot be paused and ends with "Submit", "Abandon attempt" or the deadline;
  hints, solutions and results stay hidden until then. One timed attempt runs at a time, and "New timed attempt" keeps
  the earlier ones. Results count choice and number questions only.
- **Open tasks** have no hand-in button and no self-assessment. The answer is saved while the learner writes, can always
  be changed and counts as done once something is written. The guide does not check it: the learner compares it with the
  solution and the rubric, or gets it assessed from a feedback report.
- **Contents.** The part on screen is bold in the contents. While a module is folded, its title is bold; unfold it to
  see which section.
- **Feedback report.** Tick the work to include (or "Select all available work"), "Create report", then "Copy report" or
  "Download report", and paste or attach it in a Claude chat. If copying fails, select the text in the box. A timed
  attempt in progress can be included only after it ends. If a report lacks context, attach the guide's HTML too.
- **Printing** ("Print"). Exam questions always print. "Include hints and solutions" makes a complete reference copy,
  except that nothing that reveals answers prints for an exam whose timed attempt is in progress.

## Starting this skill

These steps come from two articles in the Claude Help Center (checked 2026-12-22). Menus change, so point to both when
unsure: https://support.claude.com/en/articles/12512180-use-skills-in-claude and
https://support.claude.com/en/articles/17740565-manage-plugins-skills-and-connectors-from-one-plugins-page

- **Code execution must be on.** Individual plans: Settings > Capabilities, "Code execution and file creation" (called
  "Create and edit files" in the updated layout). Team and Enterprise: an owner turns on "Cloud code execution and file
  creation" and Skills in Organization settings > Plugins & skills, "Policy" tab (Library > Policy in the newer layout,
  where Skills is renamed Plugins). Skills are on by default on Team plans.
- **Installing.** A custom skill is uploaded as a ZIP of its folder. In the new layout: "Plugins" in the sidebar (or
  claude.ai/plugins), "Add", "Upload plugin"; the skill then appears under "Your plugins". Where the sidebar still says
  Customize: Customize > Skills, "+", "+ Create skill", "Upload a skill". Another account needs its own upload or, on
  Team and Enterprise plans, a share, which the colleague then turns on.
- **Is it on?** When you answer through this skill, it is on in this account. Say so as what you can tell ("I'm using
  study here, so it is switched on in this account"), not as a setting you checked.
- **Using it.** Click the "+" button or type "/" in the chat and pick study. Asking in plain language works too, for
  example "Use study to create a complete guide to Python functions": Claude picks skills from the request and their
  descriptions, and naming the skill helps.
- Whether typing the whole command `/study` works depends on the interface; never promise it.
- Never say that a way is undocumented unless you have read both articles.

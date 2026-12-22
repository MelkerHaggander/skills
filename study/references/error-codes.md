# Error and warning codes

`scripts/validate_study.py`, `scripts/build_study.py` and `scripts/assemble_course.py` report each problem with four
fields:

- `code` names the rule that failed, as a family and a rule name (`semantic.broken_reference`).
- `field_path` is a JSON Pointer to the value in the input file: `/tasks/3/kind` is the `kind` of the fourth task, `""`
  is the whole file, and `--html` checks point into the guide's embedded course (`/course/...`) or use an `html:`
  locator.
- `object_id` is the ID of the nearest enclosing course object (the `course_id` at the top level), or null.
- `message` says what is wrong and how to fix it.

Errors block the build and make validation fail; warnings never block, but each one deserves a look. Repair `json.*`
first, then `schema.*`, then the rest: while earlier errors remain, some later checks are skipped (`semantic.skipped`,
`validation.incomplete`). The tables below list every code by family with its severity, its meaning and the repair.

129 codes: 111 errors and 18 warnings.

## `json.*`

| Code | Severity | Meaning | Repair |
| --- | --- | --- | --- |
| `json.syntax` | error | The file is not valid JSON. | Fix the syntax at the reported line and column; trailing commas, single quotes and comments are not JSON. |
| `json.duplicate_key` | error | An object contains the same key twice. | Keep exactly one occurrence of the key in that object. |
| `json.non_finite` | error | NaN, Infinity or a number too large for a 64-bit float. | Use a finite number within the schema limits. |
| `json.too_large` | error | The JSON file exceeds the 20 MiB limit. | Shorten the course or split it into several guides. |
| `json.encoding` | error | The file is not clean UTF-8 text (byte order mark, invalid bytes, control characters or unpaired surrogates). | Save as UTF-8 without BOM and remove control characters other than tab and line breaks. |
| `json.not_object` | error | The top level of the file is not a JSON object. | Wrap the content in one object with the documented properties. |

## `schema.*`

| Code | Severity | Meaning | Repair |
| --- | --- | --- | --- |
| `schema.required` | error | A required property is missing. | Add the property; use null or an empty array where the schema allows it instead of leaving it out. |
| `schema.additional_property` | error | A property that the schema does not define. | Remove it or correct its spelling; extra metadata is not accepted. |
| `schema.type` | error | A value has the wrong JSON type. | Use the type named in the message (for example a string instead of a number, or an array instead of a single value). |
| `schema.enum` | error | A value is not one of the allowed values. | Use one of the listed values exactly, including case. |
| `schema.const` | error | A value differs from the single allowed value (for example schema_version or a grading method). | Use the exact value named in the message. |
| `schema.pattern` | error | A string does not have the required form (ID, revision, language tag, URL, date, path). | Rewrite the string to match the described form. |
| `schema.min_length` | error | A string is shorter than allowed (often empty). | Write the missing text. |
| `schema.max_length` | error | A string is longer than allowed. | Shorten the text or split it into several items. |
| `schema.min_items` | error | An array has too few items. | Add the required items (for example at least one theory section, teach-back item or application task). |
| `schema.max_items` | error | An array has too many items. | Reduce the number of items. |
| `schema.unique_items` | error | An array repeats a value. | List each value once. |
| `schema.minimum` | error | A number is below its minimum (or not above an exclusive minimum). | Use a value inside the allowed range. |
| `schema.maximum` | error | A number is above its maximum. | Use a value inside the allowed range. |
| `schema.property_name` | error | An object key is not allowed (for example an unknown ui_labels key). | Use only the documented keys. |
| `schema.not` | error | A value is explicitly forbidden: the reserved names constructor, prototype and __proto__, as an ID or an observation field name. | Choose another ID or observation field name. |

## `semantic.*`

| Code | Severity | Meaning | Repair |
| --- | --- | --- | --- |
| `semantic.duplicate_id` | error | Two course objects share an ID; IDs are unique across the whole course. | Rename one of them and update every reference to it. |
| `semantic.duplicate_option_id` | error | Two options of one choice task share an ID. | Give every option of the task its own ID. |
| `semantic.duplicate_option_label` | error | Two options of one choice task have the same text, so the learner cannot tell them apart. | Give every option its own wording, or remove the repeated option. |
| `semantic.broken_reference` | error | A reference names an ID that does not exist. | Correct the ID or add the missing object. |
| `semantic.wrong_reference_type` | error | A reference names an existing object of the wrong type. | Reference an object of the type named in the message. |
| `semantic.prerequisite_cycle` | error | Objective or module prerequisites form a cycle. | Remove one prerequisite link in the reported cycle. |
| `semantic.prerequisite_order` | error | A module lists a prerequisite module that does not come earlier in the module order. | Move the prerequisite module earlier or remove the link. |
| `semantic.objective_order` | warning | An objective's prerequisite is first taught after the objective itself: in a later module, or in a later theory section of the same module. | Teach the prerequisite earlier, or split the objective so that the part that needs it comes after it. Only for knowledge the learner already has: state it in metadata.prerequisites_md and drop the link. |
| `semantic.objective_untaught` | warning | An objective is not listed in the objective_ids of any module or theory section. | Add it to the module that teaches it, or remove it. |
| `semantic.core_objective_without_theory` | error | A core objective has no theory section. | Add the objective ID to a theory section that teaches it. |
| `semantic.core_objective_without_teach_back` | error | A core objective has no teach-back item. | Add the objective ID to a teach-back item (or write one). |
| `semantic.core_objective_without_application` | error | A core objective has no application task (role application, module_exam or final_exam, or a project_milestone). | Add an application task for it with an answer rule or rubric. |
| `semantic.task_unplaced` | error | A task is not listed in any place where it would be shown, so the learner could never see it. | List it in a module (recall, microcheck or application), an assessment or the project brief. |
| `semantic.exam_task_misplaced` | error | An exam-role task is referenced outside its assessment and its module's application_task_ids. | Reference exam tasks only from their assessment (and module exam tasks from their module's application_task_ids). |
| `semantic.exam_task_assessment` | error | An exam-role task does not belong to exactly one assessment of the same kind. | Put the task in exactly one assessment whose kind equals the task role. |
| `semantic.assessment_task_role` | error | An assessment contains a task whose role is not the assessment kind. | Set the task role to module_exam or final_exam to match the assessment, or remove it from the assessment. |
| `semantic.assessment_task_module` | error | An assessment task is owned by a module that the assessment does not cover. | Fix the task's module_id or the assessment's module_ids. |
| `semantic.assessment_unplaced` | error | A module exam is not listed by exactly one module, so it has no single place in the guide. | List each module exam in the assessment_ids of the one module it covers. |
| `semantic.correct_option_unknown` | error | An answer rule names an option ID that the task does not have. | Use option IDs from the same task's answer_spec.options. |
| `semantic.choice_key_position` | warning | One option position holds the correct option too often: in more than half of the course's single-choice tasks (from 4 tasks), or in the correct set of every multiple-choice task (from 3 tasks). The guide never shuffles options, so the position gives the answer away. | Reorder options so that the keys spread over the positions with no pattern; keep each option ID with its text, and rewrite any text that names an option by position or letter so that it quotes the option's content. |
| `semantic.choice_key_longest` | warning | The correct option is strictly the longest option in more than half of the course's single-choice tasks (from 4 tasks), so a learner can pick it by its length alone. Length counts the visible text: code span backticks, emphasis marks and link targets are left out. | Give the wrong options the same detail and precision as the key, or shorten the key; each wrong option still shows its misconception and solution_md still gives its reason. |
| `semantic.exam_without_assessments` | error | An exam-mode course has no assessments. | Add a module exam per module and, with two or more modules, one final exam. |
| `semantic.assessments_not_allowed` | error | A course that is not in exam mode has assessments. | Use an empty assessments array, or change practice_mode to exam. |
| `semantic.assessment_ids_not_allowed` | error | A module lists assessment_ids although the course is not in exam mode. | Use an empty assessment_ids array. |
| `semantic.module_exam_missing` | error | An exam-mode module does not list its module exam. | Add one module_exam assessment for the module and list its ID in the module's assessment_ids. |
| `semantic.module_exam_multiple` | error | A module lists more than one module exam. | Keep exactly one module exam per module. |
| `semantic.module_exam_modules` | error | A module exam does not cover exactly the one module that lists it. | Set the module exam's module_ids to that single module. |
| `semantic.final_exam_missing` | error | An exam-mode course with two or more modules has no final exam. | Add one final_exam assessment that integrates the important objectives. |
| `semantic.final_exam_multiple` | error | The course has more than one final exam. | Keep exactly one final exam. |
| `semantic.final_exam_single_module` | error | A one-module course has a final exam, which would duplicate the module exam. | Remove the final exam; the module exam is enough. |
| `semantic.final_exam_in_module` | error | A module lists a final exam in assessment_ids. | Remove it from the module; final exams appear in the final review. |
| `semantic.module_exam_task_not_in_application` | error | A module exam task is missing from its module's application_task_ids. | Add every module exam task to the application_task_ids of its module. |
| `semantic.final_exam_task_in_application` | error | A final exam task is listed in a module's application_task_ids. | Remove final exam tasks from application_task_ids; they belong only to the final exam. |
| `semantic.exam_role_not_allowed` | error | A task has role module_exam or final_exam in a course that is not in exam mode. | Use role application (or another non-exam role). |
| `semantic.exam_without_practice` | warning | In an exam-mode course for a beginner, a learner with some experience or an unsure learner, a module with a module exam has no application task of kind numeric, open_response, code_submission or practical_evidence, so the learner first produces an answer inside the timed exam (the untimed practice attempt reuses the exam questions). | Add an application task on another case than the exam's, with hints, a solution and an answer rule or rubric, and list it in the module's application_task_ids before the exam tasks. |
| `semantic.milestone_outside_project` | error | A project_milestone task in a course whose practice_mode is not project (exercises or exam mode). | Use another task kind (open_response or practical_evidence), or change practice_mode to project. |
| `semantic.project_brief_missing` | error | A project-mode course has no project_brief. | Add the project brief object. |
| `semantic.project_brief_not_allowed` | error | A course that is not in project mode has a project_brief. | Set project_brief to null, or change practice_mode to project. |
| `semantic.milestone_kind` | error | A task listed in milestone_task_ids is not of kind project_milestone. | Use kind project_milestone with a manual rubric for milestones. |
| `semantic.milestone_outside_brief` | error | A project_milestone task is not listed in project_brief.milestone_task_ids. | List it in milestone_task_ids, or use another kind (open_response or practical_evidence). |
| `semantic.milestone_not_linked` | warning | A milestone is not listed in any module's application_task_ids, so its home is the project brief instead of a module's application stage. | Add the milestone to the application_task_ids of the module named by its module_id. |
| `semantic.project_objective_uncovered` | error | A core objective is covered by no milestone or supplemental task. | Add the objective to a milestone or write a supplemental task for it. |
| `semantic.recall_not_earlier` | warning | A task in a module's recall_task_ids covers no objective taught in an earlier module, so it is not retrieval from earlier content. | List a recall task on an earlier module's objectives, or move the task to a microcheck or the application stage; the first module may have no recall. |
| `semantic.unverified_source` | error | Required evidence cites an optional_unverified source. | Cite a consulted or provided source, or remove the citation. |
| `semantic.source_url_missing` | error | A source of kind web has url null, so the guide cannot link to it. | Give the exact http or https URL that was opened, or use kind provided_file or provided_text for supplied material. |
| `semantic.source_file_name_missing` | error | A source of kind provided_file has file_name null, so the learner cannot tell which file it is. | Give the attached file's name, or use kind provided_text for pasted text. |
| `semantic.minutes_range` | error | estimated_minutes has min greater than max. | Make min less than or equal to max. |
| `semantic.teach_back_uncovered` | warning | A theory section is named by no teach-back point of its module, so the consolidation stage does not cover all of the theory. | Add a teach-back point (an instruction to explain, such as "Explain what a derivative is") whose theory_section_ids names the section, or name the section in an existing point that asks about it. |
| `semantic.estimate_below_figures` | warning | A module's or the course's estimated_minutes lies far below the planning figures in references/pedagogy.md for what it holds: its min or max is more than a fifth, and more than 5 minutes, below their sum. Counted: the theory (body, worked examples and misconceptions) at 150 words a minute, 2 to 4 per teach-back point, about 1 per choice question, 2 to 4 per numeric and 5 to 15 per open or code question, for every task shown in the module, and for the course the modules plus the final exam. Worked examples the learner tries, drills and milestones are not counted, so the real sum is higher. | Count the activities again from the finished course, adjusted to the learner, and state that range unchanged in the modules, the course, how_to_study_md and the delivery message. Never narrow it toward the time the learner asked for, and never cut content to silence the warning; if the total now exceeds the time you gave the learner, say so when you deliver. |
| `semantic.labels_language` | warning | Most ui_labels are the baseline text of another language than metadata.language. | Write the labels in the course language, or correct metadata.language. |
| `semantic.citation_token` | error | Text contains a provider-specific citation token (such as <cite index=...>) that the guide would show as raw text. | Remove the token; cite the source with source_ids and a portable link, file name or locator. |
| `semantic.unrendered_notation` | warning | Text contains a Mermaid, PlantUML or math code block, or LaTeX math, that the guide would show as raw source (nothing renders it). | Write formulas in plain text with Unicode symbols or in a code span; pre-render diagrams and complex notation as SVG assets. Keep it only when the notation itself is what the learner reads. |
| `semantic.markdown_in_plain_text` | warning | A plain-text field (such as a success criterion, a title, an observation field or a source note) contains Markdown that the guide would show literally: a code span between backticks, or bold text between double asterisks. | Write the field without Markdown (the plain words, or quotation marks). Only fields whose names end in _md, choice option labels and rubric cells render Markdown. Keep the marks only if the learner should see them as typed. |
| `semantic.label_placeholders` | error | A ui_labels value does not contain exactly the placeholders of the registry. | Keep every {placeholder} listed for the key in assets/ui-labels.json and add no others. |
| `semantic.placeholder_text` | error | A required text is only a placeholder (TODO, TBD, FIXME, lorem ipsum, [insert ...], ...). | Write the real content; use null where the schema allows unknown values. |
| `semantic.asset_unused` | error | An asset is not used by any theory section. | Add its ID to a theory section's asset_ids or remove the asset. |
| `semantic.asset_kind_mismatch` | error | An asset's kind and mime_type disagree. | Use kind svg with image/svg+xml, and kind raster with image/png, image/jpeg, image/gif or image/webp. |
| `semantic.role_slot_mismatch` | warning | A task's role does not fit the list it appears in (for example an application task used as a microcheck). | Check the task's role or move the reference. |
| `semantic.task_home_module` | warning | A task is shown in a different module than its module_id. | Set module_id to the module where the task is used, or move the reference. |
| `semantic.non_finite_number` | error | A numeric value is not finite. | Use a finite number. |
| `semantic.skipped` | warning | Some cross-object checks could not run because of schema errors. | Fix the schema errors and validate again to see the remaining checks. |

## `markdown.*`

| Code | Severity | Meaning | Repair |
| --- | --- | --- | --- |
| `markdown.image_not_allowed` | error | Markdown prose contains an image. | Remove the image syntax; add the picture as an asset and list its ID in a theory section's asset_ids. |
| `markdown.link_not_allowed` | error | A Markdown link uses a scheme or a relative path that a standalone offline guide cannot use safely. | Use an absolute http or https URL, a mailto: address or a #anchor to an object in this guide. |
| `markdown.broken_anchor` | error | A Markdown #anchor link targets nothing in the guide. | Link to the ID of an objective, module, theory section, teach-back, task, assessment, source, rubric criterion or asset. |

## `asset.*`

| Code | Severity | Meaning | Repair |
| --- | --- | --- | --- |
| `asset.not_found` | error | An asset file or the assets directory does not exist. | Pass --assets-dir and make asset.path relative to it. |
| `asset.path_escape` | error | An asset path leaves the assets directory (.., absolute path or symlink). | Put the file inside the assets directory and use a relative path without .. |
| `asset.too_large` | error | An asset is larger than 2 MiB, or all assets together exceed 10 MiB. | Use a smaller or simpler image. |
| `asset.mime_mismatch` | error | The file content does not match mime_type. | Set mime_type to the real format or convert the file. |
| `asset.svg_doctype` | error | An SVG contains a DOCTYPE or ENTITY declaration. | Remove the declaration; plain SVG needs neither. |
| `asset.svg_invalid` | error | An SVG is not well-formed UTF-8 XML with an <svg> root in the SVG namespace. | Fix the XML and add xmlns="http://www.w3.org/2000/svg" to the root. |
| `asset.svg_forbidden` | error | An SVG contains an element, attribute or reference outside the allowlist (script, event handler, foreignObject, image, style element, external or data: reference, url() other than #id). | Remove the reported construct; nothing is stripped automatically. |
| `asset.not_checked` | warning | The course has assets but no --assets-dir was given, so files were not checked. | Run validation with --assets-dir to check the files. |

## `html.*`

| Code | Severity | Meaning | Repair |
| --- | --- | --- | --- |
| `html.too_large` | error | The HTML file exceeds the 64 MiB validation limit. | Validate a guide built by build_study.py. |
| `html.parse` | error | The HTML could not be parsed. | Rebuild the guide with build_study.py. |
| `html.doctype` | error | The document does not start with <!DOCTYPE html>. | Rebuild the guide with build_study.py. |
| `html.lang` | error | <html> has no lang attribute. | Set metadata.language and rebuild. |
| `html.charset` | error | <meta charset="utf-8"> is missing or not first in <head>. | Rebuild the guide with build_study.py. |
| `html.csp` | error | The Content-Security-Policy meta is missing, misplaced or lacks a required directive. | Rebuild the guide with build_study.py. |
| `html.csp_hash` | error | A CSP hash does not match the inline script or style. | Rebuild the guide; do not edit the embedded script or style by hand. |
| `html.script` | error | Wrong number or kind of script elements (one executable inline script and two JSON data blocks are expected). | Rebuild the guide with build_study.py. |
| `html.style` | error | Wrong number of style elements (exactly one is expected). | Rebuild the guide with build_study.py. |
| `html.forbidden_element` | error | An element that loads or embeds outside content (script src, link, iframe, frame, object, embed, base, meta refresh, form action). | Remove it; the guide must be self-contained. |
| `html.forbidden_attribute` | error | A forbidden attribute (style, on* event handler, srcset, formaction). | Remove it; CSP forbids inline styles and handlers. |
| `html.img_src` | error | An image source is not a data: URI of an allowed image type. | Embed images as assets. |
| `html.css` | error | The stylesheet uses @import or a url() that is not a data: URI. | Remove external references from styles.css. |
| `html.broken_anchor` | error | A #link targets an ID that does not exist in the page. | Fix the link target. |
| `html.duplicate_id` | error | Two elements share an id. | Rebuild the guide; course object IDs must be unique. |
| `html.link` | error | A link uses a scheme other than http, https, mailto or #, or an external link lacks rel=noopener. | Rebuild the guide with build_study.py. |
| `html.manifest` | error | The embedded build manifest is missing, unparsable or has wrong fields or formats. | Rebuild the guide with build_study.py. |
| `html.payload` | error | The embedded course payload is missing, unparsable or not shaped {course, asset_sha256}. | Rebuild the guide with build_study.py. |
| `html.identity` | error | The manifest identity does not match the embedded course, or the recomputed content hash differs. | Rebuild the guide; never edit the embedded data by hand. |
| `html.asset_digest` | error | An embedded image does not match its recorded SHA-256, or is unknown or missing. | Rebuild the guide with build_study.py. |
| `html.missing_hook` | error | A page element or data-js hook that the app needs is missing. | Rebuild the guide with the current template and builder. |
| `html.object_count` | error | A course object is rendered zero or several times (one element per task, module, section, teach-back, assessment, source and objective). | Rebuild the guide with build_study.py. |

## `assemble.*`

| Code | Severity | Meaning | Repair |
| --- | --- | --- | --- |
| `assemble.part_key` | error | A part file contains a key other than objectives, sources, assets, modules, tasks or assessments. | Put only those arrays in part files; edit other fields in the base file. |
| `assemble.part_type` | error | A part file value, or the matching base value, is not an array. | Make the value an array of objects. |
| `assemble.labels_language` | warning | The inserted baseline labels do not match metadata.language. | Use --labels for the course language, or write a complete dictionary for other languages. |

## `validation.*`

| Code | Severity | Meaning | Repair |
| --- | --- | --- | --- |
| `validation.incomplete` | warning | Asset and Markdown checks did not run because earlier errors must be fixed first. | Fix the reported errors and validate again. |

## `env.*`

| Code | Severity | Meaning | Repair |
| --- | --- | --- | --- |
| `env.python_version` | error | Python is older than 3.10. | Run the scripts with Python 3.10 or newer. |
| `env.dependency_missing` | error | markdown-it-py or mdurl cannot be imported (scripts/_vendor is missing and the packages are not installed). | Restore scripts/_vendor from the skill package, or install the pinned versions from requirements.txt if the host allows it. |
| `env.dependency_version` | error | An installed or vendored markdown-it-py has the wrong version. | Restore scripts/_vendor from the skill package (markdown-it-py 4.3.0, mdurl 0.1.2). |
| `env.package_file_missing` | error | A file of the skill package (template, app, styles, schema or labels) is missing. | Restore the complete skill package. |
| `env.package_file_invalid` | error | A package file is unusable (unparsable schema or labels, unsupported schema keyword, version mismatch, or app/styles text that could end its element). | Restore the package file from the skill package. |
| `env.template` | error | The HTML template has unknown, missing or repeated {{study:...}} tokens. | Restore assets/study-template.html from the skill package. |
| `env.source_date_epoch` | error | SOURCE_DATE_EPOCH is set but is not a whole number of seconds between 0 and the end of the year 9999. | Unset it or set it to Unix epoch seconds. |
| `env.internal_error` | error | An unexpected internal error occurred. | Report the message; this is a defect in the scripts, not in the course. |

## `io.*`

| Code | Severity | Meaning | Repair |
| --- | --- | --- | --- |
| `io.read_failed` | error | An input file could not be read (missing, a directory, or no permission). | Check the path passed on the command line. |
| `io.write_failed` | error | The output could not be written; any previous output file is unchanged. | Check that the output directory exists and is writable, and that the path is not a directory. |

'use strict';
// Loads the guide's program, the last script in the page template, for the unit tests. Also shared builders:
// courses are built inline (no fixtures).

const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const ASSETS = path.join(__dirname, '..', '..', 'study', 'assets');
const TEMPLATE = path.join(ASSETS, 'study-template.html');
const [before, APP] = fs.readFileSync(TEMPLATE, 'utf8').split(/\n<script>|<\/script>\n<\/body>/);
const loaded = { exports: {} };
// The line offset makes error messages show the line in the template.
vm.compileFunction(APP, ['module'], { filename: TEMPLATE, lineOffset: before.split('\n').length })(loaded);
const app = loaded.exports;
const registry = require(path.join(ASSETS, 'ui-labels.json'));

const HASH = 'ab12cd34'.repeat(8);
const T0 = Date.UTC(2026, 0, 15, 9, 0, 0);

function md(text) {
  return text;
}

function manual(criteria) {
  return {
    method: 'manual',
    rubric: {
      criteria: criteria.map((id, i) => ({
        id,
        description: 'Criterion ' + (i + 1),
        needs_work: 'Missing key parts.',
        meets_goal: 'Covers the key parts.',
        extends_goal: 'Covers more than asked.'
      }))
    }
  };
}

function baseTask(id, kind, role, extra) {
  return Object.assign({
    id,
    module_id: 'm1',
    kind,
    role,
    objective_ids: ['o1'],
    prompt_md: md('Prompt for ' + id + '.'),
    response_instructions_md: md('Answer the question.'),
    theory_section_ids: ['s1'],
    source_ids: [],
    hints_md: ['First hint for ' + id + '.', 'Second hint for ' + id + '.'],
    solution_md: md('Solution for ' + id + '.'),
  }, extra);
}

function choiceSpec(ids) {
  return { options: ids.map((id) => ({ id, label_md: 'Option ' + id.toUpperCase() })) };
}

function makeCourse(mode) {
  const practiceMode = mode || 'exercises';
  const tasks = [
    baseTask('t_sc', 'single_choice', 'application', {
      answer_spec: choiceSpec(['a', 'b', 'c']),
      grading: { method: 'automatic', max_points: 1, rule: { type: 'single_choice', correct_option_id: 'b' } }
    }),
    baseTask('t_mc', 'multiple_choice', 'application', {
      answer_spec: choiceSpec(['a', 'b', 'c', 'd']),
      grading: { method: 'automatic', max_points: 2, rule: { type: 'multiple_choice', correct_option_ids: ['a', 'c'] } }
    }),
    baseTask('t_num', 'numeric', 'microcheck', {
      answer_spec: { unit_label: 'm/s2', allow_scientific_notation: false },
      grading: { method: 'automatic', max_points: 1, rule: { type: 'numeric', expected: 9.81, absolute_tolerance: 0.01, relative_tolerance: 0 } }
    }),
    baseTask('t_sci', 'numeric', 'application', {
      answer_spec: { unit_label: null, allow_scientific_notation: true },
      grading: { method: 'automatic', max_points: 1, rule: { type: 'numeric', expected: 1500, absolute_tolerance: 0, relative_tolerance: 0 } }
    }),
    baseTask('t_open', 'open_response', 'application', {
      answer_spec: { max_characters: 2000 },
      grading: manual(['c1', 'c2'])
    }),
    baseTask('t_code', 'code_submission', 'application', {
      answer_spec: { language: 'python', max_characters: 5000, execution_environment_md: 'Run it with Python 3.12.' },
      grading: manual(['c1'])
    }),
    baseTask('t_prac', 'practical_evidence', 'application', {
      answer_spec: { max_characters: 3000, observation_fields: ['temperature', 'color'] },
      grading: manual(['c1'])
    }),
    baseTask('t_proj', 'project_milestone', 'application', {
      answer_spec: { max_characters: 4000, deliverables: ['A short report', 'A photo of the result'] },
      grading: manual(['c1'])
    }),
    baseTask('e1', 'single_choice', 'module_exam', {
      answer_spec: choiceSpec(['a', 'b']),
      grading: { method: 'automatic', max_points: 1, rule: { type: 'single_choice', correct_option_id: 'a' } }
    }),
    baseTask('e2', 'numeric', 'module_exam', {
      answer_spec: { unit_label: 'kg', allow_scientific_notation: false },
      grading: { method: 'automatic', max_points: 3, rule: { type: 'numeric', expected: 2.5, absolute_tolerance: 0, relative_tolerance: 0.01 } }
    }),
    baseTask('e3', 'open_response', 'module_exam', {
      answer_spec: { max_characters: 1000 },
      grading: manual(['c1'])
    }),
    baseTask('f1', 'single_choice', 'final_exam', {
      answer_spec: choiceSpec(['a', 'b']),
      grading: { method: 'automatic', max_points: 1, rule: { type: 'single_choice', correct_option_id: 'b' } }
    })
  ];
  return {
    schema_version: '1.0.0',
    course_id: 'physics-basics',
    course_revision: '3',
    metadata: {
      title: 'Physics basics',
      subject: 'Physics',
      language: 'en',
      practice_mode: practiceMode,
      learner_level: 'beginner',
      scope_md: 'Scope.',
      out_of_scope_md: 'Out of scope.',
      prerequisites_md: 'None.',
      required_resources_md: 'A calculator.',
      estimated_minutes: { min: 60, max: 90 },
      how_to_study_md: 'Study.',
      material_policy: 'open_research',
      curriculum: null
    },
    preferences_applied: {},
    ui_labels: Object.assign({}, registry.baseline.en),
    objectives: [{
      id: 'o1',
      title: 'Compute free fall',
      observable_outcome: 'Computes the acceleration of a falling object.',
      core: true,
      prerequisite_objective_ids: [],
      success_criteria: ['Uses the right formula', 'States the unit']
    }],
    sources: [{
      id: 'src1',
      kind: 'web',
      title: 'Gravity notes',
      publisher_or_author: 'Example University',
      url: 'https://example.org/gravity',
      file_name: null,
      locator: 'Chapter 2',
      published_or_updated: '2025-01-01',
      version: null,
      accessed_on: '2026-01-02',
      status: 'consulted',
      use_note: 'Background for the first section.'
    }],
    assets: [],
    modules: [{
      id: 'm1',
      title: 'Free fall',
      summary_md: 'Summary.',
      estimated_minutes: { min: 30, max: 45 },
      objective_ids: ['o1'],
      prerequisite_module_ids: [],
      recall_task_ids: [],
      theory_sections: [
        {
          id: 's1', title: 'Acceleration', objective_ids: ['o1'], body_md: 'Body of section one.',
          worked_examples_md: [], misconceptions_md: [], microcheck_task_ids: ['t_num'], asset_ids: [], source_ids: ['src1']
        },
        {
          id: 's2', title: 'Units', objective_ids: ['o1'], body_md: 'Body of section two.',
          worked_examples_md: [], misconceptions_md: [], microcheck_task_ids: [], asset_ids: [], source_ids: []
        }
      ],
      teach_back_items: [{
        id: 'tb1', objective_ids: ['o1'], prompt_md: 'Explain free fall.',
        theory_section_ids: ['s1']
      }],
      application_task_ids: ['t_sc', 't_mc', 't_sci', 't_open', 't_code', 't_prac', 't_proj'],
      assessment_ids: ['x1']
    }],
    tasks,
    // Assessment titles are topics; the module exam's equals its module's title.
    assessments: [
      {
        id: 'x1', title: 'Free fall', kind: 'module_exam', module_ids: ['m1'], task_ids: ['e1', 'e2', 'e3'],
        default_duration_minutes: 30, allowed_aids_md: 'A calculator.', instructions_md: 'Work alone.'
      },
      {
        id: 'x2', title: 'Motion under gravity', kind: 'final_exam', module_ids: ['m1'], task_ids: ['f1'],
        default_duration_minutes: 20, allowed_aids_md: 'None.', instructions_md: 'Work alone.'
      }
    ],
    project_brief: null,
    limitations: ['None known.']
  };
}

function makeManifest(course) {
  return {
    course_id: course.course_id,
    course_revision: course.course_revision,
    schema_version: course.schema_version,
    content_hash: HASH
  };
}

function makeContext(mode) {
  const course = makeCourse(mode);
  return app.state.createContext(course, makeManifest(course));
}

// Deterministic record IDs: prefix + 32 hex digits from a counter.
function idGen() {
  let n = 0;
  return function (prefix) {
    n += 1;
    return (prefix || 'a') + '-' + n.toString(16).padStart(32, '0');
  };
}

function labels(lang) {
  return app.labels.createLabeler(registry.baseline[lang || 'en']);
}

// Fake localStorage. Options: throwOn: Set of method names that throw; quotaAfter: throw on setItem
// once more than this many writes happened.
function fakeBackend(options) {
  const opts = options || {};
  const data = new Map();
  let writes = 0;
  const throwOn = opts.throwOn || new Set();
  return {
    data,
    getItem(key) {
      if (throwOn.has('getItem')) throw new Error('SecurityError');
      return data.has(key) ? data.get(key) : null;
    },
    setItem(key, value) {
      if (throwOn.has('setItem')) {
        const e = new Error('The quota has been exceeded.');
        e.name = 'QuotaExceededError';
        throw e;
      }
      if (!key.endsWith(':probe')) writes += 1;
      if (opts.quotaAfter !== undefined && writes > opts.quotaAfter && !key.endsWith(':probe')) {
        const e = new Error('The quota has been exceeded.');
        e.name = 'QuotaExceededError';
        throw e;
      }
      data.set(key, String(value));
    },
    removeItem(key) {
      if (throwOn.has('removeItem')) throw new Error('SecurityError');
      data.delete(key);
    }
  };
}

function clone(v) {
  return JSON.parse(JSON.stringify(v));
}

module.exports = { APP, app, registry, HASH, T0, makeCourse, makeManifest, makeContext, idGen, labels, fakeBackend, clone };

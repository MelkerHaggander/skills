/* Study guide application. Plain ES2020, no external libraries.
 * Pure modules (labels, numeric, grading, ids, state, attempts, tasks, report, storage)
 * are exported for node:test. In a browser the DOM layer boots once the page is ready.
 * Safety: learner text is only written through textContent, value and text nodes.
 */
(function () {
  'use strict';

  // ------------------------------------------------------------------ constants

  var STATE_SCHEMA_VERSION = '1.0.0';
  var ID_RE = /^[a-z][a-z0-9_-]*$/;
  var RESERVED_KEYS = ['__proto__', 'constructor', 'prototype'];
  var MAX_TS = 8640000000000000;
  var LIMITS = {
    importBytes: 10 * 1024 * 1024,
    answerText: 50000,
    numericRaw: 200,
    evidenceNotes: 20000,
    observation: 20000,
    evidenceItem: 1000,
    evidenceItems: 100,
    projectTitle: 300,
    projectNotes: 50000,
    durationMin: 1,
    durationMax: 600,
    taskAttempts: 5000,
    assessmentAttempts: 2000,
    supportList: 11,
    taskOrder: 500,
    optionIds: 12
  };
  var DEBOUNCE_MS = 300;
  var NUMERIC_FLAG_MS = 800;
  var CLOCK_JUMP_MS = 120000;
  var MILESTONES = [10, 5, 1];
  var MILESTONE_LATE_MS = 5000;
  var EXAM_ROLES = ['module_exam', 'final_exam'];
  var FALLBACK_APP_FAILED = 'The interactive part of this guide could not start. The text is still readable. Details: {detail}';

  // ------------------------------------------------------------------ small helpers

  var hasOwn = Object.prototype.hasOwnProperty;

  function own(obj, key) {
    return obj !== null && typeof obj === 'object' && hasOwn.call(obj, key);
  }

  function dict() {
    return Object.create(null);
  }

  function isPlainObject(v) {
    if (v === null || typeof v !== 'object' || Array.isArray(v)) return false;
    var p = Object.getPrototypeOf(v);
    return p === Object.prototype || p === null;
  }

  function isInt(v) {
    return typeof v === 'number' && Number.isInteger(v);
  }

  function isTimestamp(v) {
    return isInt(v) && v >= 0 && v <= MAX_TS;
  }

  function isId(v) {
    return typeof v === 'string' && v.length <= 64 && ID_RE.test(v) && RESERVED_KEYS.indexOf(v) < 0;
  }

  function isRecordId(v) {
    return typeof v === 'string' && v.length >= 3 && v.length <= 64 && ID_RE.test(v);
  }

  // Length in Unicode code points, as JSON Schema maxLength counts.
  function cpLength(s) {
    var n = 0;
    for (var i = 0; i < s.length; i++) {
      var c = s.charCodeAt(i);
      if (c >= 0xd800 && c <= 0xdbff && i + 1 < s.length) {
        var d = s.charCodeAt(i + 1);
        if (d >= 0xdc00 && d <= 0xdfff) i++;
      }
      n++;
    }
    return n;
  }

  function isBlank(s) {
    return typeof s !== 'string' || !/\S/.test(s);
  }

  function pad2(n) {
    return (n < 10 ? '0' : '') + n;
  }

  function contains(list, v) {
    return list.indexOf(v) >= 0;
  }

  function isExamRole(role) {
    return contains(EXAM_ROLES, role);
  }

  // ------------------------------------------------------------------ labels

  function format(template, params) {
    var text = String(template);
    if (!params) return text;
    return text.replace(/\{([A-Za-z0-9_]+)\}/g, function (m, name) {
      return hasOwn.call(params, name) ? String(params[name]) : m;
    });
  }

  function formatNumber(n, decimalSeparator, exact) {
    if (typeof n !== 'number' || !Number.isFinite(n)) return String(n);
    var s;
    if (Number.isInteger(n) || exact) s = String(n);
    else s = String(parseFloat(n.toPrecision(12)));
    return decimalSeparator && decimalSeparator !== '.' ? s.replace('.', decimalSeparator) : s;
  }

  function fmtDate(ms) {
    var d = new Date(ms);
    return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate());
  }

  function fmtDateTime(ms) {
    var d = new Date(ms);
    return fmtDate(ms) + ' ' + pad2(d.getHours()) + ':' + pad2(d.getMinutes());
  }

  // Remaining time as mm:ss, or h:mm:ss from one hour up. Rounds up so 00:00 means expired.
  function fmtRemaining(ms) {
    var total = Math.max(0, Math.ceil(ms / 1000));
    var h = Math.floor(total / 3600);
    var m = Math.floor((total % 3600) / 60);
    var s = total % 60;
    return h > 0 ? h + ':' + pad2(m) + ':' + pad2(s) : pad2(m) + ':' + pad2(s);
  }

  function createLabeler(dictionary) {
    var src = isPlainObject(dictionary) ? dictionary : {};
    function raw(key) {
      return hasOwn.call(src, key) && typeof src[key] === 'string' ? src[key] : key;
    }
    function L(key, params) {
      return format(raw(key), params);
    }
    var dec = raw('decimal_separator');
    if (dec === 'decimal_separator') dec = '.';
    var sep = raw('list_separator');
    if (sep === 'list_separator') sep = ', ';
    L.has = function (key) {
      return hasOwn.call(src, key) && typeof src[key] === 'string';
    };
    L.raw = raw;
    L.num = function (n) {
      return formatNumber(n, dec, false);
    };
    L.exact = function (n) {
      return formatNumber(n, dec, true);
    };
    L.list = function (items) {
      return items.join(sep);
    };
    L.dateTime = fmtDateTime;
    L.date = fmtDate;
    L.remaining = fmtRemaining;
    return L;
  }

  // ------------------------------------------------------------------ numeric parsing

  var NUM_PLAIN = /^[+-]?(?:[0-9]+(?:[.,][0-9]*)?|[.,][0-9]+)$/;
  var NUM_SCI = /^[+-]?(?:[0-9]+(?:[.,][0-9]*)?|[.,][0-9]+)(?:[eE][+-]?[0-9]+)?$/;

  // Strict whole-string parse. Returns {status: 'ok', value} | {status: 'empty'} | {status: 'invalid', reason}.
  function parseNumeric(raw, allowScientific) {
    if (typeof raw !== 'string') return { status: 'invalid', reason: 'type' };
    var s = raw.trim();
    if (s === '') return { status: 'empty' };
    if (!(allowScientific ? NUM_SCI : NUM_PLAIN).test(s)) {
      var why = !allowScientific && NUM_SCI.test(s) ? 'exponent_not_allowed' : 'format';
      return { status: 'invalid', reason: why };
    }
    var normalized = s.replace(',', '.');
    var value = Number(normalized);
    if (!Number.isFinite(value)) return { status: 'invalid', reason: 'overflow' };
    var mantissa = normalized.split(/[eE]/)[0];
    if (value === 0 && /[1-9]/.test(mantissa)) return { status: 'invalid', reason: 'underflow' };
    return { status: 'ok', value: value };
  }

  // ------------------------------------------------------------------ grading

  function numericTolerance(rule) {
    return Math.max(rule.absolute_tolerance, rule.relative_tolerance * Math.abs(rule.expected));
  }

  // Compares an answer with the expected value and its tolerances. Returns {ok: false} for non-finite computations.
  function compareNumeric(actual, rule) {
    var expected = rule.expected;
    var at = rule.absolute_tolerance;
    var rt = rule.relative_tolerance;
    var finite = [actual, expected, at, rt].every(function (x) {
      return typeof x === 'number' && Number.isFinite(x);
    });
    if (!finite || at < 0 || rt < 0) return { ok: false };
    var error = Math.abs(actual - expected);
    var tolerance = numericTolerance(rule);
    if (!Number.isFinite(error) || !Number.isFinite(tolerance)) return { ok: false };
    if (tolerance === 0) return { ok: true, correct: actual === expected };
    var scale = Math.max(Math.abs(actual), Math.abs(expected), tolerance);
    var guard = Math.min(8 * Number.EPSILON * scale, tolerance * 0.000001);
    var bound = tolerance + guard;
    if (!Number.isFinite(scale) || !Number.isFinite(guard) || !Number.isFinite(bound)) return { ok: false };
    return { ok: true, correct: error <= bound };
  }

  function optionIdsOf(task) {
    var spec = task && task.answer_spec;
    var opts = spec && Array.isArray(spec.options) ? spec.options : [];
    return opts.map(function (o) {
      return o.id;
    });
  }

  function isAnswerEmpty(task, ans) {
    if (ans === null || ans === undefined || !isPlainObject(ans)) return true;
    switch (ans.kind) {
      case 'single_choice':
        return ans.option_id === null || ans.option_id === undefined;
      case 'multiple_choice':
        return !Array.isArray(ans.option_ids) || ans.option_ids.length === 0;
      case 'numeric':
        return isBlank(ans.raw);
      case 'open_response':
        return isBlank(ans.text);
      case 'code_submission':
        return isBlank(ans.text) && isBlank(ans.evidence_notes);
      case 'practical_evidence':
        if (!isBlank(ans.text)) return false;
        var obs = ans.observations;
        if (obs && typeof obs === 'object') {
          var keys = Object.keys(obs);
          for (var i = 0; i < keys.length; i++) if (!isBlank(obs[keys[i]])) return false;
        }
        return true;
      case 'project_milestone':
        return isBlank(ans.text) && !(Array.isArray(ans.evidence_references) && ans.evidence_references.length);
      default:
        return true;
    }
  }

  // Grade one task. Automatic: correct | incorrect | unanswered | invalid with points.
  // Open answers: not_graded (or unanswered when nothing was entered), never points.
  function gradeTask(task, answer) {
    var grading = task && task.grading;
    if (!grading || grading.method !== 'automatic') {
      return {
        result: isAnswerEmpty(task, answer) ? 'unanswered' : 'not_graded',
        points: null,
        max_points: null,
        automatic: false
      };
    }
    var max = grading.max_points;
    var rule = grading.rule || {};
    function out(result, reason) {
      var r = { result: result, points: result === 'correct' ? max : 0, max_points: max, automatic: true };
      if (reason) r.reason = reason;
      return r;
    }
    if (answer === null || answer === undefined) return out('unanswered');
    if (!isPlainObject(answer) || answer.kind !== task.kind) return out('invalid', 'kind');
    var options = optionIdsOf(task);
    if (task.kind === 'single_choice') {
      if (answer.option_id === null || answer.option_id === undefined) return out('unanswered');
      if (typeof answer.option_id !== 'string' || !contains(options, answer.option_id)) return out('invalid', 'option');
      return out(answer.option_id === rule.correct_option_id ? 'correct' : 'incorrect');
    }
    if (task.kind === 'multiple_choice') {
      var ids = answer.option_ids;
      if (!Array.isArray(ids)) return out('invalid', 'type');
      if (ids.length === 0) return out('unanswered');
      var seen = dict();
      for (var i = 0; i < ids.length; i++) {
        if (typeof ids[i] !== 'string' || !contains(options, ids[i])) return out('invalid', 'option');
        if (seen[ids[i]]) return out('invalid', 'duplicate');
        seen[ids[i]] = true;
      }
      var correct = Array.isArray(rule.correct_option_ids) ? rule.correct_option_ids : [];
      if (ids.length !== correct.length) return out('incorrect');
      for (var j = 0; j < correct.length; j++) if (!seen[correct[j]]) return out('incorrect');
      return out('correct');
    }
    if (task.kind === 'numeric') {
      var spec = task.answer_spec || {};
      var parsed = parseNumeric(answer.raw, spec.allow_scientific_notation === true);
      if (parsed.status === 'empty') return out('unanswered');
      if (parsed.status !== 'ok') return out('invalid', parsed.reason);
      var cmp = compareNumeric(parsed.value, rule);
      if (!cmp.ok) return out('invalid', 'overflow');
      return out(cmp.correct ? 'correct' : 'incorrect');
    }
    return out('invalid', 'kind');
  }

  // ------------------------------------------------------------------ record IDs

  function newRecordId(prefix, fill) {
    var bytes = new Uint8Array(16);
    if (typeof fill === 'function') fill(bytes);
    else {
      var c = typeof globalThis !== 'undefined' ? globalThis.crypto : undefined;
      if (!c || typeof c.getRandomValues !== 'function') throw new Error('crypto.getRandomValues is not available');
      c.getRandomValues(bytes);
    }
    var hex = '';
    for (var i = 0; i < bytes.length; i++) hex += (bytes[i] < 16 ? '0' : '') + bytes[i].toString(16);
    return (prefix || 'a') + '-' + hex;
  }

  // ------------------------------------------------------------------ course context (index)

  var contextCache = typeof WeakMap === 'function' ? new WeakMap() : null;

  function identityOf(course, manifest) {
    var m = manifest || {};
    return {
      course_id: own(m, 'course_id') ? m.course_id : course.course_id,
      course_revision: own(m, 'course_revision') ? m.course_revision : course.course_revision,
      schema_version: own(m, 'schema_version') ? m.schema_version : course.schema_version,
      content_hash: own(m, 'content_hash') ? m.content_hash : null
    };
  }

  // Build lookup maps over the immutable course. Maps use null prototypes.
  function createContext(course, manifest) {
    if (!isPlainObject(course)) throw new Error('course data is missing');
    var cx = {
      course: course,
      manifest: manifest || null,
      identity: identityOf(course, manifest),
      mode: course.metadata && course.metadata.practice_mode,
      tasks: dict(),
      taskOrder: [],
      modules: dict(),
      moduleOrder: [],
      sections: dict(),
      sectionModule: dict(),
      sectionOrder: [],
      assessments: dict(),
      assessmentOrder: [],
      taskAssessment: dict(),
      objectives: dict(),
      objectiveOrder: [],
      sources: dict()
    };
    (course.objectives || []).forEach(function (o) {
      cx.objectives[o.id] = o;
      cx.objectiveOrder.push(o.id);
    });
    (course.sources || []).forEach(function (s) {
      cx.sources[s.id] = s;
    });
    (course.modules || []).forEach(function (m) {
      cx.modules[m.id] = m;
      cx.moduleOrder.push(m.id);
      (m.theory_sections || []).forEach(function (s) {
        cx.sections[s.id] = s;
        cx.sectionModule[s.id] = m.id;
        cx.sectionOrder.push(s.id);
      });
    });
    (course.tasks || []).forEach(function (t) {
      cx.tasks[t.id] = t;
      cx.taskOrder.push(t.id);
    });
    (course.assessments || []).forEach(function (a) {
      cx.assessments[a.id] = a;
      cx.assessmentOrder.push(a.id);
      (a.task_ids || []).forEach(function (tid) {
        if (!cx.taskAssessment[tid]) cx.taskAssessment[tid] = a.id;
      });
    });
    return cx;
  }

  function contextOf(x) {
    if (x && x.tasks && x.course && x.identity) return x;
    if (contextCache) {
      var hit = contextCache.get(x);
      if (hit) return hit;
      var made = createContext(x, null);
      contextCache.set(x, made);
      return made;
    }
    return createContext(x, null);
  }

  function isManual(task) {
    return !!(task && task.grading && task.grading.method === 'manual');
  }

  function maxCharsOf(task) {
    var spec = task && task.answer_spec;
    var m = spec && isInt(spec.max_characters) ? spec.max_characters : LIMITS.answerText;
    return Math.min(m, LIMITS.answerText);
  }

  // Reserved names cannot be state keys (state validation rejects them), so such fields get no input
  // and no stored value. Content validation also rejects them; this is defense in depth.
  function observationFieldsOf(task) {
    var spec = task && task.answer_spec;
    if (!spec || !Array.isArray(spec.observation_fields)) return [];
    return spec.observation_fields.filter(function (f) {
      return RESERVED_KEYS.indexOf(f) < 0;
    });
  }

  // Project milestone evidence references are typed one per line; blank lines are ignored.
  function evidenceLines(value) {
    return String(value).split('\n').map(function (s) {
      return s.replace(/\r$/, '');
    }).filter(function (s) {
      return /\S/.test(s);
    });
  }

  // Null when the references fit the state limits, otherwise the problem to show.
  // The change is then not committed; nothing is truncated.
  function evidenceProblem(value) {
    var lines = evidenceLines(value);
    if (lines.length > LIMITS.evidenceItems) return { reason: 'too_many', count: lines.length, max: LIMITS.evidenceItems };
    for (var i = 0; i < lines.length; i++) {
      var n = cpLength(lines[i]);
      if (n > LIMITS.evidenceItem) return { reason: 'too_long', count: n, max: LIMITS.evidenceItem, line: i };
    }
    return null;
  }

  // ------------------------------------------------------------------ validation helpers

  function Reject(code, detail) {
    this.code = code;
    this.detail = detail;
  }

  function fail(path, message) {
    throw new Reject('invalid', (path || '/') + ': ' + message);
  }

  function checkKeys(obj, path, allowed, required) {
    if (!isPlainObject(obj)) fail(path, 'expected an object');
    var keys = Object.keys(obj);
    for (var i = 0; i < keys.length; i++) {
      if (contains(RESERVED_KEYS, keys[i])) fail(path + '/' + keys[i], 'forbidden key');
      if (!contains(allowed, keys[i])) fail(path + '/' + keys[i], 'unknown field');
    }
    var req = required || allowed;
    for (var j = 0; j < req.length; j++) if (!hasOwn.call(obj, req[j])) fail(path + '/' + req[j], 'missing field');
  }

  function checkString(v, path, maxLen, minLen) {
    if (typeof v !== 'string') fail(path, 'expected a string');
    var n = cpLength(v);
    if (maxLen !== undefined && n > maxLen) fail(path, 'longer than ' + maxLen + ' characters');
    if (minLen !== undefined && n < minLen) fail(path, 'shorter than ' + minLen + ' characters');
    return v;
  }

  function checkTs(v, path) {
    if (!isTimestamp(v)) fail(path, 'expected a timestamp in milliseconds');
    return v;
  }

  function checkEnum(v, path, values) {
    if (!contains(values, v)) fail(path, 'unexpected value');
    return v;
  }

  function checkMapKeys(obj, path) {
    if (!isPlainObject(obj)) fail(path, 'expected an object');
    var keys = Object.keys(obj);
    for (var i = 0; i < keys.length; i++) {
      if (contains(RESERVED_KEYS, keys[i])) fail(path + '/' + keys[i], 'forbidden key');
    }
    return keys;
  }

  // Recursive scan that rejects prototype-manipulating keys at any depth.
  function scanDangerousKeys(v, path, depth) {
    if (depth > 64) fail(path, 'nested too deeply');
    if (Array.isArray(v)) {
      for (var i = 0; i < v.length; i++) scanDangerousKeys(v[i], path + '/' + i, depth + 1);
    } else if (v !== null && typeof v === 'object') {
      var keys = Object.keys(v);
      for (var k = 0; k < keys.length; k++) {
        if (contains(RESERVED_KEYS, keys[k])) fail(path + '/' + keys[k], 'forbidden key');
        scanDangerousKeys(v[keys[k]], path + '/' + keys[k], depth + 1);
      }
    } else if (typeof v === 'number' && !Number.isFinite(v)) {
      fail(path, 'non-finite number');
    }
  }

  // Answer structure check for one task (schema Answer plus course rules). Returns an
  // error message or null. Used for imports and for every live mutation.
  function answerProblem(task, ans) {
    try {
      cleanAnswer(task, ans, '');
      return null;
    } catch (e) {
      if (e instanceof Reject) return e.detail;
      throw e;
    }
  }

  // Validate and copy an answer with explicit field extraction.
  function cleanAnswer(task, ans, path) {
    if (!isPlainObject(ans)) fail(path, 'expected an answer object');
    if (ans.kind !== task.kind) fail(path + '/kind', 'answer kind does not match the task');
    var max = maxCharsOf(task);
    switch (task.kind) {
      case 'single_choice': {
        checkKeys(ans, path, ['kind', 'option_id']);
        var oid = ans.option_id;
        if (oid !== null) {
          if (typeof oid !== 'string' || !ID_RE.test(oid) || oid.length > 64) fail(path + '/option_id', 'invalid option ID');
          if (!contains(optionIdsOf(task), oid)) fail(path + '/option_id', 'unknown option');
        }
        return { kind: 'single_choice', option_id: oid };
      }
      case 'multiple_choice': {
        checkKeys(ans, path, ['kind', 'option_ids']);
        var ids = ans.option_ids;
        if (!Array.isArray(ids)) fail(path + '/option_ids', 'expected an array');
        if (ids.length > LIMITS.optionIds) fail(path + '/option_ids', 'too many items');
        var opts = optionIdsOf(task);
        var seen = dict();
        ids.forEach(function (id, i) {
          if (!isId(id)) fail(path + '/option_ids/' + i, 'invalid option ID');
          if (!contains(opts, id)) fail(path + '/option_ids/' + i, 'unknown option');
          if (seen[id]) fail(path + '/option_ids/' + i, 'duplicate option');
          seen[id] = true;
        });
        return { kind: 'multiple_choice', option_ids: ids.slice() };
      }
      case 'numeric':
        checkKeys(ans, path, ['kind', 'raw']);
        return { kind: 'numeric', raw: checkString(ans.raw, path + '/raw', LIMITS.numericRaw) };
      case 'open_response':
        checkKeys(ans, path, ['kind', 'text']);
        return { kind: 'open_response', text: checkString(ans.text, path + '/text', max) };
      case 'code_submission':
        checkKeys(ans, path, ['kind', 'text', 'evidence_notes']);
        return {
          kind: 'code_submission',
          text: checkString(ans.text, path + '/text', max),
          evidence_notes: checkString(ans.evidence_notes, path + '/evidence_notes', LIMITS.evidenceNotes)
        };
      case 'practical_evidence': {
        checkKeys(ans, path, ['kind', 'text', 'observations']);
        var fields = observationFieldsOf(task);
        var obsIn = ans.observations;
        var keys = checkMapKeys(obsIn, path + '/observations');
        var obs = dict();
        keys.forEach(function (k) {
          if (!contains(fields, k)) fail(path + '/observations/' + k, 'unknown observation field');
          obs[k] = checkString(obsIn[k], path + '/observations/' + k, LIMITS.observation);
        });
        return { kind: 'practical_evidence', text: checkString(ans.text, path + '/text', max), observations: obs };
      }
      case 'project_milestone': {
        checkKeys(ans, path, ['kind', 'text', 'evidence_references']);
        var refs = ans.evidence_references;
        if (!Array.isArray(refs)) fail(path + '/evidence_references', 'expected an array');
        if (refs.length > LIMITS.evidenceItems) fail(path + '/evidence_references', 'too many items');
        refs.forEach(function (r, i) {
          checkString(r, path + '/evidence_references/' + i, LIMITS.evidenceItem, 1);
          if (!/\S/.test(r)) fail(path + '/evidence_references/' + i, 'empty item');
        });
        return { kind: 'project_milestone', text: checkString(ans.text, path + '/text', max), evidence_references: refs.slice() };
      }
      default:
        fail(path + '/kind', 'unknown task kind');
    }
    return null;
  }

  function emptyAnswer(task) {
    switch (task.kind) {
      case 'single_choice':
        return { kind: 'single_choice', option_id: null };
      case 'multiple_choice':
        return { kind: 'multiple_choice', option_ids: [] };
      case 'numeric':
        return { kind: 'numeric', raw: '' };
      case 'open_response':
        return { kind: 'open_response', text: '' };
      case 'code_submission':
        return { kind: 'code_submission', text: '', evidence_notes: '' };
      case 'practical_evidence': {
        var obs = dict();
        observationFieldsOf(task).forEach(function (f) {
          obs[f] = '';
        });
        return { kind: 'practical_evidence', text: '', observations: obs };
      }
      case 'project_milestone':
        return { kind: 'project_milestone', text: '', evidence_references: [] };
      default:
        return null;
    }
  }

  function cleanSupportList(task, list, path, timed) {
    if (!Array.isArray(list)) fail(path, 'expected an array');
    if (list.length > LIMITS.supportList) fail(path, 'too many items');
    if (timed && list.length) fail(path, 'support is not recorded in timed attempts');
    var hints = task && Array.isArray(task.hints_md) ? task.hints_md.length : 0;
    var seenHint = dict();
    var solution = false;
    return list.map(function (ref, i) {
      var p = path + '/' + i;
      if (!isPlainObject(ref)) fail(p, 'expected an object');
      if (ref.type === 'hint') {
        checkKeys(ref, p, ['type', 'index']);
        if (!isInt(ref.index) || ref.index < 0 || ref.index > 9) fail(p + '/index', 'invalid hint index');
        if (ref.index >= hints) fail(p + '/index', 'the task has no such hint');
        if (seenHint[ref.index]) fail(p, 'repeated hint');
        seenHint[ref.index] = true;
        return { type: 'hint', index: ref.index };
      }
      if (ref.type === 'solution') {
        checkKeys(ref, p, ['type']);
        if (solution) fail(p, 'repeated solution');
        solution = true;
        return { type: 'solution' };
      }
      fail(p + '/type', 'unknown support type');
      return null;
    });
  }

  function hasSupport(list, ref) {
    for (var i = 0; i < list.length; i++) {
      if (list[i].type === ref.type && (ref.type !== 'hint' || list[i].index === ref.index)) return true;
    }
    return false;
  }

  // ------------------------------------------------------------------ state envelope

  // Guides have no read marks, teach-back ratings, review sessions or self-assessment any more. Their four fields
  // stay in the envelope, always empty, so a backup of an older guide is still read far enough to be named as
  // another version.
  var ROOT_KEYS = [
    'state_schema_version', 'course_identity', 'saved_at_ms', 'section_progress', 'teach_back_progress',
    'task_attempts', 'assessment_attempts', 'project_notes', 'review_sessions_completed', 'manual_review_notes'
  ];
  var TASK_ATTEMPT_KEYS = ['attempt_id', 'task_id', 'created_at_ms', 'updated_at_ms', 'answer', 'support_used', 'status'];
  var ASSESSMENT_ATTEMPT_KEYS = [
    'attempt_id', 'assessment_id', 'mode', 'status', 'started_at_ms', 'duration_seconds', 'deadline_ms',
    'completed_at_ms', 'task_order', 'answers', 'support_used', 'timing_status'
  ];
  var IDENTITY_KEYS = ['course_id', 'course_revision', 'schema_version', 'content_hash'];

  function emptyState(cxIn, now) {
    var cx = contextOf(cxIn);
    return {
      state_schema_version: STATE_SCHEMA_VERSION,
      course_identity: {
        course_id: cx.identity.course_id,
        course_revision: cx.identity.course_revision,
        schema_version: cx.identity.schema_version,
        content_hash: cx.identity.content_hash
      },
      saved_at_ms: now,
      section_progress: dict(),
      teach_back_progress: dict(),
      task_attempts: [],
      assessment_attempts: [],
      project_notes: cx.mode === 'project' ? { project_title: '', planning_notes: '', updated_at_ms: null } : null,
      review_sessions_completed: [],
      manual_review_notes: []
    };
  }

  function sameIdentity(a, b) {
    return IDENTITY_KEYS.every(function (k) {
      return a[k] === b[k];
    });
  }

  // Full validation of saved progress and backups (the format: docs/state-schema.json in the repository).
  // Returns {ok: true, state} with a freshly extracted copy, or {ok: false, code, detail}
  // where code is 'invalid', 'unsupported_version' or 'wrong_course'.
  function validateState(input, cxIn) {
    try {
      return { ok: true, state: extractState(input, contextOf(cxIn)) };
    } catch (e) {
      if (e instanceof Reject) return { ok: false, code: e.code, detail: e.detail };
      return { ok: false, code: 'invalid', detail: 'unexpected structure' };
    }
  }

  function extractState(input, cx) {
    if (!isPlainObject(input)) fail('', 'expected a JSON object');
    if (!hasOwn.call(input, 'state_schema_version')) fail('/state_schema_version', 'missing field');
    if (input.state_schema_version !== STATE_SCHEMA_VERSION) {
      throw new Reject('unsupported_version', '/state_schema_version: ' + String(input.state_schema_version).slice(0, 40));
    }
    scanDangerousKeys(input, '', 0);
    checkKeys(input, '', ROOT_KEYS);
    var idIn = input.course_identity;
    checkKeys(idIn, '/course_identity', IDENTITY_KEYS);
    IDENTITY_KEYS.forEach(function (k) {
      if (typeof idIn[k] !== 'string') fail('/course_identity/' + k, 'expected a string');
    });
    if (!sameIdentity(idIn, cx.identity)) throw new Reject('wrong_course', '/course_identity');
    var state = {
      state_schema_version: STATE_SCHEMA_VERSION,
      course_identity: {
        course_id: idIn.course_id,
        course_revision: idIn.course_revision,
        schema_version: idIn.schema_version,
        content_hash: idIn.content_hash
      },
      saved_at_ms: checkTs(input.saved_at_ms, '/saved_at_ms'),
      section_progress: dict(),
      teach_back_progress: dict(),
      task_attempts: [],
      assessment_attempts: [],
      project_notes: null,
      review_sessions_completed: [],
      manual_review_notes: []
    };

    checkMapKeys(input.section_progress, '/section_progress');
    checkMapKeys(input.teach_back_progress, '/teach_back_progress');
    ['review_sessions_completed', 'manual_review_notes'].forEach(function (k) {
      if (!Array.isArray(input[k])) fail('/' + k, 'expected an array');
    });

    var attemptIds = dict();
    if (!Array.isArray(input.task_attempts)) fail('/task_attempts', 'expected an array');
    if (input.task_attempts.length > LIMITS.taskAttempts) fail('/task_attempts', 'too many items');
    var lastIndexOfTask = dict();
    input.task_attempts.forEach(function (a, i) {
      var p = '/task_attempts/' + i;
      checkKeys(a, p, TASK_ATTEMPT_KEYS);
      if (!isRecordId(a.attempt_id)) fail(p + '/attempt_id', 'invalid record ID');
      if (attemptIds[a.attempt_id]) fail(p + '/attempt_id', 'duplicate attempt ID');
      attemptIds[a.attempt_id] = true;
      if (!isId(a.task_id) || !cx.tasks[a.task_id]) fail(p + '/task_id', 'unknown task');
      var task = cx.tasks[a.task_id];
      if (isExamRole(task.role)) fail(p + '/task_id', 'exam tasks are answered in assessment attempts');
      checkTs(a.created_at_ms, p + '/created_at_ms');
      checkTs(a.updated_at_ms, p + '/updated_at_ms');
      if (a.created_at_ms > a.updated_at_ms) fail(p + '/updated_at_ms', 'earlier than created_at_ms');
      var rec = {
        attempt_id: a.attempt_id,
        task_id: a.task_id,
        created_at_ms: a.created_at_ms,
        updated_at_ms: a.updated_at_ms,
        answer: cleanAnswer(task, a.answer, p + '/answer'),
        support_used: cleanSupportList(task, a.support_used, p + '/support_used', false),
        status: checkEnum(a.status, p + '/status', ['draft', 'finalized'])
      };
      state.task_attempts.push(rec);
      lastIndexOfTask[rec.task_id] = i;
    });
    state.task_attempts.forEach(function (a, i) {
      if (a.status === 'draft' && lastIndexOfTask[a.task_id] !== i) {
        fail('/task_attempts/' + i + '/status', 'a draft must be the last attempt of its task');
      }
    });

    var inProgressPerAssessment = dict();
    var timedInProgress = 0;
    if (!Array.isArray(input.assessment_attempts)) fail('/assessment_attempts', 'expected an array');
    if (input.assessment_attempts.length > LIMITS.assessmentAttempts) fail('/assessment_attempts', 'too many items');
    input.assessment_attempts.forEach(function (a, i) {
      var rec = extractAssessmentAttempt(a, '/assessment_attempts/' + i, cx);
      if (attemptIds[rec.attempt_id]) fail('/assessment_attempts/' + i + '/attempt_id', 'duplicate attempt ID');
      attemptIds[rec.attempt_id] = true;
      if (rec.status === 'in_progress') {
        if (inProgressPerAssessment[rec.assessment_id]) {
          fail('/assessment_attempts/' + i + '/status', 'more than one attempt in progress for this assessment');
        }
        inProgressPerAssessment[rec.assessment_id] = true;
        if (rec.mode === 'timed') {
          timedInProgress++;
          if (timedInProgress > 1) fail('/assessment_attempts/' + i + '/status', 'more than one timed attempt in progress');
        }
      }
      state.assessment_attempts.push(rec);
    });

    if (input.project_notes !== null) {
      var pn = input.project_notes;
      checkKeys(pn, '/project_notes', ['project_title', 'planning_notes', 'updated_at_ms']);
      if (cx.mode !== 'project') fail('/project_notes', 'project notes exist only in project mode');
      if (pn.updated_at_ms !== null) checkTs(pn.updated_at_ms, '/project_notes/updated_at_ms');
      state.project_notes = {
        project_title: checkString(pn.project_title, '/project_notes/project_title', LIMITS.projectTitle),
        planning_notes: checkString(pn.planning_notes, '/project_notes/planning_notes', LIMITS.projectNotes),
        updated_at_ms: pn.updated_at_ms
      };
    }

    return state;
  }

  function extractAssessmentAttempt(a, p, cx) {
    checkKeys(a, p, ASSESSMENT_ATTEMPT_KEYS);
    if (!isRecordId(a.attempt_id)) fail(p + '/attempt_id', 'invalid record ID');
    if (!isId(a.assessment_id) || !cx.assessments[a.assessment_id]) fail(p + '/assessment_id', 'unknown assessment');
    var assessment = cx.assessments[a.assessment_id];
    var mode = checkEnum(a.mode, p + '/mode', ['timed', 'practice']);
    var status = checkEnum(a.status, p + '/status', ['in_progress', 'submitted', 'expired', 'abandoned']);
    var started = checkTs(a.started_at_ms, p + '/started_at_ms');
    if (!Array.isArray(a.task_order)) fail(p + '/task_order', 'expected an array');
    var expectedOrder = assessment.task_ids;
    if (a.task_order.length !== expectedOrder.length) fail(p + '/task_order', 'differs from the assessment task sequence');
    a.task_order.forEach(function (tid, i) {
      if (tid !== expectedOrder[i]) fail(p + '/task_order/' + i, 'differs from the assessment task sequence');
    });
    var rec = {
      attempt_id: a.attempt_id,
      assessment_id: a.assessment_id,
      mode: mode,
      status: status,
      started_at_ms: started,
      duration_seconds: null,
      deadline_ms: null,
      completed_at_ms: null,
      task_order: expectedOrder.slice(),
      answers: dict(),
      support_used: dict(),
      timing_status: null
    };
    if (mode === 'timed') {
      if (!isInt(a.duration_seconds) || a.duration_seconds < 1 || a.duration_seconds > 36000) {
        fail(p + '/duration_seconds', 'expected whole seconds from 1 to 36000');
      }
      checkTs(a.deadline_ms, p + '/deadline_ms');
      if (a.deadline_ms !== started + a.duration_seconds * 1000) fail(p + '/deadline_ms', 'does not equal started_at_ms plus the duration');
      rec.duration_seconds = a.duration_seconds;
      rec.deadline_ms = a.deadline_ms;
      rec.timing_status = checkEnum(a.timing_status, p + '/timing_status', ['normal', 'unreliable']);
    } else {
      if (a.duration_seconds !== null) fail(p + '/duration_seconds', 'practice attempts have no duration');
      if (a.deadline_ms !== null) fail(p + '/deadline_ms', 'practice attempts have no deadline');
      if (status === 'expired') fail(p + '/status', 'practice attempts cannot expire');
      rec.timing_status = checkEnum(a.timing_status, p + '/timing_status', ['not_applicable']);
    }
    if (status === 'in_progress') {
      if (a.completed_at_ms !== null) fail(p + '/completed_at_ms', 'must be null while in progress');
    } else {
      var done = checkTs(a.completed_at_ms, p + '/completed_at_ms');
      if (mode === 'timed') {
        if (status === 'expired') {
          if (done !== rec.deadline_ms) fail(p + '/completed_at_ms', 'an expired attempt ends at its deadline');
        } else if (done < started || done >= rec.deadline_ms) {
          fail(p + '/completed_at_ms', 'must lie between the start and the deadline');
        }
      } else if (done < started) {
        fail(p + '/completed_at_ms', 'earlier than started_at_ms');
      }
      rec.completed_at_ms = done;
    }
    checkMapKeys(a.answers, p + '/answers').forEach(function (tid) {
      if (!contains(rec.task_order, tid)) fail(p + '/answers/' + tid, 'task is not part of this assessment');
      rec.answers[tid] = cleanAnswer(cx.tasks[tid], a.answers[tid], p + '/answers/' + tid);
    });
    checkMapKeys(a.support_used, p + '/support_used').forEach(function (tid) {
      if (!contains(rec.task_order, tid)) fail(p + '/support_used/' + tid, 'task is not part of this assessment');
      rec.support_used[tid] = cleanSupportList(cx.tasks[tid], a.support_used[tid], p + '/support_used/' + tid, mode === 'timed');
    });
    return rec;
  }

  // Serialize with the schema's field order. Maps keep insertion order.
  function serialize(state, now) {
    if (now !== undefined) state.saved_at_ms = now;
    return JSON.stringify({
      state_schema_version: state.state_schema_version,
      course_identity: state.course_identity,
      saved_at_ms: state.saved_at_ms,
      section_progress: state.section_progress,
      teach_back_progress: state.teach_back_progress,
      task_attempts: state.task_attempts,
      assessment_attempts: state.assessment_attempts,
      project_notes: state.project_notes,
      review_sessions_completed: state.review_sessions_completed,
      manual_review_notes: state.manual_review_notes
    });
  }

  // Parse JSON text and validate it. Returns the validateState shape plus code 'not_json'.
  function parseState(text, cx) {
    var data;
    try {
      data = JSON.parse(text);
    } catch (e) {
      return { ok: false, code: 'not_json', detail: 'JSON syntax' };
    }
    return validateState(data, cx);
  }

  // What an import review names (import_summary). Attempts include drafts, as the attempt history does.
  function countSummary(state) {
    return { attempts: state.task_attempts.length + state.assessment_attempts.length };
  }

  // ------------------------------------------------------------------ assessment attempts

  function findAssessmentAttempt(state, attemptId) {
    for (var i = 0; i < state.assessment_attempts.length; i++) {
      if (state.assessment_attempts[i].attempt_id === attemptId) return state.assessment_attempts[i];
    }
    return null;
  }

  function inProgressFor(state, assessmentId) {
    for (var i = 0; i < state.assessment_attempts.length; i++) {
      var a = state.assessment_attempts[i];
      if (a.assessment_id === assessmentId && a.status === 'in_progress') return a;
    }
    return null;
  }

  function activeTimed(state) {
    for (var i = 0; i < state.assessment_attempts.length; i++) {
      var a = state.assessment_attempts[i];
      if (a.mode === 'timed' && a.status === 'in_progress') return a;
    }
    return null;
  }

  function attemptsOfAssessment(state, assessmentId) {
    return state.assessment_attempts.filter(function (a) {
      return a.assessment_id === assessmentId;
    });
  }

  // What the app shows for one assessment. reviewAttemptId is the finished attempt
  // the learner opened, if any. The questions are concealed on screen until an attempt is in
  // progress or a finished attempt is opened, but they always print. During a timed attempt the
  // tasks are locked, results stay hidden and a print note explains that answers are left out.
  function assessmentView(state, assessmentId, reviewAttemptId) {
    var att = inProgressFor(state, assessmentId);
    var rev = null;
    if (!att && reviewAttemptId) {
      var r = findAssessmentAttempt(state, reviewAttemptId);
      if (r && r.assessment_id === assessmentId && r.status !== 'in_progress') rev = r;
    }
    var timed = !!att && att.mode === 'timed';
    return {
      attempt: att,
      review: rev,
      concealed: !att && !rev,
      locked: timed,
      printNote: timed,
      showResults: !att
    };
  }

  function isOverdue(attempt, now) {
    return attempt.mode === 'timed' && attempt.status === 'in_progress' && now >= attempt.deadline_ms;
  }

  // An expired attempt ends at its deadline.
  function expireAttempt(attempt) {
    if (attempt.status !== 'in_progress' || attempt.mode !== 'timed') return false;
    attempt.status = 'expired';
    attempt.completed_at_ms = attempt.deadline_ms;
    return true;
  }

  function parseDurationMinutes(value) {
    var s = typeof value === 'number' ? String(value) : String(value === undefined || value === null ? '' : value).trim();
    if (!/^[0-9]{1,4}$/.test(s)) return null;
    var n = Number(s);
    return n >= LIMITS.durationMin && n <= LIMITS.durationMax ? n : null;
  }

  // Start announcement of a timed attempt, with the singular form for one minute.
  function startedAnnouncement(L, minutes) {
    return minutes === 1 ? L('announce_started_one') : L('announce_started', { minutes: minutes });
  }

  // Timer milestones: 10, 5 and 1 minute(s) left, only those below the duration.
  // `last` is the smallest threshold already handled. Only the threshold crossed last is announced,
  // and only within MILESTONE_LATE_MS of crossing it. A threshold found later (frozen or throttled
  // page, restore, a loaded version) is recorded without an announcement, so the learner is never
  // told that 5 minutes remain when less time is left.
  function milestoneStep(attempt, now, last) {
    var remaining = attempt.deadline_ms - now;
    var duration = attempt.duration_seconds * 1000;
    var next = last;
    MILESTONES.forEach(function (m) {
      if (m * 60000 < duration && remaining <= m * 60000 && m < next) next = m;
    });
    var fresh = next !== last && remaining > next * 60000 - MILESTONE_LATE_MS;
    return { last: next, announce: fresh ? next : null };
  }

  // Expire overdue timed attempts and flag clocks that run before an attempt's start.
  function reconcileAttempts(state, now) {
    var out = { expired: [], flagged: [] };
    state.assessment_attempts.forEach(function (a) {
      if (a.status !== 'in_progress' || a.mode !== 'timed') return;
      if (now >= a.deadline_ms) {
        expireAttempt(a);
        out.expired.push(a);
      } else if (now < a.started_at_ms && a.timing_status !== 'unreliable') {
        a.timing_status = 'unreliable';
        out.flagged.push(a);
      }
    });
    return out;
  }

  // Wall clock moved backward relative to the monotonic clock by more than 120 s.
  function detectClockJump(prevWall, prevMono, wallNow, monoNow) {
    var expected = prevWall + (monoNow - prevMono);
    return wallNow - expected < -CLOCK_JUMP_MS;
  }

  function markTimingUnreliable(state) {
    var changed = [];
    state.assessment_attempts.forEach(function (a) {
      if (a.status === 'in_progress' && a.mode === 'timed' && a.timing_status !== 'unreliable') {
        a.timing_status = 'unreliable';
        changed.push(a);
      }
    });
    return changed;
  }

  function startAttempt(state, cxIn, assessmentId, mode, minutes, now, newId) {
    var cx = contextOf(cxIn);
    var assessment = cx.assessments[assessmentId];
    if (!assessment) return { ok: false, reason: 'unknown_assessment' };
    if (mode !== 'timed' && mode !== 'practice') return { ok: false, reason: 'invalid_mode' };
    var rec = reconcileAttempts(state, now);
    var current = inProgressFor(state, assessmentId);
    if (current) return { ok: false, reason: 'in_progress', attempt: current, expired: rec.expired };
    var duration = null;
    if (mode === 'timed') {
      var other = activeTimed(state);
      if (other) return { ok: false, reason: 'timed_elsewhere', attempt: other, expired: rec.expired };
      duration = parseDurationMinutes(minutes);
      if (duration === null) return { ok: false, reason: 'duration_invalid', expired: rec.expired };
    }
    if (state.assessment_attempts.length >= LIMITS.assessmentAttempts) return { ok: false, reason: 'limit' };
    var attempt = {
      attempt_id: (newId || newRecordId)('a'),
      assessment_id: assessmentId,
      mode: mode,
      status: 'in_progress',
      started_at_ms: now,
      duration_seconds: mode === 'timed' ? duration * 60 : null,
      deadline_ms: mode === 'timed' ? now + duration * 60000 : null,
      completed_at_ms: null,
      task_order: assessment.task_ids.slice(),
      answers: dict(),
      support_used: dict(),
      timing_status: mode === 'timed' ? 'normal' : 'not_applicable'
    };
    state.assessment_attempts.push(attempt);
    return { ok: true, attempt: attempt, expired: rec.expired };
  }

  // Answer update. Expiry is checked first and takes priority.
  function updateAttemptAnswer(state, cxIn, attemptId, taskId, answer, now) {
    var cx = contextOf(cxIn);
    var attempt = findAssessmentAttempt(state, attemptId);
    if (!attempt) return { ok: false, reason: 'not_found' };
    if (attempt.status !== 'in_progress') return { ok: false, reason: 'terminal', attempt: attempt };
    if (isOverdue(attempt, now)) {
      expireAttempt(attempt);
      return { ok: false, reason: 'expired', attempt: attempt, expired: true };
    }
    if (!contains(attempt.task_order, taskId)) return { ok: false, reason: 'unknown_task' };
    var task = cx.tasks[taskId];
    var problem = answerProblem(task, answer);
    if (problem) return { ok: false, reason: 'invalid_answer', detail: problem };
    attempt.answers[taskId] = cleanAnswer(task, answer, '');
    return { ok: true, attempt: attempt };
  }

  function recordAttemptSupport(state, cxIn, attemptId, taskId, ref, now) {
    var cx = contextOf(cxIn);
    var attempt = findAssessmentAttempt(state, attemptId);
    if (!attempt || attempt.status !== 'in_progress') return { ok: false, reason: 'not_in_progress' };
    if (attempt.mode !== 'practice') {
      if (isOverdue(attempt, now)) expireAttempt(attempt);
      return { ok: false, reason: 'timed' };
    }
    if (!contains(attempt.task_order, taskId)) return { ok: false, reason: 'unknown_task' };
    var list = attempt.support_used[taskId] ? attempt.support_used[taskId].slice() : [];
    if (hasSupport(list, ref)) return { ok: true, attempt: attempt, changed: false };
    list.push(ref);
    try {
      attempt.support_used[taskId] = cleanSupportList(cx.tasks[taskId], list, '', false);
    } catch (e) {
      if (e instanceof Reject) return { ok: false, reason: 'invalid_support' };
      throw e;
    }
    return { ok: true, attempt: attempt, changed: true };
  }

  function finishAttempt(state, attemptId, now, status) {
    var attempt = findAssessmentAttempt(state, attemptId);
    if (!attempt) return { ok: false, reason: 'not_found' };
    if (attempt.status !== 'in_progress') return { ok: true, changed: false, attempt: attempt };
    if (isOverdue(attempt, now)) {
      expireAttempt(attempt);
      return { ok: true, changed: true, attempt: attempt };
    }
    if (attempt.mode === 'timed' && now < attempt.started_at_ms) attempt.timing_status = 'unreliable';
    attempt.status = status;
    attempt.completed_at_ms = Math.max(now, attempt.started_at_ms);
    return { ok: true, changed: true, attempt: attempt };
  }

  function submitAttempt(state, cxIn, attemptId, now) {
    return finishAttempt(state, attemptId, now, 'submitted');
  }

  function abandonAttempt(state, cxIn, attemptId, now) {
    return finishAttempt(state, attemptId, now, 'abandoned');
  }

  // ------------------------------------------------------------------ untimed task attempts

  function taskAttemptsFor(state, taskId) {
    return state.task_attempts.filter(function (a) {
      return a.task_id === taskId;
    });
  }

  function latestTaskAttempt(state, taskId) {
    for (var i = state.task_attempts.length - 1; i >= 0; i--) {
      if (state.task_attempts[i].task_id === taskId) return state.task_attempts[i];
    }
    return null;
  }

  function findTaskAttempt(state, attemptId) {
    for (var i = 0; i < state.task_attempts.length; i++) {
      if (state.task_attempts[i].attempt_id === attemptId) return state.task_attempts[i];
    }
    return null;
  }

  function newDraft(state, task, answer, support, now, newId) {
    if (state.task_attempts.length >= LIMITS.taskAttempts) return null;
    var draft = {
      attempt_id: (newId || newRecordId)('a'),
      task_id: task.id,
      created_at_ms: now,
      updated_at_ms: now,
      answer: answer,
      support_used: support,
      status: 'draft'
    };
    state.task_attempts.push(draft);
    return draft;
  }

  function untimedTask(cx, taskId) {
    var task = cx.tasks[taskId];
    if (!task) return { error: 'unknown_task' };
    if (isExamRole(task.role)) return { error: 'exam_task' };
    return { task: task };
  }

  // Record raw input on the current draft, creating the draft on first input.
  function setTaskAnswer(state, cxIn, taskId, answer, now, newId) {
    var cx = contextOf(cxIn);
    var t = untimedTask(cx, taskId);
    if (t.error) return { ok: false, reason: t.error };
    var problem = answerProblem(t.task, answer);
    if (problem) return { ok: false, reason: 'invalid_answer', detail: problem };
    var clean = cleanAnswer(t.task, answer, '');
    var latest = latestTaskAttempt(state, taskId);
    if (latest && latest.status === 'draft') {
      latest.answer = clean;
      latest.updated_at_ms = Math.max(now, latest.created_at_ms);
      return { ok: true, attempt: latest, created: false };
    }
    var draft = newDraft(state, t.task, clean, [], now, newId);
    if (!draft) return { ok: false, reason: 'limit' };
    return { ok: true, attempt: draft, created: true };
  }

  // Check answer: automatic tasks only. An open answer is never handed in; it stays one editable draft. An empty
  // answer is not finalized.
  function finalizeTaskAttempt(state, cxIn, taskId, now) {
    var cx = contextOf(cxIn);
    var t = untimedTask(cx, taskId);
    if (t.error) return { ok: false, reason: t.error };
    if (isManual(t.task)) return { ok: false, reason: 'open_answer' };
    var latest = latestTaskAttempt(state, taskId);
    if (!latest || latest.status !== 'draft') return { ok: false, reason: 'no_draft' };
    if (isAnswerEmpty(t.task, latest.answer)) return { ok: false, reason: 'empty', grade: gradeTask(t.task, latest.answer) };
    latest.status = 'finalized';
    latest.updated_at_ms = Math.max(now, latest.created_at_ms);
    return { ok: true, attempt: latest, grade: gradeTask(t.task, latest.answer) };
  }

  // Retry: an empty draft. An open answer has nothing to retry.
  function retryTask(state, cxIn, taskId, now, newId) {
    var cx = contextOf(cxIn);
    var t = untimedTask(cx, taskId);
    if (t.error) return { ok: false, reason: t.error };
    var latest = latestTaskAttempt(state, taskId);
    if (!latest || latest.status !== 'finalized') return { ok: false, reason: 'not_finalized' };
    var draft = newDraft(state, t.task, emptyAnswer(t.task), [], now, newId);
    if (!draft) return { ok: false, reason: 'limit' };
    return { ok: true, attempt: draft };
  }

  // A reveal is recorded on the current draft; after a finalized attempt (or with no
  // attempt) it starts a new draft that carries the support.
  function recordTaskSupport(state, cxIn, taskId, ref, now, newId) {
    var cx = contextOf(cxIn);
    var t = untimedTask(cx, taskId);
    if (t.error) return { ok: false, reason: t.error };
    try {
      cleanSupportList(t.task, [ref], '', false);
    } catch (e) {
      if (e instanceof Reject) return { ok: false, reason: 'invalid_support' };
      throw e;
    }
    var latest = latestTaskAttempt(state, taskId);
    if (latest && latest.status === 'draft') {
      if (hasSupport(latest.support_used, ref)) return { ok: true, attempt: latest, created: false, changed: false };
      latest.support_used.push(ref.type === 'hint' ? { type: 'hint', index: ref.index } : { type: 'solution' });
      latest.updated_at_ms = Math.max(now, latest.created_at_ms);
      return { ok: true, attempt: latest, created: false, changed: true };
    }
    var support = [ref.type === 'hint' ? { type: 'hint', index: ref.index } : { type: 'solution' }];
    var draft = newDraft(state, t.task, emptyAnswer(t.task), support, now, newId);
    if (!draft) return { ok: false, reason: 'limit' };
    return { ok: true, attempt: draft, created: true, changed: true };
  }

  // ------------------------------------------------------------------ project notes

  function updateProjectNotes(state, cxIn, patch, now) {
    var cx = contextOf(cxIn);
    if (cx.mode !== 'project') return { ok: false, reason: 'not_project' };
    if (patch.project_title !== undefined && cpLength(patch.project_title) > LIMITS.projectTitle) return { ok: false, reason: 'over_limit' };
    if (patch.planning_notes !== undefined && cpLength(patch.planning_notes) > LIMITS.projectNotes) return { ok: false, reason: 'over_limit' };
    if (!state.project_notes) state.project_notes = { project_title: '', planning_notes: '', updated_at_ms: null };
    if (patch.project_title !== undefined) state.project_notes.project_title = patch.project_title;
    if (patch.planning_notes !== undefined) state.project_notes.planning_notes = patch.planning_notes;
    state.project_notes.updated_at_ms = now;
    return { ok: true };
  }

  // ------------------------------------------------------------------ summaries and progress

  // unanswered and invalid count objective (automatic) items only; an open question
  // without an answer is counted in manual_unanswered, and one with an answer in manual_answered.
  function summarizeAttempt(courseOrContext, attempt) {
    var cx = contextOf(courseOrContext);
    var s = {
      results: [],
      auto_earned: 0,
      auto_available: 0,
      auto_count: 0,
      manual_count: 0,
      correct: 0,
      incorrect: 0,
      unanswered: 0,
      invalid: 0,
      manual_unanswered: 0,
      manual_answered: 0
    };
    attempt.task_order.forEach(function (taskId, i) {
      var task = cx.tasks[taskId];
      var ans = own(attempt.answers, taskId) ? attempt.answers[taskId] : null;
      var g = gradeTask(task, ans);
      s.results.push({ task_id: taskId, n: i + 1, result: g.result, points: g.points, max_points: g.max_points, automatic: g.automatic });
      if (g.automatic) {
        s.auto_count++;
        s.auto_available += g.max_points;
        s.auto_earned += g.points;
        if (g.result === 'correct') s.correct++;
        else if (g.result === 'incorrect') s.incorrect++;
        else if (g.result === 'unanswered') s.unanswered++;
        else if (g.result === 'invalid') s.invalid++;
      } else {
        s.manual_count++;
        if (g.result === 'unanswered') s.manual_unanswered++;
        else s.manual_answered++;
      }
    });
    return s;
  }

  // Finished work items per task: checked answers and written open answers of untimed tasks, and answered tasks
  // of submitted or expired assessment attempts.
  function finishedWork(state, cx) {
    var items = [];
    state.task_attempts.forEach(function (a) {
      var task = cx.tasks[a.task_id];
      if (isManual(task) ? !isAnswerEmpty(task, a.answer) : a.status === 'finalized') {
        items.push({ task_id: a.task_id, attempt_id: a.attempt_id, answer: a.answer });
      }
    });
    state.assessment_attempts.forEach(function (a) {
      if (a.status !== 'submitted' && a.status !== 'expired') return;
      a.task_order.forEach(function (tid) {
        var ans = own(a.answers, tid) ? a.answers[tid] : null;
        if (!isAnswerEmpty(cx.tasks[tid], ans)) items.push({ task_id: tid, attempt_id: a.attempt_id, answer: ans });
      });
    });
    return items;
  }

  // The kind of list that gives each task its home, the place where the guide shows it (the same
  // rule as studykit/placement.py): the first list in this walk that names the task. For each module in order: recall_task_ids
  // ('recall'), each theory section's microcheck_task_ids ('microcheck'), the application_task_ids that are in
  // no assessment ('application'), the tasks of the module exams it lists ('assessment'; an exam listed by
  // several modules is placed with the first); then the project brief's milestone_task_ids ('milestone') and
  // supplemental_task_ids ('supplemental'); then the final exams in assessments order ('assessment'). A task in
  // no list has none.
  function homeKinds(course) {
    var kinds = dict();
    function ids(list) {
      return Array.isArray(list) ? list : [];
    }
    function place(kind, list) {
      ids(list).forEach(function (tid) {
        if (typeof tid === 'string' && !own(kinds, tid)) kinds[tid] = kind;
      });
    }
    var assessments = dict();
    var assessmentOrder = [];
    var inAssessment = dict();
    ids(course.assessments).forEach(function (a) {
      if (!isPlainObject(a)) return;
      if (typeof a.id === 'string' && !own(assessments, a.id)) {
        assessments[a.id] = a;
        assessmentOrder.push(a.id);
      }
      ids(a.task_ids).forEach(function (tid) {
        if (typeof tid === 'string') inAssessment[tid] = true;
      });
    });
    var examModule = dict();
    ids(course.modules).forEach(function (m, mi) {
      if (!isPlainObject(m)) return;
      place('recall', m.recall_task_ids);
      ids(m.theory_sections).forEach(function (s) {
        if (isPlainObject(s)) place('microcheck', s.microcheck_task_ids);
      });
      place('application', ids(m.application_task_ids).filter(function (tid) {
        return !own(inAssessment, tid);
      }));
      ids(m.assessment_ids).forEach(function (aid) {
        var a = typeof aid === 'string' && own(assessments, aid) ? assessments[aid] : null;
        if (!a || a.kind !== 'module_exam') return;
        if (!own(examModule, aid)) examModule[aid] = mi;
        if (examModule[aid] === mi) place('assessment', a.task_ids);
      });
    });
    var brief = isPlainObject(course.project_brief) ? course.project_brief : null;
    if (brief) {
      place('milestone', brief.milestone_task_ids);
      place('supplemental', brief.supplemental_task_ids);
    }
    assessmentOrder.forEach(function (aid) {
      if (assessments[aid].kind === 'final_exam') place('assessment', assessments[aid].task_ids);
    });
    return kinds;
  }

  // Task groups of the progress panel: the review tasks repeat earlier work, so they do not belong
  // to the main path. review holds the tasks labelled task_review (home in a module's recall block) and main
  // every other task. A task listed in the project brief is labelled as a milestone or project task wherever
  // its home is, so it stays in main. The home decides, not the role: a recall block also takes tasks with role
  // microcheck or application.
  function progressGroups(cx) {
    var kinds = homeKinds(cx.course);
    var brief = isPlainObject(cx.course.project_brief) ? cx.course.project_brief : {};
    var projectLabel = dict();
    [brief.milestone_task_ids, brief.supplemental_task_ids].forEach(function (list) {
      (Array.isArray(list) ? list : []).forEach(function (tid) {
        if (typeof tid === 'string') projectLabel[tid] = true;
      });
    });
    var groups = { main: [], review: [] };
    cx.taskOrder.forEach(function (tid) {
      var kind = own(kinds, tid) && !own(projectLabel, tid) ? kinds[tid] : null;
      if (kind === 'recall') groups.review.push(tid);
      else groups.main.push(tid);
    });
    return groups;
  }

  function progressSummary(state, cxIn) {
    var cx = contextOf(cxIn);
    var groups = progressGroups(cx);
    var out = {
      tasks_total: groups.main.length,
      tasks_done: 0,
      review_total: groups.review.length,
      review_done: 0
    };
    var work = finishedWork(state, cx);
    var doneTasks = dict();
    work.forEach(function (w) {
      doneTasks[w.task_id] = true;
    });
    function finished(ids) {
      return ids.filter(function (tid) {
        return doneTasks[tid];
      }).length;
    }
    out.tasks_done = finished(groups.main);
    out.review_done = finished(groups.review);
    return out;
  }

  // ------------------------------------------------------------------ feedback report

  // Backtick fence one longer than the longest backtick run in the text (minimum 3).
  function fence(text) {
    var s = String(text);
    var longest = 0;
    var re = /`+/g;
    var m;
    while ((m = re.exec(s)) !== null) if (m[0].length > longest) longest = m[0].length;
    var f = new Array(Math.max(3, longest + 1) + 1).join('`');
    return f + 'text\n' + s + (s.length && s.charAt(s.length - 1) === '\n' ? '' : '\n') + f;
  }

  // CommonMark line endings are LF, CR and CRLF; a lone CR also starts a new line.
  function mdCell(text) {
    return String(text).replace(/\\/g, '\\\\').replace(/\|/g, '\\|').replace(/\r\n|[\r\n]/g, ' ');
  }

  function mdInline(text) {
    return String(text).replace(/\r\n|[\r\n]/g, ' ');
  }

  // Learner text inside a line: a code span whose backtick run is one longer than the
  // longest run in the text, padded with a space when the text starts or ends with a backtick
  // or a space, so the text can neither close the span nor be read as Markdown.
  function inlineCode(text) {
    var s = mdInline(text);
    var longest = 0;
    var re = /`+/g;
    var m;
    while ((m = re.exec(s)) !== null) if (m[0].length > longest) longest = m[0].length;
    var f = new Array(longest + 2).join('`');
    var pad = /^[` ]|[` ]$/.test(s) ? ' ' : '';
    return f + pad + s + pad + f;
  }

  // Bounds of an accepted range without binary noise (0.3 - 0.1 shows as 0.2): 15 significant
  // digits, the precision a double keeps for any decimal input.
  function rangeBound(n) {
    return Number.isFinite(n) ? Number(n.toPrecision(15)) : n;
  }

  function code(id) {
    return '`' + id + '`';
  }

  // An assessment as the guide names it: the label of its kind, a colon and its title, as in the heading
  // of its section ("Module exam: Returning values"). An assessment title is only its topic and can equal
  // the title of its module, so every place that names an assessment shows the kind before the title.
  function assessmentName(L, a) {
    return L(a.kind) + ': ' + a.title;
  }

  // Items the learner can select. blocked_by is the in-progress timed assessment whose
  // answer keys the item would reveal. A task attempt names its task, the place where the guide
  // shows the task, the attempt and its status (an open answer has no attempts: only whether it is
  // answered); an assessment attempt names its assessment
  // (assessmentName), the mode, the status and the start. rc.placeOf(id), when the context has it, gives the
  // place: a recall task is shown in the module that recalls it, not in the module of its module_id. Without it,
  // or when it returns null, the item names the module title of the task's module_id.
  function listReportItems(rc) {
    var cx = contextOf(rc.context);
    var state = rc.state;
    var L = rc.labels;
    var title = rc.titleOf || function () {
      return null;
    };
    var placeOf = rc.placeOf || function () {
      return null;
    };
    var timed = activeTimed(state);
    var items = [];
    state.task_attempts.forEach(function (a) {
      var task = cx.tasks[a.task_id];
      var n = taskAttemptsFor(state, a.task_id).indexOf(a) + 1;
      var mod = cx.modules[task.module_id];
      var place = placeOf(a.task_id);
      items.push({
        key: 't:' + a.attempt_id,
        type: 'task_attempt',
        attempt_id: a.attempt_id,
        task_id: a.task_id,
        title: L.list([title(a.task_id) || a.task_id, place || (mod ? mod.title : task.module_id)].concat(
          isManual(task) ? [openStatus(L, task, a.answer)]
            : [L('attempt_n', { n: n }), L(a.status === 'draft' ? 'status_draft' : 'status_finished')])),
        blocked_by: null
      });
    });
    state.assessment_attempts.forEach(function (a) {
      var as = cx.assessments[a.assessment_id];
      items.push({
        key: 'a:' + a.attempt_id,
        type: 'assessment_attempt',
        attempt_id: a.attempt_id,
        assessment_id: a.assessment_id,
        title: L.list([assessmentName(L, as), L(a.mode === 'timed' ? 'timed_attempt' : 'practice_attempt'), L('status_' + a.status),
          L('started_at', { time: L.dateTime(a.started_at_ms) })]),
        blocked_by: timed && timed.assessment_id === a.assessment_id ? a.assessment_id : null
      });
    });
    return items;
  }

  // An open answer is written or not; it is never handed in, so it has no draft or finished state.
  function openStatus(L, task, answer) {
    return L(isAnswerEmpty(task, answer) ? 'result_unanswered' : 'status_answered');
  }

  // A copy of a report context without placeOf.
  function withoutPlaces(rc) {
    var out = {};
    Object.keys(rc).forEach(function (k) {
      if (k !== 'placeOf') out[k] = rc[k];
    });
    return out;
  }

  function supportText(L, list) {
    if (!list || !list.length) return L('support_none');
    return L('support_used', {
      list: L.list(list.map(function (r) {
        return r.type === 'hint' ? L('support_hint_n', { n: r.index + 1 }) : L('support_solution');
      }))
    });
  }

  function resultLabel(L, result) {
    switch (result) {
      case 'correct': return L('result_correct');
      case 'incorrect': return L('result_incorrect');
      case 'unanswered': return L('result_unanswered');
      case 'invalid': return L('result_invalid');
      default: return L('result_not_graded');
    }
  }

  function optionLabel(task, id) {
    var opts = (task.answer_spec && task.answer_spec.options) || [];
    for (var i = 0; i < opts.length; i++) if (opts[i].id === id) return opts[i].label_md;
    return id;
  }

  // Learner response as plain text for display and reports.
  function answerPlainText(task, ans) {
    if (!ans) return '';
    switch (ans.kind) {
      case 'single_choice':
        return ans.option_id === null ? '' : ans.option_id + ': ' + optionLabel(task, ans.option_id);
      case 'multiple_choice':
        return ans.option_ids.map(function (id) {
          return id + ': ' + optionLabel(task, id);
        }).join('\n');
      case 'numeric':
        return ans.raw;
      default:
        return ans.text;
    }
  }

  function reportBuilder(rc, now) {
    var cx = contextOf(rc.context);
    var L = rc.labels;
    var titleOf = rc.titleOf || function () {
      return null;
    };
    var out = [];
    var theoryIds = [];
    var sourceIds = [];
    function line(s) {
      out.push(s === undefined ? '' : s);
    }
    function addUnique(list, id) {
      if (id && !contains(list, id)) list.push(id);
    }
    function untrusted(text) {
      line(L('rpt_untrusted'));
      line();
      line(fence(text));
      line();
    }
    function objectivesBlock(ids, level) {
      line(level + ' ' + L('rpt_objectives'));
      line();
      ids.forEach(function (oid) {
        var o = cx.objectives[oid];
        if (!o) return;
        line('- **' + mdInline(o.title) + '** (' + code(oid) + '): ' + mdInline(o.observable_outcome));
        (o.success_criteria || []).forEach(function (c) {
          line('  - ' + mdInline(c));
        });
      });
      line();
    }
    function specDetails(task) {
      var spec = task.answer_spec || {};
      if (task.kind === 'single_choice' || task.kind === 'multiple_choice') {
        line('**' + L(task.kind === 'single_choice' ? 'choose_one' : 'select_all_that_apply') + '**');
        line();
        (spec.options || []).forEach(function (o) {
          line('- ' + code(o.id) + ': ' + mdInline(o.label_md));
        });
        line();
      } else if (task.kind === 'numeric') {
        if (spec.unit_label) line('- ' + L('unit') + ': ' + mdInline(spec.unit_label));
        line('- ' + L('numeric_help') + (spec.allow_scientific_notation ? ' ' + L('numeric_help_scientific') : ''));
        line();
      } else if (task.kind === 'code_submission') {
        line('**' + L('execution_environment') + '** (' + mdInline(spec.language) + ')');
        line();
        line(spec.execution_environment_md);
        line();
      } else if (task.kind === 'practical_evidence' && (spec.observation_fields || []).length) {
        line('**' + L('observations_heading') + '**');
        line();
        spec.observation_fields.forEach(function (f) {
          line('- ' + mdInline(f));
        });
        line();
      } else if (task.kind === 'project_milestone') {
        line('**' + L('deliverables') + '**');
        line();
        (spec.deliverables || []).forEach(function (d) {
          line('- ' + mdInline(d));
        });
        line();
      }
    }
    function responseBlock(task, ans, level) {
      line(level + ' ' + L('rpt_learner_response'));
      line();
      if (isAnswerEmpty(task, ans)) {
        line(L('no_answer_given'));
        line();
        return;
      }
      if (task.kind === 'single_choice' || task.kind === 'multiple_choice' || task.kind === 'numeric' || task.kind === 'open_response') {
        untrusted(answerPlainText(task, ans));
        return;
      }
      untrusted(ans.text);
      if (task.kind === 'code_submission' && !isBlank(ans.evidence_notes)) {
        line('**' + L('rpt_execution_notes') + '**');
        line();
        untrusted(ans.evidence_notes);
      }
      if (task.kind === 'practical_evidence') {
        observationFieldsOf(task).forEach(function (f) {
          var v = ans.observations && own(ans.observations, f) ? ans.observations[f] : '';
          if (isBlank(v)) return;
          line('**' + mdInline(f) + '**');
          line();
          untrusted(v);
        });
      }
      if (task.kind === 'project_milestone' && ans.evidence_references.length) {
        line('**' + L('rpt_evidence_references') + '**');
        line();
        untrusted(ans.evidence_references.join('\n'));
      }
    }
    function expectedBlock(task, level) {
      line(level + ' ' + L('rpt_expected'));
      line();
      var g = task.grading || {};
      if (g.method === 'automatic') {
        var rule = g.rule || {};
        if (rule.type === 'single_choice') {
          line(L('correct_answer', { answer: code(rule.correct_option_id) + ' ' + mdInline(optionLabel(task, rule.correct_option_id)) }));
        } else if (rule.type === 'multiple_choice') {
          line(L('correct_answers', {
            answers: L.list(rule.correct_option_ids.map(function (id) {
              return code(id) + ' ' + mdInline(optionLabel(task, id));
            }))
          }));
        } else if (rule.type === 'numeric') {
          // Same wording as the guide's answer key: value and range carry the unit.
          var unitLabel = task.answer_spec && task.answer_spec.unit_label;
          var unit = unitLabel ? ' ' + mdInline(unitLabel) : '';
          line(L('expected_value', { value: L.exact(rule.expected) + unit }));
          var tol = numericTolerance(rule);
          if (tol > 0) {
            line();
            line(L('accepted_range', {
              low: L.exact(rangeBound(rule.expected - tol)) + unit,
              high: L.exact(rangeBound(rule.expected + tol)) + unit
            }));
          }
        }
        line();
      } else if (g.rubric) {
        line('**' + L('rubric') + '**');
        line();
        line('| ' + [L('rubric_criterion'), L('level_needs_work'), L('level_meets_goal'), L('level_extends_goal')].map(mdCell).join(' | ') + ' |');
        line('| --- | --- | --- | --- |');
        g.rubric.criteria.forEach(function (c) {
          line('| ' + [c.description + ' (' + c.id + ')', c.needs_work, c.meets_goal, c.extends_goal].map(mdCell).join(' | ') + ' |');
        });
        line();
      }
      line('**' + L('solution') + '**');
      line();
      line(task.solution_md);
      line();
    }
    function missingBlock(task, ans, level) {
      line(level + ' ' + L('rpt_missing'));
      line();
      var any = false;
      if (task.kind === 'code_submission' && (!ans || isBlank(ans.evidence_notes))) {
        line('- ' + L('rpt_missing_execution'));
        any = true;
      }
      if (task.kind === 'project_milestone' && ans && ans.evidence_references.length) {
        // The references are learner text: each one is an escaped code span.
        line('- ' + L('rpt_missing_files', { items: L.list(ans.evidence_references.map(inlineCode)) }));
        any = true;
      }
      if (task.kind === 'practical_evidence') {
        var empty = observationFieldsOf(task).filter(function (f) {
          return !ans || !ans.observations || !own(ans.observations, f) || isBlank(ans.observations[f]);
        });
        if (empty.length) {
          line('- ' + L('rpt_missing_observations', { fields: L.list(empty.map(mdInline)) }));
          any = true;
        }
      }
      if (!any) line(L('rpt_missing_none'));
      line();
    }
    function contextRefs(task) {
      var ids = task.theory_section_ids || [];
      ids.forEach(function (id) {
        addUnique(theoryIds, id);
        var sec = cx.sections[id];
        (sec && sec.source_ids || []).forEach(function (s) {
          addUnique(sourceIds, s);
        });
      });
      (task.source_ids || []).forEach(function (s) {
        addUnique(sourceIds, s);
      });
      if (ids.length) {
        line('- ' + L('rpt_theory') + ': ' + ids.map(code).join(L.raw('list_separator')));
        line();
      }
    }
    function taskSection(task, ans, opts) {
      line('### ' + mdInline(titleOf(task.id) || task.id) + ' (' + code(task.id) + ')');
      line();
      var mod = cx.modules[task.module_id];
      line('- ' + L('rpt_module') + ': ' + mdInline(mod ? mod.title : task.module_id) + ' (' + code(task.module_id) + ')');
      line();
      objectivesBlock(task.objective_ids || [], '####');
      line('#### ' + L('rpt_task'));
      line();
      line(task.prompt_md);
      line();
      line('**' + L('rpt_response_instructions') + '**');
      line();
      line(task.response_instructions_md);
      line();
      specDetails(task);
      responseBlock(task, ans, '####');
      line('#### ' + L('rpt_support'));
      line();
      line(opts.supportText);
      line();
      if (opts.showKey) expectedBlock(task, '####');
      line('#### ' + L('rpt_result'));
      line();
      var g = gradeTask(task, ans);
      if (g.automatic) line(L('rpt_automatic_result', { result: resultLabel(L, g.result) }));
      else if (g.result === 'unanswered') line(L('result_unanswered'));
      else line(L('rpt_manual_pending'));
      line();
      missingBlock(task, ans, '####');
      contextRefs(task);
    }
    function header(title) {
      var m = cx.course.metadata || {};
      line('# ' + L('rpt_title'));
      line();
      line(L('rpt_reviewer_note'));
      line();
      line('- ' + L('rpt_course') + ': ' + mdInline(m.title || ''));
      line('- ' + L('rpt_course_id') + ': ' + code(cx.identity.course_id));
      line('- ' + L('rpt_revision') + ': ' + cx.identity.course_revision);
      line('- ' + L('rpt_content_hash') + ': ' + code(cx.identity.content_hash));
      line('- ' + L('rpt_language') + ': ' + (m.language || ''));
      line('- ' + L('rpt_created') + ': ' + L.dateTime(now));
      line();
      line(L('rpt_attachment_hint'));
      line();
      if (title) {
        line('## ' + title);
        line();
      }
    }
    return {
      out: out,
      line: line,
      header: header,
      taskSection: taskSection,
      objectivesBlock: objectivesBlock,
      untrusted: untrusted,
      contextRefs: contextRefs,
      theoryIds: theoryIds,
      sourceIds: sourceIds,
      addUnique: addUnique
    };
  }

  function sourceLine(L, s) {
    var parts = ['**' + mdInline(s.title) + '** (' + code(s.id) + ')'];
    if (s.publisher_or_author) parts.push(mdInline(s.publisher_or_author));
    if (s.url) parts.push('<' + s.url + '>');
    if (s.file_name) parts.push(L('source_file', { name: mdInline(s.file_name) }));
    if (s.locator) parts.push(L('source_locator', { locator: mdInline(s.locator) }));
    if (s.version) parts.push(L('source_version', { version: mdInline(s.version) }));
    if (s.published_or_updated) parts.push(L('source_published', { date: mdInline(s.published_or_updated) }));
    if (s.accessed_on) parts.push(L('source_accessed', { date: s.accessed_on }));
    // The report is read by a reviewer, so a source the learner provided is not 'provided by you' there.
    var status = { consulted: 'source_status_consulted', provided: 'rpt_source_status_provided', optional_unverified: 'source_status_optional' }[s.status];
    if (status) parts.push(L(status));
    if (s.use_note) parts.push(mdInline(s.use_note));
    return '- ' + parts.join('. ');
  }

  // selection: {whole_course: boolean, keys: [item keys]}. Returns {ok, text, included,
  // excluded} or {ok: false, reason: 'nothing_selected' | 'blocked' | 'no_work', blocked}.
  function buildReport(rc, selection, now) {
    var cx = contextOf(rc.context);
    var L = rc.labels;
    var state = rc.state;
    // The report text keeps its item titles with the module title of the task, which its sections also name
    // (rpt_module); the place (rc.placeOf) is for the learner's item list only.
    var all = listReportItems(withoutPlaces(rc));
    var sel = selection || {};
    var whole = sel.whole_course === true;
    var keys = Array.isArray(sel.keys) ? sel.keys : [];
    var chosen = whole ? all : all.filter(function (it) {
      return contains(keys, it.key);
    });
    var blocked = chosen.filter(function (it) {
      return it.blocked_by;
    });
    if (!whole && blocked.length) return { ok: false, reason: 'blocked', blocked: blocked };
    var included = chosen.filter(function (it) {
      return !it.blocked_by;
    });
    if (!included.length) {
      // Only items of a running timed attempt were chosen: say when the report becomes available.
      if (blocked.length) return { ok: false, reason: 'blocked', blocked: blocked };
      return { ok: false, reason: whole || !keys.length && !all.length ? 'no_work' : 'nothing_selected', blocked: blocked };
    }
    var b = reportBuilder(rc, now);
    var line = b.line;
    b.header(whole ? L('rpt_whole_course') : null);
    line('## ' + L('rpt_summary'));
    line();
    included.forEach(function (it, i) {
      line((i + 1) + '. ' + mdInline(it.title));
    });
    line();
    blocked.forEach(function (it) {
      var as = cx.assessments[it.blocked_by];
      line('- ' + L('report_excluded_timed', { title: mdInline(as ? assessmentName(L, as) : it.blocked_by) }));
    });
    if (blocked.length) line();
    if (whole) {
      line('## ' + L('objectives'));
      line();
      cx.objectiveOrder.forEach(function (oid) {
        var o = cx.objectives[oid];
        line('- **' + mdInline(o.title) + '** (' + code(oid) + '): ' + mdInline(o.observable_outcome));
      });
      line();
    }
    included.forEach(function (it, i) {
      line('## ' + L('rpt_item', { n: i + 1, title: mdInline(it.title) }));
      line();
      if (it.type === 'task_attempt') {
        var a = findTaskAttempt(state, it.attempt_id);
        var task = cx.tasks[a.task_id];
        line('- ' + L('rpt_attempt_kind') + ': ' + L('rpt_kind_untimed_task'));
        line('- ' + L('rpt_status') + ': ' + (isManual(task) ? openStatus(L, task, a.answer)
          : a.status === 'draft' ? L('status_draft') + ' (' + L('rpt_partial') + ')' : L('status_finished')));
        line();
        b.taskSection(task, a.answer, { supportText: supportText(L, a.support_used), showKey: true });
      } else {
        var at = findAssessmentAttempt(state, it.attempt_id);
        var as = cx.assessments[at.assessment_id];
        var sum = summarizeAttempt(cx, at);
        line('- ' + L('rpt_attempt_kind') + ': ' + L(at.mode === 'timed' ? 'rpt_kind_timed' : 'rpt_kind_practice') + ' (' + code(as.id) + ')');
        line('- ' + L('rpt_status') + ': ' + L('status_' + at.status) + (at.status === 'in_progress' ? ' (' + L('rpt_partial') + ')' : ''));
        line('- ' + L('started_at', { time: L.dateTime(at.started_at_ms) }));
        if (at.completed_at_ms !== null) line('- ' + L('finished_at', { time: L.dateTime(at.completed_at_ms) }));
        if (at.timing_status === 'unreliable') line('- ' + L('timing_unreliable'));
        line();
        line('### ' + L('results'));
        line();
        if (sum.auto_count) line('- ' + L('objective_subtotal', { correct: L.num(sum.correct), total: L.num(sum.auto_count) }));
        line('- ' + L('unanswered_invalid_count', { unanswered: sum.unanswered, invalid: sum.invalid }));
        if (sum.manual_count) line('- ' + L('open_answers_count', { n: sum.manual_answered }));
        line('- ' + L('not_overall_grade'));
        line();
        at.task_order.forEach(function (tid) {
          var t = cx.tasks[tid];
          var ans = own(at.answers, tid) ? at.answers[tid] : null;
          var sup = at.mode === 'practice' ? supportText(L, at.support_used[tid] || []) : L('support_none');
          b.taskSection(t, ans, { supportText: sup, showKey: true });
        });
      }
    });
    if (b.theoryIds.length) {
      line('## ' + L('rpt_theory'));
      line();
      b.theoryIds.forEach(function (id) {
        var sec = cx.sections[id];
        if (!sec) return;
        line('### ' + mdInline(sec.title) + ' (' + code(id) + ')');
        line();
        line(sec.body_md);
        line();
      });
    }
    if (b.sourceIds.length) {
      line('## ' + L('sources'));
      line();
      b.sourceIds.forEach(function (id) {
        if (cx.sources[id]) line(sourceLine(L, cx.sources[id]));
      });
      line();
    }
    return { ok: true, text: b.out.join('\n'), included: included, excluded: blocked };
  }

  // ------------------------------------------------------------------ browser storage

  function storageKey(identity) {
    return 'study:1:' + identity.course_id + ':' + identity.content_hash;
  }

  // backend: localStorage-like object whose methods may throw. clock: () => epoch ms.
  // One serialized envelope per key. Every read and write catches errors.
  function createStore(backend, key, clock) {
    var store = {
      key: key,
      available: false,
      snapshot: null,
      corruptRaw: null,
      conflict: false
    };
    store.probe = function () {
      store.available = false;
      if (!backend) return false;
      var probeKey = key + ':probe';
      try {
        backend.setItem(probeKey, '1');
        var ok = backend.getItem(probeKey) === '1';
        backend.removeItem(probeKey);
        store.available = ok;
      } catch (e) {
        store.available = false;
      }
      return store.available;
    };
    store.read = function () {
      if (!store.available) return { ok: false, reason: 'unavailable' };
      try {
        var v = backend.getItem(key);
        return { ok: true, text: typeof v === 'string' ? v : null };
      } catch (e) {
        return { ok: false, reason: 'failed' };
      }
    };
    // Remember the stored text as the last loaded snapshot.
    store.adopt = function (text) {
      store.snapshot = text;
      store.conflict = false;
    };
    store.setCorrupt = function (raw) {
      store.corruptRaw = raw;
      store.snapshot = raw;
    };
    store.releaseCorrupt = function () {
      store.corruptRaw = null;
    };
    store.discardStored = function () {
      if (!store.available) return false;
      try {
        backend.removeItem(key);
        store.snapshot = null;
        store.corruptRaw = null;
        store.conflict = false;
        return true;
      } catch (e) {
        return false;
      }
    };
    // Conflict check against the last loaded or written snapshot, then write.
    store.write = function (text, force) {
      if (!store.available) return { ok: false, reason: 'unavailable' };
      if (store.corruptRaw !== null) return { ok: false, reason: 'corrupt' };
      try {
        var current = backend.getItem(key);
        if (current === undefined) current = null;
        if (!force && current !== store.snapshot) {
          store.conflict = true;
          return { ok: false, reason: 'conflict', current: current };
        }
        backend.setItem(key, text);
        store.snapshot = text;
        store.conflict = false;
        return { ok: true, saved_at: clock() };
      } catch (e) {
        return { ok: false, reason: 'failed', error: String(e && e.name || e) };
      }
    };
    // Storage event or lifecycle check: true when another tab changed the stored value.
    store.checkExternal = function (newValue) {
      if (!store.available) return false;
      var v = newValue;
      if (v === undefined) {
        try {
          v = backend.getItem(key);
        } catch (e) {
          return false;
        }
      }
      if (v === undefined) v = null;
      if (v !== store.snapshot) {
        store.conflict = true;
        return true;
      }
      return false;
    };
    return store;
  }

  // Honest status: 'saved_at' only after a successful write, 'saved' only after loading
  // the stored envelope that equals the working state.
  function createPersistence(store, clock) {
    var p = {
      status: { code: store.available ? 'not_saved_yet' : 'unavailable', time: null },
      dirty: false,
      lastResult: null
    };
    function refresh() {
      if (!store.available) p.status = { code: 'unavailable', time: null };
      else if (store.corruptRaw !== null) p.status = { code: 'corrupt', time: null };
      else if (store.conflict) p.status = { code: 'conflict', time: null };
    }
    p.loaded = function () {
      p.status = { code: 'saved', time: null };
      refresh();
    };
    p.markDirty = function () {
      p.dirty = true;
      if (store.available && store.corruptRaw === null && !store.conflict && p.status.code !== 'write_failed') {
        p.status = { code: 'pending', time: null };
      }
      refresh();
    };
    p.save = function (text, force) {
      var r = store.write(text, force);
      p.lastResult = r;
      if (r.ok) {
        p.dirty = false;
        p.status = { code: 'saved_at', time: r.saved_at };
      } else if (r.reason === 'failed') {
        p.status = { code: 'write_failed', time: null };
      }
      refresh();
      return r;
    };
    p.refresh = function () {
      refresh();
      if (store.available && store.corruptRaw === null && !store.conflict && p.status.code === 'conflict') {
        p.status = { code: p.dirty ? 'pending' : 'not_saved_yet', time: null };
      }
      return p.status;
    };
    return p;
  }

  function statusText(L, status) {
    switch (status.code) {
      case 'saved_at': return L('storage_saved_at', { time: L.dateTime(status.time) });
      case 'saved': return L('storage_saved');
      case 'pending': return L('storage_pending');
      case 'unavailable': return L('storage_unavailable');
      case 'write_failed': return L('storage_write_failed');
      case 'conflict': return L('storage_conflict');
      case 'corrupt': return L('storage_corrupt');
      default: return L('storage_not_saved_yet');
    }
  }

  function backupFileName(identity, now) {
    return 'study-' + identity.course_id + '-r' + identity.course_revision + '-' +
      String(identity.content_hash || '').slice(0, 8) + '-' + fmtDate(now) + '.json';
  }

  function reportFileName(identity, now) {
    return 'study-feedback-' + identity.course_id + '-' + fmtDate(now) + '.md';
  }

  // Pure part of the import transaction: size limit, JSON parse, validation, identity.
  function prepareImport(text, byteSize, cx) {
    if (byteSize > LIMITS.importBytes || text.length > LIMITS.importBytes) return { ok: false, code: 'too_large' };
    var r = parseState(text, cx);
    if (!r.ok) return r;
    return { ok: true, state: r.state, summary: countSummary(r.state) };
  }

  // Final step after confirmation: reconcile overdue attempts with their original
  // deadlines. Results are always recomputed from the course, never imported.
  function finishImport(candidate, now) {
    var rec = reconcileAttempts(candidate, now);
    return { state: candidate, expired: rec.expired };
  }

  // ================================================================== DOM layer

  var PROP_ATTRS = ['checked', 'disabled', 'readOnly', 'value', 'hidden', 'multiple'];

  function startApp(win, doc) {
    var L = null;
    var cx = null;
    var state = null;
    var app = {
      store: null,
      persist: null,
      reveals: dict(),
      taskHosts: dict(),
      taskArticles: dict(),
      taskInfo: dict(),
      fieldCtl: dict(),
      overLimit: dict(),
      tbHosts: dict(),
      assessmentParts: dict(),
      reviewOpen: dict(),
      notices: dict(),
      restored: dict(),
      milestone: dict(),
      endedOverLimit: dict(),
      durationDraft: dict(),
      timerEls: dict(),
      timerbarFor: null,
      timerbarTime: null,
      starting: false,
      saveTimer: null,
      refreshTimer: null,
      clockWall: 0,
      clockMono: 0,
      revealSeq: 0,
      reportKeys: dict(),
      reportSignature: null,
      storageCode: null,
      tocMark: null,
      corruptHadAttempt: false,
      statusbarH: 0,
      statusbarObserved: false
    };

    // ---------------------------------------------------------------- helpers

    function now() {
      return Date.now();
    }

    function mono() {
      return win.performance && typeof win.performance.now === 'function' ? win.performance.now() : Date.now();
    }

    function newId(prefix) {
      return newRecordId(prefix);
    }

    function byId(id) {
      return doc.getElementById(id);
    }

    function h(tag, attrs, kids) {
      var el = doc.createElement(tag);
      if (attrs) {
        Object.keys(attrs).forEach(function (k) {
          var v = attrs[k];
          if (v === null || v === undefined || v === false) return;
          if (k === 'text') el.textContent = String(v);
          else if (k === 'class') el.className = v;
          else if (contains(PROP_ATTRS, k)) el[k] = v;
          else el.setAttribute(k, v === true ? '' : String(v));
        });
      }
      (kids || []).forEach(function (kid) {
        if (kid === null || kid === undefined) return;
        el.appendChild(typeof kid === 'string' ? doc.createTextNode(kid) : kid);
      });
      return el;
    }

    function clear(el) {
      while (el.firstChild) el.removeChild(el.firstChild);
    }

    function each(list, fn) {
      for (var i = 0; i < list.length; i++) fn(list[i], i);
    }

    function query(sel) {
      return doc.querySelector(sel);
    }

    // Render a label whose {param} placeholder becomes a DOM node (for example a link).
    function labelWithNode(key, param, node, tag, cls) {
      var marker = '\u0000';
      var params = {};
      params[param] = marker;
      var text = L(key, params);
      var parts = text.split(marker);
      var el = h(tag || 'p', { class: cls || null });
      parts.forEach(function (part, i) {
        if (part) el.appendChild(doc.createTextNode(part));
        if (i < parts.length - 1) el.appendChild(node);
      });
      return el;
    }

    // An error in a handler after start-up: the guide runs, but part of it stopped working (app_error).
    function guard(name, fn) {
      try {
        return fn();
      } catch (e) {
        showAppError(name + ': ' + (e && e.message ? e.message : String(e)), true);
        return undefined;
      }
    }

    // app_failed when the course data cannot be read at start-up; app_error when one part fails, at start-up
    // (each part starts inside guard()) or later.
    function showAppError(detail, afterStart) {
      var box = byId('_s.apperror');
      if (!box) return;
      var text = L ? L(afterStart ? 'app_error' : 'app_failed', { detail: detail }) : format(FALLBACK_APP_FAILED, { detail: detail });
      if (box.hidden || box.textContent.indexOf(text) < 0) {
        box.appendChild(h('p', { text: text }));
      }
      box.hidden = false;
    }

    function announce(text) {
      var el = byId('_s.announcer');
      if (!el) return;
      el.textContent = '';
      win.setTimeout(function () {
        el.textContent = text;
      }, 60);
    }

    function alertMessage(text) {
      var el = byId('_s.alert');
      if (!el) return;
      el.textContent = '';
      win.setTimeout(function () {
        el.textContent = text;
      }, 60);
    }

    function titleOf(id) {
      var el = byId('_h.' + id);
      var t = el ? el.textContent.replace(/\s+/g, ' ').trim() : '';
      return t || null;
    }

    // Where the guide shows a task, for the report item list. The position of its article decides: a task in a
    // module (recall, theory checks, application or module exam) gives module_n and the module title, joined with
    // a space as in the guide's module links; a final exam task the assessment's kind and title (assessmentName);
    // a task in the project brief project_brief. Null for an item that is not on the page.
    function placeOf(id) {
      var art = byId(id);
      if (!art || !art.classList.contains('task')) return null;
      var mod = art.closest('section.module[data-module-id]');
      if (mod) {
        var mid = mod.getAttribute('data-module-id');
        var i = cx.moduleOrder.indexOf(mid);
        return i < 0 ? null : L('module_n', { n: i + 1 }) + ' ' + cx.modules[mid].title;
      }
      var exam = art.closest('section.assessment[data-assessment-id]');
      if (exam) {
        var a = cx.assessments[exam.getAttribute('data-assessment-id')];
        return a ? assessmentName(L, a) : null;
      }
      return art.closest('section.project') ? L('project_brief') : null;
    }

    function focusEl(el) {
      if (!el) return;
      if (!el.hasAttribute('tabindex') && !/^(A|BUTTON|INPUT|TEXTAREA|SELECT)$/.test(el.tagName)) el.setAttribute('tabindex', '-1');
      try {
        el.focus();
      } catch (e) {
        /* focus is best effort */
      }
    }

    // ---------------------------------------------------------------- saving

    function showStatus() {
      var st = app.persist.status;
      var text = statusText(L, st);
      var el = byId('_s.status');
      if (el && el.textContent !== text) el.textContent = text;
      var link = byId('_s.statuslink');
      if (link) link.hidden = !contains(['unavailable', 'write_failed', 'conflict', 'corrupt'], st.code);
      guard('storage', renderStoragePanel);
    }

    function scheduleSave() {
      app.persist.markDirty();
      showStatus();
      if (app.saveTimer) win.clearTimeout(app.saveTimer);
      app.saveTimer = null;
      if (app.store.available) app.saveTimer = win.setTimeout(flushSave, DEBOUNCE_MS);
      scheduleRefresh();
    }

    // Returns the write result, or null when nothing was written (no change, or no storage). A
    // caller that tells the learner about saving checks result.ok.
    function flushSave() {
      if (app.saveTimer) win.clearTimeout(app.saveTimer);
      app.saveTimer = null;
      if (!app.persist.dirty || !app.store.available) return null;
      var r = app.persist.save(serialize(state, now()), false);
      showStatus();
      return r;
    }

    function forceSave() {
      if (app.saveTimer) win.clearTimeout(app.saveTimer);
      app.saveTimer = null;
      if (!app.store.available) return { ok: false, reason: 'unavailable' };
      var r = app.persist.save(serialize(state, now()), true);
      showStatus();
      return r;
    }

    function scheduleRefresh() {
      if (app.refreshTimer) return;
      app.refreshTimer = win.setTimeout(function () {
        app.refreshTimer = null;
        guard('progress', renderProgress);
        guard('report', refreshReportItems);
      }, 400);
    }

    // ---------------------------------------------------------------- reveals

    function revealText(info, open) {
      if (info.kind === 'hint') return L(open ? 'hide_hint_n' : 'show_hint_n', { n: info.index + 1 });
      if (info.kind === 'rubric') return L(open ? 'hide_rubric' : 'show_rubric');
      return L(open ? 'hide_solution' : 'show_solution');
    }

    function setReveal(info, open) {
      info.body.hidden = !open;
      info.button.setAttribute('aria-expanded', open ? 'true' : 'false');
      info.button.textContent = revealText(info, open);
    }

    function convertReveals() {
      var list = doc.querySelectorAll('details.reveal');
      each(list, function (det) {
        guard('reveal', function () {
          convertReveal(det);
        });
      });
    }

    function convertReveal(det) {
      var body = null;
      each(det.children, function (c) {
        if (!body && c.classList.contains('reveal-body')) body = c;
      });
      if (!body || !det.parentNode) return;
      var wrap = doc.createElement('div');
      wrap.className = det.className || 'reveal';
      if (!wrap.classList.contains('reveal')) wrap.classList.add('reveal');
      each(det.attributes, function (attr) {
        if (attr.name.indexOf('data-') === 0) wrap.setAttribute(attr.name, attr.value);
      });
      if (!wrap.hasAttribute('data-answer-bearing')) wrap.setAttribute('data-answer-bearing', '');
      if (!body.id) body.id = '_rv.' + (app.revealSeq++);
      var info = {
        wrap: wrap,
        body: body,
        kind: det.getAttribute('data-reveal-kind') || 'solution',
        owner: det.getAttribute('data-owner-id') || '',
        index: parseInt(det.getAttribute('data-index') || '0', 10) || 0,
        button: null
      };
      info.button = h('button', { type: 'button', class: 'reveal-toggle', 'aria-expanded': 'false', 'aria-controls': body.id });
      wrap.appendChild(info.button);
      wrap.appendChild(body);
      det.parentNode.replaceChild(wrap, det);
      setReveal(info, false);
      info.button.addEventListener('click', function () {
        guard('reveal', function () {
          onRevealClick(info);
        });
      });
      if (!app.reveals[info.owner]) app.reveals[info.owner] = [];
      app.reveals[info.owner].push(info);
    }

    function isLockedTask(taskId) {
      var art = app.taskArticles[taskId];
      return !!(art && art.classList.contains('is-locked'));
    }

    function onRevealClick(info) {
      var opening = info.body.hidden;
      if (opening) {
        if (info.wrap.hidden || isLockedTask(info.owner)) return;
        if (!recordReveal(info)) return;
      }
      setReveal(info, opening);
    }

    // Returns false when the reveal must not open (timed attempt in progress).
    function recordReveal(info) {
      var t = now();
      var task = cx.tasks[info.owner];
      if (!task) return true;
      var assessmentId = cx.taskAssessment[task.id];
      if (info.kind === 'rubric') {
        // The rubric says how the work is judged, so opening it is not support use. It starts closed so the
        // learner answers first, and it stays shut while a timed attempt of its assessment runs.
        var running = assessmentId ? inProgressFor(state, assessmentId) : null;
        return !(running && running.mode === 'timed');
      }
      var ref = info.kind === 'hint' ? { type: 'hint', index: info.index } : { type: 'solution' };
      if (assessmentId || isExamRole(task.role)) {
        var att = assessmentId ? inProgressFor(state, assessmentId) : null;
        if (!att) return true;
        if (att.mode === 'timed') return false;
        var ra = recordAttemptSupport(state, cx, att.attempt_id, task.id, ref, t);
        if (ra.ok && ra.changed) {
          scheduleSave();
          var line = app.taskInfo[task.id];
          if (line) line();
        }
        return true;
      }
      var rt = recordTaskSupport(state, cx, task.id, ref, t, newId);
      if (rt.ok && rt.changed) {
        scheduleSave();
        if (rt.created) renderTask(task.id);
        else if (app.taskInfo[task.id]) app.taskInfo[task.id]();
      }
      return true;
    }

    // ---------------------------------------------------------------- answer fields

    // check(value) returns {over, message} for custom rules; otherwise a code point limit.
    function limitField(el, countId, showCount, max, check, onChange) {
      var f = { el: el, over: false };
      f.counter = h('p', { class: 'char-count', id: countId, hidden: !showCount });
      f.error = h('p', { class: 'field-error', id: countId + '.err', hidden: true, 'aria-live': 'polite' });
      var described = el.getAttribute('aria-describedby') || '';
      el.setAttribute('aria-describedby', (described + ' ' + countId + ' ' + countId + '.err').trim());
      f.update = function () {
        var value = el.value;
        var n = cpLength(value);
        var res = check ? check(value) : { over: n > max, message: L('over_limit', { count: n, max: max }) };
        f.over = res.over;
        if (showCount) f.counter.textContent = L('character_count', { count: n, max: max });
        if (f.over) {
          f.error.textContent = res.message;
          f.error.hidden = false;
          el.setAttribute('aria-invalid', 'true');
        } else {
          f.error.textContent = '';
          f.error.hidden = true;
          el.removeAttribute('aria-invalid');
        }
        return f.over;
      };
      el.addEventListener('input', function () {
        f.update();
        if (onChange) onChange(f);
      });
      f.update();
      return f;
    }

    // Same handling as over_limit: explicit error, no commit, nothing truncated.
    function evidenceCheck(value) {
      var problem = evidenceProblem(value);
      if (!problem) return { over: false, message: '' };
      if (problem.reason === 'too_many') return { over: true, message: L('evidence_too_many', { count: problem.count, max: problem.max }) };
      return { over: true, message: L('over_limit', { count: problem.count, max: problem.max }) };
    }

    function optionLabelNode(taskId, option) {
      var art = app.taskArticles[taskId];
      var found = null;
      if (art) {
        each(art.querySelectorAll('[data-option-id]'), function (li) {
          if (!found && li.getAttribute('data-option-id') === option.id) found = li.querySelector('.option-label');
        });
      }
      if (found) return found.cloneNode(true);
      return h('span', { class: 'option-label', text: option.label_md });
    }

    function hideStaticAnswerParts(taskId) {
      var art = app.taskArticles[taskId];
      if (!art) return;
      // The observation fields too, so the field list shows once, as the inputs the app builds under its heading.
      each(art.querySelectorAll('[data-js="options-static"], .options-static, .choice-note, .numeric-note, .observation-fields'), function (el) {
        el.hidden = true;
      });
    }

    // Builds the input controls for one task. opts: {prefix, answer, readOnly, onCommit(answer), onLimit(over)}.
    function buildFields(task, opts) {
      var spec = task.answer_spec || {};
      var p = opts.prefix;
      var cur = opts.answer || emptyAnswer(task);
      var root = h('div', { class: 'answer-fields' });
      var ctl = { el: root, fields: [], inputs: [] };
      var ro = !!opts.readOnly;
      function commit() {
        if (ro) return;
        var over = ctl.fields.some(function (f) {
          return f.over;
        });
        if (opts.onLimit) opts.onLimit(over);
        if (!over) opts.onCommit(ctl.answer());
      }
      ctl.over = function () {
        return ctl.fields.some(function (f) {
          return f.over;
        });
      };
      ctl.focus = function () {
        var first = null;
        ctl.fields.forEach(function (f) {
          if (!first && f.over) first = f.el;
        });
        focusEl(first || ctl.inputs[0]);
      };
      function textArea(id, labelKeyOrText, value, rows, max, showCount, cls, check, isRawLabel) {
        var ta = h('textarea', { id: id, rows: String(rows), class: cls || 'text-input', readOnly: ro });
        ta.value = value || '';
        if (cls === 'code-input') {
          ta.setAttribute('spellcheck', 'false');
          ta.setAttribute('autocapitalize', 'off');
          ta.setAttribute('autocomplete', 'off');
        }
        root.appendChild(h('label', { for: id, text: isRawLabel ? labelKeyOrText : L(labelKeyOrText) }));
        root.appendChild(ta);
        var f = limitField(ta, id + '.count', showCount && !ro, max, check, commit);
        root.appendChild(f.counter);
        root.appendChild(f.error);
        ctl.fields.push(f);
        ctl.inputs.push(ta);
        return ta;
      }
      if (task.kind === 'single_choice' || task.kind === 'multiple_choice') {
        var multi = task.kind === 'multiple_choice';
        var fs = h('fieldset', { class: 'choice-fieldset' }, [h('legend', { text: L(multi ? 'select_all_that_apply' : 'choose_one') })]);
        var boxes = [];
        (spec.options || []).forEach(function (o, i) {
          var id = p + '.o' + i;
          var input = h('input', { type: multi ? 'checkbox' : 'radio', id: id, name: p + '.choice', value: o.id, disabled: ro });
          input.checked = multi ? contains(cur.option_ids || [], o.id) : cur.option_id === o.id;
          var label = h('label', { for: id }, [optionLabelNode(task.id, o)]);
          fs.appendChild(h('div', { class: 'choice-option' }, [input, label]));
          input.addEventListener('change', commit);
          boxes.push(input);
          ctl.inputs.push(input);
        });
        root.appendChild(fs);
        ctl.answer = function () {
          if (multi) {
            return {
              kind: 'multiple_choice',
              option_ids: boxes.filter(function (b) {
                return b.checked;
              }).map(function (b) {
                return b.value;
              })
            };
          }
          var sel = null;
          boxes.forEach(function (b) {
            if (b.checked) sel = b.value;
          });
          return { kind: 'single_choice', option_id: sel };
        };
      } else if (task.kind === 'numeric') {
        var nid = p + '.num';
        var sci = spec.allow_scientific_notation === true;
        var describedBy = nid + '.help';
        var input = h('input', {
          type: 'text', id: nid, class: 'numeric-input', inputmode: sci ? 'text' : 'decimal', autocomplete: 'off',
          spellcheck: 'false', readOnly: ro
        });
        input.value = cur.raw || '';
        var row = h('div', { class: 'numeric-row' }, [h('label', { for: nid, text: L('your_answer') }), input]);
        if (spec.unit_label) {
          row.appendChild(h('span', { class: 'unit', id: nid + '.unit', text: spec.unit_label }));
          describedBy = nid + '.unit ' + describedBy;
        }
        // While the task is unfinished, text that cannot be read as a number is shown as
        // invalid input (it is still kept and graded as invalid). The flag appears after a pause
        // in typing while the field has focus, so a half-typed number is not flagged and the line
        // never appears while the learner is clicking a button below it (no layout shift under
        // the pointer). It is cleared as soon as the text is valid or empty.
        var numStatus = null;
        if (!ro) {
          // Always present and empty while valid: a live region that appears is not announced reliably.
          numStatus = h('p', { class: 'numeric-status', id: nid + '.status', 'aria-live': 'polite' });
          describedBy += ' ' + numStatus.id;
        }
        input.setAttribute('aria-describedby', describedBy);
        root.appendChild(row);
        root.appendChild(h('p', { class: 'help', id: nid + '.help', text: L('numeric_help') + (sci ? ' ' + L('numeric_help_scientific') : '') }));
        var nf = limitField(input, nid + '.count', false, LIMITS.numericRaw, null, commit);
        if (numStatus) {
          var numTimer = null;
          var setNumStatus = function (bad) {
            var text = bad ? L('result_invalid') : '';
            if (numStatus.textContent !== text) numStatus.textContent = text;
          };
          var isBadNumber = function () {
            return parseNumeric(input.value, sci).status === 'invalid';
          };
          input.addEventListener('input', function () {
            if (numTimer) win.clearTimeout(numTimer);
            numTimer = null;
            if (!isBadNumber()) {
              setNumStatus(false);
              return;
            }
            numTimer = win.setTimeout(function () {
              numTimer = null;
              if (doc.activeElement === input && isBadNumber()) setNumStatus(true);
            }, NUMERIC_FLAG_MS);
          });
          setNumStatus(isBadNumber());
          root.appendChild(numStatus);
        }
        root.appendChild(nf.error);
        ctl.fields.push(nf);
        ctl.inputs.push(input);
        ctl.answer = function () {
          return { kind: 'numeric', raw: input.value };
        };
      } else {
        var max = maxCharsOf(task);
        var mainKey = task.kind === 'code_submission' ? 'your_code' : 'your_response';
        var main = textArea(p + '.text', mainKey, cur.text, task.kind === 'code_submission' ? 10 : 6, max, true,
          task.kind === 'code_submission' ? 'code-input' : 'text-input');
        var notes = null;
        var obsInputs = [];
        var refs = null;
        if (task.kind === 'code_submission') {
          notes = textArea(p + '.notes', 'execution_notes', cur.evidence_notes, 3, LIMITS.evidenceNotes, false, 'text-input');
        } else if (task.kind === 'practical_evidence') {
          var fields = observationFieldsOf(task);
          if (fields.length) root.appendChild(h('p', { class: 'label', text: L('observations_heading') }));
          fields.forEach(function (field, i) {
            var v = cur.observations && own(cur.observations, field) ? cur.observations[field] : '';
            obsInputs.push({ field: field, el: textArea(p + '.obs' + i, field, v, 2, LIMITS.observation, false, 'text-input', null, true) });
          });
        } else if (task.kind === 'project_milestone') {
          refs = textArea(p + '.refs', 'evidence_references', (cur.evidence_references || []).join('\n'), 4, LIMITS.evidenceItem,
            false, 'text-input', evidenceCheck);
        }
        ctl.answer = function () {
          if (task.kind === 'code_submission') return { kind: 'code_submission', text: main.value, evidence_notes: notes.value };
          if (task.kind === 'practical_evidence') {
            var obs = dict();
            obsInputs.forEach(function (o) {
              obs[o.field] = o.el.value;
            });
            return { kind: 'practical_evidence', text: main.value, observations: obs };
          }
          if (task.kind === 'project_milestone') {
            return { kind: 'project_milestone', text: main.value, evidence_references: evidenceLines(refs.value) };
          }
          return { kind: 'open_response', text: main.value };
        };
      }
      if (opts.onLimit) opts.onLimit(ctl.over());
      return ctl;
    }

    // An open answer is not checked by the guide: its result says so and points to what the learner can compare
    // it with.
    function resultNode(task, answer, id) {
      var g = gradeTask(task, answer);
      var box = h('div', { class: 'result', id: id, tabindex: '-1', 'data-result': g.result, 'data-answer-bearing': '' });
      box.appendChild(h('p', { class: 'result-text', text: resultLabel(L, g.result) }));
      if (g.result === 'not_graded') box.appendChild(h('p', { class: 'note', text: L('open_answer_note') }));
      return box;
    }

    // ---------------------------------------------------------------- untimed tasks

    // An earlier choice or number answer as one short line, chosen options by their text as the guide shows them
    // (the option IDs are for the report only).
    function answerInlineNodes(task, ans) {
      if (isAnswerEmpty(task, ans)) return [doc.createTextNode(L('no_answer_given'))];
      if (ans.kind === 'numeric') return [doc.createTextNode(ans.raw)];
      var ids = ans.kind === 'single_choice' ? [ans.option_id] : ans.option_ids;
      var opts = (task.answer_spec && task.answer_spec.options) || [];
      var out = [];
      ids.forEach(function (id, i) {
        var o = null;
        opts.forEach(function (x) {
          if (x.id === id) o = x;
        });
        if (i) out.push(doc.createTextNode(L.raw('list_separator')));
        out.push(o ? optionLabelNode(task.id, o) : doc.createTextNode(String(id)));
      });
      return out;
    }

    // Earlier attempts of a choice or number task, one row each without list numbers: the attempt and its facts,
    // then a button that shows the answer given to its right, green when the attempt was correct and red when it
    // was not. The answer key itself stays behind "Show solution", so opening an earlier answer is not support use.
    function historyNode(task, attempts) {
      var wrap = h('div', { class: 'attempt-history', 'data-answer-bearing': '' });
      wrap.appendChild(h('p', { class: 'label', text: L('attempt_history') }));
      var ul = h('ul', { class: 'history-list' });
      attempts.forEach(function (a, i) {
        var g = gradeTask(task, a.answer);
        var finalized = a.status === 'finalized';
        var facts = [L(a.status === 'draft' ? 'status_draft' : 'status_finished')];
        if (finalized) facts.push(resultLabel(L, g.result));
        facts.push(supportText(L, a.support_used));
        facts.push(L.dateTime(a.updated_at_ms));
        var detailId = '_hist.' + a.attempt_id;
        var btn = h('button', { type: 'button', class: 'btn small', 'aria-expanded': 'false', 'aria-controls': detailId, text: L('view_answer') });
        var tone = finalized && g.result === 'correct' ? ' is-correct' : finalized && (g.result === 'incorrect' || g.result === 'invalid') ? ' is-incorrect' : '';
        var detail = h('span', { class: 'history-detail' + tone, id: detailId, hidden: true }, answerInlineNodes(task, a.answer));
        btn.addEventListener('click', function () {
          var open = detail.hidden;
          detail.hidden = !open;
          btn.setAttribute('aria-expanded', open ? 'true' : 'false');
          btn.textContent = L(open ? 'hide_answer' : 'view_answer');
        });
        var head = h('p', { class: 'history-facts' }, [h('strong', { text: L('attempt_n', { n: i + 1 }) }), doc.createTextNode(L.raw('list_separator') + L.list(facts))]);
        ul.appendChild(h('li', { 'data-result': finalized ? g.result : 'draft' }, [head, h('div', { class: 'history-row' }, [btn, detail])]));
      });
      wrap.appendChild(ul);
      return wrap;
    }

    // A task with an open answer: nothing to hand in, no attempts and no self-assessment. The answer stays editable
    // and is saved as the learner writes. The learner compares it with the solution and the rubric, or takes it
    // into a feedback report.
    function renderOpenTask(task, host) {
      function written() {
        var a = latestTaskAttempt(state, task.id);
        return !!a && !isAnswerEmpty(task, a.answer);
      }
      var cur = latestTaskAttempt(state, task.id);
      var ctl = buildFields(task, {
        prefix: '_in.' + task.id,
        answer: cur ? cur.answer : null,
        readOnly: false,
        onCommit: function (answer) {
          var before = written();
          var r = setTaskAnswer(state, cx, task.id, answer, now(), newId);
          if (!r.ok) return;
          scheduleSave();
          // The progress and the report list change when an answer appears or is emptied, not with every word.
          if (r.created || before !== written()) scheduleRefresh();
        }
      });
      app.fieldCtl[task.id] = ctl;
      host.appendChild(ctl.el);
    }

    function renderTask(taskId) {
      var host = app.taskHosts[taskId];
      var task = cx.tasks[taskId];
      if (!host || !task) return;
      if (cx.taskAssessment[taskId]) {
        renderAssessment(cx.taskAssessment[taskId]);
        return;
      }
      clear(host);
      if (isManual(task)) {
        renderOpenTask(task, host);
        hideStaticAnswerParts(taskId);
        return;
      }
      var list = taskAttemptsFor(state, taskId);
      var cur = list.length ? list[list.length - 1] : null;
      var finalized = !!cur && cur.status === 'finalized';
      var prefix = '_in.' + taskId;
      var info = h('p', { class: 'attempt-line' });
      host.appendChild(info);
      function updateInfo() {
        var l = taskAttemptsFor(state, taskId);
        var c = l.length ? l[l.length - 1] : null;
        info.hidden = !c;
        info.textContent = c ? L.list([L('attempt_n', { n: l.length }), L(c.status === 'draft' ? 'status_draft' : 'status_finished'), supportText(L, c.support_used)]) : '';
      }
      updateInfo();
      app.taskInfo[taskId] = updateInfo;
      if (cur && !finalized && list.length > 1) host.appendChild(h('p', { class: 'note', text: L('retry_not_independent') }));
      var ctl = buildFields(task, {
        prefix: prefix,
        answer: cur ? cur.answer : null,
        readOnly: finalized,
        onCommit: function (answer) {
          var r = setTaskAnswer(state, cx, taskId, answer, now(), newId);
          if (r.ok) {
            scheduleSave();
            if (r.created) updateInfo();
          }
        },
        onLimit: function (over) {
          app.overLimit[taskId] = over;
        }
      });
      app.fieldCtl[taskId] = ctl;
      host.appendChild(ctl.el);
      var msg = h('p', { class: 'task-msg', 'aria-live': 'polite', hidden: true });
      var actions = h('div', { class: 'task-actions' });
      if (!finalized) {
        var check = h('button', { type: 'button', class: 'btn primary', text: L('check_answer') });
        check.addEventListener('click', function () {
          guard('task', function () {
            onFinalizeTask(taskId, msg);
          });
        });
        actions.appendChild(check);
      } else {
        var retry = h('button', { type: 'button', class: 'btn', text: L('retry') });
        retry.addEventListener('click', function () {
          guard('task', function () {
            var r = retryTask(state, cx, taskId, now(), newId);
            if (r.ok) {
              scheduleSave();
              renderTask(taskId);
              scheduleRefresh();
              if (app.fieldCtl[taskId]) app.fieldCtl[taskId].focus();
            }
          });
        });
        actions.appendChild(retry);
      }
      host.appendChild(actions);
      host.appendChild(msg);
      if (finalized) {
        host.appendChild(resultNode(task, cur.answer, '_res.' + taskId));
      }
      if (list.length > 1) host.appendChild(historyNode(task, list.slice(0, -1)));
      hideStaticAnswerParts(taskId);
    }

    function onFinalizeTask(taskId, msg) {
      var task = cx.tasks[taskId];
      var ctl = app.fieldCtl[taskId];
      if (!ctl) return;
      msg.hidden = true;
      msg.classList.remove('is-error');
      if (ctl.over()) {
        msg.textContent = L('submit_blocked_over_limit');
        msg.classList.add('is-error');
        msg.hidden = false;
        ctl.focus();
        return;
      }
      var answer = ctl.answer();
      if (isAnswerEmpty(task, answer)) {
        msg.textContent = L('answer_required');
        msg.classList.add('is-error');
        msg.hidden = false;
        return;
      }
      var t = now();
      var set = setTaskAnswer(state, cx, taskId, answer, t, newId);
      if (!set.ok) {
        msg.textContent = set.reason === 'limit' ? L('attempt_limit', { max: LIMITS.taskAttempts }) : L('app_error', { detail: 'task: ' + set.reason });
        msg.classList.add('is-error');
        msg.hidden = false;
        return;
      }
      var r = finalizeTaskAttempt(state, cx, taskId, t);
      if (!r.ok) return;
      app.persist.markDirty();
      flushSave();
      showStatus();
      renderTask(taskId);
      scheduleRefresh();
      focusEl(byId('_res.' + taskId));
    }

    // ---------------------------------------------------------------- assessments

    function initAssessments() {
      each(doc.querySelectorAll('section.assessment[data-assessment-id]'), function (sec) {
        var id = sec.getAttribute('data-assessment-id');
        var a = cx.assessments[id];
        if (!a || app.assessmentParts[id]) return;
        var p = {
          id: id,
          section: sec,
          controls: sec.querySelector('[data-js="assessment-controls"]'),
          tasks: sec.querySelector('[data-js="assessment-tasks"]'),
          results: sec.querySelector('[data-js="assessment-results"]'),
          taskIds: a.task_ids.slice(),
          defaultDuration: parseDurationMinutes(sec.getAttribute('data-default-duration')) || parseDurationMinutes(a.default_duration_minutes) || 30,
          over: dict(),
          ctl: dict(),
          confirmOpen: false
        };
        if (!p.controls) {
          p.controls = h('div', { class: 'assessment-controls' });
          sec.insertBefore(p.controls, p.tasks || null);
        }
        if (!p.results) {
          p.results = h('div', { class: 'assessment-results' });
          sec.appendChild(p.results);
        }
        if (p.tasks && !p.tasks.id) p.tasks.id = '_at.' + id;
        // Printed in place of the answers while a timed attempt of this assessment runs.
        p.printNote = h('p', {
          class: 'print-only', 'data-print-note': 'active-attempt', 'data-assessment-id': id, text: L('print_active_attempt_note'), hidden: true
        });
        var anchor = p.tasks || p.results;
        anchor.parentNode.insertBefore(p.printNote, anchor);
        app.assessmentParts[id] = p;
      });
    }

    // The name of an assessment wherever the page names it: the notes about a timed attempt elsewhere and
    // about blocked or left-out report items, the question navigation and the timer bar (assessmentName).
    function assessmentNameOf(id) {
      var a = cx.assessments[id];
      return a ? assessmentName(L, a) : id;
    }

    function setLocked(p, locked) {
      p.taskIds.forEach(function (tid) {
        var art = app.taskArticles[tid];
        if (art) art.classList.toggle('is-locked', locked);
        (app.reveals[tid] || []).forEach(function (info) {
          if (locked) setReveal(info, false);
          info.wrap.hidden = locked;
        });
      });
    }

    function renderAssessment(id) {
      var p = app.assessmentParts[id];
      if (!p) return;
      var view = assessmentView(state, id, app.reviewOpen[id]);
      var att = view.attempt;
      clear(p.controls);
      clear(p.results);
      p.over = dict();
      p.ctl = dict();
      p.confirmOpen = false;
      p.counts = null;
      delete app.timerEls[id];
      // On screen only: a class, not the hidden attribute, so the questions still print.
      if (p.tasks) {
        p.tasks.hidden = false;
        p.tasks.classList.toggle('is-concealed', view.concealed);
      }
      if (p.printNote) p.printNote.hidden = !view.printNote;
      if (att) {
        app.reviewOpen[id] = null;
        renderAttemptControls(p, att);
        setLocked(p, view.locked);
        p.taskIds.forEach(function (tid) {
          renderAttemptTask(p, tid, att, 'edit');
        });
        p.results.hidden = true;
      } else {
        renderStartControls(p);
        if (app.notices[id]) p.controls.appendChild(h('p', { class: 'note is-warning', text: L(app.notices[id]) }));
        var rev = view.review;
        if (!rev) app.reviewOpen[id] = null;
        setLocked(p, false);
        p.taskIds.forEach(function (tid) {
          renderAttemptTask(p, tid, rev, rev ? 'review' : 'closed');
        });
        if (rev) renderResultsSummary(p, rev);
        renderHistory(p, rev);
        p.results.hidden = !p.results.firstChild;
      }
      updateTimerbar();
      updatePrintNotes();
    }

    function renderAllAssessments() {
      Object.keys(app.assessmentParts).forEach(function (id) {
        guard('assessment', function () {
          renderAssessment(id);
        });
      });
    }

    function renderStartControls(p) {
      var box = p.controls;
      var finished = attemptsOfAssessment(state, p.id).length > 0;
      var other = activeTimed(state);
      var durId = '_dur.' + p.id;
      var input = h('input', {
        type: 'text', id: durId, class: 'duration-input', inputmode: 'numeric', autocomplete: 'off',
        'aria-describedby': durId + '.err'
      });
      input.value = own(app.durationDraft, p.id) ? app.durationDraft[p.id] : String(p.defaultDuration);
      input.addEventListener('input', function () {
        app.durationDraft[p.id] = input.value;
      });
      var err = h('p', { class: 'field-error', id: durId + '.err', hidden: true });
      box.appendChild(h('div', { class: 'duration-row' }, [h('label', { for: durId, text: L('duration_minutes') }), input]));
      box.appendChild(err);
      var timedBtn = h('button', { type: 'button', class: 'btn primary', text: L(finished ? 'retake_timed' : 'start_exam') });
      var practiceBtn = h('button', { type: 'button', class: 'btn', text: L(finished ? 'retake_practice' : 'start_practice') });
      if (other && other.assessment_id !== p.id) {
        timedBtn.disabled = true;
        var link = h('a', { href: '#' + other.assessment_id, text: assessmentNameOf(other.assessment_id) });
        box.appendChild(labelWithNode('timed_attempt_active_elsewhere', 'title', link, 'p', 'note is-warning'));
      }
      timedBtn.addEventListener('click', function () {
        guard('start', function () {
          onStart(p, 'timed', input, err);
        });
      });
      practiceBtn.addEventListener('click', function () {
        guard('start', function () {
          onStart(p, 'practice', input, err);
        });
      });
      box.appendChild(h('div', { class: 'actions' }, [timedBtn, practiceBtn]));
    }

    function onStart(p, mode, input, err) {
      if (app.starting) return;
      app.starting = true;
      try {
        var minutes = null;
        if (mode === 'timed') {
          minutes = parseDurationMinutes(input.value);
          if (minutes === null) {
            err.textContent = L('duration_invalid', { max: LIMITS.durationMax });
            err.hidden = false;
            input.setAttribute('aria-invalid', 'true');
            focusEl(input);
            return;
          }
        }
        var r = startAttempt(state, cx, p.id, mode, minutes, now(), newId);
        if (r.expired && r.expired.length) r.expired.forEach(noteExpired);
        if (!r.ok) {
          if (r.reason === 'duration_invalid') {
            err.textContent = L('duration_invalid', { max: LIMITS.durationMax });
            err.hidden = false;
            focusEl(input);
          } else if (r.reason === 'timed_elsewhere' || r.reason === 'in_progress') {
            renderAllAssessments();
          } else {
            err.textContent = r.reason === 'limit' ? L('attempt_limit', { max: LIMITS.assessmentAttempts }) : L('app_error', { detail: 'start: ' + r.reason });
            err.hidden = false;
          }
          return;
        }
        var att = r.attempt;
        app.milestone[att.attempt_id] = Infinity;
        app.reviewOpen[p.id] = null;
        app.persist.markDirty();
        flushSave();
        showStatus();
        renderAllAssessments();
        if (mode === 'timed') {
          // At once, not after the refresh delay: a report on screen may hold this assessment's answer keys.
          guard('report', refreshReportItems);
          announce(startedAnnouncement(L, minutes));
        }
        focusEl(byId('_ast.' + p.id));
        scheduleRefresh();
      } finally {
        app.starting = false;
      }
    }

    function renderAttemptControls(p, att) {
      var box = p.controls;
      var timed = att.mode === 'timed';
      box.appendChild(h('p', {
        class: 'attempt-status', id: '_ast.' + p.id, tabindex: '-1',
        text: L.list([L(timed ? 'timed_attempt' : 'practice_attempt'), L('status_in_progress'),
          L('started_at', { time: L.dateTime(att.started_at_ms) })])
      }));
      box.appendChild(h('p', { class: 'note', text: L('attempt_in_progress_continue') }));
      if (app.restored[att.attempt_id]) box.appendChild(h('p', { class: 'note', text: L('attempt_restored') }));
      if (timed) {
        var timer = h('p', { class: 'timer', role: 'timer', id: '_tmr.' + p.id, 'aria-atomic': 'true' });
        timer.textContent = L('time_remaining', { time: L.remaining(att.deadline_ms - now()) });
        box.appendChild(timer);
        var unreliable = h('p', { class: 'note is-warning', text: L('timing_unreliable'), hidden: att.timing_status !== 'unreliable' });
        box.appendChild(unreliable);
        app.timerEls[p.id] = { el: timer, unreliable: unreliable, attempt: att };
        box.appendChild(h('p', { class: 'note locked-note', text: L('answers_hidden_during_attempt') }));
      }
      // Named after the assessment: practice attempts of several assessments can be open at once.
      var nav = h('nav', { class: 'question-nav', 'aria-label': L('question_navigation', { title: assessmentNameOf(p.id) }) });
      var ol = h('ol');
      att.task_order.forEach(function (tid, i) {
        ol.appendChild(h('li', null, [h('a', { href: '#' + tid, text: L('go_to_question', { n: i + 1 }) })]));
      });
      nav.appendChild(ol);
      box.appendChild(nav);
      // Missing and invalid answers of the unfinished attempt, counted from the answers kept
      // so far. Parseability and emptiness only, so nothing about the answer key is revealed.
      p.counts = h('p', { class: 'attempt-counts', id: '_acn.' + p.id });
      box.appendChild(p.counts);
      updateAttemptCounts(p, att);
      var msg = h('p', { class: 'task-msg is-error', 'aria-live': 'polite', hidden: true });
      var submit = h('button', { type: 'button', class: 'btn primary', text: L('submit') });
      var abandon = h('button', { type: 'button', class: 'btn', text: L('abandon_attempt'), 'aria-expanded': 'false' });
      var confirmId = '_abc.' + p.id;
      abandon.setAttribute('aria-controls', confirmId);
      var yes = h('button', { type: 'button', class: 'btn danger', text: L('confirm') });
      var no = h('button', { type: 'button', class: 'btn', text: L('cancel') });
      var confirmBox = h('div', { class: 'confirm-box', id: confirmId, hidden: true, role: 'group', 'aria-label': L('abandon_attempt') }, [
        h('p', { text: L('abandon_confirm') }), h('div', { class: 'actions' }, [yes, no])
      ]);
      box.appendChild(h('div', { class: 'actions' }, [submit, abandon]));
      box.appendChild(msg);
      box.appendChild(confirmBox);
      submit.addEventListener('click', function () {
        guard('submit', function () {
          onSubmit(p, att.attempt_id, msg);
        });
      });
      abandon.addEventListener('click', function () {
        confirmBox.hidden = false;
        abandon.setAttribute('aria-expanded', 'true');
        focusEl(no);
      });
      no.addEventListener('click', function () {
        confirmBox.hidden = true;
        abandon.setAttribute('aria-expanded', 'false');
        focusEl(abandon);
      });
      yes.addEventListener('click', function () {
        guard('abandon', function () {
          var t = now();
          var cur = findAssessmentAttempt(state, att.attempt_id);
          if (!cur) return;
          var wasOverdue = isOverdue(cur, t);
          var r = abandonAttempt(state, cx, att.attempt_id, t);
          if (!r.ok) return;
          if (wasOverdue) {
            onAttemptExpired(cur);
            return;
          }
          finishedAttempt(p, cur);
        });
      });
    }

    function updateAttemptCounts(p, att) {
      if (!p.counts) return;
      var sum = summarizeAttempt(cx, att);
      // While the attempt runs, every item still without an answer counts as missing input,
      // open items included; the results after the attempt count objective items only.
      p.counts.textContent = L('unanswered_invalid_count', { unanswered: sum.unanswered + sum.manual_unanswered, invalid: sum.invalid });
    }

    // Commit every field that fits its limits, expiry first.
    function commitAttemptFields(p, att) {
      var t = now();
      var ids = Object.keys(p.ctl);
      for (var i = 0; i < ids.length; i++) {
        var ctl = p.ctl[ids[i]];
        if (ctl.over()) continue;
        var r = updateAttemptAnswer(state, cx, att.attempt_id, ids[i], ctl.answer(), t);
        if (!r.ok && r.reason === 'expired') return false;
      }
      return true;
    }

    function onSubmit(p, attemptId, msg) {
      var att = findAssessmentAttempt(state, attemptId);
      if (!att || att.status !== 'in_progress') {
        renderAssessment(p.id);
        return;
      }
      if (isOverdue(att, now())) {
        expireAttempt(att);
        onAttemptExpired(att);
        return;
      }
      var overIds = p.taskIds.filter(function (tid) {
        return p.over[tid];
      });
      if (overIds.length) {
        msg.textContent = L('submit_blocked_over_limit');
        msg.hidden = false;
        if (p.ctl[overIds[0]]) p.ctl[overIds[0]].focus();
        return;
      }
      if (!commitAttemptFields(p, att)) {
        onAttemptExpired(att);
        return;
      }
      var r = submitAttempt(state, cx, attemptId, now());
      if (!r.ok) return;
      if (att.status === 'expired') {
        onAttemptExpired(att);
        return;
      }
      finishedAttempt(p, att);
    }

    function finishedAttempt(p, att) {
      app.reviewOpen[p.id] = att.attempt_id;
      app.persist.markDirty();
      flushSave();
      showStatus();
      renderAllAssessments();
      scheduleRefresh();
      focusEl(byId('_res.' + p.id) || p.results);
    }

    // Records that over-limit text existed when the attempt ended, then announces expiry.
    function noteExpired(att) {
      var p = app.assessmentParts[att.assessment_id];
      if (p && Object.keys(p.over).some(function (tid) {
        return p.over[tid];
      })) {
        app.endedOverLimit[att.attempt_id] = true;
      }
      app.reviewOpen[att.assessment_id] = att.attempt_id;
    }

    function onAttemptExpired(att) {
      var p = app.assessmentParts[att.assessment_id];
      noteExpired(att);
      var hadFocus = !!(p && doc.activeElement && p.section.contains(doc.activeElement));
      app.persist.markDirty();
      flushSave();
      showStatus();
      alertMessage(L('announce_expired'));
      renderAllAssessments();
      scheduleRefresh();
      if (hadFocus) focusEl(byId('_res.' + att.assessment_id));
    }

    function attemptAnswer(att, tid) {
      return att && own(att.answers, tid) ? att.answers[tid] : null;
    }

    function renderAttemptTask(p, tid, att, mode) {
      var host = app.taskHosts[tid];
      var task = cx.tasks[tid];
      if (!host || !task) return;
      clear(host);
      delete app.taskInfo[tid];
      if (mode === 'closed' || !att) return;
      var prefix = '_in.' + tid;
      if (mode === 'edit' && att.mode === 'practice') {
        var info = h('p', { class: 'attempt-line' });
        var upd = function () {
          info.textContent = supportText(L, att.support_used[tid] || []);
        };
        upd();
        app.taskInfo[tid] = upd;
        host.appendChild(info);
      }
      var ctl = buildFields(task, {
        prefix: prefix,
        answer: attemptAnswer(att, tid),
        readOnly: mode !== 'edit',
        onCommit: function (answer) {
          var r = updateAttemptAnswer(state, cx, att.attempt_id, tid, answer, now());
          if (r.ok) {
            scheduleSave();
            updateAttemptCounts(p, att);
          } else if (r.reason === 'expired') onAttemptExpired(att);
        },
        onLimit: function (over) {
          p.over[tid] = over;
        }
      });
      p.ctl[tid] = ctl;
      host.appendChild(ctl.el);
      if (mode === 'review') {
        host.appendChild(resultNode(task, attemptAnswer(att, tid), '_res.' + att.attempt_id + '.' + tid));
        if (att.mode === 'practice') host.appendChild(h('p', { class: 'attempt-line', text: supportText(L, att.support_used[tid] || []) }));
      }
    }

    function attemptLine(att) {
      var parts = [L(att.mode === 'timed' ? 'timed_attempt' : 'practice_attempt'), L('status_' + att.status),
        L('started_at', { time: L.dateTime(att.started_at_ms) })];
      if (att.completed_at_ms !== null) parts.push(L('finished_at', { time: L.dateTime(att.completed_at_ms) }));
      return L.list(parts);
    }

    // One level below the assessment heading (h3 final, h4 module assessments).
    function resultsHeadingTag(p) {
      var head = byId('_h.' + p.id);
      var m = head ? /^H([1-6])$/.exec(head.tagName) : null;
      return 'h' + (m ? Math.min(6, Number(m[1]) + 1) : 4);
    }

    function renderResultsSummary(p, att) {
      var sum = summarizeAttempt(cx, att);
      var box = h('div', { class: 'results-summary', 'data-answer-bearing': '' });
      box.appendChild(h(resultsHeadingTag(p), { class: 'results-heading', id: '_res.' + p.id, tabindex: '-1', text: L('results') }));
      box.appendChild(h('p', { text: attemptLine(att) }));
      if (att.timing_status === 'unreliable') box.appendChild(h('p', { class: 'note is-warning', text: L('timing_unreliable') }));
      if (sum.auto_count) {
        box.appendChild(h('p', { class: 'subtotal', text: L('objective_subtotal', { correct: L.num(sum.correct), total: L.num(sum.auto_count) }) }));
      }
      box.appendChild(h('p', { text: L('unanswered_invalid_count', { unanswered: sum.unanswered, invalid: sum.invalid }) }));
      if (sum.manual_count) box.appendChild(h('p', { text: L('open_answers_count', { n: sum.manual_answered }) }));
      box.appendChild(h('p', { class: 'note', text: L('not_overall_grade') }));
      if (app.endedOverLimit[att.attempt_id]) box.appendChild(h('p', { class: 'note is-warning', text: L('overlimit_not_included') }));
      var ol = h('ol', { class: 'task-results', 'data-answer-bearing': '' });
      sum.results.forEach(function (r, i) {
        var text = resultLabel(L, r.result);
        ol.appendChild(h('li', { 'data-result': r.result }, [
          h('a', { href: '#' + r.task_id, text: titleOf(r.task_id) || L('task_question', { n: i + 1 }) }),
          doc.createTextNode(': '),
          h('span', { class: 'result-text', text: text })
        ]));
      });
      box.appendChild(ol);
      p.results.appendChild(box);
    }

    function renderHistory(p, rev) {
      var list = attemptsOfAssessment(state, p.id).filter(function (a) {
        return a.status !== 'in_progress';
      });
      if (!list.length) return;
      var wrap = h('div', { class: 'attempt-history', 'data-answer-bearing': '' });
      // Every finished attempt, the one whose results are open above included.
      wrap.appendChild(h('p', { class: 'label', text: L('attempt_list') }));
      var ol = h('ol', { class: 'history-list', reversed: true });
      list.slice().reverse().forEach(function (a) {
        var sum = summarizeAttempt(cx, a);
        var text = attemptLine(a);
        if (sum.auto_count) text = L.list([text, L('objective_subtotal', { correct: L.num(sum.correct), total: L.num(sum.auto_count) })]);
        var open = !!rev && rev.attempt_id === a.attempt_id;
        var btn = h('button', {
          type: 'button', class: 'btn small', 'data-attempt-id': a.attempt_id, 'aria-expanded': open ? 'true' : 'false',
          text: L(open ? 'hide_results' : 'view_results')
        });
        if (p.tasks) btn.setAttribute('aria-controls', p.tasks.id);
        btn.addEventListener('click', function () {
          guard('history', function () {
            app.reviewOpen[p.id] = open ? null : a.attempt_id;
            renderAssessment(p.id);
            if (open) {
              var again = p.results.querySelector('[data-attempt-id="' + a.attempt_id + '"]');
              focusEl(again);
            } else {
              focusEl(byId('_res.' + p.id));
            }
          });
        });
        ol.appendChild(h('li', { 'data-status': a.status }, [h('span', { text: text }), btn]));
      });
      wrap.appendChild(ol);
      p.results.appendChild(wrap);
    }

    // ---------------------------------------------------------------- timing

    function updateTimerbar() {
      var bar = byId('_s.timerbar');
      if (!bar) return;
      var att = activeTimed(state);
      if (!att) {
        bar.hidden = true;
        if (app.timerbarFor !== null) clear(bar);
        app.timerbarFor = null;
        app.timerbarTime = null;
        return;
      }
      if (app.timerbarFor !== att.attempt_id) {
        clear(bar);
        app.timerbarTime = h('span', { class: 'timerbar-time' });
        bar.appendChild(h('a', { href: '#' + att.assessment_id, class: 'timerbar-link', text: assessmentNameOf(att.assessment_id) }));
        bar.appendChild(doc.createTextNode(' '));
        bar.appendChild(app.timerbarTime);
        app.timerbarFor = att.attempt_id;
      }
      app.timerbarTime.textContent = L('time_remaining', { time: L.remaining(att.deadline_ms - now()) });
      bar.hidden = false;
    }

    function milestoneCheck(att, t) {
      var last = own(app.milestone, att.attempt_id) ? app.milestone[att.attempt_id] : Infinity;
      var step = milestoneStep(att, t, last);
      app.milestone[att.attempt_id] = step.last;
      if (step.announce === 1) announce(L('announce_one_minute'));
      else if (step.announce !== null) announce(L('announce_minutes_left', { n: step.announce }));
    }

    // On restore, thresholds already passed are not announced late.
    function primeMilestone(att, t) {
      var remaining = att.deadline_ms - t;
      var passed = Infinity;
      MILESTONES.forEach(function (m) {
        if (remaining <= m * 60000) passed = Math.min(passed, m);
      });
      app.milestone[att.attempt_id] = passed;
    }

    function checkClock() {
      var wall = now();
      var m = mono();
      if (app.clockWall && detectClockJump(app.clockWall, app.clockMono, wall, m)) {
        var changed = markTimingUnreliable(state);
        if (changed.length) {
          scheduleSave();
          changed.forEach(function (a) {
            var te = app.timerEls[a.assessment_id];
            if (te) te.unreliable.hidden = false;
          });
        }
      }
      app.clockWall = wall;
      app.clockMono = m;
    }

    function tick() {
      checkClock();
      var att = activeTimed(state);
      if (att) {
        var t = now();
        if (t >= att.deadline_ms) {
          expireAttempt(att);
          onAttemptExpired(att);
        } else {
          var te = app.timerEls[att.assessment_id];
          if (te) {
            var text = L('time_remaining', { time: L.remaining(att.deadline_ms - t) });
            if (te.el.textContent !== text) te.el.textContent = text;
          }
          milestoneCheck(att, t);
        }
      }
      updateTimerbar();
      if (!app.statusbarObserved) syncStatusbarHeight();
    }

    // Expiry check on restore, visibility and focus return.
    function reconcileNow() {
      checkClock();
      var rec = reconcileAttempts(state, now());
      if (rec.flagged.length) scheduleSave();
      if (rec.expired.length) {
        rec.expired.forEach(function (a) {
          onAttemptExpired(a);
        });
      } else {
        rec.flagged.forEach(function (a) {
          var te = app.timerEls[a.assessment_id];
          if (te) te.unreliable.hidden = false;
        });
      }
      updateTimerbar();
    }

    // ---------------------------------------------------------------- teach-back, sections, project

    function renderProjectPlan(host) {
      clear(host);
      if (cx.mode !== 'project') return;
      var notes = state.project_notes || { project_title: '', planning_notes: '' };
      host.appendChild(h('p', { class: 'label', text: L('project_plan') }));
      var tid = '_pp.title';
      var title = h('input', { type: 'text', id: tid, class: 'text-line' });
      title.value = notes.project_title;
      host.appendChild(h('label', { for: tid, text: L('project_title') }));
      host.appendChild(title);
      var tf = limitField(title, tid + '.count', false, LIMITS.projectTitle, null, function (f) {
        if (!f.over && updateProjectNotes(state, cx, { project_title: title.value }, now()).ok) scheduleSave();
      });
      host.appendChild(tf.error);
      var nid = '_pp.notes';
      var ta = h('textarea', { id: nid, rows: '8', class: 'text-input' });
      ta.value = notes.planning_notes;
      host.appendChild(h('label', { for: nid, text: L('planning_notes') }));
      host.appendChild(ta);
      var nf = limitField(ta, nid + '.count', true, LIMITS.projectNotes, null, function (f) {
        if (!f.over && updateProjectNotes(state, cx, { planning_notes: ta.value }, now()).ok) scheduleSave();
      });
      host.appendChild(nf.counter);
      host.appendChild(nf.error);
    }

    // ---------------------------------------------------------------- progress summary

    function renderProgress() {
      var host = query('[data-js="progress-summary"]');
      if (!host) return;
      var s = progressSummary(state, cx);
      clear(host);
      var ul = h('ul', { class: 'progress-list' });
      // The main path apart from the recall tasks, which repeat earlier work.
      ul.appendChild(h('li', { 'data-progress': 'tasks', text: L('progress_tasks', { done: s.tasks_done, total: s.tasks_total }) }));
      if (s.review_total) {
        ul.appendChild(h('li', { 'data-progress': 'review', text: L('progress_review', { done: s.review_done, total: s.review_total }) }));
      }
      host.appendChild(ul);
    }

    // ---------------------------------------------------------------- downloads

    function download(text, name, type) {
      var blob = new win.Blob([text], { type: type });
      var url = win.URL.createObjectURL(blob);
      var a = h('a', { href: url, download: name, class: 'visually-hidden' });
      doc.body.appendChild(a);
      try {
        a.click();
      } finally {
        win.setTimeout(function () {
          win.URL.revokeObjectURL(url);
          if (a.parentNode) a.parentNode.removeChild(a);
        }, 1000);
      }
    }

    // ---------------------------------------------------------------- storage panel

    function renderStoragePanel() {
      var host = query('[data-js="storage-panel"]');
      if (!host || !app.persist) return;
      var st = app.persist.status;
      if (app.storageCode === st.code + ':' + st.time && host.firstChild) return;
      app.storageCode = st.code + ':' + st.time;
      clear(host);
      host.appendChild(h('p', { class: 'storage-line', 'data-status': st.code, text: statusText(L, st) }));
      if (st.code === 'conflict') {
        var keep = h('button', { type: 'button', class: 'btn', text: L('storage_conflict_keep') });
        var load = h('button', { type: 'button', class: 'btn', text: L('storage_conflict_load') });
        var yes = h('button', { type: 'button', class: 'btn danger', text: L('confirm') });
        var no = h('button', { type: 'button', class: 'btn', text: L('cancel') });
        var box = h('div', { class: 'confirm-box', hidden: true }, [h('p', { text: L('storage_conflict_load_confirm') }), h('div', { class: 'actions' }, [yes, no])]);
        keep.addEventListener('click', function () {
          guard('storage', function () {
            forceSave();
            focusEl(byId('_s.status'));
          });
        });
        load.addEventListener('click', function () {
          box.hidden = false;
          focusEl(no);
        });
        no.addEventListener('click', function () {
          box.hidden = true;
          focusEl(load);
        });
        yes.addEventListener('click', function () {
          guard('storage', loadOtherVersion);
        });
        host.appendChild(h('div', { class: 'actions' }, [keep, load]));
        host.appendChild(box);
      } else if (st.code === 'corrupt') {
        if (app.corruptHadAttempt) host.appendChild(h('p', { class: 'note is-warning', text: L('attempt_not_recoverable') }));
        var exp = h('button', { type: 'button', class: 'btn', text: L('storage_corrupt_export') });
        var del = h('button', { type: 'button', class: 'btn', text: L('storage_corrupt_discard') });
        var dyes = h('button', { type: 'button', class: 'btn danger', text: L('confirm') });
        var dno = h('button', { type: 'button', class: 'btn', text: L('cancel') });
        var dbox = h('div', { class: 'confirm-box', hidden: true }, [h('p', { text: L('storage_corrupt_discard_confirm') }), h('div', { class: 'actions' }, [dyes, dno])]);
        exp.addEventListener('click', function () {
          guard('storage', function () {
            var raw = app.store.corruptRaw;
            if (raw === null) return;
            download(raw, 'study-' + cx.identity.course_id + '-unreadable-' + fmtDate(now()) + '.txt', 'text/plain');
            app.store.releaseCorrupt();
            app.persist.markDirty();
            flushSave();
            showStatus();
          });
        });
        del.addEventListener('click', function () {
          dbox.hidden = false;
          focusEl(dno);
        });
        dno.addEventListener('click', function () {
          dbox.hidden = true;
          focusEl(del);
        });
        dyes.addEventListener('click', function () {
          guard('storage', function () {
            if (app.store.discardStored()) {
              app.persist.markDirty();
              flushSave();
            }
            showStatus();
          });
        });
        host.appendChild(h('div', { class: 'actions' }, [exp, del]));
        host.appendChild(dbox);
      }
    }

    // Conflict resolution: adopt the other tab's stored version after confirmation.
    function loadOtherVersion() {
      var r = app.store.read();
      if (!r.ok) {
        showStatus();
        return;
      }
      if (r.text === null) {
        app.store.adopt(null);
        app.persist.markDirty();
        flushSave();
        showStatus();
        return;
      }
      var parsed = parseState(r.text, cx);
      if (!parsed.ok) {
        app.store.setCorrupt(r.text);
        app.store.conflict = false;
        app.corruptHadAttempt = /"in_progress"/.test(r.text);
        app.persist.refresh();
        showStatus();
        return;
      }
      app.store.adopt(r.text);
      state = parsed.state;
      app.persist.dirty = false;
      app.persist.loaded();
      // The loaded version is restored like a reload: an overdue attempt expires
      // before its controls are shown, and thresholds already passed are not announced late.
      app.reviewOpen = dict();
      app.notices = dict();
      app.restored = dict();
      restoreAttempts();
      afterStateReplaced();
      showStatus();
    }

    // ---------------------------------------------------------------- backup export and import

    function renderBackupPanel() {
      var host = query('[data-js="backup-panel"]');
      if (!host) return;
      clear(host);
      var msg = h('p', { class: 'msg', 'aria-live': 'polite' });
      var save = h('button', { type: 'button', class: 'btn', text: L('save_backup') });
      save.addEventListener('click', function () {
        guard('backup', function () {
          var name = exportBackup();
          msg.textContent = name ? L('backup_created', { name: name }) : L('backup_failed');
        });
      });
      host.appendChild(h('div', { class: 'actions' }, [save]));
      var fid = '_bk.file';
      var file = h('input', { type: 'file', id: fid, accept: '.json,application/json' });
      host.appendChild(h('p', { class: 'label', text: L('import_backup') }));
      host.appendChild(h('label', { for: fid, text: L('choose_backup_file') }));
      host.appendChild(file);
      var review = h('div', { class: 'import-review', hidden: true });
      host.appendChild(review);
      host.appendChild(msg);
      file.addEventListener('change', function () {
        guard('import', function () {
          msg.textContent = '';
          clear(review);
          review.hidden = true;
          var f = file.files && file.files[0];
          if (!f) return;
          if (f.size > LIMITS.importBytes) {
            rejectImport(msg, file, 'too_large');
            return;
          }
          readFileText(f, function (ok, text) {
            guard('import', function () {
              if (!ok) {
                rejectImport(msg, file, 'read_failed');
                return;
              }
              var r = prepareImport(text, f.size, cx);
              if (!r.ok) {
                rejectImport(msg, file, r.code, r.detail);
                return;
              }
              showImportReview(review, msg, file, r);
            });
          });
        });
      });
    }

    function readFileText(f, done) {
      if (typeof f.text === 'function') {
        f.text().then(function (t) {
          done(true, t);
        }, function () {
          done(false, null);
        });
        return;
      }
      try {
        var fr = new win.FileReader();
        fr.onload = function () {
          done(true, String(fr.result));
        };
        fr.onerror = function () {
          done(false, null);
        };
        fr.readAsText(f);
      } catch (e) {
        done(false, null);
      }
    }

    function importReason(code, detail) {
      switch (code) {
        case 'too_large': return L('import_reason_too_large', { limit: '10 MiB' });
        case 'not_json': return L('import_reason_not_json');
        case 'wrong_course': return L('import_reason_wrong_course');
        case 'unsupported_version': return L('import_reason_unsupported_version');
        case 'read_failed': return L('import_reason_read_failed');
        // Only the JSON path of the problem is shown: it is language neutral, the English message is not.
        default: return L('import_reason_invalid', { detail: String(detail || code).split(': ')[0] });
      }
    }

    function rejectImport(msg, file, code, detail) {
      msg.textContent = L('import_rejected', { reason: importReason(code, detail) });
      file.value = '';
      focusEl(msg);
    }

    function exportBackup() {
      var t = now();
      var text = serialize(state, t);
      var check = parseState(text, cx);
      if (!check.ok) return null;
      var name = backupFileName(cx.identity, t);
      download(text, name, 'application/json');
      if (app.persist.dirty) flushSave();
      return name;
    }

    function showImportReview(review, msg, file, prepared) {
      var sum = prepared.summary;
      review.appendChild(h('p', {
        text: L('import_summary', {
          time: L.dateTime(prepared.state.saved_at_ms), attempts: sum.attempts
        })
      }));
      review.appendChild(h('p', { class: 'note is-warning', text: L('import_replace_warning') }));
      var first = h('button', { type: 'button', class: 'btn', text: L('save_current_first') });
      var replace = h('button', { type: 'button', class: 'btn danger', text: L('replace_progress') });
      var cancel = h('button', { type: 'button', class: 'btn', text: L('cancel') });
      review.appendChild(h('div', { class: 'actions' }, [first, replace, cancel]));
      review.hidden = false;
      focusEl(review.firstChild);
      first.addEventListener('click', function () {
        guard('backup', function () {
          var name = exportBackup();
          msg.textContent = name ? L('backup_created', { name: name }) : L('backup_failed');
        });
      });
      cancel.addEventListener('click', function () {
        clear(review);
        review.hidden = true;
        file.value = '';
        msg.textContent = L('import_cancelled');
        focusEl(file);
      });
      replace.addEventListener('click', function () {
        guard('import', function () {
          var done = finishImport(prepared.state, now());
          state = done.state;
          app.reviewOpen = dict();
          app.notices = dict();
          done.expired.forEach(function (a) {
            app.reviewOpen[a.assessment_id] = a.attempt_id;
            app.notices[a.assessment_id] = 'attempt_expired_while_closed';
          });
          app.restored = dict();
          state.assessment_attempts.forEach(function (a) {
            if (a.status === 'in_progress' && a.mode === 'timed') {
              app.restored[a.attempt_id] = true;
              primeMilestone(a, now());
            }
          });
          var saved = false;
          if (app.store.available) {
            app.store.releaseCorrupt();
            app.store.conflict = false;
            app.persist.markDirty();
            saved = forceSave().ok;
          } else {
            app.persist.markDirty();
          }
          clear(review);
          review.hidden = true;
          file.value = '';
          afterStateReplaced();
          showStatus();
          msg.textContent = L(saved ? 'import_done_saved' : 'import_done_memory');
          focusEl(msg);
        });
      });
    }

    // Re-render every state-bound control after the whole state was replaced.
    function afterStateReplaced() {
      app.endedOverLimit = dict();
      renderAllTasks();
      renderAllAssessments();
      var plan = query('[data-js="project-plan"]');
      if (plan) guard('project', function () {
        renderProjectPlan(plan);
      });
      app.reportSignature = null;
      guard('progress', renderProgress);
      guard('report', refreshReportItems);
      updatePrintNotes();
    }

    // ---------------------------------------------------------------- feedback report

    function reportContext() {
      return { context: cx, state: state, labels: L, titleOf: titleOf, placeOf: placeOf };
    }

    function renderReportPanel() {
      var host = query('[data-js="report-panel"]');
      if (!host) return;
      clear(host);
      var allId = '_rp.all';
      var all = h('input', { type: 'checkbox', id: allId });
      var fs = h('fieldset', { class: 'report-items' }, [h('legend', { text: L('report_items_legend') })]);
      var list = h('div', { class: 'report-list' });
      fs.appendChild(h('div', { class: 'choice-option' }, [all, h('label', { for: allId, text: L('report_select_all') })]));
      fs.appendChild(list);
      host.appendChild(fs);
      var msg = h('p', { class: 'msg', 'aria-live': 'polite' });
      var create = h('button', { type: 'button', class: 'btn primary', text: L('report_create') });
      host.appendChild(h('div', { class: 'actions' }, [create]));
      host.appendChild(msg);
      var outId = '_rp.text';
      var out = h('textarea', { id: outId, rows: '14', class: 'report-text', readOnly: true, spellcheck: 'false' });
      var copy = h('button', { type: 'button', class: 'btn', text: L('report_copy') });
      var dl = h('button', { type: 'button', class: 'btn', text: L('report_download') });
      var result = h('div', { class: 'report-output', hidden: true }, [
        h('label', { for: outId, text: L('report_text_label') }), out, h('div', { class: 'actions' }, [copy, dl])
      ]);
      host.appendChild(result);
      app.reportUi = { all: all, list: list, msg: msg, out: out, result: result, shown: null };
      all.addEventListener('change', function () {
        each(list.querySelectorAll('input[type="checkbox"]'), function (b) {
          if (!b.disabled) b.checked = all.checked;
        });
      });
      create.addEventListener('click', function () {
        guard('report', function () {
          var keys = [];
          each(list.querySelectorAll('input[type="checkbox"]'), function (b) {
            if (b.checked && !b.disabled) keys.push(b.value);
          });
          var r = buildReport(reportContext(), { whole_course: all.checked, keys: keys }, now());
          if (!r.ok) {
            result.hidden = true;
            out.value = '';
            app.reportUi.shown = null;
            if (r.reason === 'blocked') {
              msg.textContent = r.blocked.map(function (it) {
                return L('report_blocked_timed', { title: assessmentNameOf(it.blocked_by) });
              }).join(' ');
            } else {
              msg.textContent = L(r.reason === 'no_work' ? 'report_no_work' : 'report_nothing_selected');
            }
            return;
          }
          out.value = r.text;
          result.hidden = false;
          app.reportUi.shown = r.included.map(function (it) {
            return it.key;
          });
          msg.textContent = r.excluded.map(function (it) {
            return L('report_excluded_timed', { title: assessmentNameOf(it.blocked_by) });
          }).join(' ');
          focusEl(out);
        });
      });
      copy.addEventListener('click', function () {
        var manual = function () {
          msg.textContent = L('report_copy_manually');
          focusEl(out);
          try {
            out.select();
          } catch (e) {
            /* selection is best effort */
          }
        };
        var clip = win.navigator && win.navigator.clipboard;
        if (!clip || typeof clip.writeText !== 'function') {
          manual();
          return;
        }
        try {
          clip.writeText(out.value).then(function () {
            msg.textContent = L('report_copied');
          }, manual);
        } catch (e) {
          manual();
        }
      });
      dl.addEventListener('click', function () {
        guard('report', function () {
          download(out.value, reportFileName(cx.identity, now()), 'text/markdown');
        });
      });
      refreshReportItems();
    }

    function refreshReportItems() {
      var ui = app.reportUi;
      if (!ui) return;
      var items = listReportItems(reportContext());
      withdrawBlockedReport(ui, items);
      var sig = items.map(function (it) {
        return it.key + '|' + it.title + '|' + (it.blocked_by || '');
      }).join('\n');
      if (sig === app.reportSignature) return;
      app.reportSignature = sig;
      var checked = dict();
      each(ui.list.querySelectorAll('input[type="checkbox"]'), function (b) {
        if (b.checked) checked[b.value] = true;
      });
      clear(ui.list);
      if (!items.length) {
        ui.list.appendChild(h('p', { class: 'note', text: L('report_no_work') }));
        return;
      }
      items.forEach(function (it, i) {
        var id = '_rp.i' + i;
        var box = h('input', { type: 'checkbox', id: id, value: it.key, disabled: !!it.blocked_by });
        box.checked = !it.blocked_by && (!!checked[it.key] || ui.all.checked);
        // "Select all" means the whole-course report, so deselecting one item ends that choice.
        box.addEventListener('change', function () {
          if (!box.checked) ui.all.checked = false;
        });
        var row = h('div', { class: 'choice-option' }, [box, h('label', { for: id, text: it.title })]);
        if (it.blocked_by) {
          var nid = id + '.why';
          box.setAttribute('aria-describedby', nid);
          row.appendChild(h('p', { class: 'note', id: nid, text: L('report_blocked_timed', { title: assessmentNameOf(it.blocked_by) }) }));
        }
        ui.list.appendChild(row);
      });
    }

    // A report on screen that holds an item of an assessment whose timed attempt has started is
    // withdrawn, text and download included: it would show that assessment's answer keys while the
    // attempt runs. The same items are blocked when a new report is created.
    function withdrawBlockedReport(ui, items) {
      if (!ui.shown || !ui.shown.length) return;
      var blockedBy = [];
      items.forEach(function (it) {
        if (it.blocked_by && contains(ui.shown, it.key) && !contains(blockedBy, it.blocked_by)) blockedBy.push(it.blocked_by);
      });
      if (!blockedBy.length) return;
      ui.shown = null;
      ui.out.value = '';
      ui.result.hidden = true;
      ui.msg.textContent = blockedBy.map(function (id) {
        return L('report_blocked_timed', { title: assessmentNameOf(id) });
      }).join(' ');
    }

    // ---------------------------------------------------------------- print

    function renderPrintPanel() {
      var host = query('[data-js="print-panel"]');
      if (!host) return;
      clear(host);
      var id = '_pr.sol';
      var box = h('input', { type: 'checkbox', id: id });
      box.checked = doc.documentElement.classList.contains('print-solutions');
      box.addEventListener('change', function () {
        doc.documentElement.classList.toggle('print-solutions', box.checked);
      });
      host.appendChild(h('div', { class: 'choice-option' }, [box, h('label', { for: id, text: L('print_include_solutions') })]));
      app.printPanelNote = h('p', { class: 'note', text: L('print_active_attempt_note'), hidden: true });
      host.appendChild(app.printPanelNote);
      var btn = h('button', { type: 'button', class: 'btn', text: L('print_button') });
      btn.addEventListener('click', function () {
        if (typeof win.print === 'function') win.print();
      });
      host.appendChild(h('div', { class: 'actions' }, [btn]));
      var top = byId('_s.top') || byId('_s.main');
      if (top) {
        app.printTopNote = h('p', { class: 'print-only', 'data-print-note': 'active-attempt', text: L('print_active_attempt_note'), hidden: true });
        top.appendChild(app.printTopNote);
      }
      updatePrintNotes();
    }

    function updatePrintNotes() {
      var active = !!activeTimed(state);
      if (app.printPanelNote) app.printPanelNote.hidden = !active;
      if (app.printTopNote) app.printTopNote.hidden = !active;
    }

    // ---------------------------------------------------------------- table of contents

    function initToc() {
      var toc = byId('_s.toc');
      if (!toc) return;
      var list = toc.querySelector('.toc-list');
      if (list) {
        if (!list.id) list.id = '_s.toc.list';
        var toggle = h('button', { type: 'button', class: 'toc-toggle', 'aria-expanded': 'false', 'aria-controls': list.id, text: L('show_contents') });
        toc.classList.add('is-collapsed');
        toggle.addEventListener('click', function () {
          var open = toc.classList.contains('is-collapsed');
          toc.classList.toggle('is-collapsed', !open);
          toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
          toggle.textContent = L(open ? 'hide_contents' : 'show_contents');
        });
        toc.insertBefore(toggle, toc.firstChild);
      }
      // Each nested list (a module's parts, the final review's parts) starts folded. The button before the link
      // opens and closes it; following the link opens it too, so the parts show where the learner arrives.
      var seq = 0;
      each(toc.querySelectorAll('.toc-list > li'), function (li) {
        var link = li.firstElementChild;
        var sub = li.querySelector(':scope > ul.toc-sub');
        if (!sub || !link || link.tagName !== 'A') return;
        if (!sub.id) sub.id = '_s.toc.sub.' + (seq++);
        var btn = h('button', {
          type: 'button', class: 'toc-expand', 'aria-expanded': 'false', 'aria-controls': sub.id,
          'aria-label': L('toc_parts', { title: link.textContent })
        });
        function setOpen(open) {
          sub.hidden = !open;
          btn.setAttribute('aria-expanded', open ? 'true' : 'false');
          li.classList.toggle('is-open', open);
          if (app.tocMark) app.tocMark.show();
        }
        li.classList.add('has-sub');
        toc.classList.add('has-folds');
        li.insertBefore(btn, link);
        setOpen(false);
        btn.addEventListener('click', function () {
          setOpen(sub.hidden);
        });
        link.addEventListener('click', function () {
          setOpen(true);
        });
      });
      app.tocMark = tocMarker(toc);
    }

    // Marks where the learner is in the contents (aria-current, which styles.css shows in bold): the part whose
    // start was passed last, down to the theory section. In a folded list the title above it takes the mark. A
    // part reached through a link keeps the mark until the learner scrolls on, also where the page ends before
    // that part can reach the top.
    function tocMarker(toc) {
      var root = doc.documentElement;
      var parts = [];
      each(toc.querySelectorAll('.toc-list a[href^="#"]'), function (a) {
        var el = byId(fragmentId(a.getAttribute('href')));
        if (el) parts.push({ link: a, el: el });
      });
      if (!parts.length) return null;
      var current = parts[0];
      var marked = null;
      var followed = null;
      var settle = null;
      var queued = false;

      function topOf(part) {
        return part.el.getBoundingClientRect().top;
      }
      function heightOf(a) {
        return Math.round(a.getBoundingClientRect().height);
      }
      // Below the status bar, where a followed link puts the start of its part.
      function landing() {
        return parseFloat(win.getComputedStyle(root).scrollPaddingTop) || 0;
      }
      // The last part that starts above a line a quarter down the window. Over the last stretch of the page the
      // line moves to the bottom edge, so the short parts at the end get their turn too.
      function partOnScreen() {
        var pad = landing();
        var room = win.innerHeight - pad;
        var left = root.scrollHeight - win.pageYOffset - win.innerHeight;
        var line = pad + room / 4 + Math.max(0, room * 3 / 4 - left);
        var found = parts[0];
        parts.forEach(function (p) {
          if (topOf(p) <= line) found = p;
        });
        return found;
      }
      function shownLink(part) {
        var li = part.link.closest('.toc-list > li');
        var sub = li && li.querySelector(':scope > ul.toc-sub');
        return sub && sub.hidden && sub.contains(part.link) ? li.querySelector(':scope > a') : part.link;
      }
      function show() {
        var a = shownLink(current);
        if (a === marked) return;
        if (marked) {
          marked.removeAttribute('aria-current');
          marked.style.letterSpacing = '';
        }
        marked = a;
        var height = heightOf(a);
        a.setAttribute('aria-current', 'location');
        // Bold letters are wider. Where the title would wrap onto one more line and push the list down, tighten it.
        for (var i = 1; i <= 5 && heightOf(a) > height; i++) a.style.letterSpacing = -i / 100 + 'em';
        if (heightOf(a) > height) a.style.letterSpacing = '';
        // A long list scrolls in its own box on wide screens: keep the marked title inside it.
        if (toc.scrollHeight > toc.clientHeight + 1) {
          var box = toc.getBoundingClientRect();
          var r = a.getBoundingClientRect();
          if (r.top < box.top + 32) toc.scrollTop -= box.top + 32 - r.top;
          else if (r.bottom > box.bottom - 32) toc.scrollTop += r.bottom - box.bottom + 32;
        }
      }
      function refresh() {
        queued = false;
        if (!followed) current = partOnScreen();
        show();
      }
      function queue() {
        if (queued) return;
        queued = true;
        win.requestAnimationFrame(refresh);
      }
      // The page has stopped after a followed link: remember where, unless the learner scrolled away meanwhile.
      function arrive() {
        settle = null;
        if (!followed) return;
        var top = topOf(followed.part);
        if (top < -2 || top > win.innerHeight) followed = null;
        else followed.y = win.pageYOffset;
        queue();
      }
      function waitForStop() {
        if (settle) win.clearTimeout(settle);
        settle = win.setTimeout(arrive, 150);
      }
      function follow(id) {
        followed = null;
        parts.forEach(function (p) {
          if (p.el.id === id) followed = { part: p, y: null };
        });
        if (!followed) return;
        current = followed.part;
        show();
        waitForStop();
      }

      doc.addEventListener('click', function (e) {
        if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
        var a = e.target && e.target.closest ? e.target.closest('a[href^="#"]') : null;
        if (a) follow(fragmentId(a.getAttribute('href')));
      });
      win.addEventListener('scroll', function () {
        if (followed && followed.y === null) {
          waitForStop();
          return;
        }
        if (followed && Math.abs(win.pageYOffset - followed.y) > 8) followed = null;
        queue();
      }, { passive: true });
      win.addEventListener('resize', queue);
      var main = byId('_s.main');
      if (main && typeof win.ResizeObserver === 'function') new win.ResizeObserver(queue).observe(main);
      follow(fragmentId(win.location && win.location.hash));
      queue();
      return { show: show };
    }

    // ---------------------------------------------------------------- folded source list

    // The source list starts closed. A link to a source opens it before the browser scrolls, a fragment in the
    // address does the same, and printing shows it, closed again afterwards if the learner had it closed.
    function openDetailsAround(id) {
      var el = id ? byId(id) : null;
      var d = el && el.closest ? el.closest('details') : null;
      var opened = false;
      while (d) {
        if (!d.open) opened = true;
        d.open = true;
        d = d.parentNode && d.parentNode.closest ? d.parentNode.closest('details') : null;
      }
      return opened;
    }

    function fragmentId(href) {
      if (!href || href.charAt(0) !== '#') return '';
      try {
        return decodeURIComponent(href.slice(1));
      } catch (e) {
        return href.slice(1);
      }
    }

    function initFoldedSources() {
      doc.addEventListener('click', function (e) {
        var a = e.target && e.target.closest ? e.target.closest('a[href^="#"]') : null;
        if (a) openDetailsAround(fragmentId(a.getAttribute('href')));
      }, true);
      win.addEventListener('hashchange', function () {
        openDetailsAround(fragmentId(win.location.hash));
      });
      if (win.location && win.location.hash && openDetailsAround(fragmentId(win.location.hash))) {
        var target = byId(fragmentId(win.location.hash));
        if (target && typeof target.scrollIntoView === 'function') target.scrollIntoView();
      }
      var closedForPrint = [];
      win.addEventListener('beforeprint', function () {
        closedForPrint = [];
        each(doc.querySelectorAll('details[data-js="sources-details"]'), function (d) {
          if (!d.open) {
            closedForPrint.push(d);
            d.open = true;
          }
        });
      });
      win.addEventListener('afterprint', function () {
        closedForPrint.forEach(function (d) {
          d.open = false;
        });
        closedForPrint = [];
      });
    }

    // ---------------------------------------------------------------- boot

    function renderAllTasks() {
      Object.keys(app.taskHosts).forEach(function (tid) {
        guard('task', function () {
          if (cx.taskAssessment[tid]) return;
          if (isExamRole(cx.tasks[tid].role)) {
            clear(app.taskHosts[tid]);
            return;
          }
          renderTask(tid);
        });
      });
    }

    function readJsonBlock(id) {
      var el = byId(id);
      if (!el) throw new Error('missing #' + id);
      return JSON.parse(el.textContent);
    }

    function loadState() {
      var t = now();
      state = emptyState(cx, t);
      if (!app.store.available) return;
      var r = app.store.read();
      if (!r.ok) {
        app.store.available = false;
        app.persist.refresh();
        return;
      }
      if (r.text === null) {
        app.store.adopt(null);
        return;
      }
      var parsed = parseState(r.text, cx);
      if (parsed.ok) {
        state = parsed.state;
        app.store.adopt(r.text);
        app.persist.loaded();
      } else {
        app.store.setCorrupt(r.text);
        app.corruptHadAttempt = /"in_progress"/.test(r.text);
        app.persist.refresh();
      }
    }

    function restoreAttempts() {
      var t = now();
      var rec = reconcileAttempts(state, t);
      rec.expired.forEach(function (a) {
        app.reviewOpen[a.assessment_id] = a.attempt_id;
        app.notices[a.assessment_id] = 'attempt_expired_while_closed';
      });
      state.assessment_attempts.forEach(function (a) {
        if (a.status === 'in_progress' && a.mode === 'timed') {
          app.restored[a.attempt_id] = true;
          primeMilestone(a, t);
        }
      });
      if (rec.expired.length || rec.flagged.length) {
        app.persist.markDirty();
        flushSave();
      }
      if (rec.expired.length) alertMessage(L('attempt_expired_while_closed'));
    }

    function initHosts() {
      each(doc.querySelectorAll('article.task[data-task-id]'), function (art) {
        var id = art.getAttribute('data-task-id');
        if (cx.tasks[id] && !app.taskArticles[id]) app.taskArticles[id] = art;
      });
      each(doc.querySelectorAll('[data-js="task-controls"][data-task-id]'), function (host) {
        var id = host.getAttribute('data-task-id');
        if (cx.tasks[id] && !app.taskHosts[id]) app.taskHosts[id] = host;
      });
      Object.keys(app.taskArticles).forEach(function (id) {
        if (!app.taskHosts[id]) {
          var host = h('div', { class: 'task-controls', 'data-task-id': id });
          app.taskArticles[id].appendChild(host);
          app.taskHosts[id] = host;
        }
        hideStaticAnswerParts(id);
      });
    }

    function initStatusbar() {
      var bar = byId('_s.statusbar');
      var target = byId('_s.saving');
      if (bar && target) {
        var link = h('a', { href: '#_s.saving', id: '_s.statuslink', class: 'status-link', text: L('storage_status'), hidden: true });
        var status = byId('_s.status');
        bar.insertBefore(link, status ? status.nextSibling : null);
      }
      watchStatusbar();
    }

    // The sticky status bar covers the top of the viewport, and it grows when its text wraps or the
    // timer bar shows. Its measured height goes to --study-statusbar-h, which styles.css uses for
    // scroll-padding-top, so link targets and focused elements stop below it (WCAG 2.4.11).
    function syncStatusbarHeight() {
      try {
        var bar = byId('_s.statusbar');
        var root = doc.documentElement;
        if (!bar || !root || !root.style || typeof root.style.setProperty !== 'function') return;
        var px = Math.ceil(bar.getBoundingClientRect().height);
        if (!(px > 0) || px === app.statusbarH) return;
        app.statusbarH = px;
        root.style.setProperty('--study-statusbar-h', px + 'px');
      } catch (e) {
        /* layout help only: the stylesheet fallback applies */
      }
    }

    function watchStatusbar() {
      var bar = byId('_s.statusbar');
      if (!bar) return;
      syncStatusbarHeight();
      if (typeof win.ResizeObserver === 'function') {
        try {
          new win.ResizeObserver(syncStatusbarHeight).observe(bar);
          app.statusbarObserved = true;
        } catch (e) {
          app.statusbarObserved = false;
        }
      }
      if (!app.statusbarObserved) win.addEventListener('resize', syncStatusbarHeight);
    }

    function listen() {
      doc.addEventListener('visibilitychange', function () {
        guard('lifecycle', function () {
          if (doc.visibilityState === 'hidden') {
            flushSave();
          } else {
            reconcileNow();
            if (app.store.checkExternal()) {
              app.persist.refresh();
              showStatus();
            }
          }
        });
      });
      win.addEventListener('focus', function () {
        guard('lifecycle', reconcileNow);
      });
      win.addEventListener('pageshow', function () {
        guard('lifecycle', function () {
          reconcileNow();
          if (app.store.checkExternal()) {
            app.persist.refresh();
            showStatus();
          }
        });
      });
      win.addEventListener('pagehide', function () {
        guard('lifecycle', flushSave);
      });
      win.addEventListener('storage', function (e) {
        guard('storage', function () {
          if (e.key !== null && e.key !== app.store.key) return;
          if (app.store.checkExternal(e.key === null ? undefined : e.newValue)) {
            app.persist.refresh();
            showStatus();
          }
        });
      });
      win.setInterval(function () {
        guard('timer', tick);
      }, 1000);
    }

    function boot() {
      var nojs = byId('_s.nojs');
      if (nojs) nojs.hidden = true;
      var course;
      var manifest;
      try {
        var payload = readJsonBlock('_s.course');
        course = payload && payload.course;
        if (!isPlainObject(course)) throw new Error('#_s.course has no course object');
        L = createLabeler(course.ui_labels);
        manifest = readJsonBlock('_s.manifest');
        if (!isPlainObject(manifest)) throw new Error('#_s.manifest is not an object');
        cx = createContext(course, manifest);
      } catch (e) {
        // JavaScript runs, so the no-JS banner stays hidden; app_failed says the text is still readable.
        showAppError(e && e.message ? e.message : String(e));
        return;
      }
      var backend = null;
      try {
        backend = win.localStorage;
      } catch (e) {
        backend = null;
      }
      app.store = createStore(backend, storageKey(cx.identity), now);
      app.store.probe();
      app.persist = createPersistence(app.store, now);
      loadState();
      app.clockWall = now();
      app.clockMono = mono();
      initStatusbar();
      initHosts();
      convertReveals();
      initAssessments();
      restoreAttempts();
      renderAllTasks();
      renderAllAssessments();
      var plan = query('[data-js="project-plan"]');
      if (plan) guard('project', function () {
        renderProjectPlan(plan);
      });
      guard('progress', renderProgress);
      guard('backup', renderBackupPanel);
      guard('report', renderReportPanel);
      guard('print', renderPrintPanel);
      guard('toc', initToc);
      guard('sources', initFoldedSources);
      showStatus();
      listen();
      tick();
    }

    function safeBoot() {
      try {
        boot();
      } catch (e) {
        showAppError(e && e.message ? e.message : String(e));
      }
    }

    return { boot: safeBoot };
  }

  // ================================================================== exports and start

  function retakeAttempt(state, cxIn, assessmentId, mode, minutes, now, newId) {
    return startAttempt(state, cxIn, assessmentId, mode, minutes, now, newId);
  }

  var api = {
    version: '1.0.0',
    limits: LIMITS,
    labels: {
      format: format,
      createLabeler: createLabeler,
      formatNumber: formatNumber,
      fmtDate: fmtDate,
      fmtDateTime: fmtDateTime,
      fmtRemaining: fmtRemaining
    },
    numeric: {
      parseNumeric: parseNumeric,
      compareNumeric: compareNumeric,
      numericTolerance: numericTolerance
    },
    grading: {
      gradeTask: gradeTask,
      summarizeAttempt: summarizeAttempt,
      isAnswerEmpty: isAnswerEmpty
    },
    state: {
      STATE_SCHEMA_VERSION: STATE_SCHEMA_VERSION,
      createContext: createContext,
      emptyState: emptyState,
      emptyAnswer: emptyAnswer,
      validateState: validateState,
      parseState: parseState,
      serialize: serialize,
      countSummary: countSummary
    },
    attempts: {
      start: startAttempt,
      update: updateAttemptAnswer,
      recordSupport: recordAttemptSupport,
      submit: submitAttempt,
      abandon: abandonAttempt,
      reconcile: reconcileAttempts,
      retake: retakeAttempt,
      expire: expireAttempt,
      isOverdue: isOverdue,
      inProgressFor: inProgressFor,
      activeTimed: activeTimed,
      parseDurationMinutes: parseDurationMinutes,
      detectClockJump: detectClockJump,
      markTimingUnreliable: markTimingUnreliable,
      startedAnnouncement: startedAnnouncement,
      milestoneStep: milestoneStep,
      assessmentView: assessmentView
    },
    tasks: {
      setAnswer: setTaskAnswer,
      finalize: finalizeTaskAttempt,
      retry: retryTask,
      recordSupport: recordTaskSupport,
      attemptsFor: taskAttemptsFor,
      latest: latestTaskAttempt,
      evidenceLines: evidenceLines,
      evidenceProblem: evidenceProblem
    },
    progress: {
      updateProjectNotes: updateProjectNotes,
      summary: progressSummary,
      groups: progressGroups
    },
    report: {
      buildReport: buildReport,
      listReportItems: listReportItems,
      fence: fence,
      inlineCode: inlineCode,
      rangeBound: rangeBound
    },
    storage: {
      storageKey: storageKey,
      createStore: createStore,
      createPersistence: createPersistence,
      statusText: statusText,
      backupFileName: backupFileName,
      reportFileName: reportFileName,
      prepareImport: prepareImport,
      finishImport: finishImport
    },
    ids: {
      newRecordId: newRecordId
    },
    ui: {
      startApp: startApp
    }
  };

  if (typeof module === 'object' && module && module.exports) {
    module.exports = api;
  } else if (typeof document !== 'undefined') {
    var start = function () {
      startApp(window, document).boot();
    };
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
    else start();
  }
})();

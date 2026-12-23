# Contributing

Bug reports and improvements are welcome. Open an issue before a large change, so that we agree on it first.

## Set up

You need Python 3.10 or newer and Node.js 22 or newer.

```bash
pip install -r requirements-dev.txt
npm ci
npx playwright install chromium
```

## How a guide is made

1. Claude follows `study/SKILL.md` and loads the files in `study/references/` that the request needs.
2. Claude writes the course as a Python script. The helper `study/scripts/author.py` turns it into course JSON.
3. `validate_study.py --content` checks the JSON against `assets/content-schema.json` and the content rules.
4. `build_study.py` puts the course and `styles.css` into `study-template.html`, which holds the page and its program.
5. `validate_study.py --html` checks the finished file: structure, links and that it loads nothing from outside.

The code behind steps 3 to 5 is in `study/scripts/studykit/`. Do not edit `study/scripts/_vendor/`.

## After a change

| You changed | Run |
| --- | --- |
| Error codes in `codes.py` or label names in `ui-labels.json` | `python3 tools/sync_generated.py` |
| The page template, the styles, the scripts or `examples/source/` | `python3 tools/build_examples.py` |
| Anything in `study/` | `python3 tools/package_skill.py` |

Run them in this order. Then run all checks, which takes a few minutes:

```bash
python3 tools/check.py
```

`--no-browser` skips the browser tests. Commit the updated ZIP file and examples together with your change.

## The plugin

`study/` is also a Claude plugin. `study/.claude-plugin/plugin.json` describes it, and `study/README.md` is its page in
Claude's plugin directory. These files are not in the ZIP file. Check the plugin with Claude Code:

```bash
claude plugin validate --profile directory ./study
```

For a new version, raise `version` in `plugin.json` and `STUDYKIT_VERSION` in `study/scripts/studykit/__init__.py`. A test
checks that they match.

## Rules

- Write short sentences and plain words, in English. Do not use long dashes. A test checks this.
- `SKILL.md` stays short. Details go in the reference file that Claude loads for that task.
- A new content rule needs an error code, a message that says how to fix the problem, and a test.
- The scripts use only Python's standard library and the bundled packages.
- The program of a guide stays inside `study-template.html`. As a separate `app.js` it set off a false alarm in Microsoft
  Defender when people downloaded the ZIP file.
- `docs/state-schema.json` describes saved progress and backups. If you change the format, raise `STATE_SCHEMA_VERSION`
  in `study-template.html`: a guide rejects backups of another version instead of misreading them.
- GitHub Pages publishes `main` as [the project's website](https://melkerhaggander.github.io/study/). `index.html` is
  its front page. The empty file `.nojekyll` makes GitHub publish the files as they are. Keep the names of the example
  guides, or update the links to them.

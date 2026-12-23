<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.svg">
  <img src="docs/images/banner-light.svg" alt="Study: study guides that work offline" width="100%">
</picture>
</p>

Study is a skill for [Claude](https://claude.ai). You say what you want to learn. Claude writes a complete study guide
and gives you one HTML file. Open it in your browser and study without internet. Your answers are saved as you go.

**[Download the skill](https://github.com/MelkerHaggander/study/raw/HEAD/dist/study-skill.zip)**, then follow the
[three steps to install it](#install). Do you use Claude Code? [Paste one prompt](#claude-code) instead.

<p>
<a href="https://melkerhaggander.github.io/study/examples/python-functions.html">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/guide-dark.png">
  <img src="docs/images/guide-light.png" alt="A guide on Python functions. The contents are on the left. The section on return has a table, a diagram and a worked example." width="100%">
</picture>
</a>
</p>

This is a finished guide. [Open it in your browser](https://melkerhaggander.github.io/study/examples/python-functions.html).

## What you get

Each module of a guide has three stages:

| Stage | What you do |
| --- | --- |
| Theory | Read short sections with worked examples and common mistakes. Answer a quick check after each one. |
| Teach&#8209;back | Explain each section aloud in your own words. A link takes you back to the theory if you get stuck. |
| Practice | Do exercises, take timed exams or build a project. You choose which before Claude starts. |

- Choice and number questions are checked in the guide. Open answers have a solution and a rubric to compare with.
- Claude can give feedback on your open answers. The guide makes a report that you paste into a chat.
- The guide lists its sources, with the date Claude read each web page.
- The file needs no account and sends nothing over the internet. It works in light and dark, on a phone and on paper.

## Install

### Claude on the web or desktop

1. [Download `study-skill.zip`](https://github.com/MelkerHaggander/study/raw/HEAD/dist/study-skill.zip). Do not unzip
   it.
2. In Claude, open **Settings > Capabilities** and turn on **Code execution and file creation**. Some versions call it
   **Create and edit files**.
3. Open **Plugins** in the sidebar. Choose **Add**, then **Upload plugin**, and select the ZIP file.

The skill now appears under **Your plugins**.

- **The sidebar says Customize?** Choose **Customize > Skills > + > Create skill > Upload a skill** in step 3.
- **The browser unzipped the file?** Compress the `study` folder again and upload that ZIP file.
- **Team or Enterprise?** An owner of the organization must have allowed skills and code execution. The Free, Pro, Max
  and Ultra plans need nothing more than the steps above.

Menus change. Claude's help center has the current steps:
[Use skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude).

### Claude Code

Paste this prompt into Claude Code on your computer. It installs the skill, or updates the one you have:

```text
Install the Study skill for me:
1. Download https://github.com/MelkerHaggander/study/raw/HEAD/dist/study-skill.zip
2. Unzip it into ~/.claude/skills, so that ~/.claude/skills/study/SKILL.md exists.
   If an older version is there, replace the whole folder.
3. Check that Python 3.10 or newer is installed.
When all three are done, tell me to start with /study.
```

Or do the same in a terminal:

```bash
curl -L -o study-skill.zip https://github.com/MelkerHaggander/study/raw/HEAD/dist/study-skill.zip
mkdir -p ~/.claude/skills
unzip study-skill.zip -d ~/.claude/skills
```

To update this way, delete the old `study` folder first.

You can also unzip the file by hand. The skill is in the right place when `~/.claude/skills/study/SKILL.md` exists. It
then works in all your projects. For one project only, use that project's `.claude/skills` folder.

Start it with `/study` or ask in plain language. Python 3.10 or newer must be installed.

## Use

Ask in your own words and in your own language:

> Use the study skill. I want to learn to write functions in Python. I can use variables and print. I want timed exams
> and about one hour of study.

1. **Claude asks twelve questions in one message.** Only four need an answer: subject, goal, level and type of
   practice. The others have default values. Attach your own slides or notes if you have any.
2. **Claude writes the guide, checks it and gives you an HTML file.**
3. **You open the file in your browser and start.**

| You want | Do this |
| --- | --- |
| A guide based only on your own material | Attach the files and write "use only these files". |
| Feedback on open answers | Create a report under "Feedback report" in the guide. Paste it into a chat with Claude. |
| A change to a finished guide | Attach the HTML file and say what to change. The new version starts with empty progress. |

## Good to know

- **Your answers stay in one browser.** They do not follow the file to another device. Save a backup under "Saving,
  feedback and printing". You can open it in the same guide on another device.
- **The guide does not grade open answers.** Compare them with the solution, or ask Claude for feedback.
- **Claude can be wrong.** Check important facts against the sources in the guide.
- **English and Swedish are built in.** For other languages Claude also translates the buttons and headings.
- **The tests run in Chromium.** Firefox and Safari are not tested.

## Examples

| Guide | About |
| --- | --- |
| [Python functions: from def to return](https://melkerhaggander.github.io/study/examples/python-functions.html) | In English, for beginners. Code tasks and a timed exam. |
| [Upplysning, revolutioner och Napoleon](https://melkerhaggander.github.io/study/examples/historia-revolutioner.html) | In Swedish, for upper secondary school. One hour of history before a test. |

The links open the guides in your browser. The files are in the [examples](examples) folder.

## In this repository

| Folder | Contents |
| --- | --- |
| [study](study) | The skill: instructions, reference files, page template and scripts. The folder is also a Claude plugin. |
| [dist](dist) | `study-skill.zip`: the same files, ready to upload. |
| [examples](examples) | Two finished guides, and the course scripts they were built from. |
| [docs](docs) | Images, and the format of saved progress. |
| [tests](tests) | Tests of the scripts, of the page's code and of whole guides in a browser. |
| [tools](tools) | Commands that run the tests, pack the ZIP file and build the examples. |

Do you want to change something? Read [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE). The skill includes [markdown-it-py](https://github.com/executablebooks/markdown-it-py) and
[mdurl](https://github.com/executablebooks/mdurl), which are also under the MIT license. Their licenses are in
`study/scripts/_vendor/licenses`.

Study is an independent project. It is not made by Anthropic.

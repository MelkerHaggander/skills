# Study

You say what you want to learn. Claude writes a complete study guide and gives you one HTML file. Open it in your
browser and study without internet. Your answers are saved as you go.

Look at a finished guide:
[Python functions, from def to return](https://melkerhaggander.github.io/study/examples/python-functions.html).

## What you get

- **Theory** in short sections, with worked examples and a quick check after each one.
- **Teach-back**: you explain each section aloud in your own words.
- **Practice**: exercises, a timed exam or a project. You choose which before Claude starts.

Claude can also give feedback on your open answers. Create a report in the guide and paste it into a chat.

## Start

Pick the skill study under "/" or ask in plain language, in your own language:

> I want to learn to write functions in Python. I can use variables and print. I want timed exams and about one hour of
> study.

Claude asks twelve questions in one message. Only four of them need an answer.

## What it runs, reads, saves and sends

- **Runs:** the Python scripts in this plugin. They check the course and build the HTML file. They need Python 3.10 or
  newer and install nothing. In a programming course they also run the course's own code examples, to show the real
  output.
- **Reads:** web pages, when you let Claude use sources from the web. The guide lists every source. The scripts
  themselves do not use the network.
- **Saves:** your study preferences, such as language and level of detail, in Claude's memory if you have it turned on.
  Your answers in a guide are saved in your browser only.
- **Sends:** nothing. The plugin has no server, no account and no tracking. A finished guide loads nothing from the
  internet.

Claude can be wrong. Check important facts against the sources in the guide.

## License

MIT. The plugin includes [markdown-it-py](https://github.com/executablebooks/markdown-it-py) and
[mdurl](https://github.com/executablebooks/mdurl), which are also under the MIT license. Their licenses are in
`scripts/_vendor/licenses`.

Study is an independent project. It is not made by Anthropic. The source code is on
[GitHub](https://github.com/MelkerHaggander/study).

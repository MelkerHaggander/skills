# Bundled packages

Unmodified copies of two Python packages. The build scripts use them to render Markdown; nothing needs installing,
and a finished study guide contains none of this code. `studykit/deps.py` checks the versions before rendering.

| Folder | Package | License | Wheel (SHA-256) |
| --- | --- | --- | --- |
| `markdown_it/` | [markdown-it-py](https://github.com/executablebooks/markdown-it-py) 4.3.0 | MIT: `licenses/markdown-it-py-4.3.0-LICENSE.txt` | `markdown_it_py-4.3.0-py3-none-any.whl` (`7aa1511a46c39138de78d9eba92ce47e63124d8003fc98b3a351909e04239efa`) |
| `mdurl/` | [mdurl](https://github.com/executablebooks/mdurl) 0.1.2 | MIT: `licenses/mdurl-0.1.2-LICENSE.txt` | `mdurl-0.1.2-py3-none-any.whl` (`84008a41e51615a49fc9966191ff91509e3c40b939176e643fd50a5c2196b8f8`) |

markdown-it-py is a Python port of the JavaScript project markdown-it, whose notice is in
`licenses/markdown-it-js-LICENSE.txt`. The mdurl license file also holds the notice for the Joyent code its parser is
based on.

If this folder is missing, restore it from the skill package, or install the same versions:
`python3 -m pip install markdown-it-py==4.3.0 mdurl==0.1.2`.

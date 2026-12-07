# agent-skill-curl-to-code

A portable agent skill for converting a curl command into runnable
Python `requests` code and JavaScript `fetch` code. Paste a curl
command from API docs or a browser's network tab and get both
targets, with headers, JSON bodies, basic auth, and query strings
preserved. It works in Claude Code, Codex, and Gemini CLI as a
skill, and in ChatGPT or Gemini chat as a pasted playbook.

The tool never sends the request — it only translates it.

## Install

```bash
git clone https://github.com/Gamttae/agent-skill-curl-to-code.git
```

Then copy the directory into your agent's skills folder (same `SKILL.md`
format works in all of them):

| Tool | Skills folder |
| --- | --- |
| Claude Code | `~/.claude/skills/curl-to-code` |
| Codex | `~/.codex/skills/curl-to-code` |
| Gemini CLI | `~/.gemini/skills/curl-to-code` |
| ChatGPT / Gemini chat | paste `SKILL.md` into a Custom GPT's or Gem's instructions, or attach it and say "follow this skill" |

`SKILL.md` at the repo root is the skill; `scripts/` holds its tool.

## Use the script directly

No Claude needed — the script is plain Python 3.9+, zero dependencies.

```bash
python scripts/curl_to_code.py "curl https://api.example.com/users -H 'Accept: application/json'"
```

It prints Python code first, then JavaScript. `--target python` or
`--target js` prints one target; `--format json` prints both as
JSON. You can also pipe the command in on stdin.

Example output (Python target):

```python
import requests

response = requests.get(
    "https://api.example.com/users",
    headers={
        "Accept": "application/json",
    },
    timeout=30,
)
print(response.status_code)
print(response.text)
```

## Supported options

- URL (positional or `--url`), query string preserved
- `-X` / `--request` (default GET, POST when data is present)
- `-H` / `--header` (repeatable)
- `-d` / `--data` / `--data-raw` / `--data-ascii` / `--data-binary` / `--json`
  (a JSON body becomes a dict / `JSON.stringify` object, anything else a string)
- `--data-urlencode`
- `-u` / `--user` (basic auth)
- `-A` / `--user-agent`
- `--compressed` (noted in a comment; both targets decompress automatically)
- `-k` / `--insecure` (`verify=False` in Python, a note in JS)

Anything else is an error, not a silent skip: the tool exits with
code 2 and names the unsupported option. Exit codes: `0` ok,
`1` usage error, `2` unsupported option.

## Security

Never paste a real secret into a shared prompt — replace tokens
with environment variables before the generated code leaves your
machine. The generated code is a starting point: check the
response handling, the timeout, and the auth before shipping it.

## Development

Tests need pytest (`pip install pytest`); `python -m unittest` finds
0 tests because the suite is plain test functions, not unittest.TestCase classes.

```bash
python -m pytest          # 23 tests
```

## License

MIT

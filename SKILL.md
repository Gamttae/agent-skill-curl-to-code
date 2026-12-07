---
name: curl-to-code
description: Convert a curl command into Python requests and JavaScript fetch code. Paste a curl command from API docs or a browser's network tab and get runnable code in both targets, with headers, JSON bodies, basic auth, and query strings preserved. Works in Claude Code, Codex, and Gemini CLI as a skill, and in ChatGPT or Gemini chat as a pasted playbook. Use when API docs give you curl and you need it in code, when reproducing a browser request, or when moving a shell script into an app.
---

# Curl to code

API docs give you curl. Your app needs `requests` or `fetch`.
This skill translates the command instead of making you rewrite
it by hand -- and it never sends the request while doing so.

## When to use it

- API docs give you a curl command and you need it in Python or
  JavaScript.
- Reproducing a request you copied from a browser's network tab.
- Moving a shell script that calls curl into an app.
- Checking what a curl command actually does before running it.

## How it works

### 1. Copy the curl command

From the docs, from `curl` in a terminal, or from the browser's
network tab (right-click a request, Copy as cURL). Line
continuations (`\` at the end of a line) are fine.

### 2. Generate both targets

```bash
python scripts/curl_to_code.py "curl https://api.example.com/users -H 'Accept: application/json'"
```

By default it prints Python `requests` code first, then JavaScript
`fetch` code. `--target python` or `--target js` prints one.
`--format json` prints both as JSON. You can also pipe the command
in on stdin instead of passing it as an argument.

Supported options:

| Option | What it becomes |
| --- | --- |
| URL (positional or `--url`) | the request URL, query string preserved |
| `-X` / `--request` | the method (default GET, POST when data is present) |
| `-H` / `--header` (repeatable) | headers |
| `-d` / `--data` / `--data-raw` / `--data-ascii` / `--data-binary` | body; a JSON body becomes a dict / `JSON.stringify` object, anything else a string |
| `--json` | JSON body, with `Content-Type: application/json` |
| `--data-urlencode` | URL-encoded body |
| `-u` / `--user` | basic auth (`auth=(...)` in Python, an `Authorization` header in JS) |
| `-A` / `--user-agent` | `User-Agent` header |
| `--compressed` | noted in a comment; both targets decompress automatically |
| `-k` / `--insecure` | `verify=False` in Python (with a comment), a note in JS |

Exit codes: `0` ok, `1` usage error (not a curl command,
unparseable, no URL), `2` unsupported option (named in the
message).

### 3. Run the generated code

The output is runnable as-is. The Python code prints the status
code and the response body; the JavaScript code is `async`/`await`
and does the same. Pick the target you need and drop it into your
code.

### 4. Adapt auth and headers

The generated code is a starting point. Before it goes into a
real app:

- Move any token out of the code and into an environment variable.
- Check the response handling: the generated code prints the
  response, it does not check `response.ok` or handle errors.
- Check the timeout (`30` seconds by default) fits the API.

## Rules

- Never paste a real secret into a shared prompt. Replace tokens
  with environment variables before the code leaves your machine.
- Generated code is a starting point. Check the response
  handling, the timeout, and the auth before shipping it.
- The tool never sends the request. If you want to run it, run
  the generated code yourself.
- An unsupported option is an error, not a silent skip. If the
  tool reports one, translate that part by hand instead of
  guessing what it meant.

## Scripts

- `scripts/curl_to_code.py` -- stdlib-only curl converter
  (`shlex`, no dependencies), `--target python|js|both`,
  `--format text|json`, reads the command from argv or stdin,
  exit `0`/`1`/`2`.

Runs on Python 3.9+ with no dependencies. Tests live in `tests/`
and use pytest.

## Using this skill outside Claude Code

The skill is plain Markdown plus one standalone script, so it works
anywhere:

- **Claude Code:** copy this directory to `~/.claude/skills/curl-to-code/`
- **Codex:** copy it to `~/.codex/skills/curl-to-code/`
- **Gemini CLI:** copy it to `~/.gemini/skills/curl-to-code/`
- **ChatGPT / Gemini chat:** paste this file into a Custom GPT's or a
  Gem's instructions (or attach it and say "follow this skill"), then
  run the script in a terminal.

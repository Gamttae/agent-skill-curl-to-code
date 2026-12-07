"""Convert a curl command into Python requests code and JavaScript fetch code.

Parses the command with `shlex` and generates runnable code for both
targets. It never sends the request -- it only translates it.

Supported: URL (positional or --url), -X/--request, -H/--header,
-d/--data/--data-raw/--data-ascii/--data-binary/--json,
--data-urlencode, -u/--user, -A/--user-agent, --compressed (noted,
not translated), -k/--insecure (verify=False with a comment).
Query strings are preserved in the URL.

Exit codes: 0 = ok, 1 = usage error (not a curl command, unparseable,
no URL), 2 = unsupported option (named in the message).
"""

from __future__ import annotations

import argparse
import json
import pprint
import shlex
import sys
import urllib.parse

SUPPORTED_LONG_VALUE = {
    "--request": "method",
    "--header": "header",
    "--data": "data",
    "--data-raw": "data",
    "--data-ascii": "data",
    "--data-binary": "data",
    "--json": "json",
    "--data-urlencode": "urlencode",
    "--user": "auth",
    "--user-agent": "user_agent",
    "--url": "url",
}

SUPPORTED_LONG_FLAG = {
    "--insecure": "insecure",
    "--compressed": "compressed",
}

# Short options that take a value: the rest of the token (or the next
# token) is the value. Short boolean options take no value.
SHORT_VALUE = {"X": "method", "H": "header", "d": "data", "u": "auth", "A": "user_agent"}
SHORT_FLAG = {"k": "insecure"}


class CurlError(Exception):
    """Usage error: exit 1."""


class UnsupportedOptionError(Exception):
    """An option this converter does not support: exit 2."""


class Request:
    def __init__(self) -> None:
        self.method: str | None = None
        self.url: str | None = None
        self.headers: list[tuple[str, str]] = []
        self.data_parts: list[str] = []
        self.urlencoded_parts: list[str] = []
        self.has_json_flag: bool = False
        self.auth: tuple[str, str] | None = None
        self.insecure: bool = False
        self.compressed: bool = False

    @property
    def method_final(self) -> str:
        if self.method:
            return self.method.upper()
        if self.data_parts or self.urlencoded_parts or self.has_json_flag:
            return "POST"
        return "GET"

    @property
    def data(self) -> str | None:
        parts = self.data_parts + self.urlencoded_parts
        return "&".join(parts) if parts else None

    @property
    def is_json(self) -> bool:
        if self.has_json_flag:
            return True
        return _json_body(self.data) is not None


def _parse_header(text: str) -> tuple[str, str]:
    if ":" in text:
        name, value = text.split(":", 1)
        return name.strip(), value.strip()
    return text.strip(), ""


def _parse_auth(text: str) -> tuple[str, str]:
    if ":" in text:
        user, password = text.split(":", 1)
        return user, password
    return text, ""


def _encode_urlencoded(text: str) -> str:
    if "=" in text:
        name, value = text.split("=", 1)
        if value.startswith("@"):
            raise UnsupportedOptionError(
                "--data-urlencode with @file reads a file, which this tool does not support"
            )
        return f"{urllib.parse.quote_plus(name)}={urllib.parse.quote_plus(value)}"
    return urllib.parse.quote_plus(text)


def _set_field(req: Request, field: str, value: str) -> None:
    if field == "method":
        req.method = value
    elif field == "header":
        req.headers.append(_parse_header(value))
    elif field == "data":
        req.data_parts.append(value)
    elif field == "json":
        req.has_json_flag = True
        req.data_parts.append(value)
    elif field == "urlencode":
        req.urlencoded_parts.append(_encode_urlencoded(value))
    elif field == "auth":
        req.auth = _parse_auth(value)
    elif field == "user_agent":
        req.headers.append(("User-Agent", value))
    elif field == "url":
        if req.url is not None:
            raise CurlError("multiple URLs in one curl command")
        req.url = value


def parse_curl(command: str) -> Request:
    text = command.replace("\\\n", " ").strip()
    try:
        tokens = shlex.split(text)
    except ValueError as exc:
        raise CurlError(f"could not parse the command: {exc}") from exc
    if not tokens or tokens[0] != "curl":
        raise CurlError("not a curl command: it must start with 'curl'")
    req = Request()
    positional_only = False
    i = 1
    while i < len(tokens):
        token = tokens[i]
        if positional_only or not token.startswith("-") or token == "-":
            if req.url is not None:
                raise CurlError("multiple URLs in one curl command")
            req.url = token
            i += 1
            continue
        if token == "--":
            positional_only = True
            i += 1
            continue
        if token.startswith("--"):
            name, sep, inline = token.partition("=")
            if name in SUPPORTED_LONG_FLAG:
                if sep:
                    raise CurlError(f"{name} takes no value")
                field = SUPPORTED_LONG_FLAG[name]
                if field == "insecure":
                    req.insecure = True
                else:
                    req.compressed = True
            elif name in SUPPORTED_LONG_VALUE:
                if sep:
                    value = inline
                else:
                    i += 1
                    if i >= len(tokens):
                        raise CurlError(f"{name} needs a value")
                    value = tokens[i]
                _set_field(req, SUPPORTED_LONG_VALUE[name], value)
            else:
                raise UnsupportedOptionError(f"unsupported option: {name}")
            i += 1
            continue
        # Short options: -XPOST, -H'...', -k, or clustered booleans.
        j = 1
        while j < len(token):
            letter = token[j]
            if letter in SHORT_FLAG:
                req.insecure = True
                j += 1
            elif letter in SHORT_VALUE:
                rest = token[j + 1 :]
                if rest:
                    value = rest
                else:
                    i += 1
                    if i >= len(tokens):
                        raise CurlError(f"-{letter} needs a value")
                    value = tokens[i]
                _set_field(req, SHORT_VALUE[letter], value)
                j = len(token)
            else:
                raise UnsupportedOptionError(f"unsupported option: -{letter}")
        i += 1
    if req.url is None:
        raise CurlError("no URL in the curl command")
    return req


def _json_body(data: str | None) -> object:
    if data is None:
        return None
    try:
        parsed = json.loads(data)
    except (json.JSONDecodeError, ValueError):
        return None
    if isinstance(parsed, (dict, list)):
        return parsed
    return None


def _effective_headers(req: Request) -> list[tuple[str, str]]:
    headers = list(req.headers)
    names = {name.lower() for name, _ in headers}
    data = req.data
    if data is not None:
        if req.is_json:
            if "content-type" not in names:
                headers.append(("Content-Type", "application/json"))
            if "accept" not in names:
                headers.append(("Accept", "application/json"))
        elif "content-type" not in names:
            headers.append(("Content-Type", "application/x-www-form-urlencoded"))
    return headers


def _py_str(value: str) -> str:
    return json.dumps(value)


def generate_python(req: Request) -> str:
    method = req.method_final.lower()
    headers = _effective_headers(req)
    json_body = _json_body(req.data) if req.is_json else None
    if req.is_json and json_body is None and req.data is not None:
        json_body = req.data
    lines = ["import requests", "", f"response = requests.{method}("]
    lines.append(f"    {_py_str(req.url)},")
    if headers:
        lines.append("    headers={")
        for name, value in headers:
            lines.append(f"        {_py_str(name)}: {_py_str(value)},")
        lines.append("    },")
    if json_body is not None:
        if isinstance(json_body, (dict, list)):
            body = pprint.pformat(json_body, indent=2, width=80)
            indented = "\n".join("    " + line for line in body.splitlines())
            lines.append(f"    json={indented.strip()},")
        else:
            lines.append(f"    json={_py_str(str(json_body))},")
    elif req.data is not None:
        lines.append(f"    data={_py_str(req.data)},")
    if req.auth is not None:
        lines.append(f"    auth={req.auth!r},")
    if req.insecure:
        lines.append("    verify=False,  # the curl command used -k/--insecure")
    lines.append("    timeout=30,")
    lines.append(")")
    if req.compressed:
        lines.append("# Note: --compressed was ignored; requests decompresses responses automatically.")
    lines.append("print(response.status_code)")
    lines.append("print(response.text)")
    return "\n".join(lines) + "\n"


def generate_js(req: Request) -> str:
    method = req.method_final
    headers = _effective_headers(req)
    json_body = _json_body(req.data) if req.is_json else None
    lines = [f'const response = await fetch({_py_str(req.url)}, {{']
    lines.append(f'  method: "{method}",')
    if headers or req.auth is not None:
        lines.append("  headers: {")
        for name, value in headers:
            lines.append(f"    {_py_str(name)}: {_py_str(value)},")
        if req.auth is not None:
            user, password = req.auth
            lines.append(
                f'    "Authorization": "Basic " + btoa({_py_str(f"{user}:{password}")}),'
            )
        lines.append("  },")
    if json_body is not None:
        if isinstance(json_body, (dict, list)):
            body = json.dumps(json_body, indent=2)
            lines.append(f"  body: JSON.stringify({body}),")
        else:
            lines.append(f"  body: JSON.stringify({_py_str(str(json_body))}),")
    elif req.data is not None:
        lines.append(f"  body: {_py_str(req.data)},")
    lines.append("});")
    if req.insecure:
        lines.append("// Note: --insecure has no fetch equivalent; TLS is still verified.")
    if req.compressed:
        lines.append("// Note: --compressed was ignored; fetch decompresses responses automatically.")
    lines.append("console.log(response.status);")
    lines.append("console.log(await response.text());")
    return "\n".join(lines) + "\n"


def convert(command: str, target: str = "both") -> dict:
    req = parse_curl(command)
    result: dict[str, str] = {}
    if target in ("python", "both"):
        result["python"] = generate_python(req)
    if target in ("js", "both"):
        result["js"] = generate_js(req)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="curl-to-code",
        description="Convert a curl command into Python requests and JavaScript fetch code.",
    )
    parser.add_argument("command", nargs="?", help='the curl command, e.g. "curl https://example.com"')
    parser.add_argument("--target", choices=["python", "js", "both"], default="both")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    args = parser.parse_args(argv)

    command = args.command
    if command is None:
        command = sys.stdin.read()
    if not command or not command.strip():
        parser.print_usage(sys.stderr)
        print("curl-to-code: no curl command given", file=sys.stderr)
        return 1
    try:
        result = convert(command, target=args.target)
    except UnsupportedOptionError as exc:
        print(f"curl-to-code: {exc}", file=sys.stderr)
        return 2
    except CurlError as exc:
        print(f"curl-to-code: {exc}", file=sys.stderr)
        return 1

    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        if "python" in result:
            print(result["python"], end="")
        if "js" in result:
            if "python" in result:
                print()
            print(result["js"], end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

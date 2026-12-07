"""Tests for curl-to-code: parsing, both generators, CLI exit codes."""

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from curl_to_code import convert, generate_js, generate_python, parse_curl  # noqa: E402

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


def run_cli(*args, stdin=None):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "curl_to_code.py"), *args],
        capture_output=True,
        text=True,
        input=stdin,
    )


def test_simple_get():
    code = generate_python(parse_curl("curl https://example.com/api"))
    assert "requests.get(" in code
    assert '"https://example.com/api"' in code
    assert "timeout=30" in code


def test_query_string_preserved():
    code = generate_python(parse_curl("curl 'https://example.com/search?q=hello&page=2'"))
    assert '"https://example.com/search?q=hello&page=2"' in code


def test_post_with_json_data_emits_dict():
    code = generate_python(parse_curl("curl -X POST https://example.com/api -d '{\"name\": \"a\", \"n\": 3}'"))
    assert "requests.post(" in code
    assert "json=" in code
    assert "'name': 'a'" in code
    assert "'n': 3" in code
    assert '"Content-Type": "application/json"' in code


def test_data_without_explicit_method_defaults_to_post():
    code = generate_python(parse_curl("curl https://example.com/api -d 'a=1'"))
    assert "requests.post(" in code


def test_non_json_data_emits_string():
    code = generate_python(parse_curl("curl https://example.com/api -d 'a=1&b=2'"))
    assert 'data="a=1&b=2"' in code
    assert '"Content-Type": "application/x-www-form-urlencoded"' in code


def test_headers():
    code = generate_python(parse_curl("curl https://example.com -H 'Accept: application/json' -H 'X-Token: abc'"))
    assert '"Accept": "application/json"' in code
    assert '"X-Token": "abc"' in code


def test_basic_auth():
    code = generate_python(parse_curl("curl https://example.com -u alice:secret"))
    assert "auth=('alice', 'secret')" in code


def test_user_agent_flag():
    code = generate_python(parse_curl("curl https://example.com -A 'MyAgent/1.0'"))
    assert '"User-Agent": "MyAgent/1.0"' in code


def test_data_urlencode():
    code = generate_python(parse_curl("curl https://example.com -d 'a=1' --data-urlencode 'q=hello world'"))
    assert 'data="a=1&q=hello+world"' in code


def test_delete_method():
    code = generate_python(parse_curl("curl -X DELETE https://example.com/items/1"))
    assert "requests.delete(" in code


def test_insecure_flag():
    code = generate_python(parse_curl("curl -k https://example.com"))
    assert "verify=False" in code
    assert "-k/--insecure" in code


def test_compressed_is_noted():
    code = generate_python(parse_curl("curl --compressed https://example.com"))
    assert "--compressed was ignored" in code


def test_url_long_option():
    req = parse_curl("curl --url https://example.com/api")
    assert req.url == "https://example.com/api"


def test_js_output_shape():
    code = generate_js(parse_curl("curl -X POST https://example.com/api -H 'Accept: application/json' -d '{\"a\": 1}'"))
    assert 'await fetch("https://example.com/api"' in code
    assert 'method: "POST"' in code
    assert "JSON.stringify(" in code
    assert "console.log(await response.text())" in code


def test_js_basic_auth_header():
    code = generate_js(parse_curl("curl https://example.com -u alice:secret"))
    assert '"Authorization": "Basic " + btoa("alice:secret")' in code


def test_both_targets_output():
    result = convert("curl https://example.com", target="both")
    assert "requests.get(" in result["python"]
    assert "await fetch(" in result["js"]


def test_cli_unsupported_option_exits_two():
    result = run_cli("curl https://example.com --proxy http://proxy:8080")
    assert result.returncode == 2
    assert "--proxy" in result.stderr


def test_cli_non_curl_input_exits_one():
    result = run_cli("wget https://example.com")
    assert result.returncode == 1
    assert "not a curl command" in result.stderr


def test_cli_no_url_exits_one():
    result = run_cli("curl -H 'Accept: application/json'")
    assert result.returncode == 1


def test_cli_stdin_input():
    result = run_cli(stdin="curl https://example.com\n")
    assert result.returncode == 0
    assert "requests.get(" in result.stdout


def test_cli_json_format():
    result = run_cli("curl https://example.com", "--format", "json")
    assert result.returncode == 0
    data = json.loads(result.stdout)
    assert "requests.get(" in data["python"]
    assert "await fetch(" in data["js"]


def test_cli_target_python_only():
    result = run_cli("curl https://example.com", "--target", "python")
    assert result.returncode == 0
    assert "requests.get(" in result.stdout
    assert "fetch(" not in result.stdout


def test_line_continuations():
    code = generate_python(parse_curl("curl https://example.com \\\n  -H 'Accept: application/json'"))
    assert '"Accept": "application/json"' in code

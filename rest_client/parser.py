import base64
import re
from typing import Dict, List, Mapping, Optional, Tuple

from .request import Request

BOUNDARY = "###"

VARIABLES_RE = re.compile(r"^@(\w+)\s*=\s*(.+)$", re.MULTILINE)
BASIC_AUTH_RE = re.compile(r"^basic(?:\s+(.*))?$", re.IGNORECASE)


class ParserError(Exception):
    pass


def parse(
    contents: str, pos: int, dotenv_vars: Optional[Dict[str, Optional[str]]] = None
) -> Optional[Request]:
    """
    Constructs a Request object from the contents of the view and the position
    of the cursor in it.

    Query params can be set on the same line as the method and URL or in the
    lines immediately following if they are indented.

    Request headers can be set after the initial method, URL and query params block.

    The request body can be defined by leaving a blank line after the first
    URL and headers block. Note a Content-Type header must but defined.

    Example:

    POST https://httpbin.org
      ?foo=bar
      &bar=baz
    Authentication: Bearer some-JWT-token
    Content-Type: application/json

    {
        "key": "value",
        "payload": true
    }

    """
    dotenv_vars = {} if dotenv_vars is None else dotenv_vars
    try:
        variables = _get_variables(contents)
        block = _get_request_block(contents, pos)
        if block == "":
            return None
        block = _apply_variable_substitution(
            block,
            variables,
            {k: v if v is not None else "" for k, v in dotenv_vars.items()},
        )
        return _parse_request_block(block)
    except ValueError as exc:
        raise ParserError("Error parsing request block") from exc


def _get_variables(contents: str) -> Mapping[str, str]:
    return {name: value.strip() for name, value in VARIABLES_RE.findall(contents)}


def _get_request_block(contents: str, pos: int) -> str:
    top = contents.rfind(BOUNDARY, 0, pos)
    bottom = contents.find(BOUNDARY, pos)
    start = top if top != -1 else 0
    end = bottom if bottom != -1 else None
    block = contents[start:end].strip()
    lines = (
        line
        for line in block.splitlines()
        if not (line.startswith("#") or line.startswith("@"))
    )
    return "\n".join(lines).strip()


def _parse_request_block(block: str) -> Request:
    [url_section, *body_section] = block.split("\n\n", maxsplit=1)
    method, url, headers = _parse_url_section(url_section)
    body = None
    if body_section:
        body = body_section[0].strip() or None
    return Request(url=url, method=method, headers=headers, body=body)


def _parse_url_section(
    url_section: str,
) -> Tuple[str, str, Optional[Mapping[str, str]]]:
    method = "GET"
    headers = None
    [url, *query_params_header_lines] = url_section.splitlines()
    if " " in url:
        method, url = url.split(maxsplit=1)

    header_lines: List[str] = []
    for line in query_params_header_lines:
        if line.startswith(" ") or line.startswith("\t"):
            if not header_lines:
                url += line.strip()
            else:
                raise ParserError("Query parameter lines must follow the URL line")
        else:
            header_lines.append(line)

    headers = _parse_headers_section(header_lines)

    return method, url, headers


def _parse_headers_section(
    headers_section: List[str],
) -> Optional[Mapping[str, str]]:
    headers = {}
    for line in headers_section:
        key, value = line.split(":", maxsplit=1)
        key = key.strip()
        value = value.strip()
        headers[key] = _encode_basic_auth_header(key, value)

    return headers if headers else None


def _encode_basic_auth_header(key: str, value: str) -> str:
    if key.lower() != "authorization":
        return value

    basic_auth_match = BASIC_AUTH_RE.match(value)
    if basic_auth_match is None:
        return value

    credentials = basic_auth_match.group(1) or ""
    if ":" not in credentials:
        raise ParserError(
            "Basic authorization credentials must use the format 'username:password'"
        )

    encoded_credentials = base64.b64encode(credentials.encode("utf-8")).decode("ascii")
    return f"Basic {encoded_credentials}"


def _apply_variable_substitution(
    block: str, variables: Mapping[str, str], dotenv_vars: Dict[str, str]
) -> str:
    for name, value in dotenv_vars.items():
        block = block.replace("{{$dotenv %s}}" % name, value)
    for name, value in variables.items():
        block = block.replace("{{%s}}" % name, value)
    return block

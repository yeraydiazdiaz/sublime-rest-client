from pathlib import Path

import pytest

from rest_client import Request, parser


def test_single_line_no_method() -> None:
    contents = "https://example.com"

    req = parser.parse(contents, 0)

    assert req == Request(url="https://example.com")


def test_single_line_method() -> None:
    contents = "POST https://example.org"

    req = parser.parse(contents, 0)

    assert req == Request(url="https://example.org", method="POST")


@pytest.mark.parametrize("sep", ("\n", "\r\n"))
@pytest.mark.parametrize(
    "pos,expected_request",
    [
        (5, Request(url="https://example.org", method="POST")),
        (32, Request(url="https://example.com", method="GET")),
        (60, Request(url="https://another-example.com", method="GET")),
    ],
)
def test_multiple_lines(pos: int, expected_request: Request, sep: str) -> None:
    contents = "\n".join(
        [
            "POST https://example.org",
            "###",
            "\n",
            "https://example.com",
            "###",
            "\n",
            "https://another-example.com",
        ]
    )

    req = parser.parse(contents, pos)

    assert req == expected_request


@pytest.mark.parametrize("sep", ("\n", "\r\n"))
def test_query_args_on_same_line(sep: str) -> None:
    contents = sep.join(
        [
            "https://example.org?foo=bar&fizz=buzz",
        ]
    )

    req = parser.parse(contents, 0)

    assert req == Request(url="https://example.org?foo=bar&fizz=buzz")


@pytest.mark.parametrize("sep", ("\n", "\r\n"))
def test_query_args_on_following_line(sep: str) -> None:
    contents = sep.join(
        [
            "https://example.org",
            "    ?foo=bar",
            "    &fizz=buzz",
        ]
    )

    req = parser.parse(contents, 0)

    assert req == Request(url="https://example.org?foo=bar&fizz=buzz")


@pytest.mark.parametrize("sep", ("\n", "\r\n"))
def test_query_args_must_be_indented(sep: str) -> None:
    contents = sep.join(
        [
            "https://example.org",
            "?foo=bar",
            "&fizz=buzz",
        ]
    )

    with pytest.raises(parser.ParserError):
        _ = parser.parse(contents, 0)


@pytest.mark.parametrize("sep", ("\n", "\r\n"))
def test_headers(sep: str) -> None:
    contents = sep.join(
        [
            "https://example.org",
            "  ?foo=bar",
            "  &fizz=buzz",
            "content-type: application/json",
            "authentication: bearer abc:123",
        ]
    )

    req = parser.parse(contents, 0)

    assert req == Request(
        url="https://example.org?foo=bar&fizz=buzz",
        headers={
            "authentication": "bearer abc:123",
            "content-type": "application/json",
        },
    )


@pytest.mark.parametrize("sep", ("\n", "\r\n"))
def test_headers_must_not_be_mixed_with_query_params(sep: str) -> None:
    contents = sep.join(
        [
            "https://example.org",
            "  ?foo=bar",
            "content-type: application/json",
            "  &fizz=buzz",
            "authentication: bearer 123",
        ]
    )

    with pytest.raises(parser.ParserError):
        _ = parser.parse(contents, 0)


@pytest.mark.parametrize("sep", ("\n", "\r\n"))
@pytest.mark.parametrize(
    "header, expected_authorization",
    [
        ("Authorization: Basic user:passwd", "Basic dXNlcjpwYXNzd2Q="),
        ("authorization: bAsIc  user:pa:ss", "Basic dXNlcjpwYTpzcw=="),
        ("Authorization: Basic café:pässword", "Basic Y2Fmw6k6cMOkc3N3b3Jk"),
        ("Authorization: Bearer token", "Bearer token"),
    ],
)
def test_authorization_header(
    sep: str, header: str, expected_authorization: str
) -> None:
    contents = sep.join(["https://example.org", header])

    req = parser.parse(contents, 0)

    assert req == Request(
        url="https://example.org",
        headers={header.split(":", 1)[0]: expected_authorization},
    )


@pytest.mark.parametrize("sep", ("\n", "\r\n"))
def test_basic_authorization_header_uses_substituted_variables(sep: str) -> None:
    contents = sep.join(
        [
            "@username = user",
            "https://example.org",
            "Authorization: Basic {{username}}:{{$dotenv password}}",
        ]
    )

    req = parser.parse(contents, 0, {"password": "passwd"})

    assert req == Request(
        url="https://example.org", headers={"Authorization": "Basic dXNlcjpwYXNzd2Q="}
    )


@pytest.mark.parametrize("value", ("Basic username", "Basic", "Basic   "))
def test_basic_authorization_header_requires_username_and_password(value: str) -> None:
    contents = "\n".join(["https://example.org", f"Authorization: {value}"])

    with pytest.raises(parser.ParserError, match="username:password"):
        _ = parser.parse(contents, 0)


@pytest.mark.parametrize("sep", ("\n", "\r\n"))
def test_variable_substitution(sep: str) -> None:
    contents = sep.join(
        [
            "@token = 1234",
            "@foo=bar",
            "https://example.org",
            "  ?foo={{foo}}",
            "content-type: application/json",
            "authentication: bearer {{token}}",
        ]
    )

    req = parser.parse(contents, 0)

    assert req == Request(
        url="https://example.org?foo=bar",
        headers={"authentication": "bearer 1234", "content-type": "application/json"},
    )


@pytest.mark.parametrize("sep", ("\n", "\r\n"))
def test_variable_substitution_last_name_is_used(sep: str) -> None:
    contents = sep.join(
        [
            "@token = 1234",
            "@foo=bar",
            "@token = 4567",
            "# a comment",
            "https://example.org",
            "  ?foo={{foo}}",
            "content-type: application/json",
            "authentication: bearer {{token}}",
            "",
            '{"token": {{token}}}',
        ]
    )

    req = parser.parse(contents, 0)

    assert req == Request(
        url="https://example.org?foo=bar",
        headers={"authentication": "bearer 4567", "content-type": "application/json"},
        body='{"token": 4567}',
    )


@pytest.mark.parametrize("sep", ("\n", "\r\n"))
def test_variable_substitution_dotenv(sep: str) -> None:
    contents = sep.join(
        [
            "@int = 2",
            "https://example.org",
            "content-type: application/json",
            "authentication: bearer {{$dotenv token}}",
            "",
            '{"dotenv": {{$dotenv int}}, "local": {{int}}}',
        ]
    )

    req = parser.parse(contents, 0, {"token": "1234", "int": "1"})

    assert req == Request(
        url="https://example.org",
        headers={"authentication": "bearer 1234", "content-type": "application/json"},
        body='{"dotenv": 1, "local": 2}',
    )


@pytest.mark.parametrize("sep", ("\n", "\r\n"))
def test_body_must_be_treated_as_rest_of_block(sep: str) -> None:
    contents = sep.join(
        [
            "POST https://example.org",
            "content-type: application/json",
            "",
            "",
            '{ "foo": "bar",',
            "",
            "",
            '"fizz": "buzz" }',
        ]
    )

    req = parser.parse(contents, 0)

    assert req == Request(
        url="https://example.org",
        method="POST",
        headers={"content-type": "application/json"},
        body="\n".join(['{ "foo": "bar",', "", "", '"fizz": "buzz" }']),
    )


def test_client_cert_path_is_relative_to_request_file(tmp_path: Path) -> None:
    contents = "\n".join(
        [
            "@client_cert = certs/client.pem",
            "https://example.org",
        ]
    )

    req = parser.parse(contents, 0, base_dir=str(tmp_path))

    assert req.client_cert == str(tmp_path / "certs" / "client.pem")


def test_client_cert_key_and_password(tmp_path: Path) -> None:
    contents = "\n".join(
        [
            "@client_cert = certs/client.pem",
            "@key_file = certs/client.key",
            "@key_password = secret",
            "https://example.org",
        ]
    )

    req = parser.parse(contents, 0, base_dir=str(tmp_path))

    assert req.client_cert == str(tmp_path / "certs" / "client.pem")
    assert req.key_file == str(tmp_path / "certs" / "client.key")
    assert req.key_password == "secret"


def test_client_cert_key_password_from_dotenv(tmp_path: Path) -> None:
    contents = "\n".join(
        [
            "@client_cert = certs/client.pem",
            "@key_file = certs/client.key",
            "@key_password = {{$dotenv KEY_PASSWORD}}",
            "https://example.org",
        ]
    )

    req = parser.parse(
        contents, 0, dotenv_vars={"KEY_PASSWORD": "secret"}, base_dir=str(tmp_path)
    )

    assert req.client_cert == str(tmp_path / "certs" / "client.pem")
    assert req.key_file == str(tmp_path / "certs" / "client.key")
    assert req.key_password == "secret"


def test_client_cert_absolute_path_is_unchanged(tmp_path: Path) -> None:
    cert_path = tmp_path / "client.pem"
    contents = "\n".join(
        [
            f"@client_cert = {cert_path}",
            "https://example.org",
        ]
    )

    req = parser.parse(contents, 0, base_dir=str(tmp_path))

    assert req.client_cert == str(cert_path)

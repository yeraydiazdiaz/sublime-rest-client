# Changelog

## Unreleased

- Keep Unicode characters readable in formatted JSON responses and respect
  `format_json_sort_keys` independently of indentation.

## 1.2.4 (2026-12-23)

- Fix crash when no request block at position
- Do not require basic auth to have username:password form
  + The header value now respects the original value and only encodes the header if it
  is in that form

## 1.2.3 (2026-08-10)

- Add support for automatic basic auth
  + Users can now set the username and password in the request file as
  `Authorization: Basic USER:PASSWORD`, the plugin will encode the header before sending
  the request.
- Improve syntax allowing defining each request as a symbol, instead of comments
which are not as useful.

## 1.2.2 (2026-08-05)

- Set triple hash comments as symbols in syntax
  + To allow quick navigation between request definitions in a single file.
- Improve response highlighting (@ilkiri23)
- Fix incorrect splitting of body (@ilkiri23)
- Add edit_settings to commands (@ilkiri23)

## 1.2.1 (2026-01-24)

- Support for proxies.
- New option for showing response view in a panel (@james-black)

## 1.2.0 (2025-03-22)

- Upgrade urllib3 to 2.2.3.
- Add support for dotenv files.

## 1.1.0 (2024-05-02)

- Add ability to set host settings. Users can now define settings that will only be
applied to a specific host. These will need to be specified under `host_settings` in the
REST Client settings, e.g.:

```json
{
    "host_settings": {
        "localhost:8080": {
            "disable_ssl_validation": true
        }
    }
}
```

- Allow disabling of SSL validation. This is *not* recommended for general use as it
can lead to man-in-the-middle attacks, however, in specific circumstances it can be
necessary so it is allowed only as a per-host setting as described above.

## 1.0.2 (2024-04-23)

- Switch settings menu to side-by-side base and user files.

## 1.0.1 (2024-03-21)

- Add settings menu.

## 1.0.0 (2024-03-10)

- Add option to format JSON responses based on settings:
  + If `format_json` is set to `true`, responses with a Content-Type header including
  `application/json` will be formatted.
  + `format_json_indent` controls the number of spaces per indentation level,
  + Set `format_json_sort_keys` to `true` to sort the keys in alphabetical order.

## 0.2.2 (2023-10-15)

- Show message on status bar when an error occurs during parsing of a request block.
- Fix incorrectly parsing headers whose value includes a colon.

## 0.2.1 (2023-08-18)

- Upgrade urllib3 to 2.0.4

## 0.2.0 (2022-07-19)

- Upgrade urllib3 to 1.26.10
- Encode payload as UTF-8: urllib3 will default to encoding payloads as latin-1,
when the payload has characters out of the range urllib3
will raise an error. Encode the payload as utf-8 as suggested.
- Show errors on new tab: Previously errors would print a message to the status bar and
the traceback to the developer console, now message and traceback are printed to a new
tab.

## 0.1.0 (2022-05-04)

- Initial release

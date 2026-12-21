# binaric-url

A clean, reusable, 100% pure [Binaric](https://github.com/) library for RFC 3986
percent-encoding/decoding, absolute-URL parsing/validation, and query-string
helpers.

- **Pure**: every public root has `[]` effects, no capabilities, and no external
  dependencies (all code is Binaric `.sexpr` RVSDG; nothing else).
- **Strict RFC 3986**: unreserved bytes are `A-Z a-z 0-9 - _ . ~`; encoding emits
  uppercase `%XX`; decoding accepts upper/lowercase hex, rejects truncated and
  non-hex escapes, and rejects decoded output that is not valid UTF-8.
- **No 64 KiB buffer wall**: parsers scan via `bytes_at` and return views with
  `bytes_slice`; builders (encode/decode) emit in `<= 32 KiB` chunks joined with
  `bytes_concat`, so strings larger than 65,535 bytes round-trip cleanly.
- **Deterministic duplicate keys**: `query_get` returns the **first** match.

## License

MIT — see `LICENSE`. Copyright (c) 2026 Creative Artistic Technology Camp.

## Public API

| Root | Signature | Semantics |
| --- | --- | --- |
| `url_encode` | `(str) -> (str)` | Percent-encode for a URL component. Each byte outside `A-Za-z0-9-_.~` becomes `%XX` (uppercase). Space becomes `%20`. `+` is **not** unreserved, so it becomes `%2B`. |
| `url_encode_form` | `(str) -> (str)` | Like `url_encode`, except space `0x20` becomes `+`. |
| `url_decode` | `(str) -> (bool ok, str decoded)` | Component/path decoding. `%XX` decoded strictly; a literal `+` stays `+`. Returns `(false, "")` on a truncated/non-hex escape or invalid UTF-8. |
| `url_decode_form` | `(str) -> (bool ok, str decoded)` | Form/query decoding. `+` becomes space; `%XX` decoded strictly. Returns `(false, "")` on a malformed escape or invalid UTF-8. |
| `url_validate` | `(str) -> (bool)` | Validates `scheme://[userinfo@]host[:port][path][?query][#fragment]`. Scheme `[A-Za-z][A-Za-z0-9+.-]*`, `://` required, non-empty host (hostname / IPv4 / bracketed `[IPv6]` with matching `]` and non-empty content), optional port digits in `1..=65535`, and no whitespace/control bytes (`< 0x20`, `0x20`, `0x7f`) anywhere. |
| `url_parse_scheme` | `(str) -> (bool ok, str scheme)` | Lowercased ASCII scheme (e.g. `HTTPS://...` → `(true, "https")`). `(false, "")` if the URL is invalid. |
| `url_parse_host` | `(str) -> (bool ok, str host)` | Host with userinfo (last `@` in the authority) and `:port` stripped. Preserves brackets on `[::1]`. Lowercases ASCII. `(false, "")` if invalid. |
| `url_parse_port` | `(str) -> (bool ok, i64 port)` | Explicit port must be digits in `1..=65535`; otherwise the default for the scheme (`http`→80, `https`→443, any other valid scheme→0). `(false, 0)` if the URL is invalid. |
| `url_parse_path` | `(str) -> (bool ok, str path)` | Raw path between the end of the authority and `?` / `#` / end (verbatim; `""` if omitted; never an invented `/`). `(false, "")` if invalid. |
| `url_parse_query` | `(str) -> (bool ok, str query)` | Raw query without the leading `?` (`""` if absent). `(false, "")` if invalid. |
| `url_parse_fragment` | `(str) -> (bool ok, str fragment)` | Raw fragment without the leading `#` (`""` if absent). `(false, "")` if invalid. |
| `query_get` | `(str query, str key) -> (bool found, str value)` | Looks up `key` (passed decoded) in a raw query with or without a leading `?`. Splits on `&`, splits each pair on the first `=`, form-decodes name and value. Pairs without `=` have value `""`. First match wins; empty segments (`a=1&&b=2`) are skipped. `(false, "")` if absent or if a matching pair has invalid percent-encoding/UTF-8. |
| `query_append` | `(str query, str key, str value) -> (str)` | Form-encodes key and value as `<enc_k>=<enc_v>`. If `query` is empty or `?`, returns the pair alone; otherwise appends `&` + the pair (nothing else stripped). |

## Layout

```
binaric-url/
├── README.md          # this file
├── LICENSE            # MIT
├── FEEDBACK.md        # compiler/skill friction notes
├── binaric.json       # manifest: 13 roots, bundle target, 134 native tests
├── lib/               # library .sexpr sources (public roots + internal helpers)
├── test/              # pure test wrappers + oracle.py (differential vs urllib)
├── .binaric/          # git-native object store (layout v2)
└── dist/              # built bundle (gitignored)
```

## Published package

The library ships as one signed package in the catalog published at
<https://lpreimesberger.github.io/binaric-url>. Trust keys are committed in
[`keys/`](keys/).

| package | effects | bundle id |
| --- | --- | --- |
| `binaric-url` | none (pure) | `303563cedc9d97ed0f46dd92a52a968bd0fe6dfc116ebe017d4275df49297db4` |

Record `seq` 1, license `MIT`, author fingerprint
`d330227ca04ca3303d74d0ba31b67f207725f0b8c671b6077db85fb6a218e023`.

```sh
binaric pkg search --index https://lpreimesberger.github.io/binaric-url \
  --trust keys/catalog.bpub.json
```

## Build & test

Run from the repo root (requires the `binaric` CLI on `PATH`):

```sh
binaric project check           # 0 errors
binaric project test            # 134/134 native tests
binaric project build --all     # builds dist/binaric-url.bnr
binaric bundle inspect dist/binaric-url.bnr   # 13 roots, [] effects, [] caps
python3 test/oracle.py          # differential oracle vs Python urllib.parse
```

`test/oracle.py` imports `lib/` into a **temporary** store (removed on exit) and
never reads or writes the repo's `.binaric/`. It runs 400+ checks against
`urllib.parse.quote`, `quote_plus`, `unquote`, `unquote_plus`, `urlsplit`, and
`parse_qs`, including a `> 64 KiB` encode/decode round-trip.

## Examples

```text
url_encode("hello world")              => "hello%20world"
url_encode("café")                     => "caf%C3%A9"
url_encode_form("hello world")         => "hello+world"
url_decode("hello%20world")            => (true, "hello world")
url_decode("a+b")                      => (true, "a+b")
url_decode_form("hello+world")         => (true, "hello world")
url_decode("a%FF")                     => (false, "")        ; invalid UTF-8
url_decode("a%2")                      => (false, "")        ; truncated

url_validate("https://example.com")             => true
url_validate("https://example.com:0")           => false
url_validate("https://example.com:65536")       => false
url_validate("https:///foo")                    => false

url_parse_scheme("HTTPS://example.com")         => (true, "https")
url_parse_host("http://user:pass@Host:8080")    => (true, "host")
url_parse_host("http://[::1]:8443")             => (true, "[::1]")
url_parse_port("https://example.com")           => (true, 443)
url_parse_port("https://example.com:8080")      => (true, 8080)
url_parse_path("https://example.com")           => (true, "")
url_parse_path("https://example.com/api/v1")    => (true, "/api/v1")
url_parse_query("https://example.com?a=1&b=2")  => (true, "a=1&b=2")
url_parse_fragment("https://example.com#top")   => (true, "top")

query_get("a=1&a=2", "a")        => (true, "1")     ; first match
query_get("flag&a=1", "flag")    => (true, "")
query_get("?%61=1", "a")         => (true, "1")
query_get("a=hello+world", "a")  => (true, "hello world")
query_append("x=1", "a b", "c")  => "x=1&a+b=c"
```

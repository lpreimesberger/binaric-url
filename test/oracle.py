#!/usr/bin/env python3
# Copyright (c) 2026 Creative Artistic Technology Camp
# SPDX-License-Identifier: MIT
"""
Differential oracle for binaric-url against Python's urllib.parse.

This script imports the library from lib/ into a TEMPORARY .binaric store
(removed on exit), runs the public roots via the `binaric` CLI on PATH, and
compares results to Python's urllib.parse (quote, quote_plus, unquote,
unquote_plus, urlsplit, parse_qs).

It never reads or writes the repo's `.binaric/`.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def run_binaric(args, store, fuel="unlimited"):
    """Invoke binaric from PATH with a given store. Returns parsed results."""
    cmd = ["binaric"] + args
    # store run does not accept --fuel in this CLI version; we use `binaric run`
    # with a store for fuel control, or store run for simple cases.
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"binaric failed: {cmd}\nstderr: {p.stderr[:500]}\nstdout: {p.stdout[:200]}")
    return p.stdout, p.stderr


def parse_store_run(stdout):
    """Parse `binaric store run` JSON output -> list of decoded results."""
    d = json.loads(stdout)
    out = []
    for r in d["results"]:
        out.append(decode_result(r))
    return out


def decode_result(s):
    """Decode a Rust-Debug-ish result string like I64(3), Bool(true), Str("x"), Bytes(...)."""
    if s.startswith("I64("):
        return int(s[4:-1])
    if s.startswith("Bool("):
        return s[5:-1] == "true"
    if s.startswith("Str("):
        body = s[4:-1]
        return rust_debug_str(body)
    if s.startswith("Bytes("):
        body = s[6:-1]
        if body.startswith('#x"'):
            return bytes.fromhex(body[3:-1])
        return body.encode()
    raise ValueError(s)


def rust_debug_str(body):
    """body is a Rust Debug-quoted string, e.g. "\"hello\\n\"". Decode to Python str."""
    assert body.startswith('"') and body.endswith('"'), body
    inner = body[1:-1]
    out = []
    i = 0
    while i < len(inner):
        ch = inner[i]
        if ch == "\\":
            nxt = inner[i+1]
            if nxt == "n":
                out.append("\n"); i += 2
            elif nxt == "t":
                out.append("\t"); i += 2
            elif nxt == "r":
                out.append("\r"); i += 2
            elif nxt == "0":
                out.append("\0"); i += 2
            elif nxt == '"':
                out.append('"'); i += 2
            elif nxt == "\\":
                out.append("\\"); i += 2
            elif nxt == "u":
                # \u{XXXX}
                j = inner.index("}", i)
                out.append(chr(int(inner[i+3:j], 16)))
                i = j + 1
            else:
                out.append(nxt); i += 2
        else:
            out.append(ch); i += 1
    return "".join(out)


def make_store():
    """Create a temp store, import lib/, return path. Caller must remove it."""
    store = tempfile.mkdtemp(prefix="binaric-url-oracle-")
    # git init to get layout v2
    subprocess.run(["binaric", "git", "init"], cwd=store, capture_output=True, text=True)
    # import lib/ into the temp store
    p = subprocess.run(
        ["binaric", "project", "import-dir", os.path.join(ROOT, "lib"), "--store", store],
        capture_output=True, text=True,
    )
    if p.returncode != 0:
        raise RuntimeError(f"import-dir failed: {p.stderr[:500]}")
    return store


def store_run(store, name, *args):
    """Run a root in the temp store with the given string/int/bool args."""
    cmd = ["binaric", "store", "run", name, "--store", store]
    # store run signature: <name> [args...] [--store dir]; flags can go after args
    # Put args before --store.
    cmd = ["binaric", "store", "run", name] + [str(a) for a in args] + ["--store", store]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"store run failed: {cmd}\n{p.stderr[:500]}")
    return parse_store_run(p.stdout)



def run_with_fuel(store, wrapper_src, arg):
    """Run a small wrapper sexpr with --fuel unlimited against the temp store.
    Returns the parsed results list from the `results=[...]` stderr line."""
    with tempfile.NamedTemporaryFile("w", suffix=".sexpr", delete=False, dir=store) as f:
        f.write(wrapper_src)
        wpath = f.name
    try:
        p = subprocess.run(
            ["binaric", "run", wpath, "--store", store, "--fuel", "unlimited", arg],
            capture_output=True, text=True,
        )
        if p.returncode != 0:
            raise RuntimeError(f"run failed: {p.stderr[:500]}")
        # stderr last line: results=[ ... ]
        line = p.stderr.strip().split("\n")[-1]
        assert line.startswith("results=["), line[:80]
        inner = line[len("results=["):-1]
        return parse_results_list(inner)
    finally:
        os.unlink(wpath)


def parse_results_list(inner):
    """Parse a `results=[...]` list body like: I64(3), Str("x"), Bytes([104, 105]), Bool(true)."""
    out = []
    i = 0
    n = len(inner)
    while i < n:
        while i < n and inner[i] in " ,":
            i += 1
        if i >= n:
            break
        # read until matching close paren
        depth = 0
        start = i
        in_str = False
        esc = False
        while i < n:
            ch = inner[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0:
                        i += 1
                        break
            i += 1
        tok = inner[start:i].strip()
        out.append(decode_run_result(tok))
    return out


def decode_run_result(tok):
    """Decode one token from `binaric run` results list (Rust-style)."""
    if tok.startswith("I64("):
        return int(tok[4:-1])
    if tok.startswith("Bool("):
        return tok[5:-1] == "true"
    if tok.startswith("Str("):
        return rust_debug_str(tok[4:-1])
    if tok.startswith("Bytes("):
        body = tok[6:-1]
        if body.startswith("[") and body.endswith("]"):
            # Bytes([104, 105])
            nums = [int(x) for x in body[1:-1].split(",") if x.strip()]
            return bytes(nums)
        if body.startswith('#x"'):
            return bytes.fromhex(body[3:-1])
        return body.encode()
    raise ValueError(tok)


def main():
    store = make_store()
    failures = []
    total = 0

    def check(desc, got, want):
        nonlocal total
        total += 1
        if got != want:
            failures.append((desc, got, want))

    try:
        # ---------------- url_encode vs quote ----------------
        enc_cases = [
            "AZaz09-_.~",
            "hello world",
            "a+b",
            "100%",
            "/path/to/file",
            "café",
            "naïve",
            "😀",
            "日本語",
            "a=b&c=d",
            "!*'()",
            "~!@#$%^&*()_+-=[]{}|;:',.<>?/`",
            "",
            "a b c d e",
            "foo/bar baz",
        ]
        for s in enc_cases:
            want = urllib.parse.quote(s, safe="-_.~")
            got = store_run(store, "url_encode", s)[0]
            check(f"url_encode({s!r})", got, want)

        # ---------------- url_encode_form vs quote_plus ----------------
        for s in enc_cases:
            want = urllib.parse.quote_plus(s, safe="-_.~")
            got = store_run(store, "url_encode_form", s)[0]
            check(f"url_encode_form({s!r})", got, want)

        # ---------------- url_decode vs unquote ----------------
        dec_cases = [
            "hello%20world",
            "hello+world",
            "%2f",
            "%2F",
            "%c3%a9",
            "%C3%A9",
            "caf%C3%A9",
            "%F0%9F%98%80",
            "100%25",
            "a+b",
            "",
            "a%20b%20c",
            "no escapes",
        ]
        for s in dec_cases:
            # Python unquote: + stays literal, bad escapes pass through untouched.
            want = urllib.parse.unquote(s)
            got = store_run(store, "url_decode", s)
            check(f"url_decode({s!r}).ok", got[0], True)
            check(f"url_decode({s!r}).val", got[1], want)

        # malformed / invalid utf-8: urllib is lenient, our lib is strict -> expect ok=false
        for s in ["abc%", "abc%2", "abc%ZZ", "%FF", "%80", "%", "ab%4", "%2G"]:
            got = store_run(store, "url_decode", s)
            check(f"url_decode({s!r}).ok(strict)", got[0], False)
            check(f"url_decode({s!r}).val(empty)", got[1], "")

        # ---------------- url_decode_form vs unquote_plus ----------------
        for s in dec_cases:
            want = urllib.parse.unquote_plus(s)
            got = store_run(store, "url_decode_form", s)
            check(f"url_decode_form({s!r}).ok", got[0], True)
            check(f"url_decode_form({s!r}).val", got[1], want)
        for s in ["abc%ZZ", "%FF", "%", "%2G"]:
            got = store_run(store, "url_decode_form", s)
            check(f"url_decode_form({s!r}).ok(strict)", got[0], False)

        # ---------------- url_validate + component parsing vs urlsplit ----------------
        url_cases = [
            "https://example.com",
            "http://example.com",
            "ws://example.com",
            "my+scheme://host",
            "HTTPS://example.com",
            "http://user:pass@host:8080",
            "http://[::1]:8443",
            "http://[2001:db8::1]",
            "http://example.com/path",
            "http://example.com?a=1&b=2",
            "http://example.com#frag",
            "http://example.com/p?q=1#f",
            "http://example.com:65535",
            "http://192.168.1.1:80/x",
            "ftp://files.example.com:21/pub",
            "http://example.com/",
        ]
        for u in url_cases:
            sp = urllib.parse.urlsplit(u)
            got_v = store_run(store, "url_validate", u)[0]
            check(f"url_validate({u!r})", got_v, True)
            # scheme
            got_scheme = store_run(store, "url_parse_scheme", u)
            check(f"url_parse_scheme({u!r}).ok", got_scheme[0], True)
            check(f"url_parse_scheme({u!r}).val", got_scheme[1], sp.scheme.lower())
            # host: urlsplit().hostname strips IPv6 brackets, but the binaric-url
            # contract explicitly PRESERVES brackets on [::1] (see README).
            got_host = store_run(store, "url_parse_host", u)
            check(f"url_parse_host({u!r}).ok", got_host[0], True)
            py_host = sp.hostname.lower() if sp.hostname else ""
            if py_host and ":" in py_host:  # IPv6 -> re-bracket to match contract
                expected_host = "[" + py_host + "]"
            else:
                expected_host = py_host
            check(f"url_parse_host({u!r}).val", got_host[1], expected_host)
            # port (explicit or default)
            got_port = store_run(store, "url_parse_port", u)
            check(f"url_parse_port({u!r}).ok", got_port[0], True)
            if sp.port is not None:
                check(f"url_parse_port({u!r}).val", got_port[1], sp.port)
            else:
                default = {"http": 80, "https": 443}.get(sp.scheme.lower(), 0)
                check(f"url_parse_port({u!r}).val(default)", got_port[1], default)
            # path
            got_path = store_run(store, "url_parse_path", u)
            check(f"url_parse_path({u!r}).ok", got_path[0], True)
            check(f"url_parse_path({u!r}).val", got_path[1], sp.path)
            # query
            got_query = store_run(store, "url_parse_query", u)
            check(f"url_parse_query({u!r}).ok", got_query[0], True)
            check(f"url_parse_query({u!r}).val", got_query[1], sp.query)
            # fragment
            got_frag = store_run(store, "url_parse_fragment", u)
            check(f"url_parse_fragment({u!r}).ok", got_frag[0], True)
            check(f"url_parse_fragment({u!r}).val", got_frag[1], sp.fragment)

        # invalid urls
        bad_urls = [
            "https:///foo",
            "http://example.com:0",
            "http://example.com:65536",
            "http://example.com:abc",
            "http://example.com:",
            "http://exa mple.com",
            "http://example.com/\tx",
            "http://example.com/x\ny",
            "http://example.com/x\x7fy",
            "example.com",
            "1http://example.com",
            "http://[]",
            "http://",
        ]
        for u in bad_urls:
            got_v = store_run(store, "url_validate", u)[0]
            check(f"url_validate({u!r}).invalid", got_v, False)
            for root in ["url_parse_scheme", "url_parse_host", "url_parse_port",
                         "url_parse_path", "url_parse_query", "url_parse_fragment"]:
                got = store_run(store, root, u)
                check(f"{root}({u!r}).ok=false", got[0], False)

        # ---------------- query_get vs parse_qs (first match) ----------------
        qget_cases = [
            ("a=1&b=2", "b", "2"),
            ("a=1&a=2", "a", "1"),           # first-match
            ("a=1&&b=2", "b", "2"),
            ("?a=1", "a", "1"),              # leading ?
            ("%61=1", "a", "1"),             # encoded key
            ("a=hello%20world", "a", "hello world"),
            ("a=hello+world", "a", "hello world"),
            ("flag&a=1", "flag", ""),        # empty value
            ("a=x=y", "a", "x=y"),          # value containing '='
            ("k=v&k=w&z=1", "z", "1"),
        ]
        for q, k, want in qget_cases:
            got = store_run(store, "query_get", q, k)
            check(f"query_get({q!r},{k!r}).found", got[0], True)
            check(f"query_get({q!r},{k!r}).val", got[1], want)
            # cross-check with parse_qs (keep_blank_values) - parse_qs preserves order
            pq = urllib.parse.parse_qs(q, keep_blank_values=True)
            check(f"parse_qs agreement {q!r},{k!r}", pq.get(k, [None])[0] if k in pq else None, want if k in pq else None)

        # missing key
        for q, k in [("a=1&b=2", "c"), ("", "a"), ("a=1", "b")]:
            got = store_run(store, "query_get", q, k)
            check(f"query_get({q!r},{k!r}).notfound", got[0], False)
            check(f"query_get({q!r},{k!r}).empty", got[1], "")

        # malformed in matching pair -> false
        for q, k in [("a=%ZZ", "a"), ("a=%FF", "a"), ("a=%2", "a")]:
            got = store_run(store, "query_get", q, k)
            check(f"query_get({q!r},{k!r}).malformed", got[0], False)

        # ---------------- query_append round-trip through query_get ----------------
        append_cases = [
            ("", "a", "b"),
            ("?", "k", "v"),
            ("x=1", "a", "b"),
            ("", "hello world", "a b"),
            ("", "a+b", "c"),
            ("a=1", "key with space", "value&with=special"),
            ("", "k", "v/with?weird#chars"),
        ]
        for base, k, v in append_cases:
            got_append = store_run(store, "query_append", base, k, v)[0]
            # Expected by urllib:
            pair = urllib.parse.quote_plus(k) + "=" + urllib.parse.quote_plus(v)
            if base == "" or base == "?":
                want_append = pair
            else:
                want_append = base + "&" + pair
            check(f"query_append({base!r},{k!r},{v!r})", got_append, want_append)
            # round-trip: the appended value is findable by query_get (if key not already present)
            if base in ("", "?"):
                got_get = store_run(store, "query_get", got_append, k)
                check(f"roundtrip found({k!r})", got_get[0], True)
                check(f"roundtrip value({k!r})", got_get[1], v)

        # ---------------- >80 KiB round-trip (no 64KB buf_new wall) ----------------
        # `store run` has a small fixed fuel budget; use `binaric run <wrapper>
        # --store <temp store> --fuel unlimited` so a >80 KiB input can finish.
        # 70000 unreserved chars -> encoded length 70000 (> 65535, exercises the
        # chunked builder past the 64 KiB buf_new cap) and fits in argv.
        big = ("a" * 70000)
        enc_wrapper = "(program [] ((%s str)) -> (str)\n  (%e (call @url_encode %s))\n  (results %e))\n"
        enc = run_with_fuel(store, enc_wrapper, big)[0]
        check("big_encode_len", len(enc), 70000)
        dec_wrapper = "(program [] ((%s str)) -> (bool str)\n  ((%ok %d) (call @url_decode %s))\n  (results %ok %d))\n"
        dec = run_with_fuel(store, dec_wrapper, enc)
        check("big_decode_ok", dec[0], True)
        check("big_decode_roundtrip", dec[1], big)
        # Also exercise multibyte-expanding encoding past 64 KiB output with a
        # smaller argv: 22000 spaces -> %20 * 22000 = 66000 chars encoded.
        big2 = (" " * 22000)
        enc2 = run_with_fuel(store, enc_wrapper, big2)[0]
        check("big2_encode_len", len(enc2), 66000)
        dec2 = run_with_fuel(store, dec_wrapper, enc2)
        check("big2_decode_ok", dec2[0], True)
        check("big2_decode_roundtrip", dec2[1], big2)

    finally:
        shutil.rmtree(store, ignore_errors=True)

    print(f"oracle: {total} checks, {len(failures)} failures")
    if failures:
        for desc, got, want in failures[:50]:
            print(f"  FAIL {desc}: got={got!r} want={want!r}")
        sys.exit(1)
    print("oracle: OK")


if __name__ == "__main__":
    main()

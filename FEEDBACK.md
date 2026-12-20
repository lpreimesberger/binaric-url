# Compiler / Skill Friction Notes

Observations while authoring `binaric-url` in pure Binaric `.sexpr` RVSDG.

## Parse-time ergonomics

- **No nested expressions in value position.** Every literal/intermediate must be
  bound to a `%var` first. This makes arithmetic-heavy expressions verbose: e.g.
  `(prim and (prim lt a b) (prim lt b c))` must be expanded into 3+ bindings.
  A short inline-let or a `(let ...)` form (or accepting nested pure prims whose
  results are used once) would cut boilerplate significantly.
- **`select` cannot take literal branches.** `(select %cond %a %b)` requires
  `%a`/`%b` to be bare vars; a default like `(const i64 16)` must be bound first
  (`(%bad (const i64 16))`). Same for the `if`/`theta` init lists.
- **Multi-value `prim`/`call` results** require tuple destructuring
  `((%a %b) (prim ...))` — fine, but easy to miss when a single-var binding
  fails with "statement binds 1 output(s), but expression produces 2".
- **No `<=`/`>=` comparison primitives.** Only signed `lt`. Range checks like
  "is digit 48..57" must be written `47 < c < 58`, which is an off-by-one trap;
  the skill could mention this (or add `le`/`ge`).

## Theta loop semantics

- **`theta` runs at least once**, and `results` must be `1 + N` values where the
  first is the `%cont` bool. When the loop naturally exits because the index ran
  off the end, the *returned* state is the value computed in the *last* executed
  iteration — so a scanner that computes `nexti` and returns `nexti` on the
  final iteration overshoots by one (returns `n` instead of the delimiter, or
  vice-versa). The pattern that worked: return `select %cont %nexti %li`.
- **The loop body still executes once for empty input**, so any loop that emits
  one byte per iteration must guard the emit with `(select %lt %data %empty)`;
  otherwise `""` decodes/encodes to a stray `\0` byte. This was the source of two
  subtle bugs (empty `url_decode`/`url_encode` producing `\0`). Worth calling out
  in the skill's theta section.

## Store / CLI

- **`binaric store run` has no `--fuel` flag** in this build (`binaric 0.1+12`),
  and the default 10,000-step budget is hit quickly on any non-trivial string
  (e.g. ~3K chars). To run large inputs you must use `binaric run <file.sexpr>
  --store <dir> --fuel unlimited <arg>`, which requires a small wrapper `.sexpr`.
  A `--fuel` flag on `store run` (documented in the skill as
  `store run name [--fuel ...]`) would avoid the wrapper dance. Note also that
  `--fuel` placed after the subgraph name is consumed as a positional arg.
- **`binaric store put` creates layout v1** (a `manifest.json`), and only
  `binaric git init` requires layout v2 — so a `put`-heavy session must run
  `binaric store upgrade-layout` (or start with `binaric git init` and use
  `project import-dir`) before `git init` succeeds. Starting with `project
  import-dir` from a fresh `.binaric` avoids this.
- **`store run` references callees by name from the current store**, but the
  graph embeds the resolved hash; re-`put`ting a helper after a caller was stored
  leaves the caller pointing at the old hash until `store propagate` (or a clean
  `project import-dir` rebuild). This is expected (content-addressed), but the
  friction is that `store run <caller>` silently runs stale code after you edit
  a callee. `project import-dir` on a fresh store is the reliable way to rebuild
  the whole DAG in one shot.
- **Argument size**: passing a ~270 KB encoded string as a CLI arg hit
  `OSError: Argument list too long`. (Not a compiler issue — just a test-harness
  constraint handled in `test/oracle.py` by choosing a >64 KiB output that still
  fits in argv.)

## Good things

- Pure `[]`-effect functions, `bytes_at`/`bytes_slice`/`bytes_concat`/`buf_*`,
  and `str_from_bytes` UTF-8 validation (returning `false` on invalid bytes) made
  the RFC 3986 semantics and the chunked-builder design straightforward.
- `binaric project test` with `expect_bool`/`expect_i64`/`expect_str` is a clean
  way to pin down 134 edge cases without an external harness.

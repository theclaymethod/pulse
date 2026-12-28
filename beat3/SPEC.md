# Beat v3 language reference

Write **one `film(...)` call**. Inside it, put all evidence, calculations and claims in **`bind = { name = call(...), ... }`**. Put the ordered beats in **`story = [open(...), ..., close(...)]`**. Calls take named fields with `=`. Every beat needs a `view` and either `say` or `time`.

## Two complete films

A concept needs no evidence file. Save as `intro.beat` and run `beat3 check intro.beat --json`.

```beat
film(
  mode = concept,
  story = [
    open(view = poster(title = "Where does the load go?"), say = "Follow the load."),
    show(id = "cut", view = stage3d(title = "Inside the bearing",
         asset = thrust_bearing(balls = 14), orbit = deg(y = 28deg, pitch = 14deg)),
         motion = [explode(at = lift, over = lift, gap = 0.35)],
         time = say(text = "Watch the rings [lift apart](lift).", span = 2s)),
    show(from = cut, view = stage3d(title = "Assembled", asset = thrust_bearing(balls = 14)),
         motion = [explode(at = 0s, over = 500ms, gap = 0)], time = hold(span = 1s)),
    close(view = poster(title = "The balls carry the load"), time = hold(span = 1s)),
  ],
)
```

This example checks and scores. **Stage3D export is unavailable.** For a renderable concept, omit both `show` calls. Generated geometry contributes no evidence.

A proof uses real files. Run from the repository root with this source saved in its own directory. Use `beat3 lock path/to/demo.beat` once, then `beat3 check path/to/demo.beat --json`. The example shows a measured result, a calculation and a separate estimate.

```beat
film(
  title = "What did the checker catch?",
  aspect = ratio(w = 3, h = 4),
  outputs = [portrait],
  voice = speaker(id = "edge:en-US-AndrewMultilingualNeural", rate = 1.5x),
  budget = range(min = 3s, max = 30s),
  bind = {
    log = image(path = "examples/evidence/diagnostics.png"),
    m = metrics(path = "examples/evidence/metrics.json", recipe = "pytest -q"),
    missing = diff(a = $m.tests.total, b = $m.tests.passed),
    estimate = claim(value = 3x),
  },
  story = [
    open(view = poster(title = "Can a bad deck slip through?"), time = hold(span = 1s)),
    prove(view = photo(title = "A rejection", media = $log),
          motion = [wipe(at = 0s, over = 300ms)], say = "The checker rejects the deck."),
    prove(view = stat(title = "Bad decks caught", value = $m.bad_programs.caught),
          say = "It caught {$m.bad_programs.caught} bad decks."),
    prove(view = stat(title = "Tests that did not pass", value = $missing),
          time = say(text = "That leaves {$missing} tests.")),
    assert(view = stat(title = "Estimated speedup", value = $estimate),
           say = "Editing might feel {$estimate} faster."),
    caveat(of = $estimate, view = poster(title = "We did not measure editing speed"),
           time = hold(span = 2s)),
    close(view = checklist(title = "What we checked", done = ["Diagnostics", "Tests"]),
          say = "Inspect the report."),
  ],
)
```

## Exact fields

The tables list the fields for each call. Omit optional fields to use the defaults. Choose a single alternative wherever the table says “or”. Write strings in double quotes, identifiers without quotes, and references with a leading `$`. Lists use brackets even for one element. Of the typed lists, only `motion` may be empty.

### Film

| Field | Syntax | If omitted |
|---|---|---|
| `story` | List of beat calls, at least two | Required |
| `bind` | Record such as `{ m = metrics(path = "results.json"), guess = claim(value = 12%) }` | Empty record |
| `mode` | `proof` or `concept` | `proof` |
| `title` | String | Empty string |
| `aspect` | `ratio(w = 3, h = 4)` with both positive unitless numbers and height/width between 0.25 and 4 inclusive | 1080 × 1440 |
| `outputs` | List of distinct identifiers from `square`, `portrait`, `landscape`, `reel`, `essay`, `sheet` | No requests |
| `voice` | `speaker(id = "narrator", rate = 1.5x)` with both fields, nonempty string and 0.5x through 3x | Unset speaker, 1x |
| `budget` | `range(min = 0s, max = 20s)` with both durations, inclusive and ordered | Unbounded |
| `publish` | `context(card = "BEAT-14")` with nonblank card string | No destination |
| `style` | Any expression | No style |

Aspect sets an even height at width 1080. Output requests alone do not resize the score. The CLI can override aspect with `--target square`, `portrait` or `reel`. The compiler records output requests but does not publish, write essays or generate sheets. Style is opaque and ignored. Renderer settings named `bloom`, `dof`, `backend`, `engine` and `particles` are forbidden anywhere, including as binding names.

### Beats and timing

Start with one `open` and end with one `close`. Between them use `show`, `prove`, `assert` or `caveat`. A proof film must contain at least one `prove`. Concept mode removes only this minimum.

| Field | Syntax | If omitted |
|---|---|---|
| `view` | One view call from the table below | Required |
| `say` or `time` | `say = "Hello"`, `time = say(text = "Hello", span = 1s)` or `time = hold(span = 1s)` | Exactly one required |
| `of` | `of = $guess` | Required for `caveat`, forbidden elsewhere |
| `id` | Unique nonempty string, e.g. `id = "detail"` | `"beat_0"`, `"beat_1"`, … by position |
| `from` | Bare earlier id such as `from = detail` or `from = prev` for the immediate predecessor | Independent cut |
| `motion` | List of motion calls | Empty list |
| `style` | Any expression | No style |

Use identifier-compatible ids when naming a beat in `from`. Both views must have the same call name. Stage views must also share the file path or procedural model and ball count. Continuity checks compatibility only. It computes no pose.

`say = "Hello"` means `time = say(text = "Hello")`. Speech text must be nonblank. The optional `span` fixes the length. A hold always needs `span`. Beat spans are positive, at most 86400 seconds, with an `s` or `ms` suffix. Without a span, estimate `0.35 + words / (2.5 * rate)` seconds after expanding splices and stripping cue markup, counting nonblank space-separated parts. Round each beat to the nearest frame at 60 fps, minimum one frame. Check the budget against the sum. Estimated timing does not establish audio duration. A voiced Bloodshot render measures the takes, respects explicit spans and checks the budget again. See [voice setup and backend limits](README.md).

### Bindings, measurements and proof

| Call in `film.bind` | Required fields | Optional fields |
|---|---|---|
| `image`, `clip`, `scene3d`, `metrics` | `path` nonempty string | `recipe` string, default empty |
| `claim` | `value` numeric literal, optionally with a unit | None |
| `diff`, `ratio` | `a` and `b` measured readings | None |
| `round` | `value` measured reading, `places` unitless integer 0–6 | None |

- **Files.** Resolve paths from the process working directory. `beat3 lock FILE` writes a path-to-BLAKE3 map in `beat.lock` beside FILE. Use a dedicated directory per deck or pass the same `--lock PATH` to each command. Review changed pins before `beat3 lock FILE --update`. Recipes never run. A pin verifies bytes only. The checker does not inspect media codecs or verify the recipe.
- **Measurements.** Metrics files must be JSON objects with unique keys. `{"run":{"delay":{"value":20,"unit":"ms"},"count":7}}` exposes `$m.run.delay` and `$m.run.count` when bound to `m`. Use finite numeric leaves or whole quantities with unit `""`, `s`, `ms`, `x`, `%`, `fps` or `deg`. Paths use identifier keys only. There is no array indexing or separate `.value` projection on a quantity.
- **Arithmetic.** Use measured references, earlier calculations or nested calls, e.g. `round(value = ratio(a = $m.tests.passed, b = $m.tests.total), places = 2)`. No literal operands or claims. Units must match, with mixed seconds and milliseconds converted to milliseconds. `diff` subtracts b from a. `ratio` divides a by nonzero b and returns an x factor. All results must be finite. Each result retains all input origins. Bind the calculation to a name to speak it.
- **Novelty.** A file origin is its digest. A metric origin also includes the selected JSON path. Every view consumes the origins it displays, even in `open` or `show`. Each `prove` must display at least one previously unseen origin. Reusing a file under another name, rounding a seen metric or showing a generated model adds none.
- **Claims.** Show every bound claim in exactly one `assert`. Each assert must show a claim. Follow it with one later `caveat(of = $name, view = poster(title = "..."), time = hold(span = 1s))` per claim before closing. The caveat needs a visible title. Do not splice the claim into the caveat. The checker cannot evaluate the truth of the wording.

### Views

Every `title` and `label` below is a nonblank display string. A reading is a measured expression or a claim reference subject to the role rules. Optional fields have no effect when absent.

| View | Required fields | Optional fields |
|---|---|---|
| `poster` | `title` | None |
| `flow` | `title`, `steps = ["Read", "Check"]` | None |
| `code` | `title`, `lines = ["let x = 1"]` with literal strings | `highlight = 1` one-based line number |
| `checklist` | `title`, either `items = [item(label = "Read", state = done)]` or `done = ["Read"]` | None |
| `photo` | `title`, `media = $photo` bound by `image` | None |
| `clip` | `title`, `media = $movie` bound by `clip` | None |
| `compare` | `a` and `b` each a `panel(label = "Before", media = $photo)` | `title`, `axis` rows or columns, `winner` a or b |
| `stat` | `title`, `value` reading | None |
| `bars`, `chart`, `tensor` | `title`, `rows = [bar(label = "Passed", value = $m.tests.passed)]` | `winner` min or max |
| `stage3d` | `title`, `asset = $model` bound by `scene3d` or `asset = thrust_bearing(balls = 14)` | `orbit = deg(y = 28deg, pitch = 14deg)`, `stat` reading |

An `item` requires `label`. Its optional `state` is a bare identifier, unmarked by default. `done` marks completion. The `done` list is shorthand for all-completed items. A panel requires both fields and accepts an image or clip. Each numeric row can be `bar`, `point` or `cell`, always with `label` and `value`. `thrust_bearing` requires a unitless integer ball count from 3 through 256. Both orbit angles are required when present. A procedural stage can prove a fresh measured `stat`, never the constructed geometry itself.

Charts and tensors use bar layout. Highlight, axis and winner are source annotations. Do not rely on a backend to draw them. Stage3D remains score-only. Chrome does not support clip playback.

### Speech, splices and motion

Use `{$m.tests.passed}` in a title, label, flow step, completed item or speech string. Code lines are literal. Display text strips `*` emphasis marks. Speech can splice only a reference visible by the **same name and path in that beat**. Use `value = $m.tests.passed` in a stat and `say = "We passed {$m.tests.passed} tests."` in its beat. Speak x factors through the splice alone, as the checker expands `3x` to “3 times”. English digit and number-word detection is heuristic. It permits format words like 2D and 3D and article uses like “One source”. It does not fact-check prose.

Declare a cue inside the same speech string, e.g. `say = "Watch it [move here](focus)."` with `motion = [wipe(at = focus, over = 300ms)]`. Cue identifiers are unique per beat. No nested or blank phrases. The score records UTF-8 byte bounds in expanded speech. A hold cannot declare cues.

| Motion | Other required fields besides timing | Optional fields besides timing |
|---|---|---|
| `wipe` | None | None |
| `word_slam` | None | `stagger = 80ms` nonnegative, within duration, otherwise use matching spoken word onsets when available |
| `loupe` on `photo` | `from = point(x = 0.2, y = 0.4)`, `to = point(x = 0.7, y = 0.3)`, `zoom = 2x`, `size = 0.5` | None |
| `explode` on `stage3d` | `gap = 0.35` nonnegative unitless number | None |

All motions take `at` (start) and `over` (duration). Each accepts a bare local cue id or a duration. Numeric starts default to zero, numeric durations must be positive, and timed motion must fit the beat. Specify `over` unless `at` names a cue. A cue alone supplies its own start and duration when aligned. Coordinates are unitless in [0,1], zoom is greater than 1x through 8x, size is unitless in [0.05,1]. The checker's estimated score preserves cue references without inventing timestamps. Silent exports support timed wipes. Loupe and word slam require voiced Bloodshot rendering. Use one word slam per poster with one to eight space-separated words on its last line and at most one heading line. Without a stagger or matching cue, words start together. Allow at least three frames for the final word.

## Lexical grammar and diagnostics

```ebnf
Program = "film" "(" Fields ")" EOF
Expr    = Ident ("(" Fields? ")")? | Ref | Number | String
        | "[" (Expr ("," Expr)* ","?)? "]" | "{" Fields? "}"
Fields  = Field ("," Field)* ","?
Field   = Ident "=" Expr
Ref     = "$" Ident ("." Ident)*
Number  = "-"? [0-9]+ ("." [0-9]+)? ("ms" | "s" | "x" | "fps" | "deg" | "%")?
Ident   = [a-z_][a-z0-9_]*
String  = JSON double-quoted string
```

Whitespace can separate tokens. Keep references and units contiguous. No comments, positional arguments, repeated field names, infix arithmetic or trailing statements. Maximum expression depth is 80 below the root.

`beat3 score FILE` returns `beat.score/3` with assets, hashes, readings, timeline, source spans, cues and motion. `beat3 check FILE --json` returns `beat.diag/3` with a revision digest and diagnostics. Spans use zero-based UTF-8 bytes with exclusive ends. Lines and Unicode scalar columns start at one. Review each proposed fix against the same revision. Apply all its edits in the listed order, from the end of the file back to the start. `errors_after` counts errors on a rechecked buffer. Suggestions never modify your file.

| Code | What to inspect |
|---|---|
| E0100 / E0101 | File access or syntax |
| E0201 / E0202 | Call fields, types, story order or ids |
| E0301 | Claim and caveat pairing |
| E0302 / E0303 | Reading, media reference or evidence novelty |
| E0304 | Evidence bytes, JSON or lock |
| E0305 | Spoken number or invisible reference |
| E0701 / E0702 / E0703 | Time, budget, motion, cue or continuity |
| E0801 | Unsupported backend feature |

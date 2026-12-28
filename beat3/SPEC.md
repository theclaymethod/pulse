# Beat v3 language reference

## Syntax

A program is one call followed by end of input. The parser reads a single lookahead, factoring an identifier and its optional argument list. Whitespace separates tokens. Reference paths and unit suffixes are contiguous. Strings use JSON escapes. Field names must be unique within each call or record.

```ebnf
Program = Ident "(" Fields? ")" EOF
Expr    = Ident ("(" Fields? ")")? | Ref | Number | String
        | "[" (Expr ("," Expr)* ","?)? "]" | "{" Fields? "}"
Fields  = Field ("," Field)* ","?
Field   = Ident "=" Expr
Ref     = "$" Ident ("." Ident)*
Number  = "-"? [0-9]+ ("." [0-9]+)? ("ms" | "s" | "x" | "fps" | "deg" | "%")?
Ident   = [a-z_][a-z0-9_]*
```

Spans use zero-based UTF-8 byte offsets with an exclusive end. Lines and Unicode scalar columns start at one. Nesting is bounded at 80. The language has no positional arguments or arithmetic operators.

## Film and story

The following is schema notation. A question mark marks an optional field.

```text
film(story = [Beat], title? = String, mode? = proof | concept,
     aspect? = ratio(w = Number, h = Number), outputs? = [Output],
     voice? = speaker(id = String, rate = Factor),
     budget? = range(min = Duration, max = Duration),
     bind? = { name = Binding, ... }, style? = Expr, publish? = context(card = String))
Output = square | portrait | landscape | reel | essay | sheet
Beat   = Role(view = View, time = Time, id? = String, from? = Ident,
              motion? = [Motion], style? = Expr, of? = Ref)
Time   = say(text = String, span? = Duration) | hold(span = Duration)
```

Start with one open and finish with one close. Only show, prove, assert and caveat belong in between. A proof film requires at least one prove. A concept can omit proof. All other checks apply to both modes. A beat ID must be unique. The default ID uses its zero-based position. An explicit from names an earlier compatible view, or prev for the previous beat. Stage views must share a model.

Say without a span gets 0.35 seconds plus one second per 2.5 words divided by the speaker rate. Round each beat to the nearest frame with a one-frame minimum. The default rate is 1x. The allowed range is 0.5x to 3x. A budget bounds the total duration. Style and motion do not change the clock.

## Evidence and values

Bind image, clip, scene3d or metrics with a string path and optional recipe. The checked bytes supply a BLAKE3 pin. Numeric JSON projections accept finite numbers and objects containing value and unit. Each origin combines the asset digest and selected JSON path. Image and model origins use the digest alone. Every view contributes its visible origins to the seen set. A prove must add an origin, even when it uses a different binding name.

Use diff(a = Reading, b = Reading), ratio(a = Reading, b = Reading), or round(value = Reading, places = Integer) inline or in a later binding. A reading comes from metrics or an earlier derived reading. Both operands must have compatible units. Seconds and milliseconds convert before arithmetic. Ratio requires a nonzero denominator and returns an x factor. Round accepts zero to six places. Computation uses finite f64 values. Derivation retains the union of origins.

A claim(value = Number) creates an obligation. Display it in a single assert, then use caveat(of = $name, view = poster(title = "..."), time = ...) before close. The visible title must be nonempty. Repeated, early and missing discharges fail. Claims cannot enter arithmetic.

Display strings and speech support {$name} and {$name.path} splices. Speech must use a reading visible in that beat. The English scanner detects digits, cardinal number words, percentages and multipliers. It admits the format words 2D and 3D and singular article uses such as “One source”. It checks wording only. Authors remain responsible for the truth of each claim.

## Views and cues

- poster(title), flow(title, steps), code(title, lines, highlight), checklist(title, items) with item(label, state)
- photo(title, media), clip(title, media), compare(a, b, axis, winner) with panel(label, media)
- stat(title, value), bars(title, rows, winner), chart and tensor with labeled numeric rows
- stage3d(title, asset, orbit, stat) with a scene3d reference

Use named fields in every call. Example motion is `[wipe(at = 0s, over = 300ms)]`. In a say string, `[spoken phrase](cue_id)` defines a local cue. Only declared cues can appear as identifiers in at or over. Numeric values there must carry s or ms. A speech cue records byte boundaries in the expanded speech, leaving alignment to measured speech. The score preserves motion source alongside the typed timing fields.

## Wire contracts

The score schema is `beat.score/3`. Its timeline contains frame starts and durations, roles, view content, speech, cues, motions, evidence origins, readings and claim references. The assets array supplies hashes, recipes and byte sizes. The report schema is `beat.diag/3`. Every diagnostic has code, severity, message and span. Optional review-required fixes contain byte edits and errors_after.

| Code | Meaning |
|---|---|
| E0100 / E0101 | File or syntax error |
| E0201 / E0202 | Schema or story order |
| E0301 | Claim obligation |
| E0302 / E0303 | Invalid reading or repeated proof |
| E0304 | Missing, stale or invalid evidence |
| E0305 | Unbacked spoken number |
| E0701 / E0702 / E0703 | Timing, budget or cue and continuity |
| E0801 | Unsupported backend feature |

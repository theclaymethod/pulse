# Native style palettes

The eighteen Pulse styles as Blood data, plus the `--resolve` protocol that [graphics.blood](../src/graphics.blood) speaks.

```sh
pulse/art/build.sh                                  # writes pulse/art/graphics
pulse/art/graphics                                  # style names
pulse/art/graphics themes                           # all themes as JSON
pulse/art/graphics theme welch                      # one theme
pulse/art/graphics --resolve "$REQUESTS" welch      # palettes, in request order
```

`REQUESTS` is the JSON list of `Artwork` values that the compiler already encodes. A reply carries `style`, `paper` and `ink`. On failure, stdout holds the index of the failing request, or the request count for an unknown film style, and stderr holds the reason.

A request with a `kind` asks for a drawing. This resolver refuses it, because templates still draw only through `graphics.py`.

[themes.blood](themes.blood) holds colors, pigments, font stacks and face files. The page CSS stays in `pulse_deck/styles.py`.

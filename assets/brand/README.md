# LEAF brand assets

The LEAF mark is a leaf whose veins form a branching node graph.

| File | Use |
| --- | --- |
| `leaf-logo.svg` / `leaf-logo-dark.svg` | Primary horizontal logo, for light / dark backgrounds |
| `leaf-logo-stacked.svg` / `leaf-logo-stacked-dark.svg` | Stacked logo, for square or narrow spaces |
| `leaf-mark.svg` / `leaf-mark-dark.svg` | Mark only (no wordmark), for small sizes |
| `leaf-icon.svg` | App icon / avatar (rounded square) |

All files have transparent backgrounds except `leaf-icon.svg`. Text is converted to outlines, so the logos render without the font installed.

## Colours

| Role | Light | Dark |
| --- | --- | --- |
| Leaf / wordmark | `#1F4D3A` | `#4FB37A` leaf, `#F6F4EE` wordmark |
| Background | `#F6F4EE` | `#12291F` |
| Node accent | `#E8833A` | `#F0904A` |
| Tagline initials | `#B4521A` | `#F0904A` |
| Tagline text | `#3D4A43` | `#B9CBBF` |

## Typeface

Space Grotesk (SIL Open Font License): Bold for the wordmark, Medium for the tagline.

## Rebuilding the SVGs

`build_logos.py` generates every SVG in this folder: the tagline, colours and type settings are defined at its top. After changing them, run:

```sh
uv run assets/brand/build_logos.py
```

Without uv, install `fonttools` and `brotli` and run it with `python3`. Add `--check` to only report out-of-date SVGs. The script downloads Space Grotesk once from a pinned npm package and checks it against its published hash.

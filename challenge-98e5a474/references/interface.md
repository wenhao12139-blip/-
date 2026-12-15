# Drawing interface · v1.0.0

## Minimal example (synthetic only)

From the installed Skill root, put the example outputs in a scratch directory. The example fixture says A feeds B, B inhibits C and only A and B are in module I.

```sh
python3 -B scripts/figure.py build examples/network.json --input examples --out /app/work/demo
python3 -B scripts/figure.py build examples/plot.json examples/revision.json --input examples --out /app/work/demo
python3 -B scripts/selftest.py
```

**Illustrative output only** — network.svg should show one arrow, a terminal bar at C, a boundary around A and B and a two-item key. The editable node group b has two evidence IDs. The build writes network.source.json, network.audit.json, network.png and network.pdf. The same interface produces a two-series offset graph and changes the original caption to Run 2. These tiny invented fixtures demonstrate the interface only. Keep them out of actual case outputs.

## Running on case files

`python3 -B /skills/weekly-skill/scripts/figure.py build fig.json` reads the spec from the current directory. Source paths inside it resolve under --input (default /input) or use actual absolute paths. --out defaults to /app/output. --source-only writes the SVG, spec and ledger while planning. Use a work directory for drafts. Use different stems or subdirectories for different figures. Run build without --source-only to generate final exports. scan takes --input and --work (default /app/work). check takes --input and --out. A problem exits 2 with a reason. Inspect previous files before reuse. Duplicate names replace outputs. Do not put originals under the destination.

**Shared fields.** JSON strings are UTF-8. Set mode and name (safe filename stem without extension). For generated figures title is optional visible text, description is accessible SVG text. Defaults are width_mm 180, proportional height, dpi 300, RGB colors on white, font "DejaVu Sans, Noto Sans CJK SC, Arial, sans-serif". Optional height_mm pads a generated viewBox. width/height in the drawing are logical units. Use a viewBox width near 950 for an 180 mm plate with 17-unit labels. Check points as units × width_mm × 72 / (viewBox_width × 25.4). min_font_pt 7 and min_stroke_pt 0.35 are adjustable *review thresholds* pending case instructions. For existing SVG physical dimensions are inherited. A width_mm override changes exports proportionally. Edit SVG dimensions too if required.

**Evidence.** See examples/network.json. Map evidence IDs to file, locator, optional quote, page (PDF, 1-based), and optional interpretation or version. Text matching normalizes whitespace and NFC. For visual-only evidence give the exact panel, label, region and interpretation without a fabricated quote. Each node, group, edge, edit or custom binding has src as an evidence ID or list of IDs. Include design constraints and title/axis provenance in evidence as applicable. changes, uncertainty and human_confirmation pass through to the ledger. The ledger holds SHA-256 per input, decoded values, source pointers, graph routes or row-to-mark coordinates, renderer, measurements, alerts and hashes. Store portable paths and retain the original input keys for replay. A source update requires a rebuild and source review.

### graph

Start with examples/network.json. Nodes require id, label and src. Optional xy is [left,top], w defaults to 186, h is estimated from lines, radius, fill, stroke and color style the box and lettering. size sets the label em in diagram units. Set explicit xy for cycles, multi-panel or dense layouts. Allow 50 units around nodes and 110 above a titled compartment. Groups are outermost first with id, members (immediate child IDs), label and src. Boundaries derive from child geometry.

Each edge has id, from, to, type and src. Supported types are activate (green arrow), inhibit (red bar), flow, sequence, transport, associate (no arrow), reversible (both ends) and indirect (dashed arrow). Use indirect only for supported indirect direction. Encode unknown or theoretical mechanisms separately in custom mode with an explicit key. Optional context and label are shown next to the line. keys maps edge types to short localized legend phrases. Disable legend only when justified. Orthogonal routing scores path length, bends, collisions and existing lines. For difficult links adjust the node positions, label_xy (center), or via (list of axial bends between ports, 18 units beyond each node). Check all warnings. A sign conflict in one ordered pair and context stops generation. Distinct contexts need visible labels and appropriate support.

### chart

Start with examples/plot.json. plot is line, scatter or bar. Provide xlabel and ylabel including source units. table.file accepts CSV/TSV (header row 1, override header, encoding and delimiter), XLSX (specify sheet, uses cached values), or a JSON array of uniform records (optional path array of keys/indices). Supply x, y and optional series as exact headers for long data. For wide tables set y to a list of measured column names and omit series. Optional where matches exact column values by string. error is a column of supplied nonnegative *symmetric magnitudes*, or a mapping from wide y columns to error columns. Specify what error means in the caption. Check missing formula caches and nonnumeric symbols before drawing. Never coerce missing data to zero.

The categorical bar axis uses first occurrence, grouped bars and a zero baseline. Scatter and line use numeric linear axes. Lines follow record order unless sort_x is true. Only connect truly consecutive measurements. Split series or use custom for gaps. Optional xlim (numeric), ylim, order (exact series list), colors (complete series→#RRGGBB object) and values (show original value text). Colors and marker shapes are generated once for marks and keys. Fix order and colors explicitly across comparable panels. Cross-check raw values including the extrema and one interior mark per series from axis endpoints in audit.mapping and audit.axis. A supplied key missing a category stops the build.

### edit

For drawings created here, a node or group with id F has a leaf F-label, followed by F-label-2, F-label-3 for any extra lines. Other generated labels include heading-label, x-label, y-label and key-0-label for the first chart series. Use scan to inspect actual IDs. To revise a generated graph directly, point original to the baseline SVG, bind the revision request as evidence and target F-label with field #text. Keep the baseline ledger as well. For a change that must reflow, edit the JSON spec and rebuild both versions instead.

Use examples/revision.json. original points to a static UTF-8 SVG with stable IDs. edits lists id, field (existing literal attribute or #text for a leaf), old and new as exact decoded strings, reason and src. The script checks the preconditions against the original, modifies only the selected byte spans, reparses, rechecks every value and ID set, and records unchanged-region hash and source offsets. No automatic changes to sibling marks. When a color or value has dependencies, enumerate every dependent legend, mark, label and axis change. Mixed text needs a leaf tspan. For structural changes, CSS, inherited styles or files without IDs use the workflow in review.md and custom mode.

### custom

Make a precisely arranged, standalone UTF-8 SVG with explicit physical dimensions, viewBox, standard SVG namespace and unique group IDs. Supply its path as svg and evidence-bind each meaningful ID using elements. Example of **interface shape only**:

```json
{"mode":"custom","name":"panel","svg":"/app/work/panel.svg","evidence":{"e":{"file":"paper.pdf","page":2,"locator":"p.2 panel A, left label"}},"elements":[{"id":"panel-A","src":"e","role":"source panel reconstruction"}]}
```

Provide the real source ledger, labels, data, scripts and ID map. If the source is a non-SVG editable format, also preserve or deliver that native format when requested. Avoid scripts, network dependencies and image-only SVG. Review external assets before making local static copies. The static-content guard is conservative, not a sanitizer for untrusted active documents.

## Dependencies, fallback and maintenance

If a specific typeface is mandatory, set both font (SVG stack) and required_font (one family name) and confirm the actual PDF fonts. Name matching is a heuristic. Inspect substitutions and individual glyphs, particularly with the fitz fallback.

All code, example assets, styles and palettes here are self-contained original text resources. Use the local runtime first. Python 3.9+ stdlib handles graph, CSV/TSV/JSON, byte edits and SVG. On a fresh machine with package access, one supported setup is:

```sh
python3 -m pip install 'playwright>=1.40,<2' 'PyMuPDF>=1.24' 'Pillow>=10' 'openpyxl>=3.1' 'jsonschema>=4'
python3 -m playwright install chromium
```

Use an existing Chromium via FIG_BROWSER if needed. In offline environments do not wait for installs. Optional OS packages via the system repository include poppler-utils, inkscape, librsvg2-bin, fontconfig, fonts-dejavu-core and fonts-noto-cjk. Check fc-match and actual glyph coverage, especially CJK, subscripts, minus signs and Greek. Substitute an installed font only if allowed and record the change. Respect font licenses. All dependencies retain upstream terms. No API keys or external model calls are needed.

The optional engines array controls fallback order, default chrome (Playwright), inkscape, rsvg-convert, cairosvg, fitz (PyMuPDF). Prefer Chrome or Inkscape for text fidelity. Chrome measures DOM boxes. PyMuPDF or Poppler checks PDF page size, fonts and generates STEM.proof.png. PNG includes pHYs resolution and verified CRCs. Inspect differences in font substitution, shaping, clipping, styles and transparency across engines. The proof is for review, not the target PNG. Use explicit preflight for CMYK/ICC, spot colors, EPS, TIFF or template-specific exports. If none works, retain the editable source, report the failed command and missing target. Do not rename an incompatible file. Maintenance test after changing styles, schemas or renderers: run the smoke tests, build the examples and visually compare label fit, endpoint direction, color key, PDF text, dimensions and edit diff.

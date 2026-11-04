# Gotchas

These are the known limits and their fixes. Most of them come from building
the earlier decks and documents this kit replaces.

## Content and layout

- **Long titles wrap.** Titles over about 55 characters wrap to two lines and
  push the body down. The layout check flags `long_title` on shapes named
  `"title"` and on title placeholders. Shorten the title or move detail to
  the kicker or lead.
- **The layout check is advisory and heuristic.** It estimates text size at
  about 0.5 em per glyph and 1.2 line height. It skips boxes with autofit.
  - `overlap`: two text shapes cross without one containing the other.
  - `covered`: a filled shape or a picture drawn after a text shape crosses
    it without containing it, so it hides part of the text. Shapes drawn
    before the text (card backgrounds) and shapes that fully contain it
    (scrims) are not flagged. Fix it by drawing the shape first, moving it,
    or stacking rows with `valign="top"` (see `deck-api.md`).
  - Template placeholders inherit autofit and font size from the layout, so on
    template slides an overflow warning can be a false positive or a false
    negative.
  - Rotation and groups are only approximated.
  - Text boxes that exactly touch can flag as overlapping because of floating
    point. Leave a small gap.
  - An `OK` does not replace looking at the PNGs.
- **Empty lists** passed to `cards_row`, `stat_row`, `timeline`, `chain`,
  `numbered_grid` or `image_row` raise `ZeroDivisionError`. Pass at least one
  item or skip the component.
- **Stacked rows overlap by default.** `cards_row`, `compare` and
  `code_block` move down by 30% of the free space below `top`, as if alone on
  the slide. To stack them, pass `valign="top"` and start the next one at the
  y they return. The check flags the overlap as `covered`.
- **Dark style:** `stat_row`, `maprow`, `numbered_grid`, `code_block` and the
  right panel of `compare` fill with `primary`, which in `dark` is close to the
  background. Set a lighter `primary` in the brand, or compose those panels
  with `surface`.
- **Images:** python-pptx cannot read `.webp`, and `image()` raises with a
  hint. Convert first, for example with `sips -s format png in.webp --out in.png`
  on macOS. GIFs stay animated in PowerPoint, but the PNGs show a single frame.
- **Logos** are not placed on slides automatically (see `deck-api.md`). In
  Word, `[logos] light` goes in the page header and `dark` goes on the cover band.
- **Build script name:** do not call it `deck.py` or `brand.py`. The script's
  folder comes first on `sys.path`, so that name would shadow the library.

## Template brands (brands with `[deck] template`)

- **Set `[colors] background` to the template's background.** Content drawn
  on template slides picks its text contrast against the token named by
  `[components] content_bg` (`"background"` by default), not the master. On
  a dark template with the default light `background`, drawn text comes out
  dark on dark.
- **Mapped content slides get no drawn footer or page number.** The footer is
  whatever the master shows, and python-pptx does not copy the layout's
  slide-number placeholder, so there is no page number unless the master
  draws one. Call `d.footer(s)` to draw one yourself.
- **The kicker is dropped** on layouts with no subtitle or small body
  placeholder to hold it.
- **`content_slide(kicker, "")`** with an empty title breaks on template
  layouts. Always pass a title.
- **Several masters:** decks use the layouts of the first master only. The
  `brand_from_pptx.py` report notes this.

## Render on macOS (`render.py`)

- It drives PowerPoint (.pptx) or Word (.docx) through AppleScript on a
  **temporary copy with a unique name** (`office-docs-xxxxxxxx`), and it
  addresses that copy only by name. It never touches other open documents,
  and it never exports a stale version that is open in the app.
- **Office comes to the front** while it renders.
- **The first run may need the Automation permission:** System Settings →
  Privacy & Security → Automation lets your terminal control PowerPoint or
  Word. Without it, render fails with error -1743 and prints this hint.
- **"Grant File Access" ("Conceder acceso al archivo") dialog:** Office is
  sandboxed, so render puts the `office-docs-xxxxxxxx` copy and its PDF in a
  fresh `office-docs-render-*` folder inside the app's own container
  (`~/Library/Containers/com.microsoft.Powerpoint/Data/tmp`, or `...Word...`),
  else the Office group container, and deletes that folder afterwards. Office
  can always read and write there, so the dialog should no longer appear.
  If macOS does not let your terminal write into the container ("access data
  from other apps"), render falls back to the system temp folder, where the
  dialog can still show up: render then waits until it times out (600 s), and
  later renders fail right away with error -9074 (the message says so) until
  the dialog is closed. Press Esc or click Cancel in PowerPoint/Word, then run
  the render again. Allowing the terminal to access other apps' data avoids
  the fallback. macOS decides this per app: Word's container (and the Office
  group containers) can be off limits ("Operation not permitted") even when
  PowerPoint's is writable, so `.docx` renders and the Word TOC fill may still
  use the system temp folder and can still hit the dialog.
- A render that hangs for another reason times out after 600 s and closes
  the copy by name.
- `--out DIR` deletes numbered PNGs (`01.png`...) that are already in DIR, so
  stale pages do not linger. Point it at a folder used only for renders.
- **The LibreOffice fallback is untested.** It is the `soffice --headless`
  path used when Office is not installed (Linux, or a Mac without Office).

## Word (`md2docx.py`)

- **Filling the TOC can take about 80 s per build** (closer to 20 s when Word
  is already running). Word opens a temporary copy
  and updates the fields. `--no-word` skips that step. Word then asks to
  update fields when the document is opened, and the TOC fills when the user
  says yes.
- **Mermaid** runs through `npx -y @mermaid-js/mermaid-cli`, which uses the npx
  cache and needs Node and Chrome.
  - Behind a corporate proxy, the first download can hang.
  - Each block times out after 300 s. A block that fails stays as a code
    block, and the build continues.
  - `flowchart LR` and `graph LR` turn into top-to-bottom (TB) so they fit
    the page.
- **Front matter** is a `---` block at the very top of the file. A document
  that starts with a horizontal rule `---` gets it parsed as front matter, so
  start with a heading or text instead.
- Labels follow `lang` (es/en), but the default `date` is always written in
  Spanish. Set `date:` explicitly for English documents.
- Links to other `.md` files become italic text, because the document is
  standalone.
- Without `[docx] code_bg`, code blocks use F2F2F2 in every brand.

## Motion (animations and Morph)

- A PDF/PNG never shows motion: check it with `render.py FILE --video` (PowerPoint on macOS). The MP4
  plays every click and transition in order; look at the frames in `FILE-video/`.
- Morph matches shapes across consecutive slides by an identical `!!name` and the same shape type.
  Different names or types fall back to a plain fade. It goes on the arriving slide.
- Two animations on one shape need different `grpId` values or PowerPoint silently drops one (the
  motion path of the module bar disappeared until that was fixed). `build_timing` handles it.
- A placeholder animated by its layout plays on every slide; animating it again on the slide makes it
  play twice. `deck.py check` reports `double_animation`.
- Very large translucent text (alpha on a 200+ pt number) renders with halos around the glyphs in
  PowerPoint. Use a solid color mixed toward the background instead (as the section number does).
- A module-change separator holds the previous module's shapes too (they leave on the click). Static
  exports would overlay both states, so `render.py` prints them from a copy without them.
- PowerPoint is sandboxed: the video, like the PDF, is written inside its container; any other folder
  triggers a "Grant File Access" dialog and the export times out.

## Python dependencies and the network

- Scripts declare their dependencies in PEP 723 headers and run with
  `uv run`, which installs them on first use.
- **If pypi.org is blocked (corporate network or proxy SSL errors)**, set
  `UV_DEFAULT_INDEX` to your corporate mirror in your shell environment, or
  run the install outside the sandbox.
- **Never hardcode an index URL in repo files.** This is a binding rule.
- Fallback without uv: create a venv with `python-pptx`, `python-docx` and
  `pymupdf`. Then run the scripts with that venv's `python` instead of
  `uv run`, for example `python "$OD/scripts/render.py" out.pptx --build build_deck.py`.
- pandoc is required for `.docx` (`brew install pandoc`).

## Brands from a client .pptx (`brand_from_pptx.py`)

- **The report lists every text in masters and layouts**, placeholder
  prompts included. Review it for client names, project names, people and
  numbers before `--confirm`.
- **The report also lists alt text** (the description and title of any
  shape or picture) in masters and layouts.
- **Not stripped and not reported:** tags, and chart and SmartArt text. Check
  them manually in PowerPoint (View → Slide Master).
- **Sensitivity labels are kept on purpose** and reported. Decks built from
  the template inherit the label.
- The `Template` field in `app.xml` (often a path to the client's file) is
  cleared. The core dates are not.
- A hyperlink on a master that points to a removed relationship can make
  PowerPoint offer to repair the file. Remove that link from the template.
- Layout roles are guessed from layout names. Check `[deck.layouts]` against
  the layout names listed in the report.

## Handy recipes

- **QR code** for a slide:
  `uv run --with segno python -c "import segno; segno.make('https://example.com').save('qr.png', scale=14, border=2, dark='#0F2B5B')"`,
  then `d.image(s, "qr.png", ...)`.
- **Compressing a GIF** with ffmpeg in two passes, with a palette and no
  dither:
  `ffmpeg -i in.gif -vf "fps=10,scale=960:-1:flags=lanczos,palettegen=max_colors=64" pal.png`, then
  `ffmpeg -i in.gif -i pal.png -lavfi "fps=10,scale=960:-1:flags=lanczos[x];[x][1:v]paletteuse=dither=none" out.gif`.

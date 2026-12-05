# Icon, screenshots and GitHub Pages: design

## Intent

New integration icon, setup screenshots in the docs, and a GitHub Pages site for the reference. The README becomes the pitch; the Pages site documents the dialogs and the rest of the reference.

## Approaches

- Jekyll from `main:/docs` with the `just-the-docs` remote theme (picked). No build step, the Markdown stays readable on GitHub, sidebar and search come with the theme.
- Hand-written static HTML: more upkeep, duplicates the Markdown.
- MkDocs via Actions: needs a workflow and a second toolchain for a handful of pages.

## Decisions

- Icon: draft G3 from the mockup. A ring in three segments (grey off, orange standby, green running) around a blue socket, with the green power scope from the old icon in the gap at the bottom right. SVG is the source; PNGs at 256 and 512 px are rendered from it.
- Pages: `index.md`, `configuration.md` (four dialogs with screenshots, options, profiles), `entities.md`, `events-actions.md`, `behaviour.md` (including WashData). `docs/integration.md` is split into these and removed.
- README: short pitch, feature list, one screenshot, HACS install, links to the Pages site. Profiles and setup details move to the docs. Images use raw GitHub URLs so they also render in HACS.
- Texts follow the humanizer rules.

## Left out

Enabling Pages in the repository settings (Settings → Pages → `main` / `/docs`) happens after the merge.

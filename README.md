<p align="center">
  <img src="assets/brand/bloom.svg" alt="Bloom logo" width="72">
</p>

<h1 align="center">Bloom</h1>

<p align="center">
  Three AI agents that help you make the art for your site, your launch film and your logo, plus the site that shows them off.
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-FF3D9A" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/node-20%2B-FF3D9A" alt="Node 20 or newer">
  <img src="https://img.shields.io/badge/platform-macOS%20%7C%20Linux-FF3D9A" alt="macOS and Linux">
</p>

## Screenshots

<p align="center">
  <img src="assets/screenshots/home.webp" alt="The Bloom home page: the headline Bloom your idea into success next to a pink flower made of letters" width="100%">
</p>

<table>
  <tr>
    <td width="50%"><img src="assets/screenshots/art.webp" alt="The art section: a live jellyfish made of octagons beside the Dot Art description"></td>
    <td width="50%"><img src="assets/screenshots/launch.webp" alt="The launch section: the Bloom launch film playing over live streams of light"></td>
  </tr>
  <tr>
    <td width="50%"><img src="assets/screenshots/logo.webp" alt="The logo section: the Vela logo, its sail symbol on orange and its app icon"></td>
    <td width="50%"><img src="assets/screenshots/surfaces.webp" alt="The surface switcher: the same flower redrawn in hexagons"></td>
  </tr>
</table>

## What it is

Bloom is three AI agents for Claude Code and Codex. You bring the idea. The agents handle how the site looks, the launch video and the brand. Each one is packaged as a skill, so your coding agent loads it and works the way it describes.

| | Agent | What it does | Folder |
|---|---|---|---|
| 1 | Dot Art | Animated art made of hexagons, LED pixels, dither or letters, dropped into your project as a React component | `skills/dot-art` |
| 2 | Launch Video | A launch film from a direction and a link: product capture, real music on a measured beat grid, aligned captions, moves checked frame by frame and landed on the beat in EffectCraft, and full 2D films on the cinetic kit | `skills/video-editor` |
| 3 | Brand Creator | A logo, wordmark and full brand kit from a company name, based on research on 8,332 real tech logos, in a style you pick, including Geometric Monogram | `skills/brand-creator` |

The site in `site/` shows each agent with real work it made: every dot art scene running live, a launch film, and eight brands built with the brand builder (Vela, Bloom, Kite, Halo and Tessel, plus the Geometric Monograms Kestrel Exchange, Nova Analytics and Helix Quantum). Bloom's own logo came out of Brand Creator.

## Set up an agent

The quickest way is the site: every agent has a **Copy setup prompt** button. Paste the prompt into Claude Code or Codex and it clones only that agent's folder from this repo, installs it in the right skills folder for itself, checks what it needs and tells you what is missing. The prompts are built in `site/lib/prompts.ts`.

To do it by hand, for example for Dot Art in Claude Code:

```bash
git clone --depth 1 --filter=blob:none --sparse https://github.com/edison16a/bloom.git /tmp/bloom
```

```bash
git -C /tmp/bloom sparse-checkout set skills/dot-art
```

```bash
cp -R /tmp/bloom/skills/dot-art ~/.claude/skills/dot-art && cd ~/.claude/skills/dot-art/scripts && npm install
```

For Codex, use `~/.codex/skills` instead. Launch Video and Brand Creator are workspaces with their own scripts, so copy them to a folder such as `~/bloom` and link the skill inside (`.claude/skills/<name>`) into your skills folder. Each one's README lists what it needs.

## How it works

Each agent is a folder with a `SKILL.md` that tells your coding agent how to work, plus the scripts and references it uses. They were copied into this repo as they are and are never edited by the site.

- **Dot Art** is a WebGL2 engine with no runtime dependencies. A scene describes what is drawn with a little GLSL, a photo, a shape or a model. The engine renders it into a low resolution grid and draws each cell as a mark or a letter. Every loop is seamless.
- **Launch Video** turns a direction into a one page plan, records the real product, finds music with `tools/source.py`, builds the film in EffectCraft through MCP, and checks the render with `gate.py` for loudness, peaks and black frames.
- **Brand Creator** writes a brief, renders candidates, shows three to five finished options, then builds the chosen one into 18 SVGs, 42 PNGs, a brand board and a zip with `scripts/build_brand.py`. It works in a chosen logo style from `scripts/styles.py`. For Geometric Monogram, `scripts/monogram.py` draws custom letterforms on a modular grid, combines the initials (shared stems, interlocks, weaves, negative space reveals) and drops any combination where a letter stops reading. The logo page on the site has a style selector whose prompt carries the style id the skill builds with.

## Technical details

The site is a static Next.js 15 app in TypeScript, exported to plain HTML, CSS and JS in `site/out`.

```
site/
  app/            routes: home, /art, /launch, /logo
  components/     one folder per feature: art, launch, logo, setup, home, layout, ui
  content/        plain data: skills, art catalog, brands, films, launch facts
  lib/            setup prompt builder, client scene registry, clipboard
  scripts/        sync-dot-art.mjs copies the engine in from skills/dot-art
  tests/          vitest: prompts, content integrity, writing rules
  public/media/   brand kits, the launch film, screenshots of the brand boards
showcase/
  launch-film/    source of an earlier launch film and its music licence
skills/           the three agents, unchanged
assets/brand/     the Bloom logo and its brand.json
```

- **Live dot art.** `npm run sync` runs Dot Art's own installer to copy the engine into `site/components/dot-art`, the same way its gallery does. Scenes hold GLSL and functions, so pages pass scene ids and the client registry in `lib/scenes.ts` looks them up. Each canvas starts near the viewport, pauses off screen and gives its WebGL context back after 4 seconds away. Scenes that build up from nothing can start part way into their loop.
- **Design.** The interface follows the [unslop](https://github.com/heydamir/unslop) passes: one ink ramp, three text roles, one pink accent taken from the logo, Geist and Geist Mono, a 4 px spacing grid and one easing curve. The richness lives in the dot art, the film and the logos, not in the chrome.
- **The launch film.** The site plays the Bloom launch video, 24 seconds at 1920 by 1080, with a play bar that shows on hover: play and pause, the time, a progress bar you can drag and sound. An earlier film rendered from a web page in this repo, with its music licence, is kept in `showcase/launch-film`.
- **Brands.** All five were made with the brand builder from `skills/brand-creator`: candidates, an options sheet, then the full kit for option 1. Each `brand.json` the builder read sits next to its media in `site/public/media/brands`.
- **Tests.** `npm test` checks that every setup prompt clones only its own folder and covers both Claude Code and Codex, that every file the site links to exists, and that no source uses em dashes, midline dots or arrows.

## Start the project

You need Node 20 or newer.

```bash
cd site
```

```bash
npm install
```

```bash
npm run dev
```

Open http://localhost:3000. The `dev` and `build` scripts run the dot-art sync first.

```bash
npm run build
```

```bash
npm test
```

The brand creator has its own tests, run from `skills/brand-creator`:

```bash
python3 -m unittest discover -s tests
```

`npm run build` writes the static site to `site/out`, ready for any static host.

## Credits

- Music in the earlier film in `showcase/launch-film`: "Newer Wave" by Kevin MacLeod (incompetech.com), licensed under CC BY 4.0.
- Fonts bundled with Brand Creator are under the SIL Open Font License.
- Interface direction follows unslop by Damir Sokolovsky, CC BY 4.0.

## License

MIT. See [LICENSE](LICENSE).

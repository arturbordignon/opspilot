# OpsPilot website

The marketing site: a landing page and five use-case pages, as plain HTML, CSS and JavaScript.
No build step. Edit the files directly.

```
site/
├── index.html                      landing page
├── use-cases/index.html            use-case hub
├── use-cases/<name>/index.html     one page per use case
├── 404.html
├── assets/site.css                 all styles (light page, one indigo accent, Mona Sans and Inter)
├── assets/site.js                  the scenario playground, the limit slider, cases on use-case pages
├── assets/img/                     product screenshots (WebP)
├── assets/og/                      share images, 1200 × 630, one per page
├── sitemap.xml, robots.txt         for search engines
└── llms.txt                        a plain-text summary for AI answer engines
```

## Preview

Open `site/index.html` in your browser: double-click it, or drag it into a browser window. Every page links to the
others and to its styles with relative paths, so the whole site works straight from the folder.

To preview it exactly as a host will serve it, run a local server instead:

```bash
python3 -m http.server 8080 --directory site
```

Then open http://localhost:8080.

## Deploy

Any static host works. On Netlify, set the publish directory to `site` and leave the build command empty.

The pages, sitemap, robots.txt and llms.txt use `https://opspilot.netlify.app` as the address.
When the real domain is known, replace it everywhere:

```bash
grep -rl "opspilot.netlify.app" site | xargs sed -i '' 's#https://opspilot.netlify.app#https://your-domain#g'
```

(On Linux, drop the `''` after `-i`.)

## Editing notes

- Each page has its own title, description, canonical address, share image and structured data
  (FAQ, breadcrumbs, article) in its `<head>`. Keep them in step with the visible text when you edit.
- When you add a page, add it to `sitemap.xml` and `llms.txt`.
- Link between pages with relative paths that end in `index.html` (for example `../ai-agent-roi/index.html`), so
  the site keeps working when opened from disk. `404.html` is the exception: hosts serve it at any missing address,
  so its links start with `/`.
- Claims must stay true to the product: say what OpsPilot does today, and mark anything planned as
  the roadmap. The cases shown are the product's demo data from fictional businesses.
- Every statistic or incident on the site links to its source, and the same sources are listed at the
  bottom of each use-case page and in `llms.txt`. Add the link whenever you add a number.
- The playground's six scenarios live as JSON in the `<script id="scenarios">` block of `index.html`; each
  mirrors what OpsPilot does in its scenario tests (`evals/cases.json`), so keep them in step.

## Image sources

- `assets/img/*.webp`: screenshots of OpsPilot running on its demo data (from `docs/img/`), resized.
- `assets/og/*.png`: rendered from an HTML template with the site's own fonts and colours; no stock or
  generated imagery.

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
├── assets/site.js                  the live app window, approve/edit/reject, copy buttons
├── assets/img/                     product screenshots (WebP)
├── assets/og/                      share images, 1200 × 630, one per page
├── sitemap.xml, robots.txt         for search engines
└── llms.txt                        a plain-text summary for AI answer engines
```

## Preview

```bash
python3 -m http.server 8080 --directory site
```

Then open http://localhost:8080. Paths start with `/`, so open the pages through a server, not as files.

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
- Claims must stay true to the product: say what OpsPilot does today, and mark anything planned as
  the roadmap. The cases shown are the product's demo data from fictional businesses.

## Image sources

- `assets/img/*.webp`: screenshots of OpsPilot running on its demo data (from `docs/img/`), resized.
- `assets/og/*.png`: rendered from an HTML template with the site's own fonts and colours; no stock or
  generated imagery.

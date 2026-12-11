# fnyx-group website

## What this is

This is the source of fnyx-group.org, the website of fnyx-group. fnyx-group is a French non-profit association that makes free and open source software. Its projects are flust, an app, and fcorn, an open blocklist at the research stage.

## Structure

The site is static HTML with one style.css. There is no build step and no JavaScript. The JSON-LD block of the home pages is data, see Structured data.

- French pages are at the root, for example /flust/ and /mentions-legales/.
- English pages are under /en/, for example /en/flust/ and /en/legal/.
- Old URLs such as /fr/, /fr/flust/, /legal/ and /privacy/ are small redirect pages that point to the current ones.
- Images and logos are in /assets/.
- The font, Host Grotesk, is self-hosted in /assets/fonts/ with its license. The site loads nothing from other domains.

## Adding a page

Every new page goes through this checklist.

1. A title and a description, each under 160 characters.
2. A canonical link to the page itself.
3. hreflang links for fr, en and x-default. x-default points to the French page.
4. og and twitter tags, with the same title, description and image as the page.
5. The preload links of the fonts 500 and 700, as on the other pages.
6. The page in the header and footer nav, in both languages. The header holds the apps, the association and the language link, and the link to the source code is in the footer only, so that the header fits on two lines at 360px.
7. An entry in sitemap.xml.
8. A character scan, see Writing rules.

## Checks

scripts/check.py checks most of the list above, and more. It checks the title, description, canonical, hreflang, og and twitter tags of each page, the sitemap, the header and footer links in both languages, the redirect pages, the internal links and anchors, the forbidden characters, the schema.org block of the home pages, and that every character shown on a page exists in the fonts. It prints nothing but one summary line when the site is clean.

```
python3 scripts/check.py
```

It reads the fonts with fontTools when it is installed, and with fc-query from fontconfig otherwise. A GitHub Action runs it on every push and pull request, see .github/workflows/check.yml. The Action installs fontTools and brotli from scripts/requirements.txt, at fixed versions checked against their hashes, and Dependabot proposes the updates once a week, for these packages and for the actions of the workflow. To install the same versions locally, run the command below.

```
pip install --require-hashes --only-binary :all: -r scripts/requirements.txt
```

## Structured data

The two home pages carry a schema.org block of type NGO, in a script tag of type application/ld+json. It describes the association with its name, legal name, logo, address, email, RNA and SIREN numbers. The block is data, not JavaScript. Browsers never run it, and the Content-Security-Policy, which allows no script, does not block it. Search engines read it from the HTML. The block is the same in both languages, and the check script compares it with the legal notice, so the address and the numbers must change in both places at once.

## Running locally

```
python3 -m http.server
```

Then open http://localhost:8000.

## Fonts

The files in /assets/fonts/ are made by scripts/fonts.mjs from the variable Host Grotesk font of google/fonts. They hold one static file per weight, 400, 500, 600 and 700, with Basic Latin, Latin-1 and Latin Extended-A, plus the euro sign. The font has no glyph for the soft hyphen U+00AD and for 13 code points of Latin Extended-A, so these are missing. The check script fails if a page uses a character that the files do not have.

style.css also declares fallback faces, common system fonts scaled to the widths and heights of Host Grotesk, so the page does not move when the font arrives. Their values come from the font, so they must be measured again if the font changes.

To make the files again, run the commands below from the root of the repository. The script needs Node.js and the subset-font package, which is installed for the run and removed after it.

```
curl -L -o /tmp/HostGrotesk.ttf 'https://raw.githubusercontent.com/google/fonts/5b5a99da970ec99e2ac88042fbb2b7f225ec55ac/ofl/hostgrotesk/HostGrotesk%5Bwght%5D.ttf'
echo '74c77b8e850d58dd3d8b22e39111a73bef3450de9fb57018ef99119f2d484f5d  /tmp/HostGrotesk.ttf' | sha256sum -c
npm install --no-save --no-package-lock subset-font@2.9.0
node scripts/fonts.mjs /tmp/HostGrotesk.ttf
rm -rf node_modules
```

## Deployment

The site is served by GitHub Pages from the main branch. The custom domain is set in CNAME.

## Writing rules

- No colon or semicolon inside sentences. Split the sentence or use a comma instead.
- Straight apostrophes and quotes only.
- Titles use " | " as separator, for example "flust | fnyx-group".
- The following characters are forbidden, listed by code point.
  - U+2014 em dash and U+2013 en dash
  - U+00B7 middle dot and U+2022 bullet
  - U+2192 and U+2190 arrows
  - U+00AB and U+00BB angle quotes
  - U+201C, U+201D, U+2018 and U+2019 curly quotes
  - U+2026 ellipsis
  - U+2713 check mark, U+00D7 multiplication sign and U+2248 almost equal sign
  - Zero-width characters U+200B, U+200C, U+200D, U+2060 and U+FEFF

To scan the repository, run the command below. It prints nothing when the files are clean.

```
grep -rnP '[\x{2014}\x{2013}\x{00B7}\x{2022}\x{2192}\x{2190}\x{00AB}\x{00BB}\x{201C}\x{201D}\x{2018}\x{2019}\x{2026}\x{2713}\x{00D7}\x{2248}\x{200B}\x{200C}\x{200D}\x{2060}\x{FEFF}]' --exclude-dir=.git --exclude=LICENSE .
```

## License

The code is under MPL-2.0, see LICENSE. The names and logos are not covered, see TRADEMARKS.md.

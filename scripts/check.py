#!/usr/bin/env python3
"""Check the site against the rules of the README.

Run it from anywhere, with no argument. It prints the problems it finds and
exits with status 1, or prints one summary line and exits with status 0.

    python3 scripts/check.py

It checks the head of every page (title, description, canonical, hreflang, og
and twitter tags, font preloads), the sitemap, the navigation in both
languages, the redirect pages, the internal links, the forbidden characters,
the schema.org block of the home pages against the legal notice, and that
every character shown on a page exists in the self-hosted fonts.

The font check reads the fonts with fontTools when it is installed, and falls
back on fc-query from fontconfig otherwise.
"""

import json
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://fnyx-group.org"
# The source code is linked from the footer of every page, not from the header.
GITHUB = "https://github.com/fnyx-group"
MAX_LENGTH = 160
LANGS = {"fr": "fr_FR", "en": "en_US"}
# The weights of the menu and of the titles, preloaded so the swap from the
# fallback font happens before the first paint as often as possible.
PRELOADS = {"/assets/fonts/host-grotesk-500.woff2", "/assets/fonts/host-grotesk-700.woff2"}
FONTS = sorted((ROOT / "assets" / "fonts").glob("*.woff2"))

# The characters the README forbids, by code point.
FORBIDDEN = {
    0x2014: "em dash",
    0x2013: "en dash",
    0x00B7: "middle dot",
    0x2022: "bullet",
    0x2192: "right arrow",
    0x2190: "left arrow",
    0x00AB: "left angle quote",
    0x00BB: "right angle quote",
    0x201C: "left double quote",
    0x201D: "right double quote",
    0x2018: "left single quote",
    0x2019: "right single quote",
    0x2026: "ellipsis",
    0x2713: "check mark",
    0x00D7: "multiplication sign",
    0x2248: "almost equal sign",
    0x200B: "zero width space",
    0x200C: "zero width non-joiner",
    0x200D: "zero width joiner",
    0x2060: "word joiner",
    0xFEFF: "zero width no-break space",
}
TEXT_SUFFIXES = {".html", ".css", ".md", ".txt", ".xml", ".py", ".mjs", ".yml", ".svg", ""}
SKIP_DIRS = {".git", "node_modules"}

errors = []


def error(where, message):
    errors.append(f"{where}: {message}")


class Page(HTMLParser):
    """The parts of a page that the checks need."""

    def __init__(self, path):
        super().__init__(convert_charrefs=True)
        self.path = path
        self.lang = None
        self.title = ""
        self.meta = {}
        self.canonical = None
        self.alternates = {}
        self.preloads = set()
        self.ids = set()
        self.links = []  # (href, region), region is brand, header, footer or main
        self.sources = []
        self.text = []
        self.json_ld = []
        self.refresh = None
        self.stack = []
        self.region = None
        self.in_title = False
        self.in_script = None
        self.in_style = False
        self.in_body = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang")
        if tag == "body":
            self.in_body = True
        if "id" in a:
            if a["id"] in self.ids:
                error(self.path, f"duplicate id {a['id']}")
            self.ids.add(a["id"])
        if tag == "title":
            self.in_title = True
        if tag == "style":
            self.in_style = True
        if tag == "script":
            self.in_script = a.get("type", "")
            self.script_text = ""
        if tag == "meta":
            key = a.get("name") or a.get("property") or a.get("http-equiv")
            if key:
                if key.lower() == "refresh":
                    self.refresh = a.get("content", "")
                if key in self.meta:
                    error(self.path, f"meta {key} appears twice")
                self.meta[key] = a.get("content", "")
        if tag == "link":
            rel = a.get("rel", "")
            if rel == "canonical":
                self.canonical = a.get("href")
            elif rel == "alternate" and "hreflang" in a:
                self.alternates[a["hreflang"]] = a.get("href")
            elif rel == "preload":
                if a.get("as") != "font" or a.get("type") != "font/woff2" or "crossorigin" not in a:
                    error(self.path, f"preload of {a.get('href')} needs as=font, type=font/woff2 and crossorigin")
                self.preloads.add(a.get("href"))
            if "href" in a:
                self.sources.append(a["href"])
        if tag in ("header", "footer"):
            self.stack.append(tag)
        if tag == "a" and "href" in a:
            classes = a.get("class", "").split()
            region = "brand" if "brand" in classes else (self.stack[-1] if self.stack else "main")
            self.links.append((a["href"], region))
        if tag in ("img", "script", "source") and "src" in a:
            self.sources.append(a["src"])

    def handle_endtag(self, tag):
        if tag in ("header", "footer") and self.stack:
            self.stack.pop()
        if tag == "title":
            self.in_title = False
        if tag == "style":
            self.in_style = False
        if tag == "script":
            if self.in_script == "application/ld+json":
                self.json_ld.append(self.script_text)
            self.in_script = None

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        elif self.in_script is not None:
            self.script_text += data
        elif self.in_body and not self.in_style:
            self.text.append(data)


def url_of(path):
    """The public URL of a page file, for example /en/flust/."""
    rel = path.relative_to(ROOT).as_posix()
    if rel == "index.html":
        return "/"
    if rel.endswith("/index.html"):
        return "/" + rel[: -len("index.html")]
    return "/" + rel


def target_of(url):
    """The file that serves a local URL, or None."""
    path = unquote(urlsplit(url).path)
    file = ROOT / path.lstrip("/")
    if path.endswith("/"):
        file = file / "index.html"
    return file if file.is_file() else None


def text_files():
    for path in sorted(ROOT.rglob("*")):
        if any(part in SKIP_DIRS for part in path.relative_to(ROOT).parts):
            continue
        if path.is_file() and path.name != "LICENSE" and path.suffix in TEXT_SUFFIXES:
            yield path


def check_characters():
    for path in text_files():
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for number, line in enumerate(text.splitlines(), 1):
            for char in line:
                if ord(char) in FORBIDDEN:
                    rel = path.relative_to(ROOT)
                    error(f"{rel}:{number}", f"forbidden character U+{ord(char):04X} {FORBIDDEN[ord(char)]}")


def load_pages():
    pages = {}
    for path in sorted(ROOT.rglob("*.html")):
        if any(part in SKIP_DIRS for part in path.relative_to(ROOT).parts):
            continue
        page = Page(path.relative_to(ROOT).as_posix())
        page.feed(path.read_text(encoding="utf-8"))
        page.url = url_of(path)
        pages[page.url] = page
    return pages


def check_head(page):
    where = page.path
    if page.lang not in LANGS:
        error(where, f"html lang is {page.lang}")
        return
    full = SITE + page.url
    description = page.meta.get("description", "")
    if not page.title:
        error(where, "no title")
    if len(page.title) >= MAX_LENGTH:
        error(where, f"title has {len(page.title)} characters")
    if not description:
        error(where, "no description")
    if len(description) >= MAX_LENGTH:
        error(where, f"description has {len(description)} characters")
    if page.canonical != full:
        error(where, f"canonical is {page.canonical}, expected {full}")
    expected = {
        "og:url": full,
        "og:title": page.title,
        "twitter:title": page.title,
        "og:description": description,
        "twitter:description": description,
        "og:locale": LANGS[page.lang],
        "og:locale:alternate": next(v for k, v in LANGS.items() if k != page.lang),
        "twitter:card": "summary_large_image",
        "twitter:image": page.meta.get("og:image"),
        "twitter:image:alt": page.meta.get("og:image:alt"),
    }
    for key, value in expected.items():
        if page.meta.get(key) != value:
            error(where, f"{key} is {page.meta.get(key)!r}, expected {value!r}")
    image = page.meta.get("og:image", "")
    if not image.startswith(SITE + "/") or not target_of(image[len(SITE):]):
        error(where, f"og:image {image} is not a file of the site")
    if not page.meta.get("og:image:alt"):
        error(where, "no og:image:alt")


def check_hreflang(page, pages):
    where = page.path
    if set(page.alternates) != {"fr", "en", "x-default"}:
        error(where, f"hreflang has {sorted(page.alternates)}, expected fr, en and x-default")
        return
    if page.alternates[page.lang] != SITE + page.url:
        error(where, f"hreflang {page.lang} does not point to the page itself")
    if page.alternates["x-default"] != page.alternates["fr"]:
        error(where, "hreflang x-default does not point to the French page")
    for lang in ("fr", "en"):
        other = pages.get(page.alternates[lang][len(SITE):])
        if other is None:
            error(where, f"hreflang {lang} points to a missing page")
        elif other.lang != lang:
            error(where, f"hreflang {lang} points to a page in {other.lang}")
        elif other.alternates != page.alternates:
            error(where, f"hreflang differs from the one of {other.path}")


def check_sitemap(content):
    tree = ET.parse(ROOT / "sitemap.xml")
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9", "x": "http://www.w3.org/1999/xhtml"}
    seen = set()
    for url in tree.getroot().findall("s:url", ns):
        loc = url.findtext("s:loc", namespaces=ns)
        page = content.get(loc[len(SITE):]) if loc and loc.startswith(SITE) else None
        if page is None:
            error("sitemap.xml", f"{loc} is not a page of the site")
            continue
        if loc in seen:
            error("sitemap.xml", f"{loc} appears twice")
        seen.add(loc)
        alternates = {link.get("hreflang"): link.get("href") for link in url.findall("x:link", ns)}
        if alternates != page.alternates:
            error("sitemap.xml", f"the alternates of {loc} differ from the hreflang of {page.path}")
    for page in content.values():
        if SITE + page.url not in seen:
            error("sitemap.xml", f"{page.url} is missing")


def check_navigation(content, pages):
    """Every page is reachable from the header or the footer of every page of its
    language, and the footer links to the source code."""
    shells = list(content.values()) + [pages["/404.html"]]
    for page in shells:
        nav = {href for href, region in page.links if region in ("brand", "header", "footer")}
        for other in content.values():
            if other.lang == page.lang and other.url not in nav:
                error(page.path, f"the header and footer do not link to {other.url}")
        footer = {href for href, region in page.links if region == "footer"}
        if GITHUB not in footer:
            error(page.path, f"the footer does not link to {GITHUB}")
        alternate = page.alternates.get("en" if page.lang == "fr" else "fr")
        header = {href for href, region in page.links if region == "header"}
        if alternate and alternate[len(SITE):] not in header:
            error(page.path, f"the header has no language link to {alternate[len(SITE):]}")


def check_redirect(page):
    match = re.fullmatch(r"0;\s*url=(\S+)", page.refresh or "")
    if not match or not target_of(match.group(1)):
        error(page.path, f"redirect to a missing page {page.refresh!r}")
        return
    if page.meta.get("robots") != "noindex":
        error(page.path, "redirect page without noindex")
    if page.canonical != SITE + match.group(1):
        error(page.path, f"canonical is {page.canonical}, expected {SITE + match.group(1)}")


def check_links(pages):
    for page in pages.values():
        base = page.url if page.url.endswith("/") else page.url.rsplit("/", 1)[0] + "/"
        for href in [h for h, _ in page.links] + page.sources:
            parts = urlsplit(href)
            if parts.scheme or href.startswith("//"):
                continue
            if not parts.path:
                if parts.fragment and parts.fragment not in page.ids:
                    error(page.path, f"no element with id {parts.fragment}")
                continue
            path = parts.path if parts.path.startswith("/") else base + parts.path
            target = target_of(path)
            if target is None:
                error(page.path, f"broken link {href}")
            elif parts.fragment:
                other = pages.get(url_of(target))
                if other and parts.fragment not in other.ids:
                    error(page.path, f"broken anchor {href}")
    for css in ROOT.glob("*.css"):
        for url in re.findall(r'url\("?([^")]+)"?\)', css.read_text(encoding="utf-8")):
            if url.startswith("/") and not target_of(url):
                error(css.name, f"broken url {url}")


def font_charsets():
    """The code points of each font file, read with fontTools or fc-query."""
    try:
        from fontTools.ttLib import TTFont
    except ImportError:
        TTFont = None
    charsets = {}
    for font in FONTS:
        if TTFont is not None:
            charsets[font.name] = set(TTFont(font).getBestCmap())
            continue
        if shutil.which("fc-query") is None:
            error("fonts", "neither fontTools nor fc-query is installed")
            return {}
        out = subprocess.run(
            ["fc-query", "-f", "%{charset}", str(font)], capture_output=True, text=True, check=True
        ).stdout
        codes = set()
        for item in out.split():
            first, _, last = item.partition("-")
            codes.update(range(int(first, 16), int(last or first, 16) + 1))
        charsets[font.name] = codes
    return charsets


def check_json_ld(pages):
    """The schema.org block of the home pages, against the legal notice."""
    blocks = {}
    for url, page in pages.items():
        if url in ("/", "/en/"):
            if len(page.json_ld) != 1:
                error(page.path, f"{len(page.json_ld)} JSON-LD blocks, expected 1")
                continue
            try:
                blocks[url] = json.loads(page.json_ld[0])
            except json.JSONDecodeError as exc:
                error(page.path, f"JSON-LD does not parse, {exc}")
        elif page.json_ld:
            error(page.path, "JSON-LD outside the home pages")
    if len(blocks) != 2:
        return
    data = blocks["/"]
    if blocks["/en/"] != data:
        error("en/index.html", "JSON-LD differs from the one of index.html")
    expected = {
        "@context": "https://schema.org",
        "@type": "NGO",
        "@id": SITE + "/#organization",
        "name": "fnyx-group",
        "legalName": "FNYX-GROUP",
        "url": SITE + "/",
    }
    for key, value in expected.items():
        if data.get(key) != value:
            error("index.html", f"JSON-LD {key} is {data.get(key)!r}, expected {value!r}")
    logo = data.get("logo", "")
    if not logo.startswith(SITE + "/") or not target_of(logo[len(SITE):]):
        error("index.html", f"JSON-LD logo {logo} is not a file of the site")
    legal = " ".join(" ".join(pages["/mentions-legales/"].text).split())
    address = data.get("address", {})
    line = f"{address.get('streetAddress')}, {address.get('postalCode')} {address.get('addressLocality')}"
    if address.get("@type") != "PostalAddress" or address.get("addressCountry") != "FR" or line not in legal:
        error("index.html", f"JSON-LD address {line!r} is not the one of the legal notice")
    if data.get("email") not in legal:
        error("index.html", f"JSON-LD email {data.get('email')} is not in the legal notice")
    identifiers = data.get("identifier", [])
    ids = {item.get("propertyID"): item.get("value") for item in identifiers}
    if set(ids) != {"RNA", "SIREN"} or any(item.get("@type") != "PropertyValue" for item in identifiers):
        error("index.html", "JSON-LD identifier needs exactly RNA and SIREN as PropertyValue")
    rna, siren = ids.get("RNA", ""), ids.get("SIREN", "")
    if f"RNA {rna}" not in legal:
        error("index.html", f"JSON-LD RNA {rna} is not in the legal notice")
    spaced = " ".join(siren[i:i + 3] for i in range(0, len(siren), 3))
    if not re.fullmatch(r"\d{9}", siren) or f"SIREN {spaced}" not in legal:
        error("index.html", f"JSON-LD SIREN {siren} is not in the legal notice")
    if data.get("iso6523Code") != f"0002:{siren}":
        error("index.html", f"JSON-LD iso6523Code is {data.get('iso6523Code')!r}, expected '0002:{siren}'")
    if data.get("sameAs") != ["https://github.com/fnyx-group"]:
        error("index.html", f"JSON-LD sameAs is {data.get('sameAs')!r}")


def check_glyphs(pages):
    charsets = font_charsets()
    if not FONTS:
        error("fonts", "no font in assets/fonts")
    used = {}
    for page in pages.values():
        for char in "".join(page.text):
            if not char.isspace():
                used.setdefault(char, page.path)
    for name, codes in charsets.items():
        for char, where in sorted(used.items()):
            if ord(char) not in codes:
                error(where, f"U+{ord(char):04X} {char!r} is missing from {name}")


def main():
    check_characters()
    pages = load_pages()
    redirects = {url: page for url, page in pages.items() if page.refresh is not None}
    content = {
        url: page for url, page in pages.items() if url not in redirects and url != "/404.html"
    }
    for page in content.values():
        check_head(page)
        check_hreflang(page, pages)
    for page in redirects.values():
        check_redirect(page)
    if pages["/404.html"].meta.get("robots") != "noindex":
        error("404.html", "no noindex")
    for page in list(content.values()) + [pages["/404.html"]]:
        if page.preloads != PRELOADS:
            error(page.path, f"preloads {sorted(page.preloads)}, expected {sorted(PRELOADS)}")
    check_sitemap(content)
    check_navigation(content, pages)
    check_links(pages)
    check_json_ld(pages)
    check_glyphs(pages)
    if errors:
        print("\n".join(errors))
        print(f"{len(errors)} problems")
        return 1
    print(f"ok, {len(content)} pages, {len(redirects)} redirects, {len(FONTS)} fonts")
    return 0


if __name__ == "__main__":
    sys.exit(main())

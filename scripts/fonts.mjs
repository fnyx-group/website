// Generate the self-hosted Host Grotesk files in assets/fonts/.
//
// The source is the variable font from google/fonts. Each weight used by the
// site is pinned and written as its own static woff2 file, with the characters
// below and nothing else. The README explains how to run it.
//
//     node scripts/fonts.mjs path/to/HostGrotesk[wght].ttf

import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import subsetFont from "subset-font";

const WEIGHTS = [400, 500, 600, 700];

// Basic Latin, Latin-1 Supplement and Latin Extended-A, then the euro sign.
// The font has no glyph for the soft hyphen U+00AD and for 13 code points of
// Latin Extended-A, among them the Esperanto letters, so they are left out.
const RANGES = [
  [0x20, 0x7e],
  [0xa0, 0xff],
  [0x100, 0x17f],
  [0x20ac, 0x20ac],
];

const source = process.argv[2];
if (!source) {
  console.error("usage: node scripts/fonts.mjs path/to/HostGrotesk[wght].ttf");
  process.exit(1);
}

let text = "";
for (const [first, last] of RANGES) {
  for (let code = first; code <= last; code++) {
    text += String.fromCodePoint(code);
  }
}

const font = readFileSync(source);
const out = join(dirname(fileURLToPath(import.meta.url)), "..", "assets", "fonts");
for (const weight of WEIGHTS) {
  const data = await subsetFont(font, text, {
    targetFormat: "woff2",
    variationAxes: { wght: weight },
  });
  const file = join(out, `host-grotesk-${weight}.woff2`);
  writeFileSync(file, data);
  console.log(`${file} ${data.length} bytes`);
}

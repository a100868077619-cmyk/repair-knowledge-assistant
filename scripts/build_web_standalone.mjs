import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";

const rootDir = resolve(import.meta.dirname, "..");
const webDir = resolve(rootDir, "apps/web-repair");
const outputPath = resolve(rootDir, "data/deploy/web-repair-standalone/index.html");
const apiBase =
  process.env.REPAIR_API_BASE ||
  "https://web-query-test-repair-nowledge-kiqwtkdsqe.cn-beijing.fcapp.run";

const html = readFileSync(resolve(webDir, "index.html"), "utf8");
const css = readFileSync(resolve(webDir, "styles.css"), "utf8");
const duplicateUploadJs = readFileSync(resolve(webDir, "duplicate-upload.js"), "utf8").replace(
  /^export\s+/gm,
  "",
);
const appJs = readFileSync(resolve(webDir, "app.js"), "utf8").replace(
  /^import\s+\{\s*evaluateDuplicateUploadAction\s*\}\s+from\s+["']\.\/duplicate-upload\.js["'];\s*\n/,
  "",
);

const inlineConfig = `window.REPAIR_API_BASE = ${JSON.stringify(apiBase)};`;
const inlineScript = `${inlineConfig}\n\n${duplicateUploadJs}\n\n${appJs}`;

const standaloneHtml = html
  .replace(/\s*<script src="\.\/config\.js"><\/script>/, "")
  .replace(/\s*<link rel="manifest" href="\.\/manifest\.webmanifest" \/>/, "")
  .replace(/\s*<link rel="stylesheet" href="\.\/styles\.css" \/>/, `\n    <style>\n${css}\n    </style>`)
  .replace(
    /\s*<script type="module" src="\.\/app\.js\?v=[^"]+"><\/script>/,
    `\n    <script type="module">\n${inlineScript}\n    </script>`,
  );

mkdirSync(dirname(outputPath), { recursive: true });
writeFileSync(outputPath, standaloneHtml, "utf8");
console.log(outputPath);

// Produce an optional self-contained guest preview. No backend or live auth.
import { build } from "vite";
import { readFileSync, readdirSync, writeFileSync } from "node:fs";

const result = await build({
  mode: "offline",
  build: {
    write: false,
    cssCodeSplit: false,
    assetsInlineLimit: 100000,
    modulePreload: false,
    rollupOptions: { output: { codeSplitting: false } },
  },
});
const files = (Array.isArray(result) ? result : [result]).flatMap(
  (o) => o.output,
);
const chunks = files.filter((f) => f.type === "chunk");
if (chunks.length !== 1) throw Error("Expected one offline chunk");
let css = files
  .filter((f) => f.fileName.endsWith(".css"))
  .map((f) => f.source)
  .join("\n");
let script = chunks[0].code;
let html = readFileSync("index.html", "utf8").replace(
  /<script.*<\/script>/,
  "",
);
const assetMap = {};
for (const file of readdirSync("public").filter((f) =>
  /\.(webp|svg)$/.test(f),
)) {
  const path = "/" + file;
  const data =
    "data:image/" +
    (file.endsWith("svg") ? "svg+xml" : "webp") +
    ";base64," +
    readFileSync("public/" + file).toString("base64");
  assetMap[path] = data;
  html = html.replaceAll(path, data);
  for (const q of ['"', "'", "`"])
    script = script.replaceAll(
      q + path + q,
      "offlineAssets[" + JSON.stringify(path) + "]",
    );
  css = css.replaceAll(path, data);
}
const licenses = ["Inter", "Anton"]
  .map((name) => readFileSync("public/licenses/" + name + ".txt", "utf8"))
  .join("\n");
const payload =
  "<style>" +
  css +
  '</style>\n<script type="module">\nconst offlineAssets=' +
  JSON.stringify(assetMap) +
  ";\n" +
  script.replace(/<\/script/gi, "<\\/script") +
  "\n</script>\n<!--\n" +
  licenses +
  "\n-->";
writeFileSync(
  "../EVENTRA-3D.html",
  html.replace("</body>", () => payload + "</body>"),
);

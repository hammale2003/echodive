// Makes docs/images/demo.webp, demo.mp4 and demo.png from index.html. Needs Node 22, ffmpeg, img2webp and a Chrome:
//   node docs/demo/render.mjs "/path/to/chrome" [seconds to look at, such as 2.5 9.8]
// With seconds, it only writes those pictures to the folder in OUT, to see whether they are right.
import { spawn, execFileSync } from "node:child_process";
import { mkdtempSync, writeFileSync, mkdirSync, rmSync } from "node:fs";
import { tmpdir, availableParallelism } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = dirname(fileURLToPath(import.meta.url)), [chrome, ...looks] = process.argv.slice(2);
const WIDTH = 1200, HEIGHT = 750, FPS = 25, SCALE = 1.2, TABS = Math.min(6, availableParallelism());
const work = mkdtempSync(join(tmpdir(), "echodive-demo-")), port = 9300 + Math.floor(Math.random() * 500);
const browser = spawn(chrome, [`--remote-debugging-port=${port}`, `--user-data-dir=${join(work, "profile")}`, "--headless=new", "--hide-scrollbars", "--allow-file-access-from-files", "about:blank"], { stdio: "ignore" });

async function tab(page, clear = false, size = [WIDTH, HEIGHT], scale = SCALE) {
  let made;
  for (let n = 0; !made && n < 100; n++) made = await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" }).then(r => r.json()).catch(() => new Promise(r => setTimeout(r, 100)));
  const socket = new WebSocket(made.webSocketDebuggerUrl), waiting = new Map();
  let last = 0;
  await new Promise(r => socket.onopen = r);
  socket.onmessage = ({ data }) => { const m = JSON.parse(data); waiting.get(m.id)?.(m.result ?? m.error); waiting.delete(m.id); };
  const send = (method, params = {}) => new Promise(r => { waiting.set(++last, r); socket.send(JSON.stringify({ id: last, method, params })); });
  await send("Page.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: size[0], height: size[1], deviceScaleFactor: scale, mobile: false });
  if (clear) await send("Emulation.setDefaultBackgroundColorOverride", { color: { r: 0, g: 0, b: 0, a: 0 } });
  await send("Page.navigate", { url: page });
  const run = expression => send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true }).then(r => r.result?.value);
  while (!(await run("document.readyState === 'complete' && document.fonts.ready.then(() => document.fonts.size > 0)"))) await new Promise(r => setTimeout(r, 50));
  const shoot = async file => writeFileSync(file, Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
  return { run, shoot };
}

try {
  const page = pathToFileURL(join(here, "index.html")).href + "#still", images = join(here, "..", "images");
  if (looks.length) {
    const out = process.env.OUT || work, { run, shoot } = await tab(page);
    for (const t of looks) { await run(`draw(${t})`); await shoot(join(out, `look-${t}.png`)); }
  } else {
    const first = await tab(page), length = await first.run("LENGTH"), count = Math.round(length * FPS), frames = join(work, "frames");
    mkdirSync(frames);
    const name = n => join(frames, `${String(n).padStart(4, "0")}.png`);
    const tabs = [first, ...await Promise.all(Array.from({ length: TABS - 1 }, () => tab(page)))];
    let next = 0;
    await Promise.all(tabs.map(async ({ run, shoot }) => { while (next < count) { const n = next++; await run(`draw(${n / FPS})`); await shoot(name(n)); } }));
    const all = Array.from({ length: count }, (_, n) => name(n));
    execFileSync("img2webp", ["-loop", "0", "-kmin", "50", "-kmax", "250", "-lossy", "-q", "80", "-m", "4", "-d", String(1000 / FPS), ...all, "-o", join(images, "demo.webp")]);
    execFileSync("ffmpeg", ["-y", "-loglevel", "error", "-framerate", String(FPS), "-i", join(frames, "%04d.png"), "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", join(images, "demo.mp4")]);
    await first.run("draw(4.4)"); await first.shoot(join(images, "demo.png"));
    for (const look of ["light", "dark"]) { const logo = await tab(pathToFileURL(join(here, "logo.html")).href + `#${look}`, true, [470, 110], 3); await logo.shoot(join(images, `logo-${look}.png`)); }
    console.log(`${count} pictures`);
  }
} finally {
  browser.kill();
  await new Promise(r => browser.once("exit", r));
  rmSync(work, { recursive: true, force: true });
}

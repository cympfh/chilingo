#!/usr/bin/env node
/**
 * 本番と同じく /chilingo/ の接頭辞を外して転送するプロキシの下で,
 * 眺めるモードの「自動連続再生」がカードを順に進めることを headless Chrome で確かめる.
 *
 * 前提: frontend/dist がある (npm run build). playwright-core は
 *   /tmp/pw/node_modules か, PLAYWRIGHT_CORE か, 近くの node_modules を探す.
 *
 *   CHILINGO_STATIC_DIR=frontend/dist node tests/check_autoplay.mjs
 */
import { spawn } from "node:child_process";
import { createRequire } from "node:module";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const dist = process.env.CHILINGO_STATIC_DIR || path.join(root, "frontend", "dist");
const apiPort = Number(process.env.API_PORT || 18294);
const proxyPort = Number(process.env.PROXY_PORT || 18295);
const token = "tk";
const require = createRequire(import.meta.url);

if (!fs.existsSync(path.join(dist, "index.html"))) {
  console.error("frontend/dist がありません. 先に `cd frontend && npm run build` を実行してください.");
  process.exit(1);
}

function loadPlaywright() {
  const candidates = [
    process.env.PLAYWRIGHT_CORE,
    "/tmp/pw/node_modules/playwright-core",
    path.join(root, "node_modules/playwright-core"),
    path.join(root, "tests/node_modules/playwright-core"),
    path.join(os.homedir(), ".node_modules/playwright-core"),
  ].filter(Boolean);
  for (const c of candidates) {
    try {
      return require(c);
    } catch {
      /* next */
    }
  }
  throw new Error("playwright-core が見つかりません. /tmp/pw に入れるか PLAYWRIGHT_CORE を指定してください.");
}

function silentWav(ms = 120) {
  const rate = 8000;
  const samples = Math.max(1, Math.round((rate * ms) / 1000));
  const dataSize = samples * 2;
  const buf = Buffer.alloc(44 + dataSize);
  buf.write("RIFF", 0);
  buf.writeUInt32LE(36 + dataSize, 4);
  buf.write("WAVE", 8);
  buf.write("fmt ", 12);
  buf.writeUInt32LE(16, 16);
  buf.writeUInt16LE(1, 20);
  buf.writeUInt16LE(1, 22);
  buf.writeUInt32LE(rate, 24);
  buf.writeUInt32LE(rate * 2, 28);
  buf.writeUInt16LE(2, 32);
  buf.writeUInt16LE(16, 34);
  buf.write("data", 36);
  buf.writeUInt32LE(dataSize, 40);
  return buf;
}

function waitHealth(port, ms = 15000) {
  const t0 = Date.now();
  return new Promise((resolve, reject) => {
    const tryOnce = () => {
      const req = http.get({ host: "127.0.0.1", port, path: "/api/health" }, (res) => {
        let b = "";
        res.on("data", (c) => (b += c));
        res.on("end", () => (res.statusCode === 200 ? resolve(b) : retry()));
      });
      req.on("error", retry);
    };
    const retry = () => {
      if (Date.now() - t0 > ms) reject(new Error("API が起動しませんでした"));
      else setTimeout(tryOnce, 150);
    };
    tryOnce();
  });
}

function requestJson(port, method, urlPath, { body, headers } = {}) {
  return new Promise((resolve, reject) => {
    const req = http.request(
      { host: "127.0.0.1", port, path: urlPath, method, headers: { ...(body ? { "Content-Type": "application/json" } : {}), ...headers } },
      (res) => {
        let b = "";
        res.on("data", (c) => (b += c));
        res.on("end", () => {
          try {
            resolve({ status: res.statusCode, json: b ? JSON.parse(b) : null });
          } catch (e) {
            reject(new Error(`JSON を読めません: ${b}`));
          }
        });
      },
    );
    req.on("error", reject);
    if (body) req.write(JSON.stringify(body));
    req.end();
  });
}

function startProxy(fromPort, toPort) {
  const server = http.createServer((req, res) => {
    if (req.url === "/chilingo") {
      res.writeHead(301, { Location: "/chilingo/" });
      return res.end();
    }
    if (!req.url.startsWith("/chilingo/")) {
      res.writeHead(404);
      return res.end("outside prefix: " + req.url);
    }
    const up = http.request(
      { host: "127.0.0.1", port: fromPort, path: req.url.slice("/chilingo".length), method: req.method, headers: req.headers },
      (r) => {
        res.writeHead(r.statusCode, r.headers);
        r.pipe(res);
      },
    );
    up.on("error", (e) => {
      res.writeHead(502);
      res.end(String(e));
    });
    req.pipe(up);
  });
  return new Promise((resolve) => server.listen(toPort, "127.0.0.1", () => resolve(server)));
}

const dataDir = fs.mkdtempSync(path.join(os.tmpdir(), "chilingo-autoplay-"));
const child = spawn(
  "uv",
  ["run", "uvicorn", "--factory", "chilingo.app:create_app", "--port", String(apiPort), "--host", "127.0.0.1"],
  {
    cwd: root,
    env: {
      ...process.env,
      CHILINGO_DATA_DIR: dataDir,
      CHILINGO_TOKEN: token,
      CHILINGO_SEED_URL: "",
      CHILINGO_STATIC_DIR: dist,
    },
    stdio: ["ignore", "pipe", "pipe"],
  },
);
let apiLog = "";
child.stdout.on("data", (d) => (apiLog += d));
child.stderr.on("data", (d) => (apiLog += d));

const cleanup = () => {
  try {
    child.kill("SIGTERM");
  } catch {
    /* already gone */
  }
};
process.on("exit", cleanup);
process.on("SIGINT", () => process.exit(1));

let failed = true;
try {
  await waitHealth(apiPort);
  const wordsIn = [
    { zh: "苹果", ja: "リンゴ", examples: [{ zh: "我喜欢苹果。", ja: "リンゴが好き" }] },
    { zh: "茶", ja: "お茶", examples: [{ zh: "喝茶。", ja: "お茶を飲む" }] },
    { zh: "水", ja: "水", examples: [] },
  ];
  const auth = { Authorization: `Bearer ${token}` };
  for (const w of wordsIn) {
    const r = await requestJson(apiPort, "POST", "/api/words", { body: w, headers: auth });
    if (r.status !== 201) throw new Error(`登録に失敗: ${r.status} ${JSON.stringify(r.json)}`);
  }
  const listed = (await requestJson(apiPort, "GET", "/api/words")).json;
  const uids = listed.map((w) => w.uid);
  const zhs = listed.map((w) => w.zh);
  if (zhs.join(",") !== "苹果,茶,水") throw new Error("単語の順が違う: " + zhs);

  const proxy = await startProxy(apiPort, proxyPort);
  const base = `http://127.0.0.1:${proxyPort}/chilingo/`;
  const { chromium } = loadPlaywright();
  const browser = await chromium.launch({
    executablePath: process.env.CHROME_PATH || "/usr/bin/google-chrome",
    args: ["--no-sandbox", "--autoplay-policy=no-user-gesture-required"],
  });
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  const errs = [];
  page.on("pageerror", (e) => errs.push(String(e)));

  const wav = silentWav(120);
  await page.route("**/api/tts**", (route) =>
    route.fulfill({ status: 200, contentType: "audio/wav", body: wav, headers: { "Cache-Control": "no-store" } }),
  );

  await page.goto(base);
  await page.waitForSelector("text=苹果");
  await page.getByTestId("autoplay-start").click();
  await page.waitForSelector('[role=dialog] h2');

  const seen = [];
  for (let i = 0; i < uids.length; i++) {
    await page.waitForFunction(
      (want) => {
        const h = document.querySelector("[role=dialog] h2");
        return location.hash === `#w/${want.uid}` && h && h.textContent === want.zh;
      },
      { uid: uids[i], zh: zhs[i] },
      { timeout: 12000 },
    );
    seen.push({ hash: await page.evaluate(() => location.hash), zh: await page.locator("[role=dialog] h2").innerText() });
  }

  // 最後で止まり, カードは開いたまま. 少し待っても次へ進まない
  await page.waitForTimeout(1500);
  const endHash = await page.evaluate(() => location.hash);
  const endZh = await page.locator("[role=dialog] h2").innerText();
  const startHere = await page.getByTestId("autoplay-start-here").count();
  const pause = await page.getByTestId("autoplay-pause").count();

  // 履歴を増やしていない: 戻るで一覧に戻れる (1回で閉じる)
  await page.goBack();
  await page.waitForTimeout(400);
  const afterBack = await page.evaluate(() => ({ hash: location.hash, dialogs: document.querySelectorAll("[role=dialog]").length }));

  await browser.close();
  proxy.close();

  const ok =
    seen.length === 3 &&
    seen.every((s, i) => s.hash === `#w/${uids[i]}` && s.zh === zhs[i]) &&
    endHash === `#w/${uids[2]}` &&
    endZh === "水" &&
    startHere === 1 &&
    pause === 0 &&
    afterBack.dialogs === 0 &&
    errs.length === 0;
  console.log(JSON.stringify({ seen, endHash, endZh, startHere, pause, afterBack, errs }, null, 2));
  if (!ok) throw new Error("自動連続再生の確認に失敗しました");
  console.log("ok: /chilingo/ の下で自動連続再生が 3 語を順に開き, 最後で止まり, 戻るで一覧に戻った");
  failed = false;
} catch (e) {
  console.error(e);
  if (apiLog) console.error("--- api log ---\n" + apiLog.slice(-4000));
  process.exitCode = 1;
} finally {
  cleanup();
  try {
    fs.rmSync(dataDir, { recursive: true, force: true });
  } catch {
    /* ignore */
  }
  if (failed) process.exitCode = 1;
}

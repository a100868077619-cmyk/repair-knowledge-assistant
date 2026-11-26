import test from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createServer as createHttpServer } from "node:http";
import { existsSync, mkdtempSync, rmSync } from "node:fs";
import path from "node:path";
import os from "node:os";
import { createServer as createViteServer } from "vite";

function browserCandidates() {
  return [
    process.env.CHROME_BIN,
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "/usr/bin/google-chrome",
    "/mnt/c/Program Files/Google/Chrome/Application/chrome.exe",
    "/mnt/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
  ].filter(Boolean);
}
const browser = browserCandidates().find((candidate) => existsSync(candidate));
const windowsInterop = Boolean(browser && browser.toLowerCase().endsWith(".exe") && process.platform !== "win32");

function asBrowserPath(value) {
  if (!windowsInterop) return value;
  return value.replace(/^\/mnt\/([a-z])\//i, (_, drive) => drive.toUpperCase() + ":\\").replaceAll("/", "\\");
}
function listen(server) {
  return new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => resolve(server.address()));
  });
}
function closeServer(server) {
  return new Promise((resolve) => server ? server.close(() => resolve()) : resolve());
}
function delay(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

test("TechnicalCardView fences stale responses across vehicle and intent route changes", {
  skip: browser ? false : "No Chrome/Chromium/Edge executable found; browser route test skipped",
}, async () => {
  const vite = await createViteServer({
    configFile: path.resolve("vite.config.js"),
    server: { host: "127.0.0.1", port: 0, strictPort: false, hmr: false, open: false },
    logLevel: "error",
  });
  let profile = "";
  let resultServer;
  let child;
  let timeoutHandle;
  let resultServerResolve;
  const resultPromise = new Promise((resolve) => { resultServerResolve = resolve; });
  try {
    await vite.listen();
    const address = vite.httpServer.address();
    assert.ok(address && typeof address === "object" && address.port, "Vite test server did not bind a port");

    resultServer = createHttpServer((req, res) => {
      if (req.method === "OPTIONS") {
        res.writeHead(204, {
          "Access-Control-Allow-Origin": "*",
          "Access-Control-Allow-Methods": "POST, OPTIONS",
          "Access-Control-Allow-Headers": "Content-Type",
        });
        res.end();
        return;
      }
      if (req.method !== "POST" || req.url !== "/result") {
        res.writeHead(404);
        res.end();
        return;
      }
      let body = "";
      req.setEncoding("utf8");
      req.on("data", (chunk) => { body += chunk; });
      req.on("end", () => {
        try {
          const result = JSON.parse(body);
          resultServerResolve(result);
          res.writeHead(204, { "Access-Control-Allow-Origin": "*" });
        } catch {
          res.writeHead(400, { "Access-Control-Allow-Origin": "*" });
        }
        res.end();
      });
    });
    const resultAddress = await listen(resultServer);

    const profileRoot = windowsInterop ? "/mnt/c/Users/Public/Documents" : os.tmpdir();
    assert.ok(existsSync(profileRoot), "Browser profile root is not available: " + profileRoot);
    profile = mkdtempSync(path.join(profileRoot, "technical-card-route-test-"));
    const screenshot = path.join(profile, "route-test.png");
    const url = `http://127.0.0.1:${address.port}/tests/technical-card-view-harness.html?resultPort=${resultAddress.port}`;

    child = spawn(browser, [
      "--headless=new",
      "--disable-gpu",
      "--disable-extensions",
      "--disable-background-networking",
      "--disable-background-mode",
      "--disable-component-update",
      "--disable-sync",
      "--no-first-run",
      "--no-default-browser-check",
      "--no-sandbox",
      "--disable-dev-shm-usage",
      `--user-data-dir=${asBrowserPath(profile)}`,
      "--window-size=1440,1100",
      "--virtual-time-budget=25000",
      `--screenshot=${asBrowserPath(screenshot)}`,
      url,
    ], { stdio: "ignore", windowsHide: true });

    const browserExit = new Promise((resolve, reject) => {
      child.once("error", reject);
      child.once("close", (code, signal) => resolve({ code, signal }));
    });
    const timedOut = new Promise((_, reject) => {
      timeoutHandle = setTimeout(() => {
        if (child && child.exitCode === null) child.kill();
        reject(new Error("Browser route test did not report a result within 35 seconds"));
      }, 35000);
    });

    const result = await Promise.race([resultPromise, timedOut]);
    assert.ok(result && typeof result.status === "string", "Browser harness returned no status");
    assert.equal(result.status, "pass", "Browser route regression failed: " + (result.message || "no detail"));
    const exit = await Promise.race([browserExit, delay(5000).then(() => ({ code: null, signal: "exit-timeout" }))]);
    if (exit.code === null && child && child.exitCode === null) child.kill();
    assert.ok(existsSync(screenshot), "Browser screenshot was not produced");
  } finally {
    if (timeoutHandle) clearTimeout(timeoutHandle);
    if (child && child.exitCode === null) child.kill();
    await closeServer(resultServer);
    await vite.close();
    if (profile && existsSync(profile)) rmSync(profile, { recursive: true, force: true });
  }
});

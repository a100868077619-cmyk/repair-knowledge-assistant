import test from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createServer as createHttpServer } from "node:http";
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, rmSync } from "node:fs";
import net from "node:net";
import path from "node:path";
import { fileURLToPath } from "node:url";
import os from "node:os";
import { createServer as createViteServer } from "vite";

/* 独立租户工作区端到端：真实 Python API（真实 23,565 chunk 索引 + 原页缓存）
 * + 真实视图（vite dev 代理）+ 真实浏览器（手机竖屏 375x812）。
 * 两轮截图：完整旅程（技术卡证据）与缺权益拒绝态。 */

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "../../..");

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

function freePort() {
  return new Promise((resolve, reject) => {
    const server = net.createServer();
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const { port } = server.address();
      server.close(() => resolve(port));
    });
  });
}

function waitHealthy(port, timeoutMs) {
  const deadline = Date.now() + timeoutMs;
  return new Promise((resolve, reject) => {
    const attempt = async () => {
      try {
        const response = await fetch(`http://127.0.0.1:${port}/health`);
        if (response.ok) return resolve();
      } catch {}
      if (Date.now() > deadline) return reject(new Error("real API did not become healthy in time"));
      setTimeout(attempt, 800);
    };
    attempt();
  });
}

function listen(server) {
  return new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => resolve(server.address()));
  });
}

function closeServer(server) {
  return new Promise((resolve) => (server ? server.close(() => resolve()) : resolve()));
}

function delay(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function runScenario({ scenario, member, vitePort, resultPort, screenshot, profileRoot }) {
  // Windows 浏览器写不了 WSL 路径：先截到 Windows 临时目录，由调用方复制回仓库。
  const screenshotTarget = windowsInterop
    ? path.join("/mnt/c/Windows/Temp", path.basename(screenshot))
    : screenshot;
  const profile = mkdtempSync(path.join(profileRoot, `tenant-workspace-${scenario}-`));
  const url = `http://127.0.0.1:${vitePort}/tests/tenant-workspace-view-harness.html?resultPort=${resultPort}&scenario=${scenario}&member=${encodeURIComponent(member)}`;
  const child = spawn(browser, [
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
    "--window-size=375,812", // 手机竖屏
    "--virtual-time-budget=150000",
    `--screenshot=${asBrowserPath(screenshotTarget)}`,
    url,
  ], { stdio: "ignore", windowsHide: true });
  const exit = await new Promise((resolve) => {
    child.once("close", (code, signal) => resolve({ code, signal }));
  });
  if (windowsInterop && existsSync(screenshotTarget)) {
    copyFileSync(screenshotTarget, screenshot);
    rmSync(screenshotTarget, { force: true });
  }
  rmSync(profile, { recursive: true, force: true });
  return exit;
}

test("独立租户工作区端到端（真实后端 + 手机竖屏）", { skip: browser ? false : "No Chrome/Chromium/Edge executable found" }, async () => {
  const apiPort = await freePort();
  const apiLog = [];
  const api = spawn(
    path.join(REPO_ROOT, ".venv/bin/python"),
    [
      path.join(REPO_ROOT, "services/api-query/src/api_query/server.py"),
      "--chunks", path.join(REPO_ROOT, "data/cloud-search/combined_chunks.jsonl"),
      "--host", "127.0.0.1",
      "--port", String(apiPort),
    ],
    {
      cwd: REPO_ROOT,
      env: {
        ...process.env,
        TENANT_WORKSPACE_DEMO_MODE: "1",
        TECHNICAL_CARD_DEMO_MODE: "1",
        RETRIEVAL_TRACE_PATH: path.join(os.tmpdir(), `tenant-workspace-e2e-trace-${Date.now()}.jsonl`),
      },
      stdio: ["ignore", "pipe", "pipe"],
    },
  );
  api.stdout.on("data", (chunk) => apiLog.push(String(chunk)));
  api.stderr.on("data", (chunk) => apiLog.push(String(chunk)));

  let resultServer;
  let vite;
  const screenshotsDir = path.join(REPO_ROOT, "gui-test-screenshots");
  mkdirSync(screenshotsDir, { recursive: true });
  const screenshotFull = path.join(screenshotsDir, "tenant-workspace-e2e-full-375x812.png");
  const screenshotNoEnt = path.join(screenshotsDir, "tenant-workspace-e2e-no-ent-375x812.png");
  try {
    await waitHealthy(apiPort, 120000);

    vite = await createViteServer({
      configFile: path.resolve("vite.config.js"),
      server: {
        host: "127.0.0.1",
        port: 0,
        strictPort: false,
        hmr: false,
        open: false,
        proxy: {
          "/api": { target: `http://127.0.0.1:${apiPort}`, changeOrigin: true, rewrite: (p) => p.replace(/^\/api/, "") },
        },
      },
      logLevel: "error",
    });
    await vite.listen();
    const viteAddress = vite.httpServer.address();
    assert.ok(viteAddress && typeof viteAddress === "object", "Vite did not bind");

    // 收集两轮 harness 结果（full + no-entitlement）。
    const results = {};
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
          const tag = Object.keys(result.checks || {}).includes("entitlement_denied_visible") ? "no-ent" : "full";
          results[tag] = result;
          res.writeHead(204, { "Access-Control-Allow-Origin": "*" });
        } catch {
          res.writeHead(400, { "Access-Control-Allow-Origin": "*" });
        }
        res.end();
      });
    });
    const resultAddress = await listen(resultServer);

    const profileRoot = windowsInterop ? "/mnt/c/Users/Public/Documents" : os.tmpdir();
    assert.ok(existsSync(profileRoot), "profile root unavailable");

    await runScenario({
      scenario: "full",
      member: "member-a1-boss",
      vitePort: viteAddress.port,
      resultPort: resultAddress.port,
      screenshot: screenshotFull,
      profileRoot,
    });
    assert.ok(results.full, "full journey harness did not report: " + apiLog.slice(-10).join(""));
    assert.equal(
      results.full.status,
      "pass",
      "full journey failed: " + JSON.stringify({ errors: results.full.errors, checks: results.full.checks }),
    );
    assert.ok(existsSync(screenshotFull), "portrait screenshot (full) missing");

    await runScenario({
      scenario: "no-entitlement",
      member: "member-no-ent",
      vitePort: viteAddress.port,
      resultPort: resultAddress.port,
      screenshot: screenshotNoEnt,
      profileRoot,
    });
    assert.ok(results["no-ent"], "no-entitlement harness did not report");
    assert.equal(results["no-ent"].status, "pass", "no-entitlement scenario failed: " + JSON.stringify(results["no-ent"].errors));
    assert.ok(existsSync(screenshotNoEnt), "portrait screenshot (no-ent) missing");

    const fullChecks = results.full.checks || {};
    for (const [name, check] of Object.entries(fullChecks)) {
      assert.ok(check.ok, `check ${name} failed: ${check.detail}`);
    }
  } finally {
    await closeServer(resultServer);
    if (vite) await vite.close();
    api.kill("SIGTERM");
  }
});

/**
 * Starts kage-api (FastAPI + WebSocket + tools) before Next.js dev server.
 * Invoked automatically by `npm run dev`.
 *
 * - Reuses an already-healthy API on the configured port.
 * - Clears a stale listener on that port before starting a new process.
 */
import { spawn, execSync } from "child_process";
import http from "http";
import path from "path";
import { fileURLToPath } from "url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(__dirname, "../..");
const apiMain = path.join(repoRoot, "kage-api", "main.py");

const pythonCmd = process.platform === "win32" ? "python" : "python3";

const env = {
  ...process.env,
  KAGE_API_PORT: process.env.KAGE_API_PORT ?? "8000",
};

const port = env.KAGE_API_PORT;

function checkHealth() {
  return new Promise((resolve) => {
    const req = http.get(
      `http://127.0.0.1:${port}/api/health`,
      { timeout: 2500 },
      (res) => {
        res.resume();
        resolve(res.statusCode === 200);
      },
    );
    req.on("error", () => resolve(false));
    req.on("timeout", () => {
      req.destroy();
      resolve(false);
    });
  });
}

function listenerPid() {
  try {
    if (process.platform === "win32") {
      const out = execSync(`netstat -ano | findstr ":${port}" | findstr "LISTENING"`, {
        encoding: "utf8",
      });
      const line = out
        .trim()
        .split("\n")
        .find((l) => l.includes("LISTENING"));
      if (!line) return null;
      return line.trim().split(/\s+/).pop() ?? null;
    }
    const out = execSync(`lsof -ti tcp:${port} -sTCP:LISTEN`, { encoding: "utf8" }).trim();
    return out.split("\n")[0] || null;
  } catch {
    return null;
  }
}

function stopPid(pid) {
  if (!pid) return false;
  try {
    if (process.platform === "win32") {
      execSync(`taskkill /PID ${pid} /F`, { stdio: "ignore" });
    } else {
      process.kill(Number(pid), "SIGTERM");
    }
    return true;
  } catch {
    return false;
  }
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/** Block until SIGINT/SIGTERM — used when reusing an existing API process. */
function waitForShutdown() {
  return new Promise((resolve) => {
    const done = () => resolve();
    process.once("SIGINT", done);
    process.once("SIGTERM", done);
  });
}

function startPython() {
  console.log("[kage-api] Starting Python backend (single process)…");
  console.log(`[kage-api] REST http://localhost:${port}/api`);
  console.log(`[kage-api] WS   ws://localhost:${port}/ws`);

  const child = spawn(pythonCmd, [apiMain], {
    cwd: repoRoot,
    env,
    stdio: "inherit",
    shell: false,
  });

  child.on("error", (err) => {
    console.error("[kage-api] Failed to start:", err.message);
    console.error("  Ensure Python is installed and kage-api dependencies are installed:");
    console.error("  pip install -r kage-api/requirements.txt");
    process.exit(1);
  });

  child.on("exit", (code, signal) => {
    if (signal) {
      process.exit(0);
      return;
    }
    process.exit(code ?? 1);
  });

  function shutdown() {
    if (!child.killed) {
      child.kill(process.platform === "win32" ? undefined : "SIGTERM");
    }
  }

  process.on("SIGINT", shutdown);
  process.on("SIGTERM", shutdown);
}

async function main() {
  if (await checkHealth()) {
    console.log(`[kage-api] Already running on http://localhost:${port} — reusing it`);
    await waitForShutdown();
    return;
  }

  const pid = listenerPid();
  if (pid) {
    console.warn(
      `[kage-api] Port ${port} is in use (PID ${pid}) but API health check failed — stopping stale process…`,
    );
    stopPid(pid);
    await sleep(1500);
  }

  startPython();
}

main().catch((err) => {
  console.error("[kage-api]", err);
  process.exit(1);
});

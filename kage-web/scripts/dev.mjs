/**
 * Unified dev entry: kage-api + Next.js with a short API boot delay.
 */
import { spawn } from "child_process";
import { existsSync, unlinkSync } from "fs";
import os from "os";
import path from "path";
import { fileURLToPath } from "url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const kageWebRoot = path.resolve(__dirname, "..");
const nextBin = path.join(kageWebRoot, "node_modules", "next", "dist", "bin", "next");

const children = [];

function run(label, command, args, options = {}) {
  const child = spawn(command, args, {
    stdio: "inherit",
    shell: false,
    ...options,
  });
  child.on("error", (err) => {
    console.error(`[${label}]`, err.message);
    shutdown(1);
  });
  children.push({ label, child });
  return child;
}

function shutdown(code = 0) {
  for (const { child } of children) {
    if (!child.killed) {
      try {
        child.kill();
      } catch {
        /* already exited */
      }
    }
  }
  setTimeout(() => process.exit(code), 300);
}

process.on("SIGINT", () => shutdown(0));
process.on("SIGTERM", () => shutdown(0));

function pickLanIpv4() {
  const addrs = Object.values(os.networkInterfaces())
    .flat()
    .filter((n) => n && !n.internal && n.family === "IPv4")
    .map((n) => n.address);

  const wifi =
    addrs.find((a) => a.startsWith("192.168.")) ??
    addrs.find((a) => a.startsWith("10.")) ??
    addrs.find((a) => /^172\.(1[6-9]|2\d|3[01])\./.test(a)) ??
    addrs.find((a) => !a.startsWith("169.254."));

  return wifi ?? addrs[0];
}

console.log("");

// Drop stale Next rewrite manifests (old builds proxied /kage-api → :8000 without /api)
const nextDir = path.join(kageWebRoot, ".next");
for (const name of ["routes-manifest.json", "required-server-files.js", "required-server-files.json"]) {
  const file = path.join(nextDir, name);
  if (existsSync(file)) {
    try {
      unlinkSync(file);
    } catch {
      /* ignore */
    }
  }
}

console.log("KAGE dev — API + web UI");
console.log("=====================");
console.log("API proxy: /kage-api/* → http://127.0.0.1:8000/api/*");
const lanIp = pickLanIpv4();
if (lanIp) {
  console.log(`Phone/tablet: http://${lanIp}:3000/app  (same Wi‑Fi, port 3000 only)`);
  if (process.platform === "win32") {
    console.log("If phone cannot connect, allow Windows Firewall for port 3000 (Private network).");
  }
}
console.log("");

const api = run("api", "node", [path.join(__dirname, "start-api.mjs")], {
  cwd: kageWebRoot,
});

api.on("exit", (code) => {
  if (code && code !== 0) shutdown(code);
});

// Give FastAPI a moment to bind before Next.js polls /api/status
setTimeout(() => {
  const web = run("web", process.execPath, [nextBin, "dev", "-H", "0.0.0.0"], { cwd: kageWebRoot });
  web.on("exit", (code) => shutdown(code ?? 0));
}, 2500);

// Serves ./public and a runtime /config.js. No dependencies, no web server software.
// API_BASE_URL and GOOGLE_CLIENT_ID come from the Cloud Run environment, so one image
// works in every environment.

import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { extname, join, normalize, sep } from "node:path";

const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".ico": "image/x-icon",
  ".json": "application/json; charset=utf-8",
};

export function createApp({ apiBaseUrl, googleClientId, publicDir }) {
  const apiOrigin = apiBaseUrl ? new URL(apiBaseUrl).origin : "";
  const csp = [
    "default-src 'self'",
    "script-src 'self' https://accounts.google.com/gsi/client",
    "style-src 'self' 'unsafe-inline' https://accounts.google.com/gsi/style",
    "frame-src https://accounts.google.com/gsi/",
    `connect-src 'self' ${apiOrigin} https://accounts.google.com/gsi/`.trim(),
    "img-src 'self' data: https:",
    "media-src 'self' blob:",
    "object-src 'none'",
    "base-uri 'none'",
    "frame-ancestors 'none'",
  ].join("; ");

  const config = `window.APP_CONFIG = ${JSON.stringify({ apiBaseUrl, googleClientId })};\n`;

  return async function handle(req, res) {
    const send = (status, body, headers = {}) => {
      res.writeHead(status, {
        "Content-Security-Policy": csp,
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Cross-Origin-Opener-Policy": "same-origin-allow-popups",
        ...headers,
      });
      res.end(req.method === "HEAD" ? undefined : body);
    };

    if (req.method !== "GET" && req.method !== "HEAD") {
      return send(405, "Method Not Allowed", { Allow: "GET, HEAD" });
    }
    const path = new URL(req.url, "http://localhost").pathname;

    if (path === "/healthz") return send(200, "ok", { "Content-Type": "text/plain" });
    if (path === "/config.js") {
      return send(200, config, { "Content-Type": TYPES[".js"], "Cache-Control": "no-store" });
    }

    let rel;
    try {
      rel = decodeURIComponent(path);
    } catch {
      return send(400, "Bad Request");
    }
    if (rel.includes("\0")) return send(400, "Bad Request");
    const file = normalize(join(publicDir, rel === "/" ? "index.html" : rel));
    if (file !== publicDir && !file.startsWith(publicDir + sep)) return send(404, "Not Found");

    try {
      const body = await readFile(file);
      const type = TYPES[extname(file)] ?? "application/octet-stream";
      const cache = file.endsWith("index.html") ? "no-cache" : "public, max-age=300";
      return send(200, body, { "Content-Type": type, "Cache-Control": cache });
    } catch {
      return send(404, "Not Found", { "Content-Type": "text/plain" });
    }
  };
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const publicDir = fileURLToPath(new URL("./public", import.meta.url)).replace(/\/$/, "");
  const handler = createApp({
    apiBaseUrl: process.env.API_BASE_URL ?? "",
    googleClientId: process.env.GOOGLE_CLIENT_ID ?? "",
    publicDir,
  });
  const port = Number(process.env.PORT ?? 8080);
  createServer(handler).listen(port, () => console.log(`any-read frontend on :${port}`));
}

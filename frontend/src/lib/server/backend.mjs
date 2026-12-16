// Only the local development server and the private Compose network may use HTTP.
export function backendOrigin(env = process.env) {
  const hosted = env.VERCEL === "1" || Boolean(env.VERCEL_ENV);
  const url = new URL(env.FASTAPI_BASE_URL || "http://localhost:8000");
  const local = ["localhost", "127.0.0.1", "[::1]", "backend"].includes(url.hostname);
  const localHttp = !hosted && local && url.protocol === "http:";
  if ((!localHttp && url.protocol !== "https:") || url.username || url.password ||
      url.pathname !== "/" || url.search || url.hash) {
    throw new Error("Set FASTAPI_BASE_URL to the HTTPS origin of the API.");
  }
  return url.origin;
}

export function backendFetch(path, options = {}) {
  // Never follow redirects with a request body or downgrade transport.
  return fetch(backendOrigin() + path, { ...options, cache: "no-store", redirect: "error" });
}

// Small helpers shared by the API routes.
import { limiter } from "./status.js";

export const json = (data, status = 200) => Response.json(data, { status, headers: { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" } });

const allow = limiter(30, 60000); // requests a minute from one address, counted in memory only

// The request's JSON, or an answer that refuses it. Monitors are programs, not web pages: a request with an Origin
// comes from some page and is refused.
export async function readBody(request) {
  if (request.headers.get("Origin")) return { refuse: json({ error: "only the World monitor program may ask" }, 403) };
  if (!allow(request.headers.get("CF-Connecting-IP") || "?")) return { refuse: json({ error: "too many requests", next: 60 }, 429) };
  const text = await request.text();
  if (text.length > 1000) return { refuse: json({ error: "too long" }, 413) };
  try {
    return { body: JSON.parse(text) };
  } catch {
    return { refuse: json({ error: "not JSON" }, 400) };
  }
}

// A database error: the daily limit of the free plan pauses the monitors until it resets, anything else is retried.
export function failed(err, where) {
  console.error(where, err);
  if (/limit|quota|exceeded/i.test(String(err?.message || err))) return json({ error: "the daily limit is reached", paused: true }, 503);
  return json({ error: "something went wrong" }, 500);
}

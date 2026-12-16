// HamzaEditz APIs on Cloudflare Workers — port of the Vercel
// Python functions (api/tools.py, api/spot.py, api/youtube.py)
// for the routes Dhunn + the site actually use. Response shapes
// match the Python originals field for field; upstream hosts
// never appear in a response.
//
// Free-plan fit: every route is fetch + small JSON reshaping.
// Media relays stream the upstream body straight through (no
// buffering, Range passed on), so CPU stays near zero and the
// 10ms CPU cap is not the bottleneck. What CANNOT run here:
// ffmpeg merge/transcode (youtube mode=merge / mode=mp3) —
// those answer an honest 502 instead of pretending.

const UA =
  "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 " +
  "(KHTML, like Gecko) Chrome/131.0 Safari/537.36";
const SITE = "https://hamzaeditz.tech";

// ---------- Dhunn remote API config (mode=appconfig) ----------
// Same list as tools.py APP_CONFIG. New API = one line here.
const APP_CONFIG = {
  version: 1,
  apis: {
    site: ["https://hamzaeditz.tech"],
    saavn: ["https://hamzaeditz.tech/api/tools?mode=saavn"],
    spotify: ["https://hamzaeditz.tech/api/spot"],
    youtube: ["https://hamzaeditz.tech/api/youtube"],
    ytsearch: ["https://hamzaeditz.tech/api/tools?mode=ytsearch"],
    downloader: ["https://hamzaeditz.tech/api/tools?mode=dl"],
    lyrics_lrcred: ["https://lrc.red"],
    lyrics_paxsenix: ["https://lyrics.paxsenix.org"],
    lyrics_lrclib: ["https://lrclib.net"],
    lyrics_netease: ["https://music.163.com"],
    lyrics_ovh: ["https://api.lyrics.ovh"],
    update: [
      "https://raw.githubusercontent.com/hamzalasharib/telegramapi/main/update.json",
    ],
  },
};

// ---------------- origin lock + rate limit ----------------
const OK_HOSTS = new Set([
  "hamzaeditz.tech",
  "www.hamzaeditz.tech",
  "hamzaeditz.eu.cc",
  "www.hamzaeditz.eu.cc",
  "localhost",
  "127.0.0.1",
]);

function originOk(req) {
  const ref = req.headers.get("Origin") || req.headers.get("Referer") || "";
  if (!ref) return false;
  try {
    return OK_HOSTS.has(new URL(ref).hostname.toLowerCase());
  } catch {
    return false;
  }
}

// Best-effort per-IP 600/min, per isolate (same spirit as the
// Python in-memory limiter; isolates are not shared).
const RL = new Map();
function rateLimited(req) {
  const ip = req.headers.get("CF-Connecting-IP") || "local";
  const now = Date.now();
  const hits = (RL.get(ip) || []).filter((t) => now - t < 60000);
  if (hits.length >= 600) return true;
  hits.push(now);
  RL.set(ip, hits);
  if (RL.size > 5000) RL.clear();
  return false;
}

function json(obj, status = 200, extra = {}) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: {
      "Content-Type": "application/json",
      "Access-Control-Allow-Origin": "*",
      ...extra,
    },
  });
}
const forbidden = () => json({ success: false, error: "Forbidden" }, 403);
const tooMany = () =>
  json({ success: false, error: "Too many requests" }, 429);

// DL key: env override, else the already-public key the app
// ships with (same value as tools.py DL_API_KEYS).
function dlKeyOk(url, env) {
  const given = (url.searchParams.get("key") || "").trim();
  if (!given) return false;
  const keys = [env?.DL_API_KEY, "hamzaeditz"].filter(Boolean);
  return keys.some((k) => k === given);
}

// ---------------- media relay ----------------
const MEDIA_SUFFIXES = [
  "cdninstagram.com", "fbcdn.net", "snapdownloader.com",
  "instagram.com", "twimg.com", "pinimg.com", "tiktokcdn.com",
  "tiktokcdn-us.com", "tiktokcdn-in.com", "tikwm.com",
  "ytimg.com", "dlsrv.online", "spotifycdn.com", "scdn.co",
  "googlevideo.com", "www.youtube.com", "akamaihd.net",
  "cloudfront.net", "saavncdn.com",
];
function mediaHostOk(host) {
  host = (host || "").toLowerCase();
  return MEDIA_SUFFIXES.some((s) => host === s || host.endsWith("." + s));
}
function mediaUrl(u) {
  const b = btoa(unescape(encodeURIComponent(u)))
    .replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  return "/api/tools?mode=media&u=" + b;
}
function b64urlDecode(s) {
  s = s.replace(/-/g, "+").replace(/_/g, "/");
  while (s.length % 4) s += "=";
  return decodeURIComponent(escape(atob(s)));
}

// Stream an upstream media URL back, Range honoured by passing
// the header on and returning the body untouched.
async function relay(req, url, dlName = null, referer = null) {
  const probe = new URL(req.url).searchParams.get("probe") === "1";
  const headers = { "User-Agent": UA, Accept: "*/*" };
  if (referer) headers.Referer = referer;
  const rng = req.headers.get("Range");
  if (probe) headers.Range = "bytes=0-0";
  else if (rng) headers.Range = rng;
  let resp;
  try {
    resp = await fetch(url, { headers });
  } catch {
    return probe
      ? json({ success: false, error: "This download is unavailable right now. Try another quality or link." }, 502)
      : json({ error: "Media unavailable" }, 502);
  }
  const ctype = (resp.headers.get("Content-Type") || "").toLowerCase();
  const isSub = dlName && /\.(srt|vtt)$/i.test(dlName);
  if (dlName && !isSub &&
      (ctype.includes("application/json") || ctype.includes("text/html"))) {
    return probe
      ? json({ success: false, error: "This download is unavailable right now. Try another quality or link." }, 502)
      : json({ error: "Media unavailable" }, 502);
  }
  if (probe) {
    const ok = (resp.status === 200 || resp.status === 206) && resp.body;
    return ok
      ? json({ success: true })
      : json({ success: false, error: "This download is unavailable right now. Try another quality or link." }, 502);
  }
  if (!resp.ok && resp.status !== 206) {
    return json({ error: "Media unavailable" }, resp.status);
  }
  // Some tunnels ignore Range and send the whole file (the
  // Python spot relay buffered for exactly this). If the
  // client asked for a range and upstream answered 200 with a
  // sane size, slice it here so seeking still gets a 206.
  if (rng && resp.status === 200 && resp.body) {
    const len = parseInt(resp.headers.get("Content-Length") || "0");
    if (len <= 30 * 1024 * 1024) {
      const buf = new Uint8Array(await resp.arrayBuffer());
      const m = /^bytes=(\d*)-(\d*)$/.exec(rng.trim());
      if (m && buf.length) {
        let start, end;
        if (m[1]) { start = parseInt(m[1]); end = m[2] ? parseInt(m[2]) : buf.length - 1; }
        else { start = Math.max(0, buf.length - parseInt(m[2] || "0")); end = buf.length - 1; }
        end = Math.min(end, buf.length - 1);
        if (start <= end) {
          const out = new Headers();
          out.set("Content-Type", resp.headers.get("Content-Type") || "application/octet-stream");
          out.set("Content-Length", String(end - start + 1));
          out.set("Content-Range", `bytes ${start}-${end}/${buf.length}`);
          out.set("Accept-Ranges", "bytes");
          if (dlName) out.set("Content-Disposition", `attachment; filename="${dlName}"`);
          out.set("Access-Control-Allow-Origin", "*");
          return new Response(buf.slice(start, end + 1), { status: 206, headers: out });
        }
      }
      const out = new Headers();
      out.set("Content-Type", resp.headers.get("Content-Type") || "application/octet-stream");
      out.set("Content-Length", String(buf.length));
      out.set("Accept-Ranges", "bytes");
      if (dlName) out.set("Content-Disposition", `attachment; filename="${dlName}"`);
      out.set("Access-Control-Allow-Origin", "*");
      return new Response(buf, { status: 200, headers: out });
    }
  }
  const out = new Headers();
  for (const n of ["Content-Type", "Content-Length", "Content-Range",
                   "Accept-Ranges", "ETag", "Last-Modified"]) {
    const v = resp.headers.get(n);
    if (v) out.set(n, v);
  }
  if (!out.has("Accept-Ranges")) out.set("Accept-Ranges", "bytes");
  if (dlName) out.set("Content-Disposition", `attachment; filename="${dlName}"`);
  out.set("Access-Control-Allow-Origin", "*");
  return new Response(resp.body, { status: resp.status, headers: out });
}

async function fetchJson(url, opts = {}, timeoutMs = 20000) {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), timeoutMs);
  try {
    const r = await fetch(url, { ...opts, signal: ctl.signal });
    if (!r.ok) return null;
    return await r.json();
  } catch {
    return null;
  } finally {
    clearTimeout(t);
  }
}

// ================= Saavn (mode=saavn) =================
// Own deployment first (env SAAVN_API_BASE), same-shape public
// instance, then saavn.dev-shape instances — same chain as
// tools.py. Note: both Vercel-hosted OD bases were answering
// 402 during the outage, so the saavn.dev-shape fallback is
// what actually serves until the own API is redeployed.
const SAAVN_UPS = [
  "https://jiosaavn-api.oksurya-in.workers.dev",
  "https://saavn.sumit.co",
  "https://saavn.dev",
];
function odBases(env) {
  return [
    (env?.SAAVN_API_BASE || "https://hamza-saavn-api.vercel.app").replace(/\/$/, ""),
    "https://1280-nine.vercel.app",
  ];
}
async function saavnGet(path) {
  for (const base of SAAVN_UPS) {
    const j = await fetchJson(base + path, {
      headers: { "User-Agent": UA, Accept: "application/json" },
    });
    if (j && j.success && j.data != null) return j.data;
  }
  return null;
}
async function odGet(env, path) {
  const bases = odBases(env);
  for (let i = 0; i < bases.length; i++) {
    if (!bases[i]) continue;
    const j = await fetchJson(
      bases[i] + path,
      { headers: { "User-Agent": UA, Accept: "application/json" } },
      i === 0 ? 8000 : 15000
    );
    if (j && (typeof j === "object") && Object.keys(j).length) return j;
  }
  return null;
}
function saavnImg(images) {
  if (Array.isArray(images) && images.length) {
    const u = images[images.length - 1]?.url || "";
    if (u) return mediaUrl(u);
  }
  return "";
}
function saavnSong(s) {
  if (!s || typeof s !== "object") return null;
  const arts = s.artists?.primary || [];
  const artists = arts
    .filter((a) => a && a.name)
    .map((a) => ({ id: String(a.id || ""), name: a.name, image: saavnImg(a.image) }));
  const alb = s.album || {};
  const sid = String(s.id || "");
  const quals = (s.downloadUrl || []).map((d) => d?.quality).filter(Boolean);
  return {
    id: sid,
    title: s.name || "",
    artist: artists.map((a) => a.name).join(", "),
    artists,
    album: { id: String(alb.id || ""), name: alb.name || "" },
    image: saavnImg(s.image),
    duration: s.duration || 0,
    year: s.year || "",
    language: s.language || "",
    plays: s.playCount || 0,
    hasLyrics: !!s.hasLyrics,
    quality: quals.includes("320kbps") ? "320kbps" : quals[quals.length - 1] || "",
    stream: "/api/tools?mode=saavn&op=stream&id=" + encodeURIComponent(sid),
  };
}
function saavnCard(c, kind) {
  if (!c || typeof c !== "object") return null;
  let subtitle = c.description || c.subtitle || "";
  if (!subtitle && c.artists?.primary?.[0]?.name) subtitle = c.artists.primary[0].name;
  return {
    id: String(c.id || ""), kind,
    title: c.name || c.title || "",
    subtitle,
    image: saavnImg(c.image),
    year: c.year || "", language: c.language || "",
    songCount: c.songCount || 0,
  };
}
const saavnSongs = (items) =>
  (items || []).map(saavnSong).filter((x) => x && x.id);

// ----- ODSkyler-shape adapter -----
function odImg(url) {
  const u = String(url || "").replace("150x150", "500x500");
  return u.startsWith("https://") ? mediaUrl(u) : "";
}
function odSong(m) {
  if (!m || typeof m !== "object") return null;
  const info = m.more_info || {};
  let sid = String(m.id || "");
  let token = String(m.token || info.token || "");
  if (!token && info.album_id && m.encrypted_media_url) { token = sid; sid = ""; }
  if (!sid && !token) return null;
  const cid = sid && token ? sid + "~" + token : token || sid;
  const arts = (info.artists || m.artists || {}).primary || [];
  const artists = arts
    .filter((a) => a && a.name)
    .map((a) => ({ id: String(a.id || ""), name: a.name, image: odImg(a.image) }));
  let artist = artists.map((a) => a.name).join(", ");
  const subtitle = String(m.subtitle || "");
  if (!artist && subtitle.includes(" - ")) artist = subtitle.split(" - ")[0].trim();
  const duration = parseInt(info.duration || m.duration || 0) || 0;
  return {
    id: cid,
    title: m.title || m.name || "",
    artist, artists,
    album: {
      id: String(info.album_token || info.album_id || ""),
      name: info.album || "",
    },
    image: odImg(m.image),
    duration,
    year: m.year || "", language: m.language || "",
    plays: m.play_count || 0, hasLyrics: false,
    quality: "320kbps",
    stream: "/api/tools?mode=saavn&op=stream&id=" + encodeURIComponent(cid),
  };
}
const odSongs = (items) => (items || []).map(odSong).filter((x) => x && x.id);
function odCard(m, kind) {
  if (!m || typeof m !== "object") return null;
  const info = m.more_info || {};
  const cid = String(m.token || m.id || "");
  if (!cid) return null;
  return {
    id: cid, kind,
    title: m.title || m.name || "",
    subtitle: m.subtitle || "",
    image: odImg(m.image),
    year: m.year || "", language: m.language || info.language || "",
    songCount: info.song_count || m.song_count || 0,
  };
}

// DES-ECB decrypt for encrypted_media_url (public key, same as
// tools.py). Pure JS, tiny input — CPU is negligible.
function desDecryptB64(dataB64, keyStr = "38346591") {
  const IP = [58,50,42,34,26,18,10,2,60,52,44,36,28,20,12,4,62,54,46,38,30,22,14,6,64,56,48,40,32,24,16,8,57,49,41,33,25,17,9,1,59,51,43,35,27,19,11,3,61,53,45,37,29,21,13,5,63,55,47,39,31,23,15,7];
  const FP = [40,8,48,16,56,24,64,32,39,7,47,15,55,23,63,31,38,6,46,14,54,22,62,30,37,5,45,13,53,21,61,29,36,4,44,12,52,20,60,28,35,3,43,11,51,19,59,27,34,2,42,10,50,18,58,26,33,1,41,9,49,17,57,25];
  const E = [32,1,2,3,4,5,4,5,6,7,8,9,8,9,10,11,12,13,12,13,14,15,16,17,16,17,18,19,20,21,20,21,22,23,24,25,24,25,26,27,28,29,28,29,30,31,32,1];
  const P = [16,7,20,21,29,12,28,17,1,15,23,26,5,18,31,10,2,8,24,14,32,27,3,9,19,13,30,6,22,11,4,25];
  const PC1 = [57,49,41,33,25,17,9,1,58,50,42,34,26,18,10,2,59,51,43,35,27,19,11,3,60,52,44,36,63,55,47,39,31,23,15,7,62,54,46,38,30,22,14,6,61,53,45,37,29,21,13,5,28,20,12,4];
  const PC2 = [14,17,11,24,1,5,3,28,15,6,21,10,23,19,12,4,26,8,16,7,27,20,13,2,41,52,31,37,47,55,30,40,51,45,33,48,44,49,39,56,34,53,46,42,50,36,29,32];
  const SH = [1,1,2,2,2,2,2,2,1,2,2,2,2,2,2,1];
  const S = [
    [14,4,13,1,2,15,11,8,3,10,6,12,5,9,0,7,0,15,7,4,14,2,13,1,10,6,12,11,9,5,3,8,4,1,14,8,13,6,2,11,15,12,9,7,3,10,5,0,15,12,8,2,4,9,1,7,5,11,3,14,10,0,6,13],
    [15,1,8,14,6,11,3,4,9,7,2,13,12,0,5,10,3,13,4,7,15,2,8,14,12,0,1,10,6,9,11,5,0,14,7,11,10,4,13,1,5,8,12,6,9,3,2,15,13,8,10,1,3,15,4,2,11,6,7,12,0,5,14,9],
    [10,0,9,14,6,3,15,5,1,13,12,7,11,4,2,8,13,7,0,9,3,4,6,10,2,8,5,14,12,11,15,1,13,6,4,9,8,15,3,0,11,1,2,12,5,10,14,7,1,10,13,0,6,9,8,7,4,15,14,3,11,5,2,12],
    [7,13,14,3,0,6,9,10,1,2,8,5,11,12,4,15,13,8,11,5,6,15,0,3,4,7,2,12,1,10,14,9,10,6,9,0,12,11,7,13,15,1,3,14,5,2,8,4,3,15,0,6,10,1,13,8,9,4,5,11,12,7,2,14],
    [2,12,4,1,7,10,11,6,8,5,3,15,13,0,14,9,14,11,2,12,4,7,13,1,5,0,15,10,3,9,8,6,4,2,1,11,10,13,7,8,15,9,12,5,6,3,0,14,11,8,12,7,1,14,2,13,6,15,0,9,10,4,5,3],
    [12,1,10,15,9,2,6,8,0,13,3,4,14,7,5,11,10,15,4,2,7,12,9,5,6,1,13,14,0,11,3,8,9,14,15,5,2,8,12,3,7,0,4,10,1,13,11,6,4,3,2,12,9,5,15,10,11,14,1,7,6,0,8,13],
    [4,11,2,14,15,0,8,13,3,12,9,7,5,10,6,1,13,0,11,7,4,9,1,10,14,3,5,12,2,15,8,6,1,4,11,13,12,3,7,14,10,15,6,8,0,5,9,2,6,11,13,8,1,4,10,7,9,5,0,15,14,2,3,12],
    [13,2,8,4,6,15,11,1,10,9,3,14,5,0,12,7,1,15,13,8,10,3,7,4,12,5,6,11,0,14,9,2,7,11,4,1,9,12,14,2,0,6,10,13,15,3,5,8,2,1,14,7,4,10,8,13,15,12,9,0,3,5,6,11],
  ];
  const perm = (v, table, bits) => {
    let out = 0n;
    for (const pos of table)
      out = (out << 1n) | ((v >> BigInt(bits - pos)) & 1n);
    return out;
  };
  const keyBytes = new TextEncoder().encode(keyStr);
  let k = 0n;
  for (const b of keyBytes) k = (k << 8n) | BigInt(b);
  const pc1 = perm(k, PC1, 64);
  let c = Number((pc1 >> 28n) & 0x0fffffffn);
  let d = Number(pc1 & 0x0fffffffn);
  const sub = [];
  for (const sh of SH) {
    c = ((c << sh) | (c >> (28 - sh))) & 0x0fffffff;
    d = ((d << sh) | (d >> (28 - sh))) & 0x0fffffff;
    sub.push(perm((BigInt(c) << 28n) | BigInt(d), PC2, 56));
  }
  const raw = Uint8Array.from(atob(dataB64), (ch) => ch.charCodeAt(0));
  const out = [];
  for (let off = 0; off + 8 <= raw.length; off += 8) {
    let block = 0n;
    for (let i = 0; i < 8; i++) block = (block << 8n) | BigInt(raw[off + i]);
    block = perm(block, IP, 64);
    let l = Number((block >> 32n) & 0xffffffffn);
    let r = Number(block & 0xffffffffn);
    for (let i = sub.length - 1; i >= 0; i--) {
      const x = perm(BigInt(r), E, 32) ^ sub[i];
      let f = 0;
      for (let j = 0; j < 8; j++) {
        const chunk = Number((x >> BigInt(42 - j * 6)) & 0x3fn);
        const row = ((chunk & 0x20) >> 4) | (chunk & 1);
        f = (f << 4) | S[j][row * 16 + ((chunk >> 1) & 0xf)];
      }
      const nl = r;
      r = (l ^ Number(perm(BigInt(f >>> 0), P, 32))) >>> 0;
      l = nl;
    }
    let fin = perm((BigInt(r) << 32n) | BigInt(l), FP, 64);
    const bytes = [];
    for (let i = 0; i < 8; i++) { bytes.unshift(Number(fin & 0xffn)); fin >>= 8n; }
    out.push(...bytes);
  }
  let arr = Uint8Array.from(out);
  if (arr.length && arr[arr.length - 1] >= 1 && arr[arr.length - 1] <= 8)
    arr = arr.slice(0, arr.length - arr[arr.length - 1]);
  return new TextDecoder().decode(arr).trim();
}

async function odStream(env, sid, quality) {
  const token = sid.includes("~") ? sid.split("~").slice(1).join("~") : sid;
  if (!token) return [null, ""];
  const data = await odGet(env, "/api/song?token=" + encodeURIComponent(token));
  if (!data || typeof data !== "object") return [null, ""];
  const info = data.more_info || {};
  const enc = info.encrypted_media_url || data.encrypted_media_url || "";
  if (!enc) return [null, ""];
  let url;
  try { url = desDecryptB64(enc); } catch { return [null, ""]; }
  if (!url.startsWith("https://")) return [null, ""];
  const q = quality.replace("kbps", "");
  if (["12", "48", "96", "160", "320"].includes(q))
    url = url.replace(/_(12|48|96|160|320)\.mp4/, "_" + q + ".mp4");
  return [url, data.title || "song"];
}

async function modeSaavn(req, url, env) {
  const qs = url.searchParams;
  const op = (qs.get("op") || "search").trim().toLowerCase();
  const q = (qs.get("q") || "").trim();
  const sid = (qs.get("id") || "").trim();
  const page = (qs.get("page") || "0").trim();
  const limit = (qs.get("limit") || "25").trim();
  const enc = encodeURIComponent;

  if (op === "stream" || op === "download") {
    if (!sid) return json({ success: false, error: "Missing id" }, 400);
    const want = (qs.get("quality") || "320kbps").trim().toLowerCase();
    const dlName = (name) =>
      op === "download"
        ? (name.replace(/[^\w\- ]+/g, "").trim() || "song") + ".mp3"
        : null;
    if (sid.includes("~")) {
      const [odUrl, odName] = await odStream(env, sid, want);
      if (odUrl) return relay(req, odUrl, dlName(odName));
    }
    const data = await saavnGet("/api/songs/" + enc(sid.split("~")[0]));
    const song = Array.isArray(data) ? data[0] : data;
    const urls = song?.downloadUrl || [];
    const order = ["12kbps", "48kbps", "96kbps", "160kbps", "320kbps"];
    const avail = urls.filter((d) => d?.url);
    let pick = avail.find((d) => d.quality === want);
    if (!pick && avail.length) {
      const wi = order.includes(want) ? order.indexOf(want) : order.length - 1;
      const lower = avail.filter((d) => order.slice(0, wi + 1).includes(d.quality));
      pick = lower[lower.length - 1] || avail[0];
    }
    if (!pick?.url) {
      const [odUrl, odName] = await odStream(env, sid, want);
      if (odUrl) return relay(req, odUrl, dlName(odName));
      return json({ success: false, error: "Song unavailable" }, 502);
    }
    return relay(req, pick.url, dlName(song?.name || "song"));
  }

  if (op === "search") {
    if (!q) return json({ success: false, error: "Missing q" }, 400);
    const typ = (qs.get("type") || "songs").trim().toLowerCase();
    if (["songs", "albums", "artists", "playlists"].includes(typ)) {
      const pg = Math.max(1, parseInt(page) || 1);
      const od = await odGet(env, `/api/${typ}?q=${enc(q)}&n=${enc(limit)}&p=${pg}`);
      if (od && Array.isArray(od.results) && od.results.length) {
        const items = typ === "songs"
          ? odSongs(od.results)
          : od.results.map((c) => odCard(c, typ.slice(0, -1))).filter((x) => x && x.id);
        if (items.length)
          return json({ success: true, data: { total: od.total || items.length, results: items } });
      }
    }
    if (typ === "all") {
      const types = ["songs", "albums", "artists", "playlists"];
      const got = {};
      await Promise.all(types.map(async (t) => {
        got[t] = await odGet(env, `/api/${t}?q=${enc(q)}&n=${enc(limit)}&p=1`);
      }));
      if (types.some((t) => got[t]?.results?.length)) {
        const cards = (t, kind) =>
          (got[t]?.results || []).map((c) => odCard(c, kind)).filter((x) => x && x.id);
        return json({ success: true, data: {
          songs: odSongs(got.songs?.results),
          albums: cards("albums", "album"),
          artists: cards("artists", "artist"),
          playlists: cards("playlists", "playlist"),
        }});
      }
      const data = await saavnGet("/api/search?query=" + enc(q));
      if (!data) return json({ success: false, error: "Service unavailable" }, 502);
      const cards = (key, kind) =>
        (data[key]?.results || []).map((c) => saavnCard(c, kind)).filter((x) => x && x.id);
      const songs = [];
      for (const s of data.songs?.results || []) {
        const c = saavnCard(s, "song");
        if (c) {
          c.artist = c.subtitle; delete c.subtitle;
          c.stream = "/api/tools?mode=saavn&op=stream&id=" + enc(c.id);
          songs.push(c);
        }
      }
      return json({ success: true, data: {
        songs, albums: cards("albums", "album"),
        artists: cards("artists", "artist"),
        playlists: cards("playlists", "playlist"),
      }});
    }
    if (!["songs", "albums", "artists", "playlists"].includes(typ))
      return json({ success: false, error: "Unknown type" }, 400);
    const data = await saavnGet(
      `/api/search/${typ}?query=${enc(q)}&page=${enc(page)}&limit=${enc(limit)}`);
    if (!data) return json({ success: false, error: "Service unavailable" }, 502);
    const items = typ === "songs"
      ? saavnSongs(data.results)
      : (data.results || []).map((c) => saavnCard(c, typ.slice(0, -1))).filter((x) => x && x.id);
    return json({ success: true, data: { total: data.total || items.length, results: items } });
  }

  if (op === "song") {
    if (sid.includes("~")) {
      const od = await odGet(env, "/api/song?token=" + enc(sid.split("~").slice(1).join("~")));
      const out = od && typeof od === "object" ? odSong(od) : null;
      if (out) return json({ success: true, data: out });
    }
    const data = await saavnGet("/api/songs/" + enc(sid.split("~")[0]));
    const song = Array.isArray(data) ? data[0] : data;
    const out = song ? saavnSong(song) : null;
    if (!out) return json({ success: false, error: "Song unavailable" }, 502);
    return json({ success: true, data: out });
  }

  if (op === "suggestions") {
    const data = await saavnGet(
      `/api/songs/${enc(sid.split("~")[0])}/suggestions?limit=${enc(limit)}`);
    if (!data) {
      const base = await saavnGet("/api/songs/" + enc(sid.split("~")[0]));
      const song = Array.isArray(base) ? base[0] : base;
      const name = song?.artists?.primary?.[0]?.name || song?.name;
      if (name) {
        const rel = await saavnGet(
          `/api/search/songs?query=${enc(name)}&page=0&limit=${enc(limit)}`);
        if (rel) {
          const items = saavnSongs(rel.results)
            .filter((x) => x.id.split("~")[0] !== sid.split("~")[0]);
          return json({ success: true, data: { results: items } });
        }
      }
      return json({ success: false, error: "Service unavailable" }, 502);
    }
    const items = Array.isArray(data) ? data : data.results;
    return json({ success: true, data: { results: saavnSongs(items) } });
  }

  if (op === "home" || op === "new") {
    const lang = (qs.get("lang") || "hindi").trim() || "hindi";
    const od = await odGet(env, `/api/${op}?lang=${enc(lang)}&page=${enc(page || "1")}`);
    if (od && typeof od === "object") {
      const mods = [];
      for (const mod of od.modules || []) {
        const items = [];
        for (const it of mod.items || []) {
          const kind = String(it.type || "");
          const c = kind === "song" ? odSong(it)
            : ["album", "artist", "playlist"].includes(kind) ? odCard(it, kind)
            : null;
          if (c) items.push(c);
        }
        if (items.length) mods.push({ title: mod.title || "", items });
      }
      return json({ success: true, data: { modules: mods } });
    }
    return json({ success: false, error: "Service unavailable" }, 502);
  }

  if (op === "album") {
    if (!/^\d+$/.test(sid)) {
      const od = await odGet(env, "/api/album?token=" + enc(sid));
      if (od && od.songs != null) {
        const card = odCard(od, "album");
        card.songs = odSongs(od.songs);
        return json({ success: true, data: card });
      }
    }
    const data = await saavnGet("/api/albums?id=" + enc(sid));
    if (!data) return json({ success: false, error: "Album unavailable" }, 502);
    const card = saavnCard(data, "album");
    card.songs = saavnSongs(data.songs);
    return json({ success: true, data: card });
  }

  if (op === "playlist") {
    if (!/^\d+$/.test(sid)) {
      const pg = Math.max(1, parseInt(page) || 1);
      const od = await odGet(env,
        `/api/playlist?token=${enc(sid)}&n=${enc(limit)}&p=${pg}`);
      if (od && (od.list != null || od.songs != null)) {
        const card = odCard(od, "playlist");
        card.songs = odSongs(od.list || od.songs);
        return json({ success: true, data: card });
      }
    }
    const data = await saavnGet(
      `/api/playlists?id=${enc(sid)}&page=${enc(page)}&limit=${enc(limit)}`);
    if (!data) return json({ success: false, error: "Playlist unavailable" }, 502);
    const card = saavnCard(data, "playlist");
    card.songs = saavnSongs(data.songs);
    return json({ success: true, data: card });
  }

  if (op === "artist") {
    if (!/^\d+$/.test(sid)) {
      const od = await odGet(env, `/api/artist?token=${enc(sid)}&page=0`);
      if (od && od.topSongs != null) {
        const card = odCard(od, "artist");
        card.title = od.name || card.title;
        card.songs = odSongs(od.topSongs);
        card.albums = [...(od.topAlbums || []), ...(od.singles || [])]
          .map((c) => odCard(c, "album")).filter((x) => x && x.id);
        return json({ success: true, data: card });
      }
    }
    const data = await saavnGet(
      `/api/artists/${enc(sid)}?songCount=25&albumCount=25`);
    if (!data) return json({ success: false, error: "Artist unavailable" }, 502);
    const card = saavnCard(data, "artist");
    card.title = data.name || card.title;
    card.followers = data.followerCount || 0;
    card.songs = saavnSongs(data.topSongs || data.songs || []);
    card.albums = (data.topAlbums || data.albums || [])
      .map((c) => saavnCard(c, "album")).filter((x) => x && x.id);
    return json({ success: true, data: card });
  }

  if (op === "artist_songs") {
    if (!/^\d+$/.test(sid)) {
      const pg = Math.max(0, (parseInt(page) || 1) - 1);
      const od = await odGet(env, `/api/artist?token=${enc(sid)}&page=${pg}`);
      if (od?.topSongs?.length)
        return json({ success: true, data: { results: odSongs(od.topSongs) } });
    }
    const data = await saavnGet(
      `/api/artists/${enc(sid)}/songs?page=${enc(page)}&sortBy=popularity&sortOrder=desc`);
    if (!data) return json({ success: false, error: "Service unavailable" }, 502);
    const items = Array.isArray(data) ? data : data.songs;
    return json({ success: true, data: { results: saavnSongs(items) } });
  }

  return json({ success: false, error: "Unknown op" }, 400);
}

// ================= ytsearch =================
async function modeYtsearch(url) {
  const q = (url.searchParams.get("q") || "").trim().slice(0, 200);
  if (!q) return json({ success: false, error: "Type something to search." });
  const data = await fetchJson(
    "https://yt-meta.convert1s.com/search?q=" + encodeURIComponent(q),
    { headers: {
        Origin: "https://media.ytmp3.gg",
        Referer: "https://media.ytmp3.gg/",
        "User-Agent": UA, Accept: "application/json",
    }},
    30000
  );
  if (!data) return json({ success: false, error: "Search is unavailable right now." });
  const items = [];
  for (const it of (data.items || []).slice(0, 20)) {
    if (!it?.id) continue;
    let thumb = "";
    try {
      const th = new URL(it.thumbnailUrl || "");
      if (th.protocol === "https:" && mediaHostOk(th.hostname))
        thumb = mediaUrl(it.thumbnailUrl);
    } catch {}
    items.push({
      title: String(it.title || "Video"),
      url: String(it.id),
      author: String(it.uploaderName || ""),
      duration: it.duration || 0,
      views: it.viewCount || 0,
      thumb,
    });
  }
  return json({ success: true, items });
}

// ================= Spotify (/api/spot + spotdl/dl) =================
const SPOT_API = "https://spotsaver.net/api/";
const SPOT_SEARCH = "https://spotify.downloaderize.com/search.php";

async function spotCall(method, path, payload = null, params = null) {
  let u = SPOT_API + path;
  if (params) u += "?" + new URLSearchParams(params).toString();
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), 60000);
  try {
    const r = await fetch(u, {
      method,
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
        "User-Agent": "Mozilla/5.0 (HamzaEditz)",
      },
      body: payload != null ? JSON.stringify(payload) : undefined,
      signal: ctl.signal,
    });
    return await r.json().catch(() => null);
  } catch {
    return null;
  } finally {
    clearTimeout(t);
  }
}

async function spotSearch(reqBody) {
  const q = String(reqBody.q || "").trim();
  if (!q) return [400, { success: false, error: "Missing search query" }];
  let typ = String(reqBody.type || "track").trim().toLowerCase();
  if (!["track", "album", "artist", "playlist"].includes(typ)) typ = "track";
  const limit = Math.max(1, Math.min(parseInt(reqBody.limit) || 30, 50));
  const offset = Math.max(0, parseInt(reqBody.offset) || 0);
  const raw = await fetchJson(
    SPOT_SEARCH + "?" + new URLSearchParams({ q, type: typ, limit, offset }),
    { headers: { Accept: "application/json", "User-Agent": "Mozilla/5.0 (HamzaEditz)" } },
    30000
  );
  if (!raw)
    return [502, { success: false, error: "Search is unavailable right now, please try again" }];
  const results = (raw.results || [])
    .filter((it) => it && typeof it === "object")
    .map((it) => ({
      type: it.type || typ,
      name: it.name || "",
      artist: it.subtitle || "",
      cover: it.cover || "",
      url: it.url || "",
    }));
  return [200, { success: true, total: raw.total ?? results.length, results }];
}

// Resolve title+artist to a short-lived tunnel URL (server-side
// only; cached briefly per isolate like the Python warm cache).
const TUNNEL_CACHE = new Map();
async function resolveTunnel(title, artist) {
  const key = title.toLowerCase() + "|" + artist.toLowerCase();
  const hit = TUNNEL_CACHE.get(key);
  if (hit && Date.now() - hit[1] < 360000) return hit[0];
  let out = null;
  for (let attempt = 0; attempt < 2; attempt++) {
    const got = await spotCall("POST", "get-id/", { title, artist });
    const vid = got?.videoId;
    if (!vid) return null;
    out = await spotCall("POST", "download/", {
      videoId: vid, candidateIds: got.candidateIds || [],
      format: "mp3", title, licenseKey: null,
    });
    if (out) break;
  }
  const dl = out?.downloadUrl || out?.mediaUrl || out?.url;
  if (!dl) return null;
  let host = "";
  try { host = new URL(dl).hostname.toLowerCase(); } catch { return null; }
  if (!(host === "dlsrv.online" || host.endsWith(".dlsrv.online"))) return null;
  if (TUNNEL_CACHE.size > 24) TUNNEL_CACHE.clear();
  TUNNEL_CACHE.set(key, [dl, Date.now()]);
  return dl;
}

async function spotStream(req, url) {
  const title = (url.searchParams.get("title") || "").trim().slice(0, 200);
  const artist = (url.searchParams.get("artist") || "").trim().slice(0, 200);
  if (!title) return json({ error: "Missing title" }, 400);
  let u = null;
  for (let attempt = 0; attempt < 2 && !u; attempt++) {
    u = await resolveTunnel(title, artist).catch(() => null);
    if (!u) TUNNEL_CACHE.delete(title.toLowerCase() + "|" + artist.toLowerCase());
  }
  if (!u) return json({ error: "Playback unavailable for this track" }, 502);
  let dlName = null;
  if (url.searchParams.get("dl") === "1") {
    const base = (title + (artist ? " - " + artist : ""))
      .replace(/[^\x00-\x7F]/g, "")
      .replace(/[^A-Za-z0-9 ._-]/g, "")
      .slice(0, 90).trim();
    dlName = (base || "track") + ".mp3";
  }
  // Python buffered the whole file for Range; streaming the
  // tunnel response with Range passed on gives the same 206
  // behaviour without holding megabytes in the isolate.
  return relay(req, u, dlName);
}

async function spotMedia(req, url) {
  let u = url.searchParams.get("u") || "";
  // The app wraps whatever downloadUrl we returned in
  // mode=media&u=...; our download step already returns a
  // relay URL, so unwrap one level when that happens.
  try {
    const inner = new URL(u);
    if (OK_HOSTS.has(inner.hostname.toLowerCase()) &&
        inner.pathname === "/api/spot" &&
        inner.searchParams.get("mode") === "media") {
      u = inner.searchParams.get("u") || "";
    }
  } catch {}
  if (u && !/^https?:\/\//.test(u)) {
    try { u = b64urlDecode(u); } catch { u = ""; }
  }
  let host = "";
  try { host = new URL(u).hostname.toLowerCase(); } catch {}
  if (!(host === "dlsrv.online" || host.endsWith(".dlsrv.online")))
    return json({ error: "Bad media host" }, 400);
  return relay(req, u);
}

async function handleSpot(req, url) {
  if (req.method === "GET") {
    if (!originOk(req)) return forbidden();
    const mode = url.searchParams.get("mode") || "";
    if (mode === "stream") return spotStream(req, url);
    if (mode !== "media") return json({ error: "POST only" }, 405);
    return spotMedia(req, url);
  }
  if (req.method !== "POST") return json({ error: "Method not allowed" }, 405);
  if (!originOk(req)) return forbidden();
  let body;
  try { body = await req.json(); } catch { return json({ error: "Bad request" }, 400); }
  const step = body?.step;
  if (step === "search") {
    const [code, obj] = await spotSearch(body);
    return json(obj, code);
  }
  if (step === "spotify") {
    const out = await spotCall("GET", "spotify/", null, { url: body.url || "" });
    return out ? json(out) : json({ error: "Upstream unreachable" }, 502);
  }
  if (step === "get-id") {
    const out = await spotCall("POST", "get-id/",
      { title: body.title || "", artist: body.artist || "" });
    return out ? json(out) : json({ error: "Upstream unreachable" }, 502);
  }
  if (step === "download") {
    const out = await spotCall("POST", "download/", {
      videoId: body.videoId,
      candidateIds: body.candidateIds || [],
      format: body.format || "mp3",
      title: body.title || "",
      licenseKey: body.licenseKey ?? null,
    });
    if (!out) return json({ error: "Upstream unreachable" }, 502);
    // Never hand the raw tunnel URL to the client: return our
    // own relay URL in the same field the app already reads.
    const raw = out.downloadUrl || out.mediaUrl || out.url || "";
    const clean = { ...out };
    delete clean.mediaUrl; delete clean.url; delete clean.dlink;
    clean.downloadUrl = raw
      ? SITE + "/api/spot?mode=media&u=" +
        btoa(unescape(encodeURIComponent(raw)))
          .replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "")
      : "";
    return json(clean);
  }
  return json({ error: "Unknown step" }, 400);
}

// mode=spotdl + mode=dl (Spotify track — the Dhunn viaLink route)
async function spotMeta(trackUrl) {
  const data = await spotCall("GET", "spotify/", null, { url: trackUrl });
  const items = data?.items;
  return Array.isArray(items) && items[0] ? items[0] : null;
}
async function modeSpotdl(req, url) {
  const trackUrl = (url.searchParams.get("url") || "").trim().slice(0, 2000);
  const item = await spotMeta(trackUrl);
  if (!item) return json({ error: "Media unavailable" }, 404);
  const title = String(item.title || "").trim();
  const artist = String(item.artist || "").trim();
  const u = await resolveTunnel(title, artist).catch(() => null);
  if (!u) return json({ error: "Media unavailable" }, 502);
  let name = (title + (artist ? " - " + artist : "")).trim() || "spotify-track";
  name = name.replace(/[^A-Za-z0-9 ._-]/g, "").slice(0, 90).trim() || "spotify-track";
  return relay(req, u, name + ".mp3");
}
async function modeDl(req, url) {
  const target = (url.searchParams.get("url") || "").trim().slice(0, 2000);
  if (!/^https?:\/\//.test(target))
    return json({ success: false, error: "Please paste a valid link." });
  // Only the Spotify-track chain is ported (that is what Dhunn
  // calls). Other networks stay on the old stack for now and
  // answer honestly instead of faking a result.
  if (/open\.spotify\.com\/(intl-[a-zA-Z-]+\/)?track\//.test(target)) {
    const item = await spotMeta(target);
    if (item) {
      let cover = "";
      try {
        const th = new URL(item.thumbnail || "");
        if (th.protocol === "https:" && mediaHostOk(th.hostname))
          cover = mediaUrl(item.thumbnail);
      } catch {}
      const res = {
        success: true, platform: "Spotify",
        title: String(item.title || "Spotify track").trim(),
        author: String(item.artist || "").trim(),
        duration: item.duration || 0,
        cover,
        downloads: [{
          label: "MP3 Audio", kind: "audio",
          url: "/api/tools?mode=spotdl&url=" + encodeURIComponent(target),
        }],
        photos: [],
      };
      if (dlKeyOk(url, req._env)) {
        const suffix = "&key=" + encodeURIComponent(url.searchParams.get("key").trim());
        res.downloads[0].url += suffix;
        if (res.cover.startsWith("/api/tools?")) res.cover += suffix;
      }
      return json(res);
    }
  }
  return json({
    success: false,
    error: "We could not fetch that link. It may be private or removed - check the link and try again.",
  });
}

// ================= YouTube (/api/youtube) =================
// Formats list ported (snapyt chain + ytultra fallback, same
// as youtube.py). mode=dl relay ported. mode=merge/mode=mp3
// need ffmpeg — impossible on Workers free, honest 502.
const YT_AJAX = "https://www.snapyt.app/wp-admin/admin-ajax.php";
const YT_SITE = "https://www.snapyt.app/";
async function ytPost(data, timeoutMs = 15000) {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), timeoutMs);
  try {
    const r = await fetch(YT_AJAX, {
      method: "POST",
      headers: {
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "X-Requested-With": "XMLHttpRequest",
        Referer: YT_SITE,
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
      },
      body: new URLSearchParams(data).toString(),
      signal: ctl.signal,
    });
    return await r.json();
  } finally {
    clearTimeout(t);
  }
}
function parseFormats(html) {
  const formats = [];
  for (const tag of html.match(/<option\b[^>]*>/g) || []) {
    const v = tag.match(/value="(\d+)"/);
    if (!v) continue;
    const attr = (name) => {
      const m = tag.match(new RegExp(`data-${name}="([^"]*)"`));
      return m ? m[1] : "";
    };
    formats.push({
      fmt: parseInt(v[1]),
      label: attr("label").replace(/\u00a0/g, " ").trim() || "Format " + v[1],
      size: attr("size"),
      kind: attr("kind") || "video+audio",
      download: attr("force").replace(/&#038;/g, "&").replace(/&amp;/g, "&") || null,
    });
  }
  const seen = new Set();
  return formats.filter((f) => !seen.has(f.fmt) && seen.add(f.fmt));
}
async function fetchFormats(videoUrl) {
  let partial = null, last = null;
  for (let i = 0; i < 3; i++) {
    try {
      const j = await ytPost({ action: "vd_fresh_nonce" }, 12000);
      const nonce = j.data.nonce;
      const j2 = await ytPost(
        { action: "process_video_url", video_url: videoUrl, security: nonce },
        18000
      );
      if (!j2.success || !j2.data?.redirect) throw new Error("submit failed");
      const r = await fetch(j2.data.redirect, {
        headers: { "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)" },
      });
      const html = await r.text();
      const formats = parseFormats(html);
      if (!formats.length) throw new Error("no formats");
      if (formats.some((f) => (f.kind || "").startsWith("audio"))) return formats;
      partial = formats;
    } catch (e) {
      last = e;
    }
  }
  if (partial) return partial;
  throw last || new Error("source did not respond");
}
const YTULTRA_URL = "https://api.ytultra.com/ikool/youtube/download";
async function fetchFormatsYtultra(videoUrl) {
  let last = null;
  for (let i = 0; i < 4; i++) {
    try {
      const r = await fetch(YTULTRA_URL, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "*/*",
          Origin: "https://www.ytultra.com",
          Referer: "https://www.ytultra.com/",
          "User-Agent": "Mozilla/5.0 (Linux; Android 15; CPH2577 Build/AP3A.240617.008) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.8154.33 Mobile Safari/537.36",
          lang: "en",
          "x-app-id": "2",
          nonce: "2f832e44806d96effe8c913ee425f3b2",
          sign: "ea67662ebbf526662a67d3d7f8ea0e793c05d99bd7b50947ca5e200dd8edee1a",
          timestamp: String(Date.now()),
        },
        body: JSON.stringify({ url: videoUrl }),
      });
      const j = await r.json();
      if (String(j.code) !== "0000") throw new Error("code " + j.code);
      const videos = [], audios = [], seen = new Set();
      for (const m of j.data?.medias || []) {
        if (!m.url) continue;
        const itag = parseInt((m.url.match(/[?&]itag=(\d+)/) || [])[1]) || 0;
        if (seen.has(itag)) continue;
        if (itag === 18 || itag === 22) {
          seen.add(itag);
          videos.push({ fmt: itag, label: (m.quality || "360p") + " MP4",
                        size: m.sizeStr || "", kind: "video+audio", download: m.url });
        } else if ([160, 133, 134, 135, 136, 137].includes(itag)) {
          seen.add(itag);
          videos.push({ fmt: itag, label: (m.quality || "360p") + " MP4",
                        size: m.sizeStr || "", kind: "video-only", download: m.url });
        } else if (itag === 140) {
          seen.add(itag);
          audios.push({ fmt: itag, label: "Audio M4A",
                        size: m.sizeStr || "", kind: "audio", download: m.url });
        }
      }
      const out = [...videos, ...audios];
      if (!out.length) throw new Error("no playable formats");
      return out;
    } catch (e) {
      last = e;
    }
  }
  throw last || new Error("backup source did not respond");
}
function videoIdOf(u) {
  const m = String(u || "").match(/(?:v=|youtu\.be\/|shorts\/|embed\/)([A-Za-z0-9_-]{6,})/);
  return m ? m[1] : "video";
}
function ytDlUrl(forceUrl, fname) {
  const b = btoa(unescape(encodeURIComponent(forceUrl)))
    .replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  return "/api/youtube?mode=dl&u=" + b + "&name=" + encodeURIComponent(fname);
}
function relayName(videoUrl, fmt) {
  const label = fmt.label || "video";
  const up = label.toUpperCase();
  const ext = up.includes("WEBM") || up.includes("OPUS") ? "webm"
    : up.includes("MP3") ? "mp3" : up.includes("M4A") ? "m4a" : "mp4";
  const slug = label.replace(/[^A-Za-z0-9]+/g, "-").replace(/^-|-$/g, "") || "video";
  return `${videoIdOf(videoUrl)}-${slug}.${ext}`;
}
function validYtMedia(u) {
  try {
    const p = new URL(u);
    if (p.protocol !== "https:") return false;
    if (p.hostname === "www.snapyt.app" &&
        p.pathname === "/wp-admin/admin-ajax.php" &&
        p.search.includes("action=snapyt_force_download")) return true;
    return p.hostname.endsWith(".googlevideo.com") &&
           p.pathname === "/videoplayback";
  } catch {
    return false;
  }
}
// No ffmpeg here: video-only rows stay honestly labelled
// "no audio" (kind video-only), fake MP3 rows become a plain
// audio relay row. Muxed rows (what Dhunn picks) are untouched.
function postprocess(videoUrl, formats) {
  const out = [];
  let audioDone = false;
  for (const f of formats) {
    const up = (f.label || "").toUpperCase();
    if (up.startsWith("MP3")) {
      if (!audioDone) {
        const a = formats.find((g) => (g.kind || "").startsWith("audio") && g.download);
        if (a) {
          out.push({ fmt: 900, label: "Audio", size: a.size || "", kind: "audio",
                     download: ytDlUrl(a._raw || a.download, videoIdOf(videoUrl) + "-Audio.m4a") });
          audioDone = true;
        }
      }
      continue;
    }
    if ((f.kind || "") === "video-only")
      f.label = (f.label || "Video") + " · no audio";
    out.push(f);
  }
  return out;
}
async function handleYoutube(req, url) {
  const mode = (url.searchParams.get("mode") || "").trim().toLowerCase();
  if (mode === "dl") {
    let u;
    try { u = b64urlDecode(url.searchParams.get("u") || ""); }
    catch { return json({ success: false, error: "Bad request" }, 400); }
    if (!validYtMedia(u)) return json({ success: false, error: "Bad request" }, 400);
    const raw = (url.searchParams.get("name") || "").trim();
    const fname = raw.replace(/[^A-Za-z0-9._-]/g, "").slice(0, 90) || "youtube-video.mp4";
    return relay(req, u, fname, YT_SITE);
  }
  if (mode === "merge" || mode === "mp3") {
    return json({ success: false,
      error: "This quality is unavailable right now. Try another quality or link." }, 502);
  }
  if (!originOk(req)) return forbidden();
  const videoUrl = (url.searchParams.get("url") || "").trim();
  if (!videoUrl) return json({ success: false, error: "Missing ?url=" }, 400);
  if (!videoUrl.includes("youtu"))
    return json({ success: false, error: "Please paste a YouTube link." }, 400);
  try {
    let formats;
    if ((url.searchParams.get("src") || "").trim().toLowerCase() === "ytultra") {
      formats = await fetchFormatsYtultra(videoUrl);
    } else {
      try {
        formats = await fetchFormats(videoUrl);
        if (!formats.some((f) => (f.kind || "").startsWith("audio"))) {
          try {
            const extra = await fetchFormatsYtultra(videoUrl);
            formats.push(...extra.filter((f) => f.kind === "audio"));
          } catch {}
        }
      } catch {
        formats = await fetchFormatsYtultra(videoUrl);
      }
    }
    for (const f of formats) {
      f._raw = f.download;
      if (f.download) f.download = ytDlUrl(f.download, relayName(videoUrl, f));
    }
    formats = postprocess(videoUrl, formats);
    for (const f of formats) delete f._raw;
    return json({ success: true, formats });
  } catch {
    return json({ success: false,
      error: "Could not fetch formats. The source site is busy — please try again." }, 502);
  }
}

// ================= /api/tools router =================
async function handleTools(req, url, env) {
  const mode = (url.searchParams.get("mode") || "").trim().toLowerCase();
  const action = (url.searchParams.get("action") || "").trim().toLowerCase();
  req._env = env;
  // Download relays skip the origin lock (Android download
  // managers / webviews send no Referer) — same list as Python.
  const dlRelay =
    ["nsdl", "mp3dl", "tgdl", "spotdl"].includes(mode) ||
    (mode === "media" && url.searchParams.get("dl") === "1") ||
    (["knight", "hub"].includes(mode) &&
      (url.searchParams.get("path") || "").startsWith("/files/"));
  const keyRoute = dlKeyOk(url, env) &&
    (["dl", "media", "nsdl", "mp3dl", "ytsearch"].includes(mode) ||
      (mode === "hub" && (url.searchParams.get("path") || "").startsWith("/files/")));
  if (action === "dlfile" || dlRelay || keyRoute) {
    if (rateLimited(req)) return tooMany();
  } else if (!originOk(req)) {
    return forbidden();
  } else if (rateLimited(req)) {
    return tooMany();
  }

  try {
    if (mode === "appconfig") return json(APP_CONFIG);
    if (mode === "saavn") return await modeSaavn(req, url, env);
    if (mode === "ytsearch") return await modeYtsearch(url);
    if (mode === "dl") return await modeDl(req, url);
    if (mode === "spotdl") return await modeSpotdl(req, url);
    if (mode === "media") {
      let u;
      try { u = b64urlDecode(url.searchParams.get("u") || ""); }
      catch { return json({ error: "Bad request" }, 400); }
      let parts;
      try { parts = new URL(u); } catch { return json({ error: "Bad request" }, 400); }
      if (parts.protocol !== "https:" || !mediaHostOk(parts.hostname))
        return json({ error: "Bad request" }, 400);
      let dlName = null;
      if (url.searchParams.get("dl") === "1") {
        dlName = (url.searchParams.get("name") || "")
          .replace(/[^A-Za-z0-9._-]/g, "").slice(0, 80) || "download";
      }
      return relay(req, u, dlName);
    }
    if (mode || action)
      return json({ success: false, error: "Service unavailable" }, 502);
    return json({ success: false, error: "Service unavailable" }, 502);
  } catch {
    return json({ error: "Service unavailable" }, 502);
  }
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (req.method === "OPTIONS") {
      return new Response(null, {
        status: 204,
        headers: {
          "Access-Control-Allow-Origin": "*",
          "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
          "Access-Control-Allow-Headers": "Content-Type",
        },
      });
    }
    if (url.pathname === "/api/tools") return handleTools(req, url, env);
    if (url.pathname === "/api/spot") {
      if (rateLimited(req)) return tooMany();
      return handleSpot(req, url);
    }
    if (url.pathname === "/api/youtube") {
      if (rateLimited(req)) return tooMany();
      return handleYoutube(req, url);
    }
    return json({ success: false, error: "Not found" }, 404);
  },
};

export { desDecryptB64 };

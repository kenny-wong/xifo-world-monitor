// (monitor 2.97.1) Your bots' job pictures on Live Players, with an edge drawn into them so that they stand out from the
// map: dark close to the icon, a thin pale rim round it. Drawn once per job; a CSS shadow on 500 of them made dragging
// slow.
const BOX = 64; // the icon inside the picture
export const PAD = 9; // the room around it for the edge (players.css sizes img.edged by BOX and PAD)
const EDGE = [["#05070c", 4.4], ["#e8edf7", 3.2]]; // colour and width, from the icon outwards
const TURNS = 16;

async function picture(url) {
  const img = new Image();
  img.src = url;
  await img.decode();
  return img;
}
function sheet() {
  const c = document.createElement("canvas");
  c.width = c.height = BOX + 2 * PAD;
  return c;
}

// url: a job picture. sharp: pixel art, scaled up without smoothing. Returns a data: URL (the CSP has no blob:).
export async function edged(url, sharp = false) {
  const img = await picture(url);
  let cur = sheet();
  const first = cur.getContext("2d");
  first.imageSmoothingEnabled = !sharp;
  first.filter = "brightness(1.4)";
  first.drawImage(img, PAD, PAD, BOX, BOX);
  for (const [colour, width] of EDGE) {
    const next = sheet(), ctx = next.getContext("2d");
    for (let i = 0; i < TURNS; i++) {
      const a = (i / TURNS) * 2 * Math.PI;
      ctx.drawImage(cur, Math.cos(a) * width, Math.sin(a) * width);
    }
    ctx.globalCompositeOperation = "source-in";
    ctx.fillStyle = colour;
    ctx.fillRect(0, 0, next.width, next.height);
    ctx.globalCompositeOperation = "source-over";
    ctx.drawImage(cur, 0, 0);
    cur = next;
  }
  return cur.toDataURL();
}

// The plain symbol of img/jobs.svg (no XIUI on this PC) as a picture of its own.
let sheetText = null;
export async function symbolUrl(job) {
  sheetText ??= fetch("img/jobs.svg").then((r) => r.text());
  const inner = new RegExp(`<symbol id="j-${job}"[^>]*>(.*?)</symbol>`, "s").exec(await sheetText)?.[1] || "";
  return `data:image/svg+xml,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="-12 -12 24 24" width="${BOX}" height="${BOX}" color="#aab2c2">${inner}</svg>`)}`;
}

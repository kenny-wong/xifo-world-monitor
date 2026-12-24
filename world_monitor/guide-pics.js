// The pictures of a walkthrough: the wikis show most maps as thumbnails of 100 to 250 pixels, too small to read. Here a
// map gets its full-size file at a readable size, and every picture that is no icon opens in the popup with a click
// (guide.js). DOM-free (tested in Node).
const PIC = /<img src="\/api\/guide\/img\?u=([^"]*)" alt="([^"]*)" loading="lazy"(?: width="(\d+)")?(?: height="(\d+)")?>/g;
const ICON = 60;            // a picture lower or narrower than this is an icon in the text: left as it is
const STRIP = 3;            // so is one this many times as wide as high, up to STRIP_MOST wide: an item's description
const STRIP_MOST = 400;
const MAP_LEAST = 90;       // a map's thumbnail is at least this wide or high
const SQUARE_LEAST = 100;   // a square picture this wide is an area map, whatever its file is called
export const MAP_WIDTH = 560;

const served = (url) => `/api/guide/img?u=${encodeURIComponent(url)}`;
const attr = (v) => String(v).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

// The full-size file of a MediaWiki thumbnail (/images/thumb/a/ab/Name.jpg/120px-Name.jpg -> /images/a/ab/Name.jpg);
// any other address as it is
export function fullSize(url) {
  const m = /^(https:\/\/[^/]+\/images\/)thumb\/(.+\.(?:png|jpe?g|gif|webp))\/[^/]+$/i.exec(url);
  return m ? m[1] + m[2] : url;
}

// A name for a picture without words of its own: its file's ("Zeruhn_Mines-map1.jpg" -> "Zeruhn Mines map 1")
export function pictureName(url) {
  let file = fullSize(url).split('/').pop().replace(/\.\w+$/, '');
  try { file = decodeURIComponent(file); } catch { /* a stray % in the name */ }
  return file.replace(/[_-]+/g, ' ').replace(/\bmap ?(\d+)/i, 'map $1').trim();
}

export function isMap(url, words, w, h) {
  if (w < MAP_LEAST && h < MAP_LEAST) return false;
  const name = `${words} ${pictureName(url)}`;
  return /(^|[^a-z])map([^a-z]|$)/i.test(name) || /[a-z]Map([^a-z]|$)/.test(name)     // "Davoi map", "UtsuIchiMap"
    || (w >= SQUARE_LEAST && Math.abs(w / h - 1) <= 0.05);
}

// The words written right under or after a picture, "" when they are too long to be its caption (HTML, as it stands)
export function captionAfter(html) {
  const text = html.replace(/^(?:\s|<\/(?:a|span|div)>|<(?:div|span)>)+/, '')
    .split(/\n|<(?!\/?(?:a|b|i|em|strong|span)\b)/)[0].replace(/<[^>]*>/g, '').trim();
  return text.length <= 60 ? text.replace(/"/g, '&quot;') : '';
}

// The walkthrough's HTML with its maps big and its pictures ready to open. A wiki's hover box holds its thumbnail and,
// beside it, the big copy: one of them is enough.
export function bigPictures(html) {
  let last = { full: '', end: 0 };
  return String(html || '').replace(PIC, (tag, u, alt, width, height, at, whole) => {
    const w = Number(width) || 0;
    const h = Number(height) || 0;
    if (w && h && (w < ICON || h < ICON || (w >= h * STRIP && w <= STRIP_MOST))) return tag;
    let small;
    try { small = decodeURIComponent(u); } catch { return tag; }
    const full = fullSize(small);
    const again = full === last.full && !/<(?:td|li|tr|h\d|table)\b/.test(whole.slice(last.end, at));
    last = { full, end: at + tag.length };
    if (again) return '';
    const words = alt || captionAfter(whole.slice(at + tag.length, at + tag.length + 400));
    const big = w && h && isMap(small, words, w, h);
    const size = big ? ` width="${Math.max(w, MAP_WIDTH)}" height="${Math.round((h * Math.max(w, MAP_WIDTH)) / w)}"`
      : `${w ? ` width="${w}"` : ''}${h ? ` height="${h}"` : ''}`;
    // data-small: shown when the full-size file cannot be read
    return `<img src="${big ? served(full) : `/api/guide/img?u=${u}`}" alt="${alt}" loading="lazy"${size}`
      + ` class="g-pic${big ? ' g-bigmap' : ''}" data-full="${attr(served(full))}" data-small="/api/guide/img?u=${u}"`
      + ` data-name="${words || attr(pictureName(small))}" title="Click to see it bigger">`;
  });
}

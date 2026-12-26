// example-route.html: a right click on the map, Suggest route, and the ways it finds from Port San d'Oria to Valkurm
// Dunes. The ways, times and lines are what the map's planner gave for that trip (December 2026).
import { click, goTo, play, say, wait } from "./example.js";

const FROM = [7420, 2150], TO = [7477.4, 3129];
const TO_GUIDE = "M7420 2150C7415.6 2144 7377.7 2084.6 7372 2084C7366.3 2083.4 7359.3 2137.6 7358 2143";
const WAYS = [
  {
    name: "Survival guide", sub: "arrive at Survival Guide, Gustav Tunnel", time: "8 min", zones: [231, 103],
    steps: [["Go to the Survival Guide in Northern San d'Oria", "≈ 3 min"], ["Survival guide teleport to Gustav Tunnel", "≈ 15 s"], ["Go to the destination", "Gustav Tunnel (exit K-6) → Valkurm Dunes · ≈ 5 min"]],
    line: [["", TO_GUIDE], ["k-portal", "M7358 2143C7322.4 2188.5 7003.6 2536.4 6969.6 2639.7C6935.6 2743 6985.4 3212.2 6987 3270"],
      ["", "M6987 3270C7009.8 3257.2 7190.5 3143.6 7235.5 3130.7C7280.5 3117.8 7455.2 3129.2 7477.4 3129"]],
  },
  {
    name: "Survival guide", sub: "arrive at Survival Guide, La Theine Plateau", time: "12 min", zones: [231, 102, 103],
    steps: [], line: [],
  },
  {
    name: "On foot", sub: "through Northern San d'Oria, West Ronfaure, La Theine Plateau…", time: "19 min", zones: [231, 100, 102, 103],
    steps: [["Go to the destination", "Northern San d'Oria (exit D-7) → West Ronfaure (exit F-12) → La Theine Plateau (exit I-13) → Valkurm Dunes"]],
    line: [["", "M7420 2150C7415.6 2144 7378.6 2086.7 7372 2084C7365.4 2081.3 7323.3 2118 7348 2121C7372.7 2124 7625.1 2089.4 7641.9 2116.5C7658.7 2143.6 7551.4 2378.2 7531.7 2416.3C7512 2454.4 7417.5 2482.5 7427.2 2531.7C7436.9 2580.9 7613.7 2908.2 7637.1 2952.7C7660.5 2997.2 7697.6 3000.5 7683 3016.7C7668.4 3032.9 7496.2 3118.7 7477.4 3129"]],
  },
];

const $ = (sel) => document.querySelector(sel);
const map = $("#map"), world = $(".world"), tiles = $(".tiles"), line = $(".route"), marks = $(".markers"), menu = $("#menu"), card = $("#card");
const [info, data] = await Promise.all(["tiles/info.json", "data/zones.json"].map((u) => fetch(u).then((r) => r.json())));
$(".shapes").setAttribute("width", info.width);
$(".shapes").setAttribute("height", info.height);
$("#zones").innerHTML = data.zones.filter((z) => z.shape).map((z) => `<path class="zone" data-exp="${z.exp}" data-zone="${z.id}" d="${z.shape.map((p) => `M${p.join("L")}Z`).join("")}"/>`).join("");

// ---- the piece of the map around the trip, with room for the card on the right ----
let at = { x: 0, y: 0, s: 1 };
function fit() {
  const w = innerWidth, h = innerHeight;
  const s = Math.min((h - 90) / 1240, (w * 0.56) / 780);
  at = { s, x: w * 0.3 - 7330 * s, y: 24 - 2060 * s + Math.max(0, (h - 90 - 1240 * s) / 2) };
  world.style.transform = `translate(${at.x}px, ${at.y}px) scale(${s})`;
  world.style.setProperty("--inv", 1 / s);
  const level = Math.max(0, Math.min(info.maxLevel, Math.ceil(info.maxLevel + Math.log2(s * devicePixelRatio))));
  const size = info.tile * 2 ** (info.maxLevel - level); // of one tile, in map pixels
  let html = "";
  for (let ty = Math.max(0, Math.floor(-at.y / s / size)); ty * size < Math.min(info.height, (h - at.y) / s); ty++) {
    for (let tx = Math.max(0, Math.floor(-at.x / s / size)); tx * size < Math.min(info.width, (w - at.x) / s); tx++) {
      const tw = Math.min(size, info.width - tx * size), th = Math.min(size, info.height - ty * size);
      html += `<img src="tiles/${level}/${tx}_${ty}.${info.format}" alt="" style="left:${tx * size}px;top:${ty * size}px;width:${tw}px;height:${th}px">`;
    }
  }
  tiles.innerHTML = html;
}
fit();
addEventListener("resize", fit);
const onScreen = ([x, y]) => [at.x + x * at.s, at.y + y * at.s];

// ---- a way: its row in the card, and its line drawn from start to end ----
function drawCard(pick) {
  card.innerHTML = `<div class="trip-head"><h3>To Valkurm Dunes (G-8)</h3></div><p class="trip-from"><span>From</span> you, Port San d'Oria</p><ol class="trip-ways">${WAYS.map((w, i) => `
    <li class="trip-way${i === pick ? " on" : ""}"><button type="button" tabindex="-1"><span class="trip-rank">${i + 1}</span><span class="trip-name"><b>${w.name}</b><small>${w.sub}</small></span><span class="trip-time">≈ ${w.time}</span></button>${i === pick
    ? `<ol class="route-steps">${w.steps.map(([a, b], n) => `<li><span class="r-n">${n + 1}</span><span class="r-txt"><b>${a}</b><span class="r-how">${b}</span></span></li>`).join("")}</ol>` : ""}</li>`).join("")}</ol>`;
  card.hidden = false;
}

async function drawWay(pick, still) {
  const way = WAYS[pick];
  drawCard(pick);
  map.classList.add("route-focus");
  document.querySelectorAll("#zones .zone").forEach((z) => z.classList.toggle("on-way", way.zones.includes(Number(z.dataset.zone))));
  line.innerHTML = ["case", "seg"].map((part) => way.line.map(([kind, d]) => `<path class="route-${part} ${kind}" d="${d}"/>`).join("")).join("");
  marks.querySelector(".end").hidden = false;
  if (still) return;
  const legs = way.line.map((_, i) => [line.children[i], line.children[i + way.line.length]]);
  legs.flat().forEach((p) => { p.style.opacity = 0; });
  for (const leg of legs) {
    const len = leg[0].getTotalLength(), ms = Math.max(350, Math.min(2200, len * 1.4));
    await Promise.all(leg.map((p) => {
      p.style.opacity = "";
      return p.classList.contains("k-portal") ? p.animate({ opacity: [0, 1] }, 700).finished
        : p.animate({ strokeDasharray: [`${len}px`, `${len}px`], strokeDashoffset: [`${len}px`, "0px"] }, { duration: ms, easing: "ease-in-out" }).finished;
    }));
  }
}

function reset() {
  menu.hidden = card.hidden = true;
  map.classList.remove("route-focus");
  line.innerHTML = "";
  document.querySelectorAll(".hot").forEach((b) => b.classList.remove("hot"));
  marks.innerHTML = `<div class="live-mark me" style="left:${FROM[0]}px;top:${FROM[1]}px"><span class="lm-dot"></span><span class="lm-name">You</span></div>
    <span class="route-stop end" style="left:${TO[0]}px;top:${TO[1]}px" hidden>★</span>`;
  say("You are here, and want to go to Valkurm Dunes");
}

const lit = async (b, still) => {
  await goTo(b, 700);
  b.classList.add("hot");
  if (!still) await wait(350);
  await click();
};

play([
  async (still) => {
    await goTo([innerWidth * 0.5, innerHeight * 0.45], 10);
    if (!still) await wait(1300);
  },
  async (still) => {
    say("Right-click the place you want to go to");
    await goTo(onScreen(TO), 1200);
    if (!still) await wait(300);
    await click("right");
    const [x, y] = onScreen(TO);
    menu.hidden = false;
    menu.style.left = `${Math.min(x + 4, innerWidth - menu.offsetWidth - 8)}px`;
    menu.style.top = `${Math.min(y - 40, innerHeight - menu.offsetHeight - 64)}px`;
    if (!still) await wait(900);
  },
  async (still) => {
    say("Choose <b>Suggest route</b>");
    await lit(menu.querySelector("button"), still);
    menu.hidden = true;
    say("The quickest way is drawn, with each step in the list");
    await drawWay(0, still);
    if (!still) await wait(3000);
  },
  async (still) => {
    say("Click another way to see that one");
    await lit(card.querySelectorAll(".trip-way > button")[2], still);
    await drawWay(2, still);
  },
], reset);

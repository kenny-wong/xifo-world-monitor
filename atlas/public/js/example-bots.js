// example-bots.html: the camera on a party's fight, the next scene, a favourite, and what the others catch and make.
import { click, goTo, play, say, still, wait } from "./example.js";

const $ = (sel) => document.querySelector(sel);
const stage = $("#bw-stage"), tokens = $("#tokens");
const job = (j) => `<svg viewBox="-12 -12 24 24"><use href="img/jobs.svg#j-${j}" x="-12" y="-12" width="24" height="24"/></svg>`;
// where each stands: parts of the stage's width and height
const SCENES = [
  { title: "Sable's party", area: "Valkurm Dunes · Lv 20-21", foe: ["Snipper", 23, "crab"], who: [["Sable", "WAR", 21, -0.2, -0.17], ["Mirra", "WHM", 20, 0.21, -0.19], ["Tobin", "THF", 21, -0.19, 0.17], ["Ilka", "BLM", 20, 0.2, 0.14]] },
  { title: "Orrin's party", area: "Buburimu Peninsula · Lv 24-25", foe: ["Goblin Gambler", 26, "goblin"], who: [["Orrin", "PLD", 25, -0.2, -0.15], ["Fenna", "RDM", 24, 0.2, -0.19], ["Dask", "SAM", 25, -0.18, 0.18], ["Lumi", "BRD", 24, 0.21, 0.15]] },
];
const WORK = [["Perrin", "RNG", "Moat Carp", "caught in Mhaura", 4401], ["Nalli", "MNK", "Iron Ingot x4", "made in Bastok", 651], ["Corvo", "THF", "Bastore Sardine", "caught in Selbina", 4360]];

function show(n) {
  const s = SCENES[n], w = stage.clientWidth, h = stage.clientHeight, at = (x, y) => `translate(${w * (0.5 + x)}px, ${h * (0.43 + y)}px)`;
  document.body.classList.toggle("next", n === 1);
  tokens.innerHTML = `<div class="bw-foe-tok" style="transform: ${at(0, -0.02)}"><div class="bw-shade"></div><div class="bw-body"><img src="game/fam/${s.foe[2]}.webp" alt=""></div><div class="bw-plate"><b>${s.foe[0]}</b> <span>Lv ${s.foe[1]}</span><div class="bw-hp"><i></i></div></div></div>`
    + s.who.map(([name, j, lvl, x, y], k) => `<div class="bw-tok fight" style="--hp: ${[82, 100, 64, 100][k]}; --c: ${k === 2 ? "#efb13f" : "#3fd08a"}; --dl: -${k * 0.3}s; transform: ${at(x, y)}"><div class="bw-d">${job(j)}</div><div class="bw-t">${name} <small>Lv ${lvl}</small></div></div>`).join("");
  const [title, area, why] = $("#bw-cap").children;
  title.textContent = s.title;
  area.textContent = s.area;
  why.textContent = `Fighting ${s.foe[0]} Lv ${s.foe[1]}`;
  $(".who").innerHTML = s.who.map(([name, j]) => `<div>${job(j)}<span>${name}</span><button type="button" class="bw-star" tabindex="-1">☆</button></div>`).join("");
}
const hp = (v) => { $(".bw-hp i").style.width = `${v}%`; };
function beaten() {
  hp(0);
  $(".bw-foe-tok").classList.add("down");
  document.querySelectorAll(".bw-tok").forEach((t) => t.classList.remove("fight"));
  $("#bw-cap .why").textContent = `${$(".bw-plate b").textContent} is beaten`;
}
const row = ([name, j, what, how, item]) => `<div class="row new">${job(j)}<span><b>${what}</b><small>${name}, ${how}</small></span><img src="game/items/${item}.png" alt=""></div>`;
function work(n) { // the newest on top
  $("#work").innerHTML = WORK.slice(0, n).reverse().map(row).join("");
  document.querySelectorAll("#work .row").forEach((r, k) => { if (k) r.classList.remove("new"); });
}

play([
  async () => {
    if (still) return;
    await wait(1100);
    for (const v of [78, 52, 30]) { hp(v); await wait(800); }
    beaten();
    work(2);
    await wait(2200);
  },
  async () => {
    say("<b>Next scene</b> takes you to another party");
    await goTo($("#next"));
    await click();
    stage.classList.add("cut");
    if (!still) await wait(280);
    show(1);
    stage.classList.remove("cut");
    if (!still) { await wait(900); hp(70); await wait(900); }
  },
  async () => {
    say("Click a star: that bot is now one of your favourites");
    const star = $(".who .bw-star");
    await goTo(star);
    await click();
    star.textContent = "★";
    star.classList.add("on");
    document.querySelector(".bw-tok").classList.add("fav");
    $("#none").hidden = true;
    $("#favs").innerHTML = `<div class="row">${job("PLD")}<span><b>Orrin</b><small>Lv 25, Buburimu Peninsula</small></span></div>`;
    hp(45);
    work(3);
    if (!still) await wait(1600);
  },
], () => {
  show(0);
  work(1);
  $("#none").hidden = false;
  $("#favs").innerHTML = "";
  say("The camera goes to the liveliest place by itself");
});

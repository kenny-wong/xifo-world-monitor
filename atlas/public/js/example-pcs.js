// example-pcs.html: the Other devices switch on the PC you play on, and the page opened on a phone with the address it gives.
import { click, goTo, play, say, wait } from "./example.js";

const $ = (sel) => document.querySelector(sel);
const btn = $(".lan-btn"), sw = $(".lan-switch"), panel = $("#panel"), typed = $("#typed");
const ADDRESS = "http://192.168.1.20:8870/";
const WALK = [[46, 40], [49, 46], [54, 50], [52, 58], [47, 62], [43, 55], [42, 47]];
let step = 0;

function walk() { // you, moving on both screens at once
  const [x, y] = WALK[step++ % WALK.length];
  document.querySelectorAll(".dot").forEach((d) => Object.assign(d.style, { left: `${x}%`, top: `${y}%` }));
}
walk();
setInterval(walk, 1400);

function reset() {
  panel.hidden = true;
  $("#open").hidden = true;
  $("#web").hidden = true;
  typed.textContent = "";
  btn.className = "lan-btn";
  sw.classList.remove("hot");
  sw.setAttribute("aria-checked", "false");
  say("Click <b>Other devices</b> in the top bar");
}

const press = async (el, still) => {
  await goTo(el);
  el.classList.add("hot");
  if (!still) await wait(300);
  await click();
};

play([
  async (still) => {
    if (!still) await wait(700);
    await press(btn, still);
    panel.hidden = false;
    if (!still) await wait(900);
  },
  async (still) => {
    say("Turn the switch on");
    await press(sw.querySelector("i"), still);
    sw.setAttribute("aria-checked", "true");
    btn.classList.add("on");
    $("#open").hidden = false;
    if (!still) await wait(1500);
  },
  async (still) => {
    say("Open the address in the browser on your phone");
    await goTo(typed);
    await click();
    for (let i = 1; i <= ADDRESS.length; i++) {
      typed.textContent = ADDRESS.slice(0, i);
      if (!still) await wait(70);
    }
    if (!still) await wait(500);
    $("#web").hidden = false;
    say("It shows the same page there, to look at only");
    if (!still) await wait(2500);
  },
], reset);

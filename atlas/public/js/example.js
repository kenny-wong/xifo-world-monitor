// The small moving examples of the popup that introduces new features (the monitor's features.js; one page each,
// example-*.html): a pointer that goes to things and clicks them, a line that says what happens, and the steps in a loop.
// Nothing here is asked of the monitor or changed. With "reduce motion" on, only the last picture shows.
export const wait = (ms) => new Promise((r) => { setTimeout(r, ms); });
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;

const pointer = document.createElement("div");
pointer.className = "ex-pointer";
pointer.innerHTML = '<i></i><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 2.5v17l4.4-4.2 2.9 6.4 3-1.4-2.8-6.2h6z"/></svg>';
const says = document.createElement("p");
says.className = "ex-says";
document.body.append(pointer, says);

// to an element's middle, or to a spot [x, y] of the window
export async function goTo(target, ms = 900) {
  const r = Array.isArray(target) ? null : target.getBoundingClientRect();
  const [x, y] = r ? [r.left + r.width / 2, r.top + r.height / 2] : target;
  pointer.style.transitionDuration = `${ms}ms`;
  pointer.style.transform = `translate(${x}px, ${y}px)`;
  if (!still) await wait(ms + 150);
}

// kind "right": a right click
export async function click(kind = "left") {
  if (still) return;
  pointer.dataset.click = kind;
  await wait(320);
  delete pointer.dataset.click;
}

export const say = (html) => { says.innerHTML = html; };

// steps: functions run one after the other, again and again; reset() before each round
export async function play(steps, reset, pause = 4500) {
  for (;;) {
    reset();
    for (const step of steps) await step(still);
    if (still) {
      pointer.hidden = true;
      return;
    }
    await wait(pause);
  }
}
export { still };

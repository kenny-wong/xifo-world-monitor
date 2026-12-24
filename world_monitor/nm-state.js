// How the NMs tab sorts by what an NM is doing now. DOM-free (tested in Node).

// the Now column: up (lowest HP first), then can pop, then by the time left, waiting, not up; nothing known: no value
export function stateRank(st) {
  switch (st?.s) {
    case 'up': return [0, st.hpp ?? 101];
    case 'ready': return [1, 0];
    case 'respawn':
    case 'cooldown':
    case 'hours': return [2, st.left ?? 0];
    case 'waiting': return [3, 0];
    case 'down': return [4, 0];
    default: return null;
  }
}

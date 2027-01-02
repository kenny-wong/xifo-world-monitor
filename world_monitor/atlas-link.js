// What the page and the World map in its frame tell each other. To the map: a spot or an area to show (the window's
// 'wm-map-spot'; with route: true the ways there too), and how many NMs each area has, for its "NMs here". From it: that
// it is ready, and an area whose NMs to open ('wm-open-nm'). Only messages of this address and of that frame are heard.
export function setupAtlasLink({ frame, showMap, counts }) {
  let ready = false; // the map has loaded and had its first look
  let spot = null;
  let told = '';
  const post = (data) => frame.contentWindow?.postMessage(data, location.origin);
  const sendSpot = () => {
    if (!spot || !ready) return;
    post({ wmSpot: spot });
    spot = null;
  };
  const sendCounts = async () => {
    if (!ready) return;
    const nms = await counts().catch(() => null);
    const text = JSON.stringify(nms);
    if (!nms || text === told) return;
    told = text;
    post({ wmNmCounts: nms });
  };
  window.addEventListener('message', (e) => {
    if (e.origin !== location.origin || e.source !== frame.contentWindow || !e.data) return;
    if (e.data.wmReady) {
      ready = true;
      told = '';
      sendSpot();
      sendCounts();
    } else if (Number.isInteger(e.data.wmNms)) {
      window.dispatchEvent(new CustomEvent('wm-open-nm', { detail: { zone: e.data.wmNms } }));
    }
  });
  window.addEventListener('wm-map-spot', (e) => {
    spot = e.detail;
    showMap();
    sendSpot();
  });
  window.addEventListener('wm-nm-filters', sendCounts); // (nms.js: another choice of NMs)
}

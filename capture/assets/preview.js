// The iframe's viewport stays at film resolution, including vmin typography.
const frame = document.querySelector('iframe');
const slider = document.querySelector('input');
const play = document.querySelector('button');
const message = document.querySelector('output');
const size = () => {
  const scale = Math.min(innerWidth / frame.width, (innerHeight - 60) / frame.height);
  frame.style.transform = 'translate(-50%,-50%) scale(' + Math.max(.01, scale) + ')';
};
addEventListener('resize', size);
size();

frame.onload = async () => {
  const stage = frame.contentWindow;
  let playing = false, origin, rendering, pending = null, sequence = 0;
  const stop = () => { sequence++; playing = false; play.textContent = 'Play'; };
  const drain = async () => {
    while (pending !== null) {
      const at = pending;
      pending = null;
      await stage.seek(at / stage.scene.fps);
    }
  };
  const show = n => {
    pending = n;
    rendering ??= drain().finally(() => { rendering = null; });
    return rendering;
  };
  const tick = async token => {
    if (token !== sequence) return;
    slider.value = Math.floor((performance.now() - origin) * stage.scene.fps / 1000);
    await show(slider.valueAsNumber);
    if (token !== sequence) return;
    if (slider.value === slider.max) stop();
    else requestAnimationFrame(() => tick(token));
  };
  try {
    await stage.initialized;
    if (stage.studioError) throw Error(stage.studioError);
    await show(0);
    slider.disabled = play.disabled = false;
    slider.oninput = () => { stop(); show(slider.valueAsNumber); };
    play.onclick = () => {
      if (playing) return stop();
      if (slider.value === slider.max) slider.value = 0;
      origin = performance.now() - slider.valueAsNumber * 1000 / stage.scene.fps;
      playing = true;
      play.textContent = 'Pause';
      tick(++sequence);
    };
    window.seek = seconds => {
      stop();
      slider.value = Math.round(seconds * stage.scene.fps);
      return show(slider.valueAsNumber);
    };
    window.ready = 1;
  } catch (error) { message.textContent = error.message; }
};
frame.srcdoc = document.querySelector('textarea').value;

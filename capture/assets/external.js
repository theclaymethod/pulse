// Installed before scene scripts. Keep a real clock for loading and presentation.
(() => {
  const wall = performance.now.bind(performance)
  const present = requestAnimationFrame.bind(window)
  let now = 1000, id = 0, frame = 0, device, failure
  const pending = new Map()
  performance.now = () => now
  Date.now = () => 1700000000000 + Math.floor(now)
  window.requestAnimationFrame = fn => { pending.set(++id, fn); return id }
  window.cancelAnimationFrame = key => pending.delete(key)
  addEventListener('error', e => { failure = e.error || Error(e.message) })
  addEventListener('unhandledrejection', e => { failure = e.reason })
  if (navigator.gpu) {
    const configure = GPUCanvasContext.prototype.configure
    GPUCanvasContext.prototype.configure = function (config) {
      configure.call(this, config)
      device = config.device
      device.addEventListener('uncapturederror', e => { failure ??= Error(e.error.message) })
    }
  }

  window.pulseStart = async kind => {
    if (!navigator.gpu) throw Error('WebGPU required')
    const deadline = wall() + 30000
    while (!device || !(kind === 'metropolis' ? window.drive :
                        kind === 'singularity' ? window.scene?.freeze : pending.size)) {
      if (failure) throw failure
      if (window.pulseWebGLAttempts) throw Error('WebGL requested')
      if (wall() > deadline) throw Error('No ready WebGPU scene for ' + kind)
      await new Promise(resolve => setTimeout(resolve, 20))
    }
    const start = window.scene?.state?.t
    window.seek = async () => {
      now = 1000 + frame * 1000 / 60
      if (kind === 'metropolis') {
        const {state, show} = window.drive
        if (frame && (state.swing || frame % 2 === 0)) {
          if (state.finished) throw Error('Metropolis route ended')
          state.step()
        }
        show()
      } else if (kind === 'singularity') {
        window.scene.freeze({t: start + frame / 60})
      } else {
        // Callbacks requested during a tick belong to the next frame.
        for (const key of [...pending.keys()]) {
          const fn = pending.get(key)
          pending.delete(key)
          if (fn) await fn(now)
        }
      }
      await device.queue.onSubmittedWorkDone()
      await new Promise(resolve => present(() => present(resolve)))
      if (failure) throw failure
      if (window.pulseWebGLAttempts) throw Error('WebGL requested')
      return String(frame++)
    }
  }
})()

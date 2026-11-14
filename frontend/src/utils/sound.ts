// Small interface sounds, made in the browser with the Web Audio API: no audio files are downloaded.
//
//   tap       a soft tick when a button is pressed
//   fileAdded a two-note rising chime when files are picked or dropped
//   success   a bright three-note arpeggio when something finishes (upload checked, order placed, import accepted)
//   error     a low falling tone when something fails
//
// The on/off choice is kept in this browser's local storage (key "scm_sound"), never sent to us, and is
// listed in the Cookie Policy. Sounds start only after the visitor has interacted with the page, as browsers require.

const KEY = 'scm_sound'
export const SOUND_CHANGED = 'scm:sound-changed'

let ctx: AudioContext | null = null

export function soundOn(): boolean {
  try { return localStorage.getItem(KEY) !== 'off' } catch { return true }
}

export function setSoundOn(on: boolean) {
  try {
    if (on) localStorage.removeItem(KEY)
    else localStorage.setItem(KEY, 'off')
  } catch { /* storage blocked: the choice lasts until reload */ }
  window.dispatchEvent(new Event(SOUND_CHANGED))
  if (on) play('success')
}

function audio(): AudioContext | null {
  if (typeof window === 'undefined' || !('AudioContext' in window)) return null
  ctx ??= new AudioContext()
  if (ctx.state === 'suspended') void ctx.resume()
  return ctx
}

/** One soft enveloped note. */
function note(ac: AudioContext, freq: number, start: number, length: number, volume: number, type: OscillatorType = 'sine') {
  const osc = ac.createOscillator()
  const gain = ac.createGain()
  osc.type = type
  osc.frequency.setValueAtTime(freq, start)
  gain.gain.setValueAtTime(0.0001, start)
  gain.gain.exponentialRampToValueAtTime(volume, start + 0.012)
  gain.gain.exponentialRampToValueAtTime(0.0001, start + length)
  osc.connect(gain).connect(ac.destination)
  osc.start(start)
  osc.stop(start + length + 0.02)
}

export type Sound = 'tap' | 'fileAdded' | 'success' | 'error'

export function play(sound: Sound) {
  if (!soundOn()) return
  const ac = audio()
  if (!ac) return
  const t = ac.currentTime + 0.005
  switch (sound) {
    case 'tap':
      note(ac, 1320, t, 0.05, 0.025, 'triangle')
      break
    case 'fileAdded':
      note(ac, 659.25, t, 0.16, 0.07)          // E5
      note(ac, 987.77, t + 0.08, 0.24, 0.07)   // B5
      break
    case 'success':
      note(ac, 523.25, t, 0.18, 0.06)          // C5
      note(ac, 659.25, t + 0.07, 0.18, 0.06)   // E5
      note(ac, 783.99, t + 0.14, 0.18, 0.06)   // G5
      note(ac, 1046.5, t + 0.21, 0.34, 0.05)   // C6
      break
    case 'error':
      note(ac, 311.13, t, 0.16, 0.07, 'triangle')
      note(ac, 233.08, t + 0.12, 0.28, 0.07, 'triangle')
      break
  }
}

/** A soft tick on every button press anywhere on the page. Call once at start-up. */
export function installButtonTaps() {
  document.addEventListener('pointerdown', e => {
    const target = (e.target as Element | null)?.closest('button, .btn, [role=button], .chip, .nav a, .tabbar a')
    if (target && !(target as HTMLButtonElement).disabled) play('tap')
  }, { passive: true })
}

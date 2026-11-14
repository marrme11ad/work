// Turns the interface sounds (utils/sound.ts) on or off for this browser.
import { Volume2, VolumeX } from 'lucide-react'
import { useEffect, useState } from 'react'
import { setSoundOn, SOUND_CHANGED, soundOn } from '../utils/sound'

export default function SoundToggle({ withLabel = false }: { withLabel?: boolean }) {
  const [on, setOn] = useState(soundOn)
  useEffect(() => {
    const sync = () => setOn(soundOn())
    window.addEventListener(SOUND_CHANGED, sync)
    return () => window.removeEventListener(SOUND_CHANGED, sync)
  }, [])
  const label = on ? 'Sounds on' : 'Sounds off'
  return (
    <button type="button" className={`sound-toggle${on ? ' on' : ''}`} aria-pressed={on} title={on ? 'Turn interface sounds off' : 'Turn interface sounds on'}
            aria-label={withLabel ? undefined : label} onClick={() => setSoundOn(!on)}>
      {on ? <Volume2 aria-hidden="true" /> : <VolumeX aria-hidden="true" />}
      {withLabel && <span>{label}</span>}
    </button>
  )
}

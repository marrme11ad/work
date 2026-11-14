// A drop zone for files: drag files onto it or click to pick them. Each added file shows as a chip that can be
// removed, and adding files plays a short chime (utils/sound.ts).
import { FileSpreadsheet, UploadCloud, X } from 'lucide-react'
import { useId, useRef, useState } from 'react'
import { play } from '../utils/sound'

const sizeText = (n: number) => (n < 1024 ? `${n} B` : n < 1024 ** 2 ? `${(n / 1024).toFixed(0)} KB` : `${(n / 1024 ** 2).toFixed(1)} MB`)

export default function FileDrop({ files, onChange, accept, label }:
  { files: File[]; onChange: (files: File[]) => void; accept: string; label: string }) {
  const id = useId()
  const input = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)
  const allowed = accept.split(',').map(s => s.trim().toLowerCase())

  const add = (picked: File[]) => {
    const ok = picked.filter(f => allowed.some(ext => f.name.toLowerCase().endsWith(ext)))
    if (ok.length < picked.length) play('error')
    if (!ok.length) return
    const names = new Set(files.map(f => f.name + f.size))
    onChange([...files, ...ok.filter(f => !names.has(f.name + f.size))])
    play('fileAdded')
  }

  return (
    <div>
      <label htmlFor={id} className="sr-only">{label}</label>
      <div
        className={`dropzone${over ? ' over' : ''}`}
        role="button" tabIndex={0} aria-describedby={`${id}-help`}
        onClick={() => input.current?.click()}
        onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); input.current?.click() } }}
        onDragOver={e => { e.preventDefault(); setOver(true) }}
        onDragLeave={() => setOver(false)}
        onDrop={e => { e.preventDefault(); setOver(false); add([...e.dataTransfer.files]) }}
      >
        <span className="dropzone-icon"><UploadCloud aria-hidden="true" /></span>
        <span className="dropzone-title">{over ? 'Drop to add' : 'Drag files here, or click to choose'}</span>
        <span id={`${id}-help`} className="hint">{accept.split(',').join(', ')} &middot; any file names &middot; one or several</span>
      </div>
      {/* Outside the drop zone, so the click it receives doesn't bubble back and open the picker twice */}
      <input ref={input} id={id} type="file" multiple accept={accept} className="sr-only" tabIndex={-1}
             onChange={e => { add([...(e.target.files ?? [])]); e.target.value = '' }} />
      {files.length > 0 && (
        <ul className="file-chips" aria-label="Files to upload">
          {files.map((f, i) => (
            <li key={f.name + f.size}>
              <FileSpreadsheet aria-hidden="true" />
              <span className="name">{f.name}</span>
              <span className="size">{sizeText(f.size)}</span>
              <button type="button" aria-label={`Remove ${f.name}`} onClick={() => onChange(files.filter((_, j) => j !== i))}><X aria-hidden="true" /></button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

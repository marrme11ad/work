// Development only: lets the "UI notes" tool (src/dev/UiNotes.tsx) save the notes you leave on parts of the
// page into frontend/ui-notes.json, where Claude reads them (the /ui-notes command in .claude/skills).
//
// It runs only under "npm run dev" (apply: 'serve'), never in the production build. It reads and writes that
// one file and nothing else, and only for requests that carry the X-UI-Notes header, which a web page on
// another site cannot add without the browser asking this server first (and Vite only answers localhost).
import { existsSync, readFileSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import type { Connect, Plugin } from 'vite'

const FILE = fileURLToPath(new URL('../ui-notes.json', import.meta.url))
const MAX_BYTES = 512 * 1024

function readNotes(): unknown[] {
  if (!existsSync(FILE)) return []
  try {
    const data = JSON.parse(readFileSync(FILE, 'utf8'))
    return Array.isArray(data) ? data : []
  } catch {
    return []
  }
}

const handler: Connect.NextHandleFunction = (req, res) => {
  const send = (status: number, body: unknown) => {
    res.statusCode = status
    res.setHeader('Content-Type', 'application/json')
    res.end(JSON.stringify(body))
  }
  if (req.headers['x-ui-notes'] !== '1') return send(403, { error: 'Missing X-UI-Notes header' })
  if (req.method === 'GET') return send(200, readNotes())
  if (req.method !== 'PUT') return send(405, { error: 'Use GET or PUT' })

  let size = 0
  const chunks: Buffer[] = []
  req.on('data', (c: Buffer) => {
    size += c.length
    if (size > MAX_BYTES) { send(413, { error: 'Too many notes' }); req.destroy() } else chunks.push(c)
  })
  req.on('end', () => {
    if (size > MAX_BYTES) return
    try {
      const notes = JSON.parse(Buffer.concat(chunks).toString('utf8'))
      if (!Array.isArray(notes)) return send(400, { error: 'Expected a list of notes' })
      writeFileSync(FILE, JSON.stringify(notes, null, 2) + '\n')
      send(200, notes)
    } catch {
      send(400, { error: 'Not valid JSON' })
    }
  })
}

export function uiNotes(): Plugin {
  return {
    name: 'ui-notes',
    apply: 'serve',
    configureServer(server) {
      server.middlewares.use('/__ui-notes', handler)
    },
  }
}

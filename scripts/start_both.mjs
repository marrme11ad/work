// Starts the website and the phone app together, each on its own address (npm start runs this):
//
//     http://localhost:8000   the website and the desktop app     (backend/app/main.py,   frontend/dist)
//     http://localhost:8001   the phone app                       (backend/app/mobile.py, frontend/dist-mobile)
//
// Both use the same data, so an account works in both. Ctrl+C stops both.
import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'

const runPython = fileURLToPath(new URL('./run_python.mjs', import.meta.url))
const servers = [
  { name: 'web   ', args: ['-m', 'uvicorn', 'app.main:app', '--port', '8000'] },
  { name: 'mobile', args: ['-m', 'uvicorn', 'app.mobile:app', '--port', '8001'] },
]

console.log('Website and desktop app:  http://localhost:8000')
console.log('Phone app:                http://localhost:8001\n')

const children = servers.map(({ name, args }) => {
  const child = spawn(process.execPath, [runPython, ...args], { stdio: ['inherit', 'pipe', 'pipe'] })
  const prefix = line => (line ? `[${name}] ${line}` : line)
  for (const stream of [child.stdout, child.stderr]) {
    stream.setEncoding('utf8')
    stream.on('data', chunk => process.stdout.write(chunk.split('\n').map(prefix).join('\n')))
  }
  return child
})

let stopping = false
const stopAll = code => {
  if (stopping) return
  stopping = true
  for (const child of children) if (child.exitCode === null) child.kill('SIGTERM')
  process.exitCode = code
}
process.on('SIGINT', () => stopAll(0))
process.on('SIGTERM', () => stopAll(0))
for (const child of children) child.on('exit', code => stopAll(code ?? 1)) // one stopping stops the other

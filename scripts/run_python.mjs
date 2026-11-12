// Runs a command with the backend's own Python (backend/.venv), inside the backend folder, the same way on
// Windows, macOS and Linux. package.json uses it for npm start, npm test and the other backend commands:
//
//     node scripts/run_python.mjs -m unittest        is what "npm test" runs
//     npm run python -- -m app.notifications.outbox  any other Python command, from the project folder
import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import { BACKEND_DIR, backendPython } from './find_python.mjs'

const python = backendPython()
if (!existsSync(python)) {
  console.error('The backend has no Python environment yet (backend/.venv). Set it up first with:  npm run setup')
  process.exit(1)
}

const child = spawn(python, process.argv.slice(2), {
  cwd: BACKEND_DIR,
  stdio: 'inherit',
  // Python reads and writes text as UTF-8 on Windows too, as it already does on macOS and Linux
  env: { ...process.env, PYTHONUTF8: '1' },
})

// Ctrl+C reaches Python directly, because it runs in the same terminal: let it shut down cleanly, then end with it.
process.on('SIGINT', () => {})
// A request to stop sent to this script alone (by an editor or a process manager) is passed on.
for (const signal of ['SIGTERM', 'SIGHUP']) process.on(signal, () => child.kill(signal))

child.on('error', problem => {
  console.error(`Couldn't start ${python}: ${problem.message}. Run  npm run setup  to repair the environment.`)
  process.exitCode = 1
})
child.on('exit', code => {
  process.exitCode = code ?? 1
})

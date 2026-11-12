// npm run setup: gets everything the site needs, the same way on Windows, macOS and Linux.
//
//   1. backend/.venv          a Python environment with the packages in backend/requirements.txt
//   2. frontend/node_modules  the frontend's packages, exactly as locked in frontend/package-lock.json
//   3. frontend/dist          the built frontend, which the backend serves on http://localhost:8000
//
// Run it again whenever you like (after pulling changes, for example): it repairs a Python environment that
// doesn't work on this computer, reinstalls the frontend's packages only when the lock file has changed, and
// always rebuilds the frontend.
import { spawnSync } from 'node:child_process'
import { existsSync, rmSync, statSync } from 'node:fs'
import { basename, join } from 'node:path'
import {
  BACKEND_DIR,
  FRONTEND_DIR,
  OLDEST_PYTHON,
  VENV_DIR,
  backendPython,
  findSystemPython,
  isNewEnough,
  pythonVersion,
} from './find_python.mjs'

const OLDEST_NODE = 20
const IS_WINDOWS = process.platform === 'win32'

function step(title) {
  console.log(`\n=== ${title}`)
}

function stop(message) {
  console.error(`\nSetup stopped: ${message}`)
  process.exit(1)
}

/** Runs a program in the foreground, showing its output. Stops the setup if it fails. */
function run(command, args, { cwd, shell = false, label = [basename(command), ...args].join(' ') } = {}) {
  const result = spawnSync(command, args, { cwd, stdio: 'inherit', shell })
  if (result.error) stop(`couldn't start "${label}" (${result.error.message})`)
  if (result.status !== 0) stop(`"${label}" failed (see the messages above)`)
}

/** Runs npm: under "npm run setup" the very same npm, otherwise the one on the PATH. */
function npm(args, cwd) {
  const label = `npm ${args.join(' ')}`
  const npmCli = process.env.npm_execpath
  if (npmCli && /^npm-cli\.c?js$/.test(basename(npmCli))) run(process.execPath, [npmCli, ...args], { cwd, label })
  else if (IS_WINDOWS) run(label, [], { cwd, shell: true, label }) // npm is a .cmd file on Windows, which needs a shell
  else run('npm', args, { cwd, label })
}

function setUpPython() {
  step('Python environment for the backend (backend/.venv)')
  const python = backendPython()
  if (!isNewEnough(existsSync(python) ? pythonVersion(python) : null)) {
    if (existsSync(VENV_DIR)) {
      console.log(
        "backend/.venv doesn't work on this computer (it was made on another computer, or by a Python that is too " +
          'old or has been removed). Making a new one.',
      )
      rmSync(VENV_DIR, { recursive: true, force: true })
    }
    const system = findSystemPython()
    if (!system) {
      stop(
        `Python ${OLDEST_PYTHON.join('.')} or newer is needed and none was found. Install it from ` +
          'https://www.python.org/downloads/ (on Windows, tick "Add python.exe to PATH"), then run npm run setup again.',
      )
    }
    console.log(`Creating it with Python ${system.version.join('.')} (${[system.command, ...system.args].join(' ')})`)
    run(system.command, [...system.args, '-m', 'venv', VENV_DIR], { label: 'python -m venv backend/.venv' })
  }
  run(python, ['-m', 'pip', 'install', '--disable-pip-version-check', '-r', 'requirements.txt'], {
    cwd: BACKEND_DIR,
    label: 'pip install -r backend/requirements.txt',
  })
}

function setUpFrontend() {
  step('Packages for the frontend (frontend/node_modules)')
  const lockFile = join(FRONTEND_DIR, 'package-lock.json')
  const installed = join(FRONTEND_DIR, 'node_modules', '.package-lock.json') // npm writes this after installing
  if (existsSync(installed) && statSync(installed).mtimeMs >= statSync(lockFile).mtimeMs) {
    console.log('Already installed and up to date.')
  } else {
    npm(['ci', '--no-audit', '--no-fund'], FRONTEND_DIR)
  }

  step('Building the frontend (frontend/dist)')
  npm(['run', 'build'], FRONTEND_DIR)
}

const nodeMajor = Number(process.versions.node.split('.')[0])
if (nodeMajor < OLDEST_NODE) {
  stop(`Node.js ${OLDEST_NODE} or newer is needed (this is ${process.versions.node}). Get it from https://nodejs.org/`)
}
setUpPython()
setUpFrontend()
console.log('\nAll set. Start the site with:  npm start   and open http://localhost:8000')

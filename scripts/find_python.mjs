// Where Python is, on Windows, macOS and Linux. Used by the other scripts in this folder.
//
// - backendPython(): the backend's own Python environment, backend/.venv. Its programs live in .venv\Scripts on
//   Windows and in .venv/bin everywhere else, which is why the commands in README.md go through these scripts.
// - findSystemPython(): a Python installed on this computer that is new enough to create that environment.
import { spawnSync } from 'node:child_process'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

export const ROOT_DIR = join(dirname(fileURLToPath(import.meta.url)), '..')
export const BACKEND_DIR = join(ROOT_DIR, 'backend')
export const FRONTEND_DIR = join(ROOT_DIR, 'frontend')
export const VENV_DIR = join(BACKEND_DIR, '.venv')
export const OLDEST_PYTHON = [3, 11]

const IS_WINDOWS = process.platform === 'win32'

// Names Python is installed under, most likely first. On Windows "py" is the launcher that python.org installs;
// on macOS "python3" may be an old version from Apple, so versioned names are tried as well.
const SYSTEM_PYTHONS = IS_WINDOWS
  ? [['py', ['-3']], ['python', []], ['python3', []]]
  : [['python3', []], ['python3.13', []], ['python3.12', []], ['python3.11', []], ['python', []]]

/** The Python program inside backend/.venv (it may not exist yet). */
export function backendPython() {
  return IS_WINDOWS ? join(VENV_DIR, 'Scripts', 'python.exe') : join(VENV_DIR, 'bin', 'python')
}

/** The [major, minor] version of a Python program, or null if it can't be run. */
export function pythonVersion(command, args = []) {
  const result = spawnSync(command, [...args, '-c', 'import sys; print("%d.%d" % sys.version_info[:2])'], {
    encoding: 'utf8',
    windowsHide: true,
  })
  if (result.status !== 0) return null
  const [major, minor] = result.stdout.trim().split('.').map(Number)
  return Number.isInteger(major) && Number.isInteger(minor) ? [major, minor] : null
}

/** True if a version from pythonVersion() is OLDEST_PYTHON or newer. */
export function isNewEnough(version) {
  if (!version) return false
  const [major, minor] = version
  return major > OLDEST_PYTHON[0] || (major === OLDEST_PYTHON[0] && minor >= OLDEST_PYTHON[1])
}

/** A new enough Python installed on this computer, as { command, args, version }, or null if there is none. */
export function findSystemPython() {
  for (const [command, args] of SYSTEM_PYTHONS) {
    const version = pythonVersion(command, args)
    if (isNewEnough(version)) return { command, args, version }
  }
  return null
}

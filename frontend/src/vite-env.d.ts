/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** "mobile" in the phone app's build (.env.mobile); unset in the website's */
  readonly VITE_TARGET?: string
}

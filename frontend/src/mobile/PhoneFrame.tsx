// The phone app opened on a wide screen (a laptop or desktop): it shows itself inside a phone-sized frame, so it
// looks and behaves exactly as on a phone, with a note on how to open it on a real phone and a link to the website.
import { Monitor, Smartphone } from 'lucide-react'
import { LogoMark } from '../components/Logo'
import LanguageSwitch from '../components/LanguageSwitch'

/** The website's address on this computer: the phone app's port minus one (8001 -> 8000, 5174 -> 5173). */
function websiteAddress() {
  const port = Number(window.location.port)
  return port ? `${window.location.protocol}//${window.location.hostname}:${port - 1}/` : '/'
}

export default function PhoneFrame() {
  const here = window.location.href
  return (
    <div className="phone-stage">
      <div className="phone-stage-info">
        <div className="flex items-center gap-3"><LogoMark size={36} /><b className="text-[17px]">Supply Chain AI</b></div>
        <h1><Smartphone aria-hidden="true" />Phone app</h1>
        <p>This is the app for phones. On a phone connected to the same network, open this address in the browser, then use
          &ldquo;Add to Home Screen&rdquo; to install it like a regular app.</p>
        <code className="phone-stage-url">{window.location.host}</code>
        <p>On a computer, use the web version: it has the full website and a desktop layout.</p>
        <a className="btn" href={websiteAddress()}><Monitor aria-hidden="true" />Open the web version</a>
        <div className="mt-6"><LanguageSwitch /></div>
      </div>
      <div className="phone-device" aria-label="Phone app preview">
        <iframe src={here} title="Supply Chain AI phone app" />
      </div>
    </div>
  )
}

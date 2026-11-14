// The phone app's first screen when nobody is signed in: what the app is, and the ways in.
import { Boxes, ClipboardList, TrendingUp } from 'lucide-react'
import DemoButton from '../components/DemoButton'
import { LogoMark } from '../components/Logo'
import { useApp } from '../state/appContext'

export default function MobileWelcome() {
  const { site, go } = useApp()
  return (
    <div className="m-welcome">
      <div className="m-welcome-top">
        <LogoMark size={56} />
        <h1>{site.product_name}</h1>
        <p>Stock, forecasts and purchase orders in your pocket.</p>
      </div>
      <ul className="m-welcome-points">
        <li><TrendingUp aria-hidden="true" /><span><b>Demand forecasts</b>Holt-Winters and linear regression, with measured accuracy</span></li>
        <li><Boxes aria-hidden="true" /><span><b>Reorder alerts</b>What runs out next, at every location</span></li>
        <li><ClipboardList aria-hidden="true" /><span><b>Purchase orders</b>Place and receive orders on the go</span></li>
      </ul>
      <div className="m-welcome-actions">
        <button className="btn primary large" onClick={() => go('login')}>Sign in</button>
        <DemoButton className="btn large" />
        <button className="btn ghost large" onClick={() => go('signup')}>Create account</button>
      </div>
      <p className="m-welcome-legal">
        <a href="#/legal/terms">Terms of Service</a> · <a href="#/legal/privacy">Privacy Policy</a> · <a href="#/pricing">Pricing</a>
      </p>
    </div>
  )
}

// Which app this build is: the website with the desktop app ("web"), or the phone app ("mobile").
// The phone app is built with `vite --mode mobile` (see vite.config.ts and .env.mobile).
export const IS_MOBILE_APP = import.meta.env.VITE_TARGET === 'mobile'

/** True when the phone app should draw itself inside a phone-sized frame (mobile/PhoneFrame.tsx): a wide window,
 *  and not already inside the frame. */
export const showPhoneFrame = () => IS_MOBILE_APP && window.self === window.top && window.innerWidth >= 768

// Shared layout for legal pages, and highlighting of unfilled [FILL IN] values.
import type { ReactNode } from 'react'
import { LANG } from '../../i18n'
import { useApp } from '../../state/appContext'

/** Shows a configured value; unfilled placeholders are highlighted so they can't be missed. */
export function Value({ v }: { v: string }) {
  if (!v) return <mark>[FILL IN]</mark>
  return v.includes('[FILL IN') ? <mark>{v}</mark> : <>{v}</>
}

/** Layout for every legal page, with a Draft notice until `legal_reviewed` is set in site_config.json. */
export function LegalDocument({ title, version, children }: { title: string; version: string; children: ReactNode }) {
  const { site } = useApp()
  return (
    <article className="legal">
      {LANG !== 'en' && (
        <div className="notice" role="note" data-no-translate>
          {LANG === 'ru'
            ? 'Юридические документы доступны только на английском языке. Действует английская версия.'
            : 'Los documentos legales solo están disponibles en inglés. Prevalece la versión en inglés.'}
        </div>
      )}
      {!site.legal_reviewed && (
        <div className="notice warn" role="note">
          <b>Draft.</b> This document is a template prepared for review. It is not legal advice and must be checked by a
          qualified lawyer for your business and the places you operate before launch.
        </div>
      )}
      <h1>{title}</h1>
      <p className="muted">Effective {version}</p>
      {children}
    </article>
  )
}

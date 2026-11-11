// Browser-tab titles for the legal pages.
export function legalTitle(page: string): string {
  return ({ privacy: 'Privacy Policy', terms: 'Terms of Service', refunds: 'Refund Policy', cookies: 'Cookie Policy',
    dpa: 'Data Processing Addendum', company: 'Company information' } as Record<string, string>)[page] ?? 'Legal'
}

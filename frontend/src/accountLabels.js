// Display the Company instead of ERPNext's opaque abbreviation. Select values
// must remain the original document name so existing accounting links are kept.
export function accountLabel(account) {
  if (!account) return ''
  const title = account.account_name || account.name || ''
  return account.company ? `${title} · ${account.company}` : title
}

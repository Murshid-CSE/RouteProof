export async function request<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch(
    '/api' + path,
    body === undefined
      ? {}
      : {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
        },
  )
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    const detail = payload?.detail
    if (Array.isArray(detail))
      throw new Error(detail.map((e) => e.loc.join('.') + ' — ' + e.msg).join('\n'))
    throw new Error(
      typeof detail === 'string'
        ? detail
        : 'Request failed (' + response.status + '). Check the local API.',
    )
  }
  return response.json()
}

// Page through history so every saved snapshot can be selected.
export async function all<T>(path: string) {
  const result: T[] = []
  while (true) {
    const page = await request<{ items: T[]; total: number }>(
      path + '?limit=100&offset=' + result.length,
    )
    result.push(...page.items)
    if (result.length >= page.total || !page.items.length) return result
  }
}

export function download(filename: string, value: unknown) {
  const href = URL.createObjectURL(
    new Blob([JSON.stringify(value, null, 2)], { type: 'application/json' }),
  )
  const link = document.createElement('a')
  link.href = href
  link.download = filename + '.json'
  link.click()
  setTimeout(() => URL.revokeObjectURL(href), 1000)
}

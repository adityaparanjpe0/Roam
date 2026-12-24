export const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
export const API_TIMEOUT_MS = 10_000

export function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

export function text(value: unknown, maximum: number): value is string {
  return typeof value === 'string' && value.trim().length > 0 && Array.from(value).length <= maximum
}

export function integer(value: unknown, minimum: number): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= minimum
}

export function calendarDate(value: unknown): value is string {
  if (typeof value !== 'string' || !/^(?!0000)[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(value)) return false
  const date = new Date(`${value}T00:00:00Z`)
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value
}

export function timestamp(value: unknown): value is string {
  return typeof value === 'string' && calendarDate(value.slice(0, 10))
    && /^[0-9]{4}-[0-9]{2}-[0-9]{2}T(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9](?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})$/.test(value)
    && Number.isFinite(Date.parse(value))
}

export async function readJson(response: Response): Promise<unknown> {
  if (response.headers.get('content-type')?.split(';')[0].trim().toLowerCase() !== 'application/json') {
    throw new SyntaxError('Expected a JSON response')
  }
  return response.json()
}

export class RequestTimeout extends Error {}

/** Keep the timeout and caller cancellation active through response body reads. */
export async function request<T>(
  path: string,
  options: RequestInit,
  read: (response: Response) => Promise<T>,
  signal?: AbortSignal,
  timeoutMs = API_TIMEOUT_MS,
): Promise<T> {
  signal?.throwIfAborted()
  const controller = new AbortController()
  let timedOut = false
  const timeout = setTimeout(() => { timedOut = true; controller.abort() }, timeoutMs)
  const cancel = () => controller.abort()
  signal?.addEventListener('abort', cancel, { once: true })
  try {
    const response = await fetch(path, {
      ...options, credentials: 'same-origin', cache: 'no-store', redirect: 'error', signal: controller.signal,
    })
    controller.signal.throwIfAborted()
    const result = await read(response)
    controller.signal.throwIfAborted()
    return result
  } catch (error) {
    if (signal?.aborted) throw new DOMException('Request cancelled', 'AbortError')
    if (timedOut) throw new RequestTimeout()
    throw error
  } finally {
    clearTimeout(timeout)
    signal?.removeEventListener('abort', cancel)
  }
}

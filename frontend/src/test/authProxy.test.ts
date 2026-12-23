// @vitest-environment node
import { afterEach, expect, test, vi } from 'vitest'
import { resolveConfig } from 'vite'
import config from '../../vite.config'

afterEach(() => { vi.restoreAllMocks(); vi.unstubAllEnvs() })

test.each([
  [undefined, 'http://127.0.0.1:8000'],
  ['false', 'http://127.0.0.1:8000'],
  ['true', 'http://backend:8000'],
])('ROAM_DOCKER_DEV=%s preserves proxy paths, Origin and timeouts', async (mode, target) => {
  vi.stubEnv('ROAM_DOCKER_DEV', mode)
  vi.resetModules()
  const { default: current } = await import('../../vite.config')
  // Only the container command overrides the host loopback binding.
  expect(current.server).toMatchObject({ host: '127.0.0.1', port: 5173, strictPort: true })
  expect(current.server?.proxy).toEqual({
    '^/api/v1/trips/[^/?]+/generate/?(?:\\?|$)': { target, proxyTimeout: 75_000 },
    '^/api(?:/|$)': { target, proxyTimeout: 15_000 },
    '^/auth(?:/|$)': { target, proxyTimeout: 40_000 },
    '^/health$': { target, proxyTimeout: 5_000 },
  })
  const proxies = Object.entries(current.server?.proxy ?? {})
  const timeoutFor = (url: string) => proxies.find(([pattern]) => new RegExp(pattern).test(url))?.[1]
  expect(timeoutFor('/api/v1/trips/trip-id/generate?trace=1')).toMatchObject({ proxyTimeout: 75_000 })
  expect(timeoutFor('/api/v1/trips/trip-id/itinerary/accept')).toMatchObject({ proxyTimeout: 15_000 })
  expect(timeoutFor('/api/v1/trips/trip-id/generate/extra')).toMatchObject({ proxyTimeout: 15_000 })
})

test('the Docker switch rejects arbitrary proxy destinations without echoing them', async () => {
  vi.stubEnv('ROAM_DOCKER_DEV', 'https://untrusted.invalid')
  vi.resetModules()
  await expect(import('../../vite.config')).rejects.toThrow(/^ROAM_DOCKER_DEV must be true or false\.$/)
})

test('proxy errors never log callback query, token, or original error stack', () => {
  const output = vi.spyOn(console, 'error').mockImplementation(() => {})
  config.customLogger?.error('http proxy error: /auth/google/callback?code=SENSITIVE', {
    error: new Error('SENSITIVE-STACK'),
  })
  const printed = output.mock.calls.flat().join(' ')
  expect(printed).toContain('Roam backend proxy failed')
  expect(printed).not.toContain('SENSITIVE')
})

test('debug logging cannot enable raw proxied callback URL logs', async () => {
  vi.stubEnv('DEBUG', 'vite:*')
  await expect(resolveConfig({ ...config, configFile: false }, 'serve', 'development')).rejects.toThrow('Disable DEBUG')
})

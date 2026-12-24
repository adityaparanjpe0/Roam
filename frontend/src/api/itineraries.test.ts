import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { acceptItinerary, generateItinerary, getItinerary } from './itineraries'
import { CSRF, errorResponse, GENERATION_ID, OTHER_TRIP_ID, previewFixture, REQUEST_KEY, savedFixture, TRIP_ID, TRIP_PATH } from '../test/itineraryFixtures'

const fetchMock = vi.fn<typeof fetch>()

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
  document.cookie = `roam_csrf=${CSRF}; path=/`
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  document.cookie = 'roam_csrf=; path=/; max-age=0'
})

describe('itinerary API', () => {
  it('uses the authenticated transport, allowlists fields, and sends one UUID header per write', async () => {
    const preview = previewFixture()
    const saved = savedFixture()
    fetchMock.mockResolvedValueOnce(Response.json({ ...preview, private_extra: 'ignored' }))
      .mockResolvedValueOnce(Response.json(saved)).mockResolvedValueOnce(Response.json(saved))
    const draft = { base_version: 1, replace_existing: true, owner_id: 'not sent' }
    await expect(generateItinerary(TRIP_ID, draft, REQUEST_KEY)).resolves.toEqual(preview)
    await expect(acceptItinerary(TRIP_ID, {
      base_version: 1, generation_id: GENERATION_ID, acknowledge_warnings: true,
    }, OTHER_TRIP_ID)).resolves.toEqual(saved)
    await expect(getItinerary(TRIP_ID)).resolves.toEqual(saved)
    expect(fetchMock).toHaveBeenNthCalledWith(1, `${TRIP_PATH}/generate`, expect.objectContaining({
      method: 'POST', credentials: 'same-origin', cache: 'no-store', redirect: 'error',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-CSRF-Token': CSRF, 'Idempotency-Key': REQUEST_KEY },
      body: JSON.stringify({ base_version: 1, replace_existing: true }),
    }))
    expect(fetchMock).toHaveBeenNthCalledWith(2, `${TRIP_PATH}/itinerary/accept`, expect.objectContaining({
      method: 'POST', headers: expect.objectContaining({ 'Idempotency-Key': OTHER_TRIP_ID }),
      body: JSON.stringify({ base_version: 1, generation_id: GENERATION_ID, acknowledge_warnings: true }),
    }))
    expect(fetchMock).toHaveBeenNthCalledWith(3, `${TRIP_PATH}/itinerary`, expect.objectContaining({
      method: 'GET', headers: { Accept: 'application/json' },
    }))
  })

  it('validates the idempotency key and fails closed without CSRF', async () => {
    await expect(generateItinerary(TRIP_ID, { base_version: 1 }, 'bad')).rejects.toMatchObject({ code: 'VALIDATION_FAILED' })
    document.cookie = 'roam_csrf=; path=/; max-age=0'
    await expect(generateItinerary(TRIP_ID, { base_version: 1 }, REQUEST_KEY)).rejects.toMatchObject({ code: 'CSRF_FAILED' })
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('maps only ITINERARY_NOT_FOUND to empty and safely classifies server failures', async () => {
    fetchMock.mockResolvedValueOnce(errorResponse('ITINERARY_NOT_FOUND', 404))
      .mockResolvedValueOnce(errorResponse('RESOURCE_NOT_FOUND', 404))
      .mockResolvedValueOnce(errorResponse('VERSION_CONFLICT', 409, { current_version: 4, private: 'secret' }))
      .mockResolvedValueOnce(new Response('<html>gateway failure</html>', { status: 504 }))
      .mockResolvedValueOnce(errorResponse('GENERATION_TIMEOUT', 504))
    await expect(getItinerary(TRIP_ID)).resolves.toBeNull()
    await expect(getItinerary(TRIP_ID)).rejects.toMatchObject({ code: 'RESOURCE_NOT_FOUND' })
    const generate = () => generateItinerary(TRIP_ID, { base_version: 1 }, REQUEST_KEY)
    await expect(generate()).rejects.toMatchObject({
      code: 'VERSION_CONFLICT', currentVersion: 4, requestId: REQUEST_KEY,
      message: 'This trip changed. Reload it before planning again.',
    })
    await expect(generate()).rejects.toMatchObject({ code: 'UNAVAILABLE', status: 504 })
    await expect(generate()).rejects.toMatchObject({ code: 'GENERATION_TIMEOUT', status: 504 })
  })

  it('rejects wrong trip, malformed nested data, and non-JSON success', async () => {
    const preview = previewFixture()
    fetchMock.mockResolvedValueOnce(Response.json({ ...preview, trip_id: OTHER_TRIP_ID }))
      .mockResolvedValueOnce(Response.json({ ...preview, budget: { ...preview.budget, unknown_cost_count: '1' } }))
      .mockResolvedValueOnce(new Response('not JSON', { status: 200 }))
      .mockResolvedValueOnce(Response.json({ ...savedFixture(), generation_id: OTHER_TRIP_ID }))
    for (let count = 0; count < 3; count += 1) {
      await expect(generateItinerary(TRIP_ID, { base_version: 1 }, REQUEST_KEY)).rejects.toMatchObject({ code: 'INVALID_RESPONSE' })
    }
    await expect(acceptItinerary(TRIP_ID, { base_version: 1, generation_id: GENERATION_ID }, REQUEST_KEY))
      .rejects.toMatchObject({ code: 'INVALID_RESPONSE' })
  })

  it('distinguishes cancellation from network failure and keeps the 85s/10s timeout split', async () => {
    vi.useFakeTimers()
    fetchMock.mockRejectedValueOnce(new TypeError('private network detail'))
    await expect(getItinerary(TRIP_ID)).rejects.toMatchObject({ code: 'NETWORK_ERROR' })
    fetchMock.mockImplementation((_url, options) => new Promise((_resolve, reject) => {
      options?.signal?.addEventListener('abort', () => reject(new DOMException('cancelled', 'AbortError')))
    }))
    const controller = new AbortController()
    const cancelled = expect(getItinerary(TRIP_ID, controller.signal)).rejects.toMatchObject({ name: 'AbortError' })
    controller.abort()
    await cancelled
    const slowRead = expect(getItinerary(TRIP_ID)).rejects.toMatchObject({ code: 'TIMEOUT' })
    const readSignal = fetchMock.mock.lastCall?.[1]?.signal
    const generated = generateItinerary(TRIP_ID, { base_version: 1 }, REQUEST_KEY)
    const slowGeneration = expect(generated).rejects.toMatchObject({ code: 'TIMEOUT' })
    const generationSignal = fetchMock.mock.lastCall?.[1]?.signal
    await vi.advanceTimersByTimeAsync(9_999)
    expect(readSignal?.aborted).toBe(false)
    await vi.advanceTimersByTimeAsync(1)
    await slowRead
    await vi.advanceTimersByTimeAsync(74_999)
    expect(generationSignal?.aborted).toBe(false)
    await vi.advanceTimersByTimeAsync(1)
    await slowGeneration
    expect(vi.getTimerCount()).toBe(0)
  })
})

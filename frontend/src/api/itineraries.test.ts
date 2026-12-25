import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { acceptItinerary, generateItinerary, getItinerary } from './itineraries'
import { CSRF, errorResponse, GENERATION_ID, OTHER_TRIP_ID, multiDayPreview, previewFixture, REQUEST_KEY, savedFixture, TRIP_ID, TRIP_PATH } from '../test/itineraryFixtures'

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

function reviewedFixture() {
  const plan = multiDayPreview()
  const observed_at = '2029-12-31T12:00:00Z'
  return {
    ...plan,
    data_mode: 'reviewed', provider: 'mock', model: null,
    destination_id: 'fixture_city', catalog_version: 'fixture-v1',
    attribution: 'Fictional review fixture',
    evidence_as_of: '2030-01-01T12:00:00Z',
    evidence_fresh_until: '2030-01-02T12:00:00Z',
    expires_at: '2030-01-01T12:30:00Z',
    days: plan.days.map((day) => ({
      ...day,
      activities: day.activities.map((activity) => ({
        ...activity,
        hours_status: activity.id === REQUEST_KEY && day === plan.days[0] ? 'unknown' : 'verified',
        source: { origin: 'original_observation', version: 'fixture-v1', observed_at },
        travel_from_previous: activity.travel_from_previous && {
          ...activity.travel_from_previous,
          classification: 'engine_estimate', source_version: 'walk-v1', observed_at,
        },
      })),
    })),
  }
}

describe('reviewed itinerary API', () => {
  it.each([
    { model_mode: 'mock', provider: 'mock', model: null },
    { model_mode: 'live', provider: 'groq', model: 'openai/gpt-oss-20b' },
  ])('preserves $model_mode provenance through preview, acceptance and historical reload', async (inference) => {
    const preview = { ...reviewedFixture(), ...inference }
    const { expires_at, ...schedule } = preview
    expect(expires_at).toBe('2030-01-01T12:30:00Z')
    const saved = { ...schedule, state: 'saved', saved_at: '2030-01-01T12:05:00Z', trip_version: 2 }
    fetchMock.mockResolvedValueOnce(Response.json(preview))
      .mockResolvedValueOnce(Response.json(saved)).mockResolvedValueOnce(Response.json(saved))
    const parsed = await generateItinerary(TRIP_ID, { base_version: 1 }, REQUEST_KEY)
    expect(parsed).toEqual(preview)
    expect(parsed.days[0].activities.map((activity) => activity.estimated_cost_minor)).toEqual([null, 1800, 0])
    await expect(acceptItinerary(TRIP_ID, {
      base_version: 1, generation_id: GENERATION_ID, acknowledge_warnings: true,
    }, REQUEST_KEY)).resolves.toEqual(saved)
    await expect(getItinerary(TRIP_ID)).resolves.toEqual(saved)
  })

  it.each([
    { data_mode: 'synthetic' },
    { provider: 'groq' },
    { model_mode: 'live' },
    { model: undefined },
    { attribution: ' ' },
    { catalog_version: 'invalid version' },
    { expires_at: '2030-01-03T12:00:00Z' },
    { days: previewFixture().days },
  ])('rejects incompatible or malformed reviewed fields: %j', async (patch) => {
    fetchMock.mockResolvedValueOnce(Response.json({ ...reviewedFixture(), ...patch }))
    await expect(generateItinerary(TRIP_ID, { base_version: 1 }, REQUEST_KEY))
      .rejects.toMatchObject({ code: 'INVALID_RESPONSE' })
  })

  it('keeps a blocked preview readable without turning it into a save', async () => {
    const preview = reviewedFixture()
    const missing = { status: 'unavailable', mode: 'walking', duration_seconds: null,
      buffer_seconds: 900, classification: null, source_version: null, observed_at: null }
    const second = preview.days[0].activities[1]
    const blocked = {
      ...preview,
      days: preview.days.map((day) => ({
        ...day,
        activities: day.activities.map((activity) => activity === second
          ? { ...activity, travel_from_previous: missing } : activity),
      })),
      validation: {
        ...preview.validation, save_eligible: false, acknowledgement_required: false,
        coverage: preview.validation.coverage.map((check) => check.category === 'travel'
          ? { ...check, status: 'unverified' } : check),
        issues: [...preview.validation.issues,
          { code: 'ROUTE_UNVERIFIED', severity: 'warning', activity_ids: [second.id], message: 'Walking evidence is missing.' }],
      },
    }
    fetchMock.mockResolvedValueOnce(Response.json(blocked))
      .mockResolvedValueOnce(Response.json({ ...blocked, state: 'saved', saved_at: '2030-01-01T12:05:00Z' }))
      .mockResolvedValueOnce(Response.json({ ...blocked, validation: preview.validation }))
    await expect(generateItinerary(TRIP_ID, { base_version: 1 }, REQUEST_KEY)).resolves.toEqual(blocked)
    await expect(getItinerary(TRIP_ID)).rejects.toMatchObject({ code: 'INVALID_RESPONSE' })
    await expect(generateItinerary(TRIP_ID, { base_version: 1 }, REQUEST_KEY)).rejects.toMatchObject({ code: 'INVALID_RESPONSE' })
  })

  it('rejects inconsistent reviewed warnings and acknowledgement flags', async () => {
    const preview = reviewedFixture()
    fetchMock.mockResolvedValueOnce(Response.json({
      ...preview, validation: { ...preview.validation, acknowledgement_required: false },
    })).mockResolvedValueOnce(Response.json({
      ...preview,
      validation: {
        ...preview.validation,
        issues: preview.validation.issues.map((issue) => issue.code === 'HOURS_UNKNOWN'
          ? { ...issue, activity_ids: [OTHER_TRIP_ID] } : issue),
      },
    }))
    const generate = () => generateItinerary(TRIP_ID, { base_version: 1 }, REQUEST_KEY)
    await expect(generate()).rejects.toMatchObject({ code: 'INVALID_RESPONSE' })
    await expect(generate()).rejects.toMatchObject({ code: 'INVALID_RESPONSE' })
  })

  it.each([
    [422, 'DESTINATION_UNSUPPORTED'], [422, 'DESTINATION_TIMEZONE_MISMATCH'],
    [422, 'INSUFFICIENT_CANDIDATES'], [422, 'GENERATION_CONTEXT_TOO_LARGE'],
    [429, 'ALLOWANCE_EXHAUSTED'], [429, 'PROVIDER_RATE_LIMITED'],
    [502, 'PROVIDER_REFUSED'], [503, 'PROVIDER_UNAVAILABLE'], [504, 'PROVIDER_TIMEOUT'],
    [401, 'AUTHENTICATION_REQUIRED'], [409, 'PREVIEW_EXPIRED'],
  ] as const)('maps %i %s without retrying or exposing upstream text', async (status, code) => {
    fetchMock.mockResolvedValueOnce(errorResponse(code, status))
    const result = generateItinerary(TRIP_ID, { base_version: 1 }, REQUEST_KEY)
    await expect(result).rejects.toMatchObject({ code, status, requestId: REQUEST_KEY })
    await expect(result).rejects.not.toThrow('private upstream text')
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })
})

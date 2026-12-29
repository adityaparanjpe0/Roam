import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { getItinerary, mutateItinerary } from './itineraries'
import type { ManualOperation } from './itineraries'
import { CSRF, errorResponse, OTHER_TRIP_ID, REQUEST_KEY, reviewedFixture, savedFixture, TRIP_ID, TRIP_PATH } from '../test/itineraryFixtures'

const fetchMock = vi.fn<typeof fetch>()
const path = TRIP_PATH + '/itinerary'
const schedule = { date: '2030-01-01', start_time: '10:00', end_time: '11:00' }
const lock = { type: 'set_activity_lock', activity_id: REQUEST_KEY, locked: true } satisfies ManualOperation
const commands: ManualOperation[] = [
  { type: 'add_activity', ...schedule, title: 'Lunch', category: 'food', cost: { amount_minor: 0, basis: 'group' } },
  { type: 'edit_activity', activity_id: REQUEST_KEY, changes: { location_label: null } },
  { type: 'move_activity', activity_id: REQUEST_KEY, ...schedule },
  { type: 'remove_activity', activity_id: REQUEST_KEY, confirm_empty_itinerary: true },
  lock,
]

function manualFixture() {
  const { model_mode, provider, model, destination_id, catalog_version, attribution,
    evidence_as_of, evidence_fresh_until, days, validation, trip_id, generation_id, timezone, policy, budget } = reviewedFixture()
  const [first, second] = days[0].activities
  return {
    trip_id, generation_id, timezone, policy, data_mode: 'manual', state: 'saved', trip_version: 3,
    historical_generation: { data_mode: 'reviewed', model_mode, provider, model, destination_id,
      catalog_version, attribution, evidence_as_of, evidence_fresh_until, saved_at: evidence_as_of },
    days: [{ ...days[0], activities: [
      { ...first, origin: 'reviewed', locked: true, cost_basis: 'per_person', cost_certainty: 'user', estimated_cost_minor: 0 },
      { ...second, origin: 'user_entered', locked: false, source: null, hours_status: 'unknown',
        cost_basis: null, cost_certainty: 'unknown', estimated_cost_minor: null,
        travel_from_previous: { status: 'unavailable', mode: 'walking', duration_seconds: null, buffer_seconds: 900 } },
    ] }],
    validation: {
      status: 'UNVERIFIED',
      coverage: validation.coverage.map((check) => ({
        ...check, status: ['travel', 'hours', 'budget'].includes(check.category) ? 'unverified' : 'passed',
      })),
      issues: [
        ...[first, second].map((stop) => ({ code: 'HOURS_UNKNOWN', severity: 'warning', activity_ids: [stop.id], message: 'Unknown hours' })),
        ...['COST_UNKNOWN', 'ROUTE_UNVERIFIED'].map((code) => ({ code, severity: 'warning', activity_ids: [second.id], message: 'Unverified' })),
      ],
    },
    budget: { ...budget, confirmed_group_minor: 0, estimated_group_minor: 0, known_group_minor: 0, user_group_minor: 0, unknown_cost_count: 1 },
  }
}

function success(patch = {}) {
  return { applied_version: 3, replayed: false, itinerary: manualFixture(), ...patch }
}

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
  document.cookie = 'roam_csrf=' + CSRF + '; path=/'
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  document.cookie = 'roam_csrf=; path=/; max-age=0'
})

describe('manual itinerary client', () => {
  it.each(commands.map((operation) => [operation.type, operation] as const))('sends %s with only contract fields', async (_type, operation) => {
    fetchMock.mockResolvedValueOnce(Response.json(success()))
    const request = { base_version: 2, operation: { ...operation, origin: 'fabricated' }, owner_id: TRIP_ID }
    await expect(mutateItinerary(TRIP_ID, request, REQUEST_KEY)).resolves.toEqual(success())
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe(path)
    expect(init).toMatchObject({
      method: 'PATCH', credentials: 'same-origin', cache: 'no-store',
      headers: { 'Idempotency-Key': REQUEST_KEY, 'X-CSRF-Token': CSRF, 'Content-Type': 'application/json' },
    })
    expect(JSON.parse(String(init?.body))).toEqual({ base_version: 2, operation })
  })

  it('distinguishes a mixed response, an empty save and a never-saved trip', async () => {
    const mixed = manualFixture()
    const empty = {
      ...mixed, days: [], budget: { ...mixed.budget, unknown_cost_count: 0 },
      validation: { status: 'FEASIBLE', issues: [], coverage: mixed.validation.coverage.map((check) => ({
        ...check, status: check.category === 'budget' ? 'passed' : 'not_applicable',
      })) },
    }
    fetchMock.mockResolvedValueOnce(Response.json(mixed)).mockResolvedValueOnce(Response.json(empty))
      .mockResolvedValueOnce(errorResponse('ITINERARY_NOT_FOUND', 404))
    await expect(getItinerary(TRIP_ID)).resolves.toEqual(mixed)
    await expect(getItinerary(TRIP_ID)).resolves.toEqual(empty)
    await expect(getItinerary(TRIP_ID)).resolves.toBeNull()
  })

  it.each([savedFixture(5), { ...reviewedFixture(), state: 'saved', saved_at: '2030-01-01T12:05:00Z', trip_version: 5 }])(
    'reads legacy variants on receipt replay', async (itinerary) => {
      fetchMock.mockResolvedValueOnce(Response.json(success({ itinerary, replayed: true })))
      await expect(mutateItinerary(TRIP_ID, { base_version: 2, operation: lock }, REQUEST_KEY))
        .resolves.toMatchObject({ applied_version: 3, replayed: true, itinerary: { data_mode: itinerary.data_mode, trip_version: 5 } })
    },
  )

  it.each([
    { applied_version: 4 }, { replayed: 'false' },
    { itinerary: { ...manualFixture(), trip_id: OTHER_TRIP_ID } },
    { itinerary: { ...manualFixture(), budget: { ...manualFixture().budget, unknown_cost_count: 0 } } },
  ])('rejects malformed or mismatched success data', async (patch) => {
    fetchMock.mockResolvedValueOnce(Response.json(success(patch)))
    await expect(mutateItinerary(TRIP_ID, { base_version: 2, operation: lock }, REQUEST_KEY))
      .rejects.toMatchObject({ code: 'INVALID_RESPONSE' })
  })

  it('validates acknowledgement details and sends the provided token on resubmission', async () => {
    const details = { base_version: 2, acknowledgement_token: 'a'.repeat(64),
      findings: [{ code: 'HOURS_UNKNOWN', date: '2030-01-01', activity_ids: [], includes_new_activity: true }] }
    fetchMock.mockResolvedValueOnce(errorResponse('ACKNOWLEDGEMENT_REQUIRED', 409, details))
      .mockResolvedValueOnce(errorResponse('ACKNOWLEDGEMENT_REQUIRED', 409, { ...details, findings: [] }))
      .mockResolvedValueOnce(Response.json(success()))
    const data = { base_version: 2, operation: commands[0] }
    await expect(mutateItinerary(TRIP_ID, data, REQUEST_KEY)).rejects.toMatchObject({
      code: 'ACKNOWLEDGEMENT_REQUIRED', acknowledgement: details,
    })
    await expect(mutateItinerary(TRIP_ID, data, REQUEST_KEY)).rejects.toMatchObject({ code: 'INVALID_RESPONSE' })
    const acknowledged = { ...data, acknowledgement_token: details.acknowledgement_token }
    await mutateItinerary(TRIP_ID, acknowledged, OTHER_TRIP_ID)
    const init = fetchMock.mock.calls[2][1]
    expect(init?.headers).toMatchObject({ 'Idempotency-Key': OTHER_TRIP_ID })
    expect(JSON.parse(String(init?.body))).toEqual(acknowledged)
  })

  it.each([
    [401, 'AUTHENTICATION_REQUIRED', {}], [403, 'CSRF_FAILED', {}], [404, 'RESOURCE_NOT_FOUND', {}],
    [409, 'IDEMPOTENCY_CONFLICT', {}], [409, 'LOCKED_ACTIVITY', {}],
    [409, 'VERSION_CONFLICT', { current_version: 4 }], [422, 'VALIDATION_FAILED', {}],
    [422, 'ITINERARY_INFEASIBLE', { conflict: 'BUDGET_EXCEEDED' }],
  ] as const)('maps HTTP %s %s', async (status, code, details) => {
    fetchMock.mockResolvedValueOnce(errorResponse(code, status, details))
    await expect(mutateItinerary(TRIP_ID, { base_version: 2, operation: lock }, REQUEST_KEY)).rejects.toMatchObject({
      code, status, requestId: REQUEST_KEY,
      ...('current_version' in details ? { currentVersion: details.current_version } : {}),
      ...('conflict' in details ? { feasibilityConflict: details.conflict } : {}),
    })
  })

  it('does not retry automatically and keeps the key and body on explicit retry', async () => {
    const data = { base_version: 2, operation: lock }
    fetchMock.mockRejectedValueOnce(new TypeError('network down'))
      .mockResolvedValueOnce(Response.json(success({ replayed: true })))
    await expect(mutateItinerary(TRIP_ID, data, REQUEST_KEY)).rejects.toMatchObject({ code: 'NETWORK_ERROR' })
    expect(fetchMock).toHaveBeenCalledTimes(1)
    await expect(mutateItinerary(TRIP_ID, data, REQUEST_KEY)).resolves.toMatchObject({ replayed: true })
    expect(fetchMock.mock.calls[1][1]?.body).toBe(fetchMock.mock.calls[0][1]?.body)
    expect(fetchMock.mock.calls[1][1]?.headers).toEqual(fetchMock.mock.calls[0][1]?.headers)
  })

  it('uses the existing cancellation and timeout conventions', async () => {
    vi.useFakeTimers()
    fetchMock.mockImplementation((_url, init) => new Promise((_resolve, reject) => {
      init?.signal?.addEventListener('abort', () => reject(new DOMException('Cancelled', 'AbortError')))
    }))
    const data = { base_version: 2, operation: lock }
    const controller = new AbortController()
    const cancelled = expect(mutateItinerary(TRIP_ID, data, REQUEST_KEY, controller.signal)).rejects.toMatchObject({ name: 'AbortError' })
    controller.abort()
    await cancelled
    const timedOut = expect(mutateItinerary(TRIP_ID, data, REQUEST_KEY)).rejects.toMatchObject({ code: 'TIMEOUT' })
    await vi.advanceTimersByTimeAsync(10_000)
    await timedOut
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })
})

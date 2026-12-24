import { act, renderHook, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { CSRF, errorResponse, OTHER_TRIP_ID, previewFixture, savedFixture, TRIP_ID, TRIP_PATH } from '../../test/itineraryFixtures'
import { useItinerary } from './useItinerary'
import { useSavedTrip } from './useSavedTrip'

const fetchMock = vi.fn<typeof fetch>()
const noSaved = () => errorResponse('ITINERARY_NOT_FOUND', 404)
const noop = () => {}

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

function writeCall(index: number) {
  const options = fetchMock.mock.calls[index]?.[1]
  return { key: new Headers(options?.headers).get('Idempotency-Key'), body: options?.body }
}

it('loads empty, reviews warnings, saves explicitly, and updates the existing trip snapshot', async () => {
  fetchMock.mockImplementation(async (input) => {
    switch (input) {
      case TRIP_PATH: return Response.json({
        id: TRIP_ID, version: 1, title: 'Test trip', destination_label: 'NYC',
        start_date: '2030-01-01', end_date: '2030-01-01', timezone: 'America/New_York',
        created_at: '2029-12-01T00:00:00Z', updated_at: '2029-12-01T00:00:00Z',
        traveler_count: 1, budget_per_person_minor: 20_000, currency: 'USD', interests: ['food'],
        free_text_constraints: null, status: 'draft',
      })
      case `${TRIP_PATH}/itinerary`: return noSaved()
      case `${TRIP_PATH}/generate`: return Response.json(previewFixture())
      case `${TRIP_PATH}/itinerary/accept`: return Response.json(savedFixture())
      default: throw new Error('Unexpected request')
    }
  })
  const { result } = renderHook(() => {
    const trip = useSavedTrip(TRIP_ID)
    const version = trip.state.status === 'success' ? trip.state.trip.version : 1
    return { trip: trip.state, plan: useItinerary(TRIP_ID, version, trip.syncItineraryVersion) }
  })
  expect(result.current.plan.activity).toBe('loading')
  await waitFor(() => expect(result.current.plan.saved.status).toBe('empty'))
  await act(async () => { await result.current.plan.generate() })
  expect(result.current.plan.preview?.itinerary.validation.issues[0].code).toBe('COST_UNKNOWN')
  act(() => { void result.current.plan.accept() })
  expect(result.current.plan.error?.code).toBe('ACKNOWLEDGEMENT_REQUIRED')
  expect(fetchMock).toHaveBeenCalledTimes(3)
  await act(async () => { await result.current.plan.accept(true) })
  expect(result.current.plan.saved).toEqual({ status: 'saved', itinerary: savedFixture() })
  expect(result.current.plan.preview).toBeNull()
  expect(result.current.trip).toMatchObject({ status: 'success', trip: { version: 2 } })
  expect(writeCall(2).key).toMatch(/^[\da-f-]{36}$/i)
  expect(writeCall(3)).toMatchObject({ key: expect.stringMatching(/^[\da-f-]{36}$/i), body: expect.stringContaining('"acknowledge_warnings":true') })
  expect(writeCall(2).key).not.toBe(writeCall(3).key)
})

it('keeps the saved itinerary, suppresses duplicate writes, and retries the same generation only on demand', async () => {
  fetchMock.mockResolvedValueOnce(Response.json(savedFixture(1))).mockRejectedValueOnce(new TypeError('offline'))
    .mockResolvedValueOnce(errorResponse('GENERATION_IN_PROGRESS', 409))
    .mockResolvedValueOnce(errorResponse('INVALID_PROPOSAL', 422))
    .mockResolvedValueOnce(Response.json(previewFixture()))
  const { result } = renderHook(() => useItinerary(TRIP_ID, 1, noop))
  await waitFor(() => expect(result.current.saved.status).toBe('saved'))
  await act(async () => {
    const first = result.current.generate(true)
    void result.current.generate()
    await first
  })
  expect(fetchMock).toHaveBeenCalledTimes(2)
  expect(result.current).toMatchObject({ error: { code: 'NETWORK_ERROR' }, canRetry: true, saved: { status: 'saved' } })
  await act(async () => { await result.current.retry() })
  expect(result.current).toMatchObject({ error: { code: 'GENERATION_IN_PROGRESS' }, canRetry: true })
  await act(async () => { await result.current.retry() })
  expect(result.current).toMatchObject({ error: { code: 'INVALID_PROPOSAL' }, canRetry: false })
  expect(writeCall(1)).toEqual(writeCall(2))
  expect(writeCall(2)).toEqual(writeCall(3))
  await act(async () => { await result.current.generate(false) })
  expect(writeCall(4).key).not.toBe(writeCall(1).key)
  expect(result.current.preview?.status).toBe('reviewable')
  expect(result.current.saved).toEqual({ status: 'saved', itinerary: savedFixture(1) })
})

it('replays an ambiguous acceptance using its original payload even after the preview expires', async () => {
  vi.useFakeTimers()
  const preview = previewFixture(new Date(Date.now() + 1000).toISOString())
  fetchMock.mockResolvedValueOnce(noSaved()).mockResolvedValueOnce(Response.json(preview))
    .mockRejectedValueOnce(new TypeError('response lost')).mockResolvedValueOnce(Response.json(savedFixture()))
  const onAccepted = vi.fn()
  const { result } = renderHook(() => useItinerary(TRIP_ID, 1, onAccepted))
  await act(async () => { await vi.advanceTimersByTimeAsync(0) })
  await act(async () => { await result.current.generate() })
  await act(async () => {
    const first = result.current.accept(true)
    void result.current.accept(false)
    await first
  })
  expect(fetchMock).toHaveBeenCalledTimes(3)
  expect(result.current.canRetry).toBe(true)
  await act(async () => { await vi.advanceTimersByTimeAsync(1000) })
  expect(result.current.preview?.status).toBe('expired')
  await act(async () => { await result.current.retry() })
  expect(writeCall(2)).toEqual(writeCall(3))
  expect(onAccepted).toHaveBeenCalledExactlyOnceWith(savedFixture())
})

it('blocks an expired replay locally and surfaces version and authentication conflicts', async () => {
  const expired = previewFixture(new Date(Date.now() - 1000).toISOString())
  fetchMock.mockResolvedValueOnce(Response.json(savedFixture(1))).mockResolvedValueOnce(Response.json(expired))
    .mockResolvedValueOnce(errorResponse('VERSION_CONFLICT', 409, { current_version: 3 }))
    .mockResolvedValueOnce(errorResponse('AUTHENTICATION_REQUIRED', 401))
  const { result } = renderHook(() => useItinerary(TRIP_ID, 1, noop))
  await waitFor(() => expect(result.current.saved.status).toBe('saved'))
  await act(async () => { await result.current.generate(true) })
  expect(result.current.preview?.status).toBe('expired')
  act(() => { void result.current.accept(true) })
  expect(result.current.error?.code).toBe('PREVIEW_EXPIRED')
  expect(fetchMock).toHaveBeenCalledTimes(2)
  await act(async () => { await result.current.generate(true) })
  expect(result.current.error).toMatchObject({ code: 'VERSION_CONFLICT', currentVersion: 3 })
  expect(result.current.saved.status).toBe('saved')
  act(() => result.current.reload())
  await waitFor(() => expect(result.current.error?.code).toBe('AUTHENTICATION_REQUIRED'))
  expect(result.current.preview).toBeNull()
  expect(result.current.saved.status).toBe('error')
})

it('aborts on trip changes and unmount, ignoring late responses even if fetch completes', async () => {
  let finishOld: (response: Response) => void = noop
  fetchMock.mockResolvedValueOnce(noSaved())
    .mockImplementationOnce(() => new Promise((resolve) => { finishOld = resolve }))
    .mockResolvedValueOnce(Response.json({ ...savedFixture(), trip_id: OTHER_TRIP_ID }))
    .mockImplementationOnce(() => new Promise(() => {}))
  const { result, rerender, unmount } = renderHook(({ id }) => useItinerary(id, 1, noop), {
    initialProps: { id: TRIP_ID },
  })
  await waitFor(() => expect(result.current.saved.status).toBe('empty'))
  act(() => { void result.current.generate() })
  expect(result.current.activity).toBe('generating')
  const oldSignal = fetchMock.mock.calls[1][1]?.signal
  rerender({ id: OTHER_TRIP_ID })
  expect(oldSignal?.aborted).toBe(true)
  expect(result.current.preview).toBeNull()
  await waitFor(() => expect(result.current.saved.status).toBe('saved'))
  await act(async () => { finishOld(Response.json(previewFixture())) })
  expect(result.current.preview).toBeNull()
  expect(result.current.saved).toMatchObject({ itinerary: { trip_id: OTHER_TRIP_ID } })
  act(() => result.current.reload())
  const freshSignal = fetchMock.mock.calls[3][1]?.signal
  unmount()
  expect(freshSignal?.aborted).toBe(true)
})

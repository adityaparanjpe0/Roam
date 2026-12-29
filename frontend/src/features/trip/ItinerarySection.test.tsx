import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { deferred } from '../../test/deferred'
import { CSRF, errorResponse, GENERATION_ID, multiDayPreview, OTHER_TRIP_ID, previewFixture, REQUEST_KEY, reviewedFixture, savedFixture, TRIP_ID } from '../../test/itineraryFixtures'
import { savedTrip } from '../../test/tripFixtures'
import ItinerarySection from './ItinerarySection'

const fetchMock = vi.fn<typeof fetch>()
const onAccepted = vi.fn()
const onReloadTrip = vi.fn()
const onCheckAccount = vi.fn()
const trip = savedTrip({ id: TRIP_ID, version: 1 })

function renderSection() {
  return render(<ItinerarySection trip={trip} onAccepted={onAccepted}
    onReloadTrip={onReloadTrip} onCheckAccount={onCheckAccount} />)
}

function currentReviewedFixture() {
  const now = Date.now()
  const fixture = reviewedFixture()
  return {
    ...fixture,
    evidence_as_of: new Date(now - 60_000).toISOString(),
    expires_at: new Date(now + 60_000).toISOString(),
    evidence_fresh_until: new Date(now + 120_000).toISOString(),
    days: fixture.days.map((day) => ({
      ...day,
      activities: day.activities.map((activity) => ({
        ...activity,
        source: { ...activity.source, observed_at: new Date(now - 120_000).toISOString() },
        travel_from_previous: activity.travel_from_previous && {
          ...activity.travel_from_previous, observed_at: new Date(now - 120_000).toISOString(),
        },
      })),
    })),
  }
}

beforeEach(() => {
  vi.resetAllMocks()
  vi.stubGlobal('fetch', fetchMock)
  document.cookie = `roam_csrf=${CSRF}; path=/`
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  document.cookie = 'roam_csrf=; path=/; max-age=0'
})

test('announces generation, prevents duplicates, renders the itinerary, and explicitly saves it', async () => {
  const pending = deferred<Response>()
  const preview = multiDayPreview()
  const saved = { ...savedFixture(), days: preview.days, budget: preview.budget, validation: preview.validation }
  fetchMock.mockResolvedValueOnce(errorResponse('ITINERARY_NOT_FOUND', 404))
    .mockReturnValueOnce(pending.promise).mockResolvedValueOnce(Response.json(saved))
  renderSection()
  expect(await screen.findByText('No saved itinerary yet')).toBeInTheDocument()
  const generate = screen.getByRole('button', { name: 'Generate itinerary' })
  fireEvent.click(generate)
  fireEvent.click(generate)
  expect(generate).toBeDisabled()
  expect(screen.getByRole('status')).toHaveTextContent('Generating an itinerary preview')
  expect(fetchMock).toHaveBeenCalledTimes(2)
  await act(async () => { pending.resolve(Response.json(preview)) })
  expect(screen.getByRole('heading', { name: 'Unsaved preview' })).toHaveFocus()
  expect(screen.getByText('Partially verified')).toBeInTheDocument()
  expect(screen.getByText('Synthetic demonstration.')).toBeInTheDocument()
  expect(screen.getByText('10:00 AM')).toBeInTheDocument()
  expect(screen.getByText('45 min')).toBeInTheDocument()
  expect(screen.getAllByText(/14 min walking · 15 min scheduling buffer/)).toHaveLength(2)
  expect(screen.getByText('Cost unknown')).toBeInTheDocument()
  expect(screen.getByText('USD 0.00 · confirmed group cost')).toBeInTheDocument()
  expect(screen.getByText('USD 18.00 · estimated per person')).toBeInTheDocument()
  const budget = within(screen.getByRole('complementary', { name: 'Trip budget' }))
  expect(budget.getByText('USD 48.00')).toBeInTheDocument()
  expect(budget.getByText('USD 152.00')).toBeInTheDocument()
  expect(budget.getByText(/excludes any unknown costs/)).toBeInTheDocument()
  const days = within(screen.getByRole('navigation', { name: 'Itinerary days' }))
  fireEvent.click(days.getByRole('button', { name: /Day 2/ }))
  expect(days.getByRole('button', { name: /Day 2/ })).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByRole('heading', { name: 'Paper Harbor gallery' })).toBeInTheDocument()
  expect(screen.getByText('10:30 AM')).toBeInTheDocument()
  const save = screen.getByRole('button', { name: 'Save itinerary' })
  expect(save).toBeDisabled()
  const ack = screen.getByRole('checkbox', { name: /reviewed the planning notes/ })
  ack.focus()
  expect(ack).toHaveFocus()
  fireEvent.click(ack)
  fireEvent.click(save)
  expect(await screen.findByRole('heading', { name: 'Saved itinerary' })).toHaveFocus()
  expect(screen.getByRole('status')).toHaveTextContent('Itinerary saved')
  expect(screen.getByRole('heading', { name: 'Planning notes' })).toBeInTheDocument()
  expect(onAccepted).toHaveBeenCalledExactlyOnceWith(saved)
  expect(JSON.parse(String(fetchMock.mock.lastCall?.[1]?.body))).toEqual({
    base_version: 1, generation_id: preview.generation_id, acknowledge_warnings: true,
  })
})

test('keeps a saved itinerary on generation failure and can switch away from a replacement preview', async () => {
  fetchMock.mockResolvedValueOnce(Response.json(savedFixture(1))).mockRejectedValueOnce(new TypeError('lost'))
    .mockResolvedValueOnce(Response.json(multiDayPreview()))
  renderSection()
  const generate = await screen.findByRole('button', { name: 'Generate replacement preview' })
  expect(screen.queryByRole('navigation', { name: 'Itinerary days' })).not.toBeInTheDocument()
  fireEvent.click(generate)
  expect(await screen.findByRole('alert')).toHaveTextContent(/may still have completed/)
  expect(screen.getByRole('heading', { name: 'Synthetic lunch' })).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Retry the same generation' }))
  expect(await screen.findByRole('heading', { name: 'Unsaved preview' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Add activity' })).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Replace saved itinerary' })).toBeDisabled()
  fireEvent.click(screen.getByRole('button', { name: 'View saved itinerary' }))
  expect(screen.getByRole('heading', { name: 'Saved itinerary' })).toHaveFocus()
  fireEvent.click(screen.getByRole('button', { name: 'Return to preview' }))
  expect(screen.getByRole('heading', { name: 'Unsaved preview' })).toHaveFocus()
  expect(onAccepted).not.toHaveBeenCalled()
})

test('offers the same acceptance retry even after expiry and does not offer a replacement while it is unresolved', async () => {
  vi.useFakeTimers()
  const preview = previewFixture(new Date(Date.now() + 1000).toISOString())
  fetchMock.mockResolvedValueOnce(Response.json(savedFixture(1))).mockResolvedValueOnce(Response.json(preview))
    .mockRejectedValueOnce(new TypeError('lost')).mockResolvedValueOnce(Response.json(savedFixture()))
  renderSection()
  await act(async () => { await vi.advanceTimersByTimeAsync(0) })
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Generate replacement preview' })) })
  fireEvent.click(screen.getByRole('checkbox'))
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Replace saved itinerary' })) })
  await act(async () => { await vi.advanceTimersByTimeAsync(1000) })
  expect(screen.getByText(/This preview has expired/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /generate a new preview/i })).not.toBeInTheDocument()
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Retry saving the same preview' })) })
  expect(onAccepted).toHaveBeenCalledTimes(1)
  expect(fetchMock.mock.calls[2][1]?.headers).toEqual(fetchMock.mock.calls[3][1]?.headers)
  expect(fetchMock.mock.calls[2][1]?.body).toBe(fetchMock.mock.calls[3][1]?.body)
})

test('blocks ineligible previews and guides stale versions back to canonical trip data', async () => {
  const preview = multiDayPreview()
  fetchMock.mockResolvedValueOnce(Response.json(savedFixture(1)))
    .mockResolvedValueOnce(Response.json({ ...preview, validation: {
      ...preview.validation, save_eligible: false, acknowledgement_required: false,
    } })).mockResolvedValueOnce(errorResponse('VERSION_CONFLICT', 409, { current_version: 2 }))
  renderSection()
  fireEvent.click(await screen.findByRole('button', { name: 'Generate replacement preview' }))
  expect(await screen.findByText(/cannot be saved because/)).toBeInTheDocument()
  expect(screen.queryByRole('checkbox')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Replace saved itinerary' })).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Generate a new preview' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Reload trip and itinerary' }))
  expect(onReloadTrip).toHaveBeenCalledTimes(1)
  expect(screen.getByRole('button', { name: 'View saved itinerary' })).toBeInTheDocument()
})

test('offers itinerary reload and a sign-in check without exposing upstream details', async () => {
  fetchMock.mockResolvedValueOnce(errorResponse('DATABASE_UNAVAILABLE', 503))
    .mockResolvedValueOnce(errorResponse('AUTHENTICATION_REQUIRED', 401))
  renderSection()
  fireEvent.click(await screen.findByRole('button', { name: 'Retry loading itinerary' }))
  const account = await screen.findByRole('button', { name: 'Recheck sign-in' })
  expect(screen.getByRole('alert')).not.toHaveTextContent('private upstream text')
  fireEvent.click(account)
  expect(onCheckAccount).toHaveBeenCalledTimes(1)
})

test('reviews and saves reviewed places without implying live AI, then reloads the same evidence', async () => {
  const preview = currentReviewedFixture()
  const { expires_at, ...schedule } = preview
  const saved = { ...schedule, state: 'saved', saved_at: expires_at, trip_version: 2 }
  const pending = deferred<Response>()
  fetchMock.mockResolvedValueOnce(errorResponse('ITINERARY_NOT_FOUND', 404))
    .mockResolvedValueOnce(Response.json(preview))
    .mockReturnValueOnce(pending.promise).mockResolvedValueOnce(Response.json(saved))
  const view = renderSection()
  fireEvent.click(await screen.findByRole('button', { name: 'Generate itinerary' }))
  expect(await screen.findByText('Reviewed places.')).toBeInTheDocument()
  expect(screen.getByText(/without live AI/)).toBeInTheDocument()
  expect(screen.queryByText('Synthetic demonstration.')).not.toBeInTheDocument()
  expect(screen.getByText('Attribution: Fictional review fixture')).toBeInTheDocument()
  fireEvent.click(screen.getByText('Evidence dates and limitations'))
  expect(screen.getByText('Evidence reviewed')).toBeVisible()
  expect(screen.getByText('Evidence valid until')).toBeVisible()
  expect(screen.getByText('Opening hours unknown')).toBeInTheDocument()
  expect(screen.getByText('Cost unknown')).toBeInTheDocument()
  expect(screen.getByText('Estimated USD 18.00 · per person')).toBeInTheDocument()
  expect(screen.getByText('Free · whole group')).toBeInTheDocument()
  expect(screen.getByText('Known subtotal')).toBeInTheDocument()
  expect(screen.queryByText('Budget less known costs')).not.toBeInTheDocument()
  expect(screen.getAllByText(/Estimated walk/)).toHaveLength(2)
  fireEvent.click(screen.getByRole('button', { name: /Day 2/ }))
  expect(screen.getByRole('heading', { name: 'Paper Harbor gallery' })).toBeInTheDocument()
  const ack = screen.getByRole('checkbox', { name: /reviewed the planning notes/ })
  expect(ack).not.toBeChecked()
  const save = screen.getByRole('button', { name: 'Save itinerary' })
  expect(save).toBeDisabled()
  fireEvent.click(ack)
  fireEvent.click(save)
  fireEvent.click(save)
  expect(screen.getByRole('status')).toHaveTextContent('Saving itinerary')
  expect(onAccepted).not.toHaveBeenCalled()
  expect(fetchMock).toHaveBeenCalledTimes(3)
  await act(async () => { pending.resolve(Response.json(saved)) })
  expect(screen.getByRole('heading', { name: 'Saved itinerary' })).toHaveFocus()
  expect(onAccepted).toHaveBeenCalledExactlyOnceWith(saved)
  view.unmount()
  renderSection()
  expect(await screen.findByRole('heading', { name: 'Saved itinerary' })).toBeInTheDocument()
  expect(screen.getByText('Attribution: Fictional review fixture')).toBeInTheDocument()
  expect(fetchMock.mock.lastCall?.[1]?.method).toBe('GET')
})

test('shows inference from the response only and renders provider content as plain text', async () => {
  const preview = currentReviewedFixture()
  const sourceText = '<script>should not run</script> javascript:alert(1)'
  const { expires_at, ...schedule } = preview
  fetchMock.mockResolvedValueOnce(Response.json({
    ...schedule, state: 'saved', saved_at: expires_at,
    model_mode: 'live', provider: 'groq', model: 'openai/gpt-oss-20b',
    attribution: sourceText,
  }))
  const { container } = renderSection()
  expect(await screen.findByText(/live AI \(Groq\)/)).toBeInTheDocument()
  expect(screen.getByText(`Attribution: ${sourceText}`)).toBeInTheDocument()
  expect(container.querySelector('script')).toBeNull()
  expect(screen.queryByRole('link')).not.toBeInTheDocument()
  expect(screen.queryByRole('combobox')).not.toBeInTheDocument()
  expect(fetchMock).toHaveBeenCalledTimes(1)
})

test('resets acknowledgement for a new preview and keeps a blocked reviewed plan readable', async () => {
  const preview = currentReviewedFixture()
  const missingRoute = {
    mode: 'walking', status: 'unavailable', duration_seconds: null, buffer_seconds: 900,
    classification: null, source_version: null, observed_at: null,
  }
  const day = preview.days[0]
  const blocked = {
    ...preview, generation_id: OTHER_TRIP_ID,
    days: [{ ...day, activities: day.activities.map((stop, index) =>
      index === 1 ? { ...stop, travel_from_previous: missingRoute } : stop) }, ...preview.days.slice(1)],
    validation: {
      ...preview.validation, save_eligible: false, acknowledgement_required: false,
      coverage: preview.validation.coverage.map((check) =>
        check.category === 'travel' ? { ...check, status: 'unverified' } : check),
      issues: [...preview.validation.issues, {
        code: 'ROUTE_UNVERIFIED', severity: 'warning', activity_ids: [day.activities[1].id], message: 'Missing route',
      }],
    },
  }
  fetchMock.mockResolvedValueOnce(errorResponse('ITINERARY_NOT_FOUND', 404))
    .mockResolvedValueOnce(Response.json(preview))
    .mockResolvedValueOnce(Response.json({ ...preview, generation_id: TRIP_ID }))
    .mockResolvedValueOnce(Response.json(blocked))
  renderSection()
  fireEvent.click(await screen.findByRole('button', { name: 'Generate itinerary' }))
  fireEvent.click(await screen.findByRole('checkbox'))
  fireEvent.click(screen.getByRole('button', { name: 'Generate a new preview' }))
  await screen.findByRole('button', { name: 'Save itinerary' })
  expect(screen.getByRole('checkbox')).not.toBeChecked()
  expect(screen.getByRole('button', { name: 'Save itinerary' })).toBeDisabled()
  fireEvent.click(screen.getByRole('button', { name: 'Generate a new preview' }))
  expect(await screen.findByText(/Walking evidence unavailable/)).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Juniper Print Studio' })).toBeInTheDocument()
  expect(screen.getByText(/cannot be saved because/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Save itinerary' })).not.toBeInTheDocument()
})

test('explains budget rejection without replacing the saved itinerary', async () => {
  fetchMock.mockResolvedValueOnce(Response.json(savedFixture(1)))
    .mockResolvedValueOnce(errorResponse('BUDGET_EXCEEDED', 422))
  renderSection()
  fireEvent.click(await screen.findByRole('button', { name: 'Generate replacement preview' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Confirmed costs exceed the trip budget')
  expect(screen.getByRole('heading', { name: 'Saved itinerary' })).toBeInTheDocument()
  expect(fetchMock).toHaveBeenCalledTimes(2)
})

test('keeps a preview readable but removes its save control when the trip version advances', async () => {
  fetchMock.mockResolvedValueOnce(errorResponse('ITINERARY_NOT_FOUND', 404))
    .mockResolvedValueOnce(Response.json(currentReviewedFixture()))
  const view = renderSection()
  fireEvent.click(await screen.findByRole('button', { name: 'Generate itinerary' }))
  fireEvent.click(await screen.findByRole('checkbox'))
  expect(screen.getByRole('button', { name: 'Save itinerary' })).toBeEnabled()
  view.rerender(<ItinerarySection trip={{ ...trip, version: 2 }} onAccepted={onAccepted}
    onReloadTrip={onReloadTrip} onCheckAccount={onCheckAccount} />)
  expect(screen.getByText('This trip changed after the preview was generated. Generate a new preview to save a plan.')).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Lantern Market tasting' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Save itinerary' })).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Generate a new preview' })).toBeEnabled()
  expect(fetchMock).toHaveBeenCalledTimes(2)
})

function manualSave(version: number, stops: { title: string; locked?: boolean; date?: string }[]) {
  const base = previewFixture()
  const date = stops[0]?.date ?? '2030-01-01'
  const activities = stops.map((stop, index) => ({
    ...base.days[0].activities[0], id: index ? GENERATION_ID : REQUEST_KEY,
    title: stop.title, starts_at: `${date}T${15 + 2 * index}:00:00Z`,
    ends_at: `${date}T${16 + 2 * index}:00:00Z`,
    origin: 'user_entered', locked: stop.locked ?? false, source: null, hours_status: 'unknown',
    estimated_cost_minor: 0, cost_basis: 'group', cost_certainty: 'user',
    travel_from_previous: index ? { status: 'unavailable', mode: 'walking', duration_seconds: null, buffer_seconds: 900 } : null,
  }))
  const issues = activities.map((item) => ({
    code: 'HOURS_UNKNOWN', severity: 'warning', activity_ids: [item.id], message: 'Opening hours unknown.',
  }))
  if (activities.length > 1) issues.push({
    code: 'ROUTE_UNVERIFIED', severity: 'warning', activity_ids: [activities[1].id], message: 'Travel unknown.',
  })
  return {
    ...base, trip_version: version, state: 'saved', data_mode: 'manual',
    historical_generation: { data_mode: 'synthetic', model_mode: 'mock', saved_at: '2030-01-01T12:00:00Z' },
    days: [{ ...base.days[0], date, activities }],
    budget: { ...base.budget, unknown_cost_count: 0, user_group_minor: 0 },
    validation: {
      status: activities.length ? 'UNVERIFIED' : 'FEASIBLE', issues,
      coverage: base.validation.coverage.map(({ category }) => ({
        category, status: category === 'hours' && activities.length || category === 'travel' && activities.length > 1
          ? 'unverified' : category === 'budget' || category === 'temporal' && activities.length || category === 'overlap' && activities.length > 1
            ? 'passed' : 'not_applicable',
      })),
    },
  }
}

function renderEditor() {
  return render(<ItinerarySection trip={{ ...trip, timezone: 'America/New_York', start_date: '2030-01-01', end_date: '2030-01-02' }}
    onAccepted={onAccepted} onReloadTrip={onReloadTrip} onCheckAccount={onCheckAccount} />)
}

function mutationResult(version: number, stops: Parameters<typeof manualSave>[1]) {
  return Response.json({ applied_version: version, replayed: false, itinerary: manualSave(version, stops) })
}

function lastPayload() {
  return JSON.parse(String(fetchMock.mock.lastCall?.[1]?.body))
}

function field(label: string | RegExp, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } })
}

test('adds a zero-cost activity to an empty saved day and waits for canonical confirmation', async () => {
  const pending = deferred<Response>()
  fetchMock.mockResolvedValueOnce(Response.json(manualSave(1, []))).mockReturnValueOnce(pending.promise)
  renderEditor()
  fireEvent.click(await screen.findByRole('button', { name: 'Add activity' }))
  expect(screen.getByRole('heading', { name: 'Saved itinerary' })).toBeInTheDocument()
  expect(screen.queryByText('No saved itinerary yet')).not.toBeInTheDocument()
  field('Activity name', 'Market')
  field('Start time', '10:00')
  field('End time', '11:00')
  field(/^Cost \(/, '0')
  field('Cost basis', 'group')
  fireEvent.click(screen.getByRole('button', { name: 'Review change' }))
  const save = screen.getByRole('button', { name: 'Save change' })
  fireEvent.click(save)
  fireEvent.click(save)
  expect(fetchMock).toHaveBeenCalledTimes(2)
  expect(lastPayload()).toMatchObject({
    base_version: 1,
    operation: {
      type: 'add_activity', date: '2030-01-01', title: 'Market',
      start_time: '10:00', end_time: '11:00', cost: { amount_minor: 0, basis: 'group' },
    },
  })
  expect(screen.queryByRole('heading', { name: 'Market' })).not.toBeInTheDocument()
  expect(screen.getByRole('status')).toHaveTextContent('Saving itinerary change')
  await act(async () => { pending.resolve(mutationResult(2, [{ title: 'Market' }])) })
  expect(await screen.findByRole('heading', { name: 'Market' })).toBeInTheDocument()
  expect(screen.getByText(/USD 0.00 · user-provided · whole group/)).toBeInTheDocument()
  expect(screen.getByText('Confirmed and user-provided costs')).toBeInTheDocument()
  expect(onAccepted).toHaveBeenCalledOnce()
})

test('submits detail and local-time changes separately, preserving the stable ID', async () => {
  fetchMock.mockResolvedValueOnce(Response.json(manualSave(1, [{ title: 'Market' }])))
    .mockResolvedValueOnce(mutationResult(2, [{ title: 'Gallery' }]))
    .mockResolvedValueOnce(mutationResult(3, [{ title: 'Gallery', date: '2030-01-02' }]))
  renderEditor()
  fireEvent.click(await screen.findByRole('button', { name: 'Edit Market' }))
  field('Activity name', 'Gallery')
  fireEvent.click(screen.getByRole('button', { name: 'Review change' }))
  fireEvent.click(screen.getByRole('button', { name: 'Save change' }))
  expect(await screen.findByRole('heading', { name: 'Gallery' })).toBeInTheDocument()
  expect(lastPayload().operation).toEqual({
    type: 'edit_activity', activity_id: REQUEST_KEY, changes: { title: 'Gallery' },
  })
  fireEvent.click(screen.getByRole('button', { name: 'Move Gallery' }))
  expect(screen.getByLabelText('Start time')).toHaveValue('10:00')
  field('Date', '2030-01-02')
  fireEvent.click(screen.getByRole('button', { name: 'Review change' }))
  fireEvent.click(screen.getByRole('button', { name: 'Save change' }))
  expect(await screen.findByText('Jan 2, 2030')).toBeInTheDocument()
  expect(lastPayload()).toEqual({
    base_version: 2, operation: {
      type: 'move_activity', activity_id: REQUEST_KEY, date: '2030-01-02', start_time: '10:00', end_time: '11:00',
    },
  })
})

test('locks separately, blocks activity edits, unlocks, then confirms final removal', async () => {
  fetchMock.mockResolvedValueOnce(Response.json(manualSave(1, [{ title: 'Market' }])))
    .mockResolvedValueOnce(mutationResult(2, [{ title: 'Market', locked: true }]))
    .mockResolvedValueOnce(mutationResult(3, [{ title: 'Market' }]))
    .mockResolvedValueOnce(mutationResult(4, []))
  renderEditor()
  fireEvent.click(await screen.findByRole('button', { name: 'Lock Market' }))
  fireEvent.click(screen.getByRole('button', { name: 'Lock activity' }))
  const unlock = await screen.findByRole('button', { name: 'Unlock Market' })
  expect(screen.getByText(/Unlock to edit, move, or remove/)).toBeInTheDocument()
  for (const action of ['Edit', 'Move', 'Remove']) {
    expect(screen.getByRole('button', { name: `${action} Market` })).toBeDisabled()
  }
  fireEvent.click(unlock)
  fireEvent.click(screen.getByRole('button', { name: 'Unlock activity' }))
  const remove = await screen.findByRole('button', { name: 'Remove Market' })
  expect(remove).toBeEnabled()
  expect(lastPayload().operation).toEqual({ type: 'set_activity_lock', activity_id: REQUEST_KEY, locked: false })
  fireEvent.click(remove)
  expect(screen.getByText(/removes the final activity/)).toBeInTheDocument()
  expect(fetchMock).toHaveBeenCalledTimes(3)
  fireEvent.click(screen.getByRole('button', { name: 'Remove activity' }))
  expect(await screen.findByText('No activities on this day.')).toBeInTheDocument()
  expect(lastPayload().operation).toEqual({ type: 'remove_activity', activity_id: REQUEST_KEY, confirm_empty_itinerary: true })
  expect(screen.getByRole('button', { name: 'Add activity' })).toBeEnabled()
})

test('requires warning acknowledgement and retries with a fresh idempotency key', async () => {
  fetchMock.mockResolvedValueOnce(Response.json(manualSave(1, [{ title: 'Market' }])))
    .mockResolvedValueOnce(errorResponse('ACKNOWLEDGEMENT_REQUIRED', 409, {
      base_version: 1, acknowledgement_token: 'a'.repeat(64),
      findings: [{ code: 'HOURS_UNKNOWN', date: '2030-01-01', activity_ids: [REQUEST_KEY], includes_new_activity: false }],
    }))
    .mockResolvedValueOnce(mutationResult(2, [{ title: 'Gallery' }]))
  renderEditor()
  fireEvent.click(await screen.findByRole('button', { name: 'Edit Market' }))
  field('Activity name', 'Gallery')
  fireEvent.click(screen.getByRole('button', { name: 'Review change' }))
  fireEvent.click(screen.getByRole('button', { name: 'Save change' }))
  const acknowledge = await screen.findByRole('button', { name: 'Acknowledge and save' })
  expect(screen.getByRole('heading', { name: 'Market' })).toBeInTheDocument()
  expect(fetchMock).toHaveBeenCalledTimes(2)
  fireEvent.click(acknowledge)
  expect(await screen.findByRole('heading', { name: 'Gallery' })).toBeInTheDocument()
  expect(lastPayload().acknowledgement_token).toBe('a'.repeat(64))
  expect(new Headers(fetchMock.mock.calls[2][1]?.headers).get('Idempotency-Key'))
    .not.toBe(new Headers(fetchMock.mock.calls[1][1]?.headers).get('Idempotency-Key'))
})

test('reloads a stale edit without losing it or automatically sending it again', async () => {
  fetchMock.mockResolvedValueOnce(Response.json(manualSave(1, [{ title: 'Market' }])))
    .mockResolvedValueOnce(errorResponse('VERSION_CONFLICT', 409, { current_version: 2 }))
    .mockResolvedValueOnce(Response.json(manualSave(2, [{ title: 'Newer market' }])))
    .mockResolvedValueOnce(mutationResult(3, [{ title: 'Gallery' }]))
  renderEditor()
  fireEvent.click(await screen.findByRole('button', { name: 'Edit Market' }))
  field('Activity name', 'Gallery')
  fireEvent.click(screen.getByRole('button', { name: 'Review change' }))
  fireEvent.click(screen.getByRole('button', { name: 'Save change' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Reload saved itinerary' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Review change again' }))
  expect(screen.getByRole('heading', { name: 'Newer market' })).toBeInTheDocument()
  expect(onReloadTrip).not.toHaveBeenCalled()
  expect(fetchMock).toHaveBeenCalledTimes(3)
  fireEvent.click(screen.getByRole('button', { name: 'Save change' }))
  expect(await screen.findByRole('heading', { name: 'Gallery' })).toBeInTheDocument()
  expect(lastPayload()).toEqual({
    base_version: 2, operation: { type: 'edit_activity', activity_id: REQUEST_KEY, changes: { title: 'Gallery' } },
  })
})

test('shows cost changes and retains form values while invalidating an earlier warning token', async () => {
  fetchMock.mockResolvedValueOnce(Response.json(manualSave(1, [{ title: 'Market' }])))
    .mockResolvedValueOnce(errorResponse('ACKNOWLEDGEMENT_REQUIRED', 409, {
      base_version: 1, acknowledgement_token: 'a'.repeat(64),
      findings: [{ code: 'HOURS_UNKNOWN', date: '2030-01-01', activity_ids: [REQUEST_KEY], includes_new_activity: false }],
    }))
    .mockResolvedValueOnce(mutationResult(2, [{ title: 'Updated market' }]))
  renderEditor()
  fireEvent.click(await screen.findByRole('button', { name: 'Edit Market' }))
  field('Activity name', 'Gallery')
  field(/^Cost \(/, '25.50')
  field('Cost basis', 'per_person')
  fireEvent.click(screen.getByRole('button', { name: 'Review change' }))
  expect(screen.getByText(/USD 25.50 · per person/)).toBeInTheDocument()
  expect(screen.getByText(/USD 0.00 · whole group/)).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Save change' }))
  expect(await screen.findByRole('heading', { name: 'Review planning warnings' })).toHaveFocus()
  fireEvent.click(screen.getByRole('button', { name: 'Change details' }))
  expect(screen.getByLabelText('Activity name')).toHaveValue('Gallery')
  expect(screen.getByLabelText(/^Cost \(/)).toHaveValue('25.50')
  expect(screen.getByRole('heading', { name: 'Edit Market' })).toHaveFocus()
  field('Activity name', 'Updated market')
  fireEvent.click(screen.getByRole('button', { name: 'Review change' }))
  expect(screen.queryByRole('button', { name: 'Acknowledge and save' })).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Save change' }))
  expect(await screen.findByRole('heading', { name: 'Updated market' })).toBeInTheDocument()
  expect(lastPayload().acknowledgement_token).toBeUndefined()
})

test.each([{ stops: [] }, { stops: [{ title: 'Market', locked: true }] }])(
  'does not let a stale edit reapply to an unavailable activity (%j)',
  async ({ stops }) => {
    fetchMock.mockResolvedValueOnce(Response.json(manualSave(1, [{ title: 'Market' }])))
      .mockResolvedValueOnce(errorResponse('VERSION_CONFLICT', 409, { current_version: 2 }))
      .mockResolvedValueOnce(Response.json(manualSave(2, stops)))
    renderEditor()
    fireEvent.click(await screen.findByRole('button', { name: 'Edit Market' }))
    field('Activity name', 'Gallery')
    fireEvent.click(screen.getByRole('button', { name: 'Review change' }))
    fireEvent.click(screen.getByRole('button', { name: 'Save change' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Reload saved itinerary' }))
    expect(await screen.findByText(stops.length ? /now locked/ : /no longer in the saved itinerary/)).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Review change again' })).not.toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(3)
  },
)

test('a removal that becomes final on reload needs a new explicit confirmation', async () => {
  fetchMock.mockResolvedValueOnce(Response.json(manualSave(1, [{ title: 'Market' }, { title: 'Museum' }])))
    .mockResolvedValueOnce(errorResponse('VERSION_CONFLICT', 409, { current_version: 2 }))
    .mockResolvedValueOnce(Response.json(manualSave(2, [{ title: 'Market' }])))
    .mockResolvedValueOnce(mutationResult(3, []))
  renderEditor()
  fireEvent.click(await screen.findByRole('button', { name: 'Remove Market' }))
  expect(screen.queryByText(/removes the final activity/)).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Remove activity' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Reload saved itinerary' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Review change again' }))
  expect(screen.getByText(/removes the final activity/)).toBeInTheDocument()
  expect(fetchMock).toHaveBeenCalledTimes(3)
  fireEvent.click(screen.getByRole('button', { name: 'Remove activity' }))
  expect(await screen.findByText('No activities on this day.')).toBeInTheDocument()
  expect(lastPayload().operation.confirm_empty_itinerary).toBe(true)
  expect(screen.getByRole('heading', { name: 'Saved itinerary' })).toHaveFocus()
})

test('retries an ambiguous edit with the same key and payload and returns focus to its trigger', async () => {
  fetchMock.mockResolvedValueOnce(Response.json(manualSave(1, [{ title: 'Market' }])))
    .mockRejectedValueOnce(new TypeError('Offline'))
    .mockResolvedValueOnce(mutationResult(2, [{ title: 'Gallery' }]))
  renderEditor()
  fireEvent.click(await screen.findByRole('button', { name: 'Edit Market' }))
  field('Activity name', 'Gallery')
  fireEvent.click(screen.getByRole('button', { name: 'Review change' }))
  fireEvent.click(screen.getByRole('button', { name: 'Save change' }))
  const retry = await screen.findByRole('button', { name: 'Retry the same change' })
  expect(screen.getByText(/couldn’t confirm whether the change was saved/)).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Market' })).toBeInTheDocument()
  fireEvent.click(retry)
  expect(await screen.findByRole('button', { name: 'Edit Gallery' })).toHaveFocus()
  expect(fetchMock.mock.calls[2][1]?.body).toBe(fetchMock.mock.calls[1][1]?.body)
  expect(fetchMock.mock.calls[2][1]?.headers).toEqual(fetchMock.mock.calls[1][1]?.headers)
})

test('explains a known conflict and restores trigger focus on cancel', async () => {
  fetchMock.mockResolvedValueOnce(Response.json(manualSave(1, [{ title: 'Market' }])))
    .mockResolvedValueOnce(errorResponse('ITINERARY_INFEASIBLE', 422, { conflict: 'ACTIVITY_OVERLAP' }))
  renderEditor()
  const move = await screen.findByRole('button', { name: 'Move Market' })
  fireEvent.click(move)
  field('Start time', '12:00')
  field('End time', '13:00')
  fireEvent.click(screen.getByRole('button', { name: 'Review change' }))
  expect(screen.getByText(/10:00–11:00/)).toBeInTheDocument()
  expect(screen.getByText(/12:00–13:00/)).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Save change' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('overlaps another activity')
  fireEvent.click(screen.getByRole('button', { name: 'Change details' }))
  expect(screen.getByLabelText('Start time')).toHaveValue('12:00')
  fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(move).toHaveFocus()
})

test('hides itinerary content and focuses the session error when authentication expires during edit', async () => {
  fetchMock.mockResolvedValueOnce(Response.json(manualSave(1, [{ title: 'Market' }])))
    .mockResolvedValueOnce(errorResponse('AUTHENTICATION_REQUIRED', 401))
  renderEditor()
  fireEvent.click(await screen.findByRole('button', { name: 'Edit Market' }))
  field('Activity name', 'Gallery')
  fireEvent.click(screen.getByRole('button', { name: 'Review change' }))
  fireEvent.click(screen.getByRole('button', { name: 'Save change' }))
  expect(await screen.findByRole('alert')).toHaveFocus()
  expect(screen.queryByRole('heading', { name: 'Market' })).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Recheck sign-in' }))
  expect(onCheckAccount).toHaveBeenCalledOnce()
})

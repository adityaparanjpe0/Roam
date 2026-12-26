import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { deferred } from '../../test/deferred'
import { CSRF, errorResponse, multiDayPreview, OTHER_TRIP_ID, previewFixture, reviewedFixture, savedFixture, TRIP_ID } from '../../test/itineraryFixtures'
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

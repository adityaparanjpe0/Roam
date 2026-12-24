import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { deferred } from '../../test/deferred'
import { CSRF, errorResponse, multiDayPreview, previewFixture, savedFixture, TRIP_ID } from '../../test/itineraryFixtures'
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
  expect(screen.getByText('Synthetic demonstration.')).toBeInTheDocument()
  const generate = screen.getByRole('button', { name: 'Generate itinerary' })
  fireEvent.click(generate)
  fireEvent.click(generate)
  expect(generate).toBeDisabled()
  expect(screen.getByRole('status')).toHaveTextContent('Generating a demo preview')
  expect(fetchMock).toHaveBeenCalledTimes(2)
  await act(async () => { pending.resolve(Response.json(preview)) })
  expect(screen.getByRole('heading', { name: 'Unsaved preview' })).toHaveFocus()
  expect(screen.getByText('Partially verified')).toBeInTheDocument()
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

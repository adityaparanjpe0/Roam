import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import type { ItineraryActivity } from '../../api/itineraries'
import type { ManualOperation } from '../../api/manualItinerary'
import type { TripResponse } from '../../api/trips'
import { formatTripLocalTime } from './tripFormatting'

export type EditFormSelection =
  | { kind: 'add'; date: string }
  | { kind: 'edit' | 'move'; date: string; activity: ItineraryActivity }

const CATEGORIES = ['sightseeing', 'food', 'culture', 'outdoors', 'shopping', 'other'] as const

export default function ItineraryEditForm({ selection, trip, active, onReview, onCancel }: {
  selection: EditFormSelection
  trip: TripResponse
  active: boolean
  onReview: (operation: ManualOperation) => void
  onCancel: () => void
}) {
  const stop = selection.kind === 'add' ? null : selection.activity
  const scheduling = selection.kind !== 'edit'
  const details = selection.kind !== 'move'
  const amount = stop?.estimated_cost_minor == null ? '' : (stop.estimated_cost_minor / 100).toFixed(2)
  const basis = stop?.cost_basis ?? (stop ? '' : 'per_person')
  const heading = useRef<HTMLHeadingElement>(null)
  const errorMessage = useRef<HTMLParagraphElement>(null)
  const [error, setError] = useState('')
  useEffect(() => { if (active) heading.current?.focus() }, [active])
  useEffect(() => { if (active && error) errorMessage.current?.focus() }, [active, error])

  function review(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    const values = new FormData(event.currentTarget)
    const value = (key: string) => String(values.get(key) ?? '').trim()
    const date = value('date')
    const start_time = value('start')
    const end_time = value('end')
    if (scheduling && start_time >= end_time) {
      setError('End time must be after start time on the same day.')
      return
    }
    if (selection.kind === 'move') {
      onReview({ type: 'move_activity', activity_id: selection.activity.id, date, start_time, end_time })
      return
    }
    const title = value('title')
    const category = CATEGORIES.find((item) => item === value('category'))
    if (!title || !category) {
      setError('Enter an activity name and category.')
      return
    }
    const location_label = value('location') || null
    const enteredAmount = value('cost')
    const enteredBasis = value('basis')
    const [whole, fraction = ''] = enteredAmount.split('.')
    const minor = Number(whole + fraction.padEnd(2, '0'))
    const costChanged = enteredAmount ? minor !== stop?.estimated_cost_minor || enteredBasis !== basis : amount !== ''
    if (enteredAmount && (
      !/^\d+(?:\.\d{1,2})?$/.test(enteredAmount) || minor > 100_000_000
      || (costChanged && enteredBasis !== 'group' && enteredBasis !== 'per_person')
    )) {
      setError('Enter a cost between 0 and 1,000,000 with up to two decimal places, and select a cost basis.')
      return
    }
    const cost = enteredAmount && (enteredBasis === 'group' || enteredBasis === 'per_person')
      ? { amount_minor: minor, basis: enteredBasis } as const : null
    if (selection.kind === 'add') {
      onReview({ type: 'add_activity', title, category, date, start_time, end_time, location_label, cost })
      return
    }
    const activity = selection.activity
    const changes = {
      ...(title !== activity.title && { title }),
      ...(category !== activity.category && { category }),
      ...(location_label !== activity.location_label && { location_label }),
      ...(costChanged && { cost }),
    }
    if (!Object.keys(changes).length) {
      setError('Change at least one detail before continuing.')
      return
    }
    onReview({ type: 'edit_activity', activity_id: activity.id, changes })
  }

  return <form hidden={!active} className="itinerary-edit-panel" onSubmit={review}>
    <h4 ref={heading} tabIndex={-1}>{selection.kind === 'add' ? 'Add activity'
      : selection.kind === 'move' ? `Move ${stop?.title}` : `Edit ${stop?.title}`}</h4>
    <div className="itinerary-edit-fields">
      {details && <>
        <label>Activity name<input name="title" defaultValue={stop?.title} maxLength={120} required /></label>
        <label>Category<select name="category" defaultValue={stop?.category ?? 'other'}>
          {CATEGORIES.map((item) => <option key={item} value={item}>{item[0].toUpperCase() + item.slice(1)}</option>)}
        </select></label>
        <label>Location (optional)<input name="location" defaultValue={stop?.location_label ?? ''} maxLength={200} /></label>
        <label>Cost ({trip.currency}, optional)<input name="cost" inputMode="decimal" defaultValue={amount} maxLength={10} /></label>
        <label>Cost basis<select name="basis" defaultValue={basis}>
          <option value="">Not specified</option><option value="per_person">Per person</option><option value="group">Whole group</option>
        </select></label>
      </>}
      {scheduling && <>
        <label>Date<input type="date" name="date" required min={trip.start_date} max={trip.end_date} defaultValue={selection.date} /></label>
        <label>Start time<input name="start" type="time" required defaultValue={stop ? formatTripLocalTime(stop.starts_at, trip.timezone) : ''} /></label>
        <label>End time<input name="end" type="time" required defaultValue={stop ? formatTripLocalTime(stop.ends_at, trip.timezone) : ''} /></label>
      </>}
    </div>
    {scheduling && <p className="itinerary-muted">Local time: {trip.timezone}</p>}
    {error && <p ref={errorMessage} tabIndex={-1} role="alert" className="itinerary-review-note">{error}</p>}
    <div className="itinerary-edit-actions">
      <button className="itinerary-button itinerary-primary" type="submit">Review change</button>
      <button className="itinerary-button itinerary-secondary" type="button" onClick={onCancel}>Cancel</button>
    </div>
  </form>
}

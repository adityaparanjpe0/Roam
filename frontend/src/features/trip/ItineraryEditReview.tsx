import { useEffect, useRef } from 'react'
import type { ItineraryActivity } from '../../api/itineraries'
import type { useItinerary } from './useItinerary'
import { formatTripDate } from './tripFormatting'

const FINDINGS: Record<string, string> = {
  ROUTE_UNVERIFIED: 'Travel time could not be verified.',
  HOURS_UNKNOWN: 'Opening hours could not be verified.',
  SOURCE_STALE: 'Some evidence is no longer current.',
}

export default function ItineraryEditReview({ lifecycle, onCancel, onChangeDetails }: {
  lifecycle: ReturnType<typeof useItinerary>
  onCancel: () => void
  onChangeDetails?: () => void
}) {
  const { edit, activity, submitEdit, retryEdit, reload, reapplyEdit } = lifecycle
  const heading = useRef<HTMLHeadingElement>(null)
  const status = edit.status
  useEffect(() => { heading.current?.focus() }, [status])
  if (!('operation' in edit)) return null

  const { operation } = edit
  const busy = activity !== 'idle'
  const removal = operation.type === 'remove_activity'
  const final = removal && operation.confirm_empty_itinerary
  const lock = operation.type === 'set_activity_lock'
  const confirm = removal ? 'Remove activity' : lock
    ? (operation.locked ? 'Lock activity' : 'Unlock activity') : 'Save change'
  const stop = operation.type !== 'add_activity' && lifecycle.saved.status === 'saved'
    ? lifecycle.saved.itinerary.days.flatMap<ItineraryActivity>((day) => day.activities)
      .find((activity) => activity.id === operation.activity_id) : undefined
  const title = operation.type === 'add_activity' ? operation.title : stop?.title
  const changesPlace = operation.type === 'edit_activity' && stop
    && (!('origin' in stop) || stop.origin !== 'user_entered')
    && (operation.changes.title !== undefined || operation.changes.category !== undefined
      || operation.changes.location_label !== undefined)

  return <section className="itinerary-edit-panel" aria-label="Review itinerary change">
    <h4 ref={heading} tabIndex={-1}>{edit.status === 'acknowledgement' ? 'Review planning warnings'
      : removal ? 'Remove this activity?' : lock ? `${operation.locked ? 'Lock' : 'Unlock'} this activity?` : 'Save this itinerary change?'}</h4>
    {title && <p><strong>{title}</strong>{'date' in operation &&
      <> · {formatTripDate(operation.date)}, {operation.start_time}–{operation.end_time} local time</>}</p>}
    {removal && <p>{final ? 'This removes the final activity. Your saved itinerary will remain, but it will be empty.'
      : 'This removes the activity from your saved itinerary.'}</p>}
    {lock && <p>{operation.locked ? 'This activity must be unlocked before it can be edited, moved, or removed.'
      : 'Unlocking will allow changes to this activity. Its current details will stay the same.'}</p>}
    {changesPlace && <p>Changing these details makes this a manual activity. Previous place evidence may no longer apply.</p>}
    {'error' in edit && <p role="alert">{edit.error.message}</p>}
    {edit.status === 'acknowledgement' && <ul>
      {edit.details.findings.map((finding, index) => <li key={index}>
        {formatTripDate(finding.date)}: {FINDINGS[finding.code] ?? 'Some details could not be verified.'}
      </li>)}
    </ul>}
    <div className="itinerary-edit-actions">
      {edit.status === 'ambiguous'
        ? <button type="button" className="itinerary-button itinerary-primary" disabled={busy} onClick={() => { void retryEdit() }}>Retry the same change</button>
        : edit.status === 'conflict'
          ? <button type="button" className="itinerary-button itinerary-primary" disabled={busy}
            onClick={edit.reloaded ? reapplyEdit : reload}>
            {edit.reloaded ? 'Review change again' : 'Reload saved itinerary'}
          </button>
          : <button type="button" className="itinerary-button itinerary-primary" disabled={busy}
            onClick={() => { void submitEdit(edit.status === 'acknowledgement') }}>
            {edit.status === 'acknowledgement' ? 'Acknowledge and save' : busy ? 'Saving change…' : confirm}
          </button>}
      {onChangeDetails && (edit.status === 'draft' || edit.status === 'failure' || edit.status === 'acknowledgement') &&
        <button type="button" className="itinerary-button itinerary-secondary" disabled={busy} onClick={onChangeDetails}>Change details</button>}
      {edit.status !== 'ambiguous' && <button type="button" className="itinerary-button itinerary-secondary" disabled={busy} onClick={onCancel}>Cancel</button>}
    </div>
  </section>
}

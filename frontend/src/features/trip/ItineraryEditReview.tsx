import { useEffect, useRef } from 'react'
import type { useItinerary } from './useItinerary'
import { formatTripBudget, formatTripDate, formatTripLocalTime } from './tripFormatting'

const FINDINGS: Record<string, string> = {
  ROUTE_UNVERIFIED: 'Travel time could not be verified.',
  HOURS_UNKNOWN: 'Opening hours could not be verified.',
  SOURCE_STALE: 'Some evidence is no longer current.',
}

const CONFLICTS: ReadonlyMap<string, string> = new Map([
  ['ACTIVITY_OVERLAP', 'This time overlaps another activity. Choose a different time.'],
  ['INSUFFICIENT_TRAVEL_TIME', 'There is not enough time to travel between these activities. Leave a larger gap.'],
  ['PLACE_CLOSED', 'This activity falls outside known opening hours. Choose a different time.'],
  ['BUDGET_EXCEEDED', 'This change exceeds the trip budget. Review the cost before saving.'],
  ['ESTIMATED_BUDGET_EXCEEDED', 'Known costs including estimates exceed the trip budget. Review the cost before saving.'],
])

function costLabel(amount: number | null, basis: string | null, currency: string) {
  return amount === null ? 'Cost unknown'
    : `${formatTripBudget(amount, currency)} · ${basis === 'group' ? 'whole group' : basis === 'per_person' ? 'per person' : 'basis unknown'}`
}

export default function ItineraryEditReview({ lifecycle, onCancel, onChangeDetails, onCheckAccount }: {
  lifecycle: ReturnType<typeof useItinerary>
  onCancel: () => void
  onChangeDetails?: () => void
  onCheckAccount: () => void
}) {
  const { edit, activity, submitEdit, retryEdit, reload, reapplyEdit } = lifecycle
  const heading = useRef<HTMLHeadingElement>(null)
  const status = edit.status
  useEffect(() => { if (status !== 'submitting') heading.current?.focus() }, [status])
  if (!('operation' in edit)) return null

  const { operation } = edit
  const busy = activity !== 'idle'
  const removal = operation.type === 'remove_activity'
  const final = removal && operation.confirm_empty_itinerary
  const lock = operation.type === 'set_activity_lock'
  const confirm = removal ? 'Remove activity' : lock
    ? (operation.locked ? 'Lock activity' : 'Unlock activity') : 'Save change'
  const saved = lifecycle.saved.status === 'saved' ? lifecycle.saved.itinerary : undefined
  const target = operation.type !== 'add_activity' ? operation.activity_id : undefined
  const day = saved?.days.find((day) => day.activities.some((activity) => activity.id === target))
  const stop = day?.activities.find((activity) => activity.id === target)
  const title = operation.type === 'add_activity' ? operation.title : stop?.title
  const locked = stop && 'locked' in stop && stop.locked
  const blocked = target !== undefined && (!stop || (locked && !lock))
  const error = 'error' in edit ? edit.error : undefined
  const targetRejected = edit.status === 'failure'
    && (error?.code === 'RESOURCE_NOT_FOUND' || error?.code === 'LOCKED_ACTIVITY')
  const changesPlace = operation.type === 'edit_activity' && stop
    && (!('origin' in stop) || stop.origin !== 'user_entered')
    && (operation.changes.title !== undefined || operation.changes.category !== undefined
      || operation.changes.location_label !== undefined)
  const reviewRows: { label: string; before?: string; after: string }[] = []
  if ('date' in operation) {
    const previousTime = stop && day && saved
      ? `${formatTripDate(day.date)}, ${formatTripLocalTime(stop.starts_at, saved.timezone)}–${formatTripLocalTime(stop.ends_at, saved.timezone)}`
      : undefined
    reviewRows.push({ label: 'Local time', before: previousTime, after: `${formatTripDate(operation.date)}, ${operation.start_time}–${operation.end_time}` })
  }
  if (operation.type === 'add_activity') {
    reviewRows.push({ label: 'Category', after: operation.category })
    if (operation.location_label) reviewRows.push({ label: 'Location', after: operation.location_label })
    reviewRows.push({ label: 'Cost', after: costLabel(operation.cost?.amount_minor ?? null, operation.cost?.basis ?? null, saved?.budget.currency ?? 'USD') })
  }
  if (operation.type === 'edit_activity' && stop && saved) {
    const { changes } = operation
    if (changes.title !== undefined) reviewRows.push({ label: 'Name', before: stop.title, after: changes.title })
    if (changes.category !== undefined) reviewRows.push({ label: 'Category', before: stop.category, after: changes.category })
    if (changes.location_label !== undefined) reviewRows.push({
      label: 'Location', before: stop.location_label ?? 'Not specified', after: changes.location_label ?? 'Not specified',
    })
    if (changes.cost !== undefined) reviewRows.push({
      label: 'Cost', before: costLabel(stop.estimated_cost_minor, stop.cost_basis, saved.budget.currency),
      after: costLabel(changes.cost?.amount_minor ?? null, changes.cost?.basis ?? null, saved.budget.currency),
    })
  }

  return <section className="itinerary-edit-panel" aria-label="Review itinerary change">
    <h4 ref={heading} tabIndex={-1}>{edit.status === 'acknowledgement' ? 'Review planning warnings'
      : removal ? 'Remove this activity?' : lock ? `${operation.locked ? 'Lock' : 'Unlock'} this activity?` : 'Save this itinerary change?'}</h4>
    {title && <p><strong>{title}</strong></p>}
    {reviewRows.length > 0 && <dl className="itinerary-edit-changes">
      {reviewRows.map(({ label, before, after }) => <div key={label}>
        <dt>{label}</dt>
        {before !== undefined && <dd><span>Before:</span> {before}</dd>}
        <dd>{before !== undefined && <span>Proposed: </span>}{after}</dd>
      </div>)}
    </dl>}
    {removal && <p>{final ? 'This removes the final activity. Your saved itinerary will remain, but it will be empty.'
      : 'This removes the activity from your saved itinerary.'}</p>}
    {lock && <p>{operation.locked ? 'This activity must be unlocked before it can be edited, moved, or removed.'
      : 'Unlocking will allow changes to this activity. Its current details will stay the same.'}</p>}
    {changesPlace && <p>Changing these details makes this a manual activity. Previous place evidence may no longer apply.</p>}
    {error && <p role="alert">{edit.status === 'conflict'
      ? (edit.reloaded ? 'The saved itinerary is up to date. Review your draft against it before saving.'
        : 'This trip changed. Reload the saved itinerary before reviewing this draft again.')
      : (error.feasibilityConflict && CONFLICTS.get(error.feasibilityConflict)) || error.message}</p>}
    {edit.status === 'ambiguous' && <p>We couldn’t confirm whether the change was saved. Retry this same change rather than submitting a new one.</p>}
    {blocked && (edit.status !== 'conflict' || edit.reloaded) && <p role="status">
      {stop ? 'This activity is now locked. Cancel this change and unlock the activity first.'
        : 'This activity is no longer in the saved itinerary. Cancel this change and choose another activity.'}
    </p>}
    {edit.status === 'acknowledgement' && <ul>
      {edit.details.findings.map((finding, index) => <li key={index}>
        {formatTripDate(finding.date)}: {FINDINGS[finding.code] ?? 'Some details could not be verified.'}
      </li>)}
    </ul>}
    <div className="itinerary-edit-actions">
      {edit.status === 'ambiguous'
        ? <button type="button" className="itinerary-button itinerary-primary" disabled={busy} onClick={() => { void retryEdit() }}>Retry the same change</button>
        : edit.status === 'conflict'
          ? (!edit.reloaded || !blocked) && <button type="button" className="itinerary-button itinerary-primary" disabled={busy}
            onClick={edit.reloaded ? reapplyEdit : reload}>
            {edit.reloaded ? 'Review change again' : 'Reload saved itinerary'}
          </button>
          : error?.code === 'CSRF_FAILED'
            ? <button type="button" className="itinerary-button itinerary-secondary" disabled={busy} onClick={onCheckAccount}>Recheck sign-in</button>
            : targetRejected && !blocked
              ? <button type="button" className="itinerary-button itinerary-secondary" disabled={busy} onClick={reload}>Reload saved itinerary</button>
              : !blocked && <button type="button" className="itinerary-button itinerary-primary" disabled={busy}
            onClick={() => { void submitEdit(edit.status === 'acknowledgement') }}>
            {edit.status === 'acknowledgement' ? 'Acknowledge and save' : busy ? 'Saving change…' : confirm}
          </button>}
      {onChangeDetails && !blocked && (edit.status === 'draft' || edit.status === 'failure' || edit.status === 'acknowledgement') &&
        <button type="button" className="itinerary-button itinerary-secondary" disabled={busy} onClick={onChangeDetails}>Change details</button>}
      {edit.status !== 'ambiguous' && <button type="button" className="itinerary-button itinerary-secondary" disabled={busy} onClick={onCancel}>Cancel</button>}
    </div>
  </section>
}

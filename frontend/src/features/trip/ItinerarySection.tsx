import { useId, useLayoutEffect, useRef, useState } from 'react'
import type { FormEvent, Ref } from 'react'
import type { ItineraryPreview, SavedItinerary } from '../../api/itineraries'
import type { TripResponse } from '../../api/trips'
import ItineraryEditForm from './ItineraryEditForm'
import type { EditFormSelection } from './ItineraryEditForm'
import ItineraryEditReview from './ItineraryEditReview'
import ItineraryPlan from './ItineraryPlan'
import { useItinerary } from './useItinerary'
import './Itinerary.css'

interface Props {
  trip: TripResponse
  onAccepted: (plan: SavedItinerary) => void
  onReloadTrip: () => void
  onCheckAccount: () => void
}

function ReviewActions({ plan, saved, expired, stale, disabled, saving, onAccept }: {
  plan: ItineraryPreview
  saved: boolean
  expired: boolean
  stale: boolean
  disabled: boolean
  saving: boolean
  onAccept: (acknowledge: boolean) => void
}) {
  const [acknowledged, setAcknowledged] = useState(false)
  const requiresAck = plan.validation.acknowledgement_required
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!disabled && !expired && !stale && plan.validation.save_eligible && (!requiresAck || acknowledged)) onAccept(acknowledged)
  }

  if (expired || stale || !plan.validation.save_eligible) return <p className="itinerary-review-note">
    {expired ? 'This preview has expired. Generate a new preview to save a plan.'
      : stale ? 'This trip changed after the preview was generated. Generate a new preview to save a plan.'
      : 'This preview cannot be saved because required planning evidence is missing. You can still review the proposed schedule and planning notes.'}
  </p>

  return <form className="itinerary-review" onSubmit={submit}>
    <h4>{saved ? 'Replace your saved itinerary?' : 'Save this itinerary?'}</h4>
    {saved && <p>Saving this preview replaces your current itinerary.</p>}
    {requiresAck && <label className="itinerary-ack">
      <input type="checkbox" checked={acknowledged} disabled={disabled}
        onChange={(event) => setAcknowledged(event.target.checked)} />
      <span>I’ve reviewed the planning notes and understand what is unverified.</span>
    </label>}
    <button className="itinerary-button itinerary-primary" type="submit" disabled={disabled || (requiresAck && !acknowledged)}>
      {saving ? 'Saving itinerary…' : saved ? 'Replace saved itinerary' : 'Save itinerary'}
    </button>
  </form>
}

function PlanHeader({ headingRef, title, plan, expired, stale }: {
  headingRef: Ref<HTMLHeadingElement>
  title: string
  plan: ItineraryPreview | SavedItinerary
  expired: boolean
  stale: boolean
}) {
  return <header className="itinerary-plan-header">
    <h3 ref={headingRef} tabIndex={-1}>{title}</h3>
    <p className="itinerary-verdict">
      {expired ? 'Preview expired · ' : stale ? 'Trip changed · ' : ''}
      {plan.state === 'preview' && !plan.validation.save_eligible ? 'Cannot be saved'
        : plan.validation.status === 'FEASIBLE'
          ? (plan.data_mode === 'synthetic' ? 'All applicable demo checks passed' : 'Planning checks passed')
          : 'Partially verified'}
    </p>
  </header>
}

export default function ItinerarySection({ trip, onAccepted, onReloadTrip, onCheckAccount }: Props) {
  const [justSaved, setJustSaved] = useState(false)
  const [form, setForm] = useState<{ selection: EditFormSelection; version: number } | null>(null)
  const lifecycle = useItinerary(trip.id, trip.version, handleAccepted, onAccepted)
  const { activity, error, preview, canRetry, retryOperation, edit } = lifecycle
  const saved = lifecycle.saved.status === 'saved' ? lifecycle.saved.itinerary : null
  const [showSavedFor, setShowSavedFor] = useState<string | null>(null)
  const showPreview = preview !== null && preview.itinerary.generation_id !== showSavedFor
  const shown = showPreview ? preview.itinerary : saved
  const expired = showPreview && preview.status === 'expired'
  const stale = showPreview && preview.itinerary.trip_version < trip.version
  const busy = activity !== 'idle'
  const sessionError = error?.code === 'AUTHENTICATION_REQUIRED' || error?.code === 'CSRF_FAILED'
  const versionConflict = error?.code === 'VERSION_CONFLICT'
  const retryingSave = retryOperation === 'accepting'
  const reviewingEdit = 'operation' in edit
  const editing = reviewingEdit || (form !== null && edit.status === 'idle')
  const canEdit = !busy && !canRetry && !editing && !sessionError && !versionConflict
  const canGenerate = lifecycle.saved.status !== 'loading' && lifecycle.saved.status !== 'error'
    && !sessionError && !versionConflict && !retryingSave
  const mainHeading = useRef<HTMLHeadingElement>(null)
  const planHeading = useRef<HTMLHeadingElement>(null)
  const errorMessage = useRef<HTMLParagraphElement>(null)
  const moveFocus = useRef(false)
  const editTrigger = useRef<HTMLButtonElement | null>(null)
  const lockDescriptionPrefix = useId()

  useLayoutEffect(() => {
    if (sessionError && error) {
      editTrigger.current = null
      errorMessage.current?.focus()
    } else if (!editing && editTrigger.current) {
      const trigger = editTrigger.current
      editTrigger.current = null
      if (trigger.isConnected && !trigger.disabled) trigger.focus()
      else (planHeading.current ?? mainHeading.current)?.focus()
    }
  }, [editing, error, sessionError])

  useLayoutEffect(() => {
    if (!moveFocus.current || busy) return
    moveFocus.current = false
    if (error) errorMessage.current?.focus()
    else (planHeading.current ?? mainHeading.current)?.focus()
  }, [busy, error, shown?.generation_id, showPreview])

  function handleAccepted(plan: SavedItinerary) {
    onAccepted(plan)
    setJustSaved(true)
  }

  function generate() {
    moveFocus.current = true
    setJustSaved(false)
    void lifecycle.generate(saved !== null || error?.code === 'REPLACEMENT_REQUIRED')
  }

  function accept(acknowledged: boolean) {
    moveFocus.current = true
    setJustSaved(false)
    void lifecycle.accept(acknowledged)
  }

  function retry() {
    moveFocus.current = true
    void lifecycle.retry()
  }

  function reload() {
    moveFocus.current = true
    lifecycle.reload()
  }

  function openForm(selection: EditFormSelection, trigger: HTMLButtonElement) {
    if (!saved || !canEdit) return
    editTrigger.current = trigger
    lifecycle.discardEdit()
    setForm({ selection, version: saved.trip_version })
  }

  function cancelEdit() {
    lifecycle.discardEdit()
    setForm(null)
  }

  const status = activity === 'loading' ? 'Loading itinerary…'
    : activity === 'generating' ? 'Generating an itinerary preview. This may take up to about a minute.'
    : activity === 'accepting' ? 'Saving itinerary…'
    : activity === 'editing' ? 'Saving itinerary change…'
    : edit.status === 'success' ? 'Itinerary change saved.'
    : justSaved ? 'Itinerary saved.'
    : expired ? 'The itinerary preview has expired.'
    : stale ? 'The trip changed. Generate a new itinerary preview.'
    : showPreview ? 'Itinerary preview is ready for review.' : ''

  return <section className="itinerary-section" aria-labelledby="trip-itinerary-heading">
    <header className="itinerary-heading">
      <div>
        <h2 id="trip-itinerary-heading" ref={mainHeading} tabIndex={-1}>Itinerary</h2>
      </div>
      {canGenerate && shown && <button className="itinerary-button itinerary-secondary" type="button"
        disabled={busy || editing} onClick={generate}>
        {preview ? 'Generate a new preview' : 'Generate replacement preview'}
      </button>}
    </header>
    <p className="itinerary-status" role="status" aria-atomic="true">{status}</p>
    {error && <div className="itinerary-error">
      <p ref={errorMessage} tabIndex={-1} role="alert">{error.message}</p>
      <div className="itinerary-buttons">
        {sessionError ? <button type="button" className="itinerary-button itinerary-secondary" onClick={onCheckAccount}>
          Recheck sign-in
        </button> : versionConflict ? <button type="button" className="itinerary-button itinerary-secondary" onClick={reviewingEdit ? reload : onReloadTrip}>
          Reload trip and itinerary
        </button> : canRetry ? <button type="button" className="itinerary-button itinerary-secondary" disabled={busy} onClick={retry}>
          {retryingSave ? 'Retry saving the same preview' : 'Retry the same generation'}
        </button> : lifecycle.saved.status === 'error' && error.code !== 'RESOURCE_NOT_FOUND'
          ? <button type="button" className="itinerary-button itinerary-secondary" disabled={busy} onClick={reload}>Retry loading itinerary</button> : null}
      </div>
    </div>}
    {saved && preview && <div className="itinerary-view-switch">
      <button type="button" className="itinerary-button itinerary-secondary" disabled={editing} onClick={() => {
        moveFocus.current = true
        setShowSavedFor(showPreview ? preview.itinerary.generation_id : null)
      }}>{showPreview ? 'View saved itinerary' : 'Return to preview'}</button>
      {showPreview && <p>This preview does not change your saved itinerary.</p>}
    </div>}
    {shown ? <>
      <PlanHeader headingRef={planHeading} title={showPreview ? 'Unsaved preview' : 'Saved itinerary'}
        plan={shown} expired={expired} stale={stale} />
      {!showPreview && form && edit.status !== 'success' && <ItineraryEditForm
        selection={form.selection} active={!reviewingEdit} trip={trip} onCancel={cancelEdit}
        onReview={(operation) => lifecycle.setEditDraft(operation, form.version)} />}
      {!showPreview && reviewingEdit && <ItineraryEditReview lifecycle={lifecycle} onCancel={cancelEdit} onCheckAccount={onCheckAccount}
        onChangeDetails={form ? () => {
          setForm({ ...form, version: edit.baseVersion })
          lifecycle.discardEdit()
        } : undefined} />}
      <ItineraryPlan key={`plan-${shown.generation_id}`} plan={shown}
        dayActions={shown.state === 'saved' ? (date) => <div className="itinerary-edit-actions">
          <button type="button" className="itinerary-button itinerary-secondary" disabled={!canEdit}
            onClick={(event) => openForm({ kind: 'add', date: date ?? trip.start_date }, event.currentTarget)}>Add activity</button>
        </div> : undefined}
        activityActions={shown.state === 'saved' ? (stop, date) => {
          const locked = 'locked' in stop && stop.locked
          const lockedDescription = locked ? `${lockDescriptionPrefix}-${stop.id}` : undefined
          return <>
            {locked && <p id={lockedDescription} className="itinerary-lock-note"><strong>Locked.</strong> Unlock to edit, move, or remove this activity.</p>}
            <div className="itinerary-edit-actions">
              <button className="itinerary-button itinerary-secondary" type="button" disabled={!canEdit || locked}
                aria-label={`Edit ${stop.title}`} onClick={(event) => openForm({ kind: 'edit', date, activity: stop }, event.currentTarget)}>Edit</button>
              <button className="itinerary-button itinerary-secondary" type="button" disabled={!canEdit || locked}
                aria-label={`Move ${stop.title}`} onClick={(event) => openForm({ kind: 'move', date, activity: stop }, event.currentTarget)}>Move</button>
              <button className="itinerary-button itinerary-secondary" type="button" disabled={!canEdit || locked}
                aria-label={`Remove ${stop.title}`} onClick={(event) => {
                  editTrigger.current = event.currentTarget
                  setForm(null)
                  lifecycle.setEditDraft({
                    type: 'remove_activity', activity_id: stop.id,
                    confirm_empty_itinerary: shown.days.reduce((count, day) => count + day.activities.length, 0) === 1,
                  })
                }}>Remove</button>
              <button className="itinerary-button itinerary-secondary" type="button" disabled={!canEdit}
                aria-label={`${locked ? 'Unlock' : 'Lock'} ${stop.title}`} aria-describedby={lockedDescription} onClick={(event) => {
                  editTrigger.current = event.currentTarget
                  setForm(null)
                  lifecycle.setEditDraft({ type: 'set_activity_lock', activity_id: stop.id, locked: !locked })
                }}>{locked ? 'Unlock' : 'Lock'}</button>
            </div>
          </>
        } : undefined} />
      {showPreview && <ReviewActions key={`review-${preview.itinerary.generation_id}`} plan={preview.itinerary}
        saved={saved !== null} expired={expired} stale={stale}
        disabled={busy || canRetry || sessionError || versionConflict}
        saving={activity === 'accepting'} onAccept={accept} />}
    </> : lifecycle.saved.status === 'empty' && <div className="itinerary-empty">
      <h3>No saved itinerary yet</h3>
      <p>Generate a day-by-day preview with activities, travel gaps, and a spending summary. Review it before deciding what to save.</p>
      {canGenerate && <button className="itinerary-button itinerary-primary" type="button"
        disabled={busy} onClick={generate}>
        {error?.code === 'REPLACEMENT_REQUIRED' ? 'Generate replacement preview' : 'Generate itinerary'}
      </button>}
    </div>}
  </section>
}

import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { acceptItinerary, generateItinerary, getItinerary, ItineraryApiError, mutateItinerary } from '../../api/itineraries'
import type { AcceptItineraryRequest, GenerateItineraryRequest, ItineraryPreview, ManualAcknowledgementDetails, ManualItineraryMutationRequest, ManualOperation, SavedItinerary } from '../../api/itineraries'
import { manualPayload } from '../../api/manualItinerary'

type PlannerMutation =
  | { kind: 'generating'; key: string; payload: GenerateItineraryRequest }
  | { kind: 'accepting'; key: string; payload: AcceptItineraryRequest }
type ManualMutation = { kind: 'editing'; key: string; payload: ManualItineraryMutationRequest }
type Mutation = PlannerMutation | ManualMutation

interface Scope {
  tripId: string
  active?: AbortController
  retry?: Mutation
  version: number
}

type SavedState = { status: 'loading' } | { status: 'empty' }
  | { status: 'saved'; itinerary: SavedItinerary } | { status: 'error'; error: ItineraryApiError }
type Review = { status: 'reviewable' | 'expired'; itinerary: ItineraryPreview }

type Draft = { operation: ManualOperation; baseVersion: number }
type EditState = { status: 'idle' }
  | { status: 'success'; appliedVersion: number; replayed: boolean }
  | (Draft & (
    { status: 'draft' | 'submitting' }
    | { status: 'acknowledgement'; details: ManualAcknowledgementDetails }
    | { status: 'failure' | 'ambiguous'; error: ItineraryApiError }
    | { status: 'conflict'; error: ItineraryApiError; reloaded: boolean }
  ))

interface Lifecycle {
  tripId: string
  saved: SavedState
  preview: Review | null
  activity: 'idle' | 'loading' | Mutation['kind']
  error: ItineraryApiError | null
  canRetry: boolean
  retryOperation: Mutation['kind'] | null
  edit: EditState
}

function initial(tripId: string): Lifecycle {
  return { tripId, saved: { status: 'loading' }, preview: null, activity: 'loading', error: null, canRetry: false, retryOperation: null, edit: { status: 'idle' } }
}

function retryWithSameKey(error: ItineraryApiError): boolean {
  // A missing/unusable response or unavailable storage is not proof of rollback.
  return error.code === 'NETWORK_ERROR' || error.code === 'TIMEOUT' || error.code === 'INVALID_RESPONSE'
    || error.code === 'UNAVAILABLE' || error.code === 'DATABASE_UNAVAILABLE'
    || error.code === 'INTERNAL_ERROR' || error.code === 'GENERATION_IN_PROGRESS'
    || (error.code === 'HTTP_ERROR' && (error.status === undefined || error.status >= 200 && error.status < 300))
}

function expired(preview: ItineraryPreview): boolean {
  return Date.parse(preview.expires_at) <= Date.now()
}

function refreshedEdit(edit: EditState, version: number | undefined): EditState {
  if (!('operation' in edit) || edit.status === 'ambiguous') return edit
  const draft = { operation: edit.operation, baseVersion: edit.baseVersion }
  if (edit.status === 'conflict' || version !== draft.baseVersion) {
    return { ...draft, status: 'conflict', error: new ItineraryApiError('VERSION_CONFLICT'), reloaded: version !== undefined }
  }
  return { ...draft, status: 'draft' }
}

function load(scope: Scope, update: (apply: (state: Lifecycle) => Lifecycle) => void,
  onCanonical?: (itinerary: SavedItinerary) => void) {
  const controller = new AbortController()
  scope.active = controller
  void getItinerary(scope.tripId, controller.signal).then((itinerary) => {
    if (controller.signal.aborted) return
    if (itinerary && itinerary.trip_version < scope.version) {
      const error = new ItineraryApiError('VERSION_CONFLICT')
      update((state) => ({
        ...state, activity: 'idle', error,
        saved: state.saved.status === 'saved' ? state.saved : { status: 'error', error },
      }))
      return
    }
    if (itinerary) scope.version = itinerary.trip_version
    update((state) => ({
      ...state, activity: 'idle',
      saved: itinerary ? { status: 'saved', itinerary } : { status: 'empty' },
      edit: refreshedEdit(state.edit, itinerary?.trip_version),
    }))
    if (itinerary) onCanonical?.(itinerary)
  }).catch((failure: unknown) => {
    if (controller.signal.aborted) return
    const error = failure instanceof ItineraryApiError ? failure : new ItineraryApiError('NETWORK_ERROR')
    const hide = error.code === 'AUTHENTICATION_REQUIRED' || error.code === 'RESOURCE_NOT_FOUND'
    if (hide) scope.retry = undefined
    update((state) => ({
      ...state, activity: 'idle', error,
      saved: !hide && state.saved.status === 'saved' ? state.saved : { status: 'error', error },
      preview: hide ? null : state.preview,
      canRetry: !hide && state.canRetry,
      retryOperation: hide ? null : state.retryOperation,
      edit: hide ? { status: 'idle' } : state.edit,
    }))
  }).finally(() => { if (scope.active === controller) scope.active = undefined })
}

/**
 * Mount within the same account-keyed boundary as useSavedTrip. Pass its
 * syncItineraryVersion callback to update the trip snapshot after a save.
 */
export function useItinerary(tripId: string, tripVersion: number, onAccepted: (itinerary: SavedItinerary) => void,
  onCanonical = onAccepted) {
  const [lifecycle, setLifecycle] = useState(() => initial(tripId))
  const scopeRef = useRef<Scope | null>(null)
  const state = lifecycle.tripId === tripId ? lifecycle : initial(tripId)
  if (lifecycle.tripId !== tripId) setLifecycle(state)

  useLayoutEffect(() => {
    const scope: Scope = { tripId, version: 0 }
    scopeRef.current = scope
    load(scope, setLifecycle)
    return () => {
      scopeRef.current = null
      scope.active?.abort()
    }
  }, [tripId])

  useLayoutEffect(() => {
    const scope = scopeRef.current
    if (!scope) return
    scope.version = Math.max(scope.version, tripVersion)
    setLifecycle((previous) => {
      const edit = previous.edit
      if (!('operation' in edit) || edit.status === 'ambiguous' || edit.status === 'submitting'
        || edit.status === 'conflict' || edit.baseVersion === scope.version) return previous
      return { ...previous, edit: {
        status: 'conflict', operation: edit.operation, baseVersion: edit.baseVersion,
        error: new ItineraryApiError('VERSION_CONFLICT'), reloaded: false,
      } }
    })
  }, [tripId, tripVersion])

  const reviewed = state.preview
  useEffect(() => {
    if (reviewed?.status !== 'reviewable') return
    const timer = setTimeout(() => {
      setLifecycle((previous) => previous.preview === reviewed
        ? { ...previous, preview: { ...reviewed, status: 'expired' } } : previous)
    }, Math.max(0, Date.parse(reviewed.itinerary.expires_at) - Date.now()))
    return () => clearTimeout(timer)
  }, [reviewed])

  function idleScope(): Scope | null {
    const scope = scopeRef.current
    return scope?.tripId === tripId && !scope.active ? scope : null
  }

  async function mutate(scope: Scope, operation: PlannerMutation) {
    const controller = new AbortController()
    scope.active = controller
    scope.retry = undefined
    setLifecycle((previous) => ({ ...previous, activity: operation.kind, error: null, canRetry: false, retryOperation: null }))
    let accepted: SavedItinerary | undefined
    try {
      if (operation.kind === 'generating') {
        const itinerary = await generateItinerary(tripId, operation.payload, operation.key, controller.signal)
        if (controller.signal.aborted || scopeRef.current !== scope) return
        const status = expired(itinerary) ? 'expired' : 'reviewable'
        setLifecycle((previous) => ({ ...previous, activity: 'idle', preview: { status, itinerary } }))
      } else {
        const itinerary = await acceptItinerary(tripId, operation.payload, operation.key, controller.signal)
        if (controller.signal.aborted || scopeRef.current !== scope) return
        if (itinerary.trip_version < scope.version) throw new ItineraryApiError('VERSION_CONFLICT')
        accepted = itinerary
        scope.version = itinerary.trip_version
        setLifecycle((previous) => ({
          ...previous, activity: 'idle', preview: null,
          saved: previous.saved.status === 'saved' && previous.saved.itinerary.trip_version > itinerary.trip_version
            ? previous.saved : { status: 'saved', itinerary },
        }))
      }
    } catch (failure) {
      if (controller.signal.aborted || scopeRef.current !== scope) return
      const error = failure instanceof ItineraryApiError ? failure : new ItineraryApiError('NETWORK_ERROR')
      const canRetry = retryWithSameKey(error)
      scope.retry = canRetry ? operation : undefined
      const hide = error.code === 'AUTHENTICATION_REQUIRED' || error.code === 'RESOURCE_NOT_FOUND' && operation.kind === 'generating'
      setLifecycle((previous) => ({
        ...previous, activity: 'idle', error, canRetry, retryOperation: canRetry ? operation.kind : null,
        saved: hide ? { status: 'error', error } : previous.saved,
        preview: hide ? null : error.code === 'PREVIEW_EXPIRED' && previous.preview
          ? { ...previous.preview, status: 'expired' } : previous.preview,
      }))
    } finally {
      if (scope.active === controller) scope.active = undefined
    }
    if (accepted) onAccepted(accepted)
  }

  function generate(replaceExisting = false) {
    const scope = idleScope()
    if (!scope || 'operation' in state.edit || scope.retry?.kind === 'editing'
      || scope.retry?.kind === 'accepting' || state.saved.status === 'error'
      || state.error?.code === 'VERSION_CONFLICT') return
    return mutate(scope, {
      kind: 'generating', key: crypto.randomUUID(),
      payload: { base_version: scope.version, replace_existing: replaceExisting },
    })
  }

  function accept(acknowledgeWarnings = false) {
    const scope = idleScope()
    if (!scope || 'operation' in state.edit || scope.retry || !reviewed || state.saved.status === 'error' || state.error?.code === 'VERSION_CONFLICT') return
    const preview = reviewed.itinerary
    const error = reviewed.status === 'expired' || expired(preview) ? new ItineraryApiError('PREVIEW_EXPIRED')
      : preview.trip_version !== scope.version ? new ItineraryApiError('VERSION_CONFLICT')
      : !preview.validation.save_eligible ? new ItineraryApiError('PREVIEW_NOT_ELIGIBLE')
      : preview.validation.acknowledgement_required && !acknowledgeWarnings ? new ItineraryApiError('ACKNOWLEDGEMENT_REQUIRED')
      : null
    if (error) {
      setLifecycle((previous) => ({ ...previous, error }))
      return
    }
    return mutate(scope, {
      kind: 'accepting', key: crypto.randomUUID(),
      payload: { base_version: preview.trip_version, generation_id: preview.generation_id, acknowledge_warnings: acknowledgeWarnings },
    })
  }

  function reload() {
    const scope = idleScope()
    if (!scope) return
    setLifecycle((previous) => ({ ...previous, activity: 'loading', error: null }))
    load(scope, setLifecycle, state.edit.status !== 'idle' ? onCanonical : undefined)
  }

  function retry() {
    const scope = idleScope()
    if (scope?.retry && scope.retry.kind !== 'editing' && state.error?.code !== 'AUTHENTICATION_REQUIRED') return mutate(scope, scope.retry)
    if (scope && state.saved.status === 'error') reload()
  }

  function setEditDraft(operation: ManualOperation, openedVersion?: number) {
    const scope = idleScope()
    if (!scope || scope.retry || state.saved.status !== 'saved') return
    const original = state.edit
    const baseVersion = 'operation' in original ? original.baseVersion : openedVersion ?? state.saved.itinerary.trip_version
    // Snapshot the allowed wire fields; edits to caller-owned form objects
    // cannot change a submitted operation or an ambiguous retry.
    const draft = { operation: manualPayload({ base_version: baseVersion, operation }).operation, baseVersion }
    setLifecycle((previous) => ({
      ...previous,
      edit: original.status === 'conflict' ? { ...original, ...draft }
        : baseVersion !== scope.version ? {
          ...draft, status: 'conflict', error: new ItineraryApiError('VERSION_CONFLICT'), reloaded: false,
        } : { ...draft, status: 'draft' },
    }))
  }

  function discardEdit() {
    const scope = idleScope()
    if (!scope) return
    if (scope.retry?.kind === 'editing') scope.retry = undefined
    setLifecycle((previous) => ({ ...previous, edit: { status: 'idle' } }))
  }

  async function sendEdit(scope: Scope, attempt: ManualMutation) {
    const controller = new AbortController()
    const { operation, base_version: baseVersion } = attempt.payload
    const draft = { operation, baseVersion }
    scope.active = controller
    scope.retry = undefined
    setLifecycle((previous) => ({ ...previous, activity: 'editing', error: null, edit: { ...draft, status: 'submitting' } }))
    let canonical: SavedItinerary | undefined
    try {
      const { itinerary, replayed, applied_version } = await mutateItinerary(tripId, attempt.payload, attempt.key, controller.signal)
      if (controller.signal.aborted || scopeRef.current !== scope) return
      if (itinerary.trip_version < scope.version) {
        // The receipt still confirms the command. Don't replace the snapshot
        // or invite reapplication of a command that already committed.
        setLifecycle((previous) => ({
          ...previous, activity: 'idle', preview: null,
          error: new ItineraryApiError('VERSION_CONFLICT'),
          edit: { status: 'success', appliedVersion: applied_version, replayed },
        }))
        return
      }
      scope.version = itinerary.trip_version
      canonical = itinerary
      setLifecycle((previous) => ({
        ...previous, activity: 'idle', preview: null,
        saved: { status: 'saved', itinerary },
        edit: { status: 'success', appliedVersion: applied_version, replayed },
      }))
    } catch (failure) {
      if (controller.signal.aborted || scopeRef.current !== scope) return
      const error = failure instanceof ItineraryApiError ? failure : new ItineraryApiError('NETWORK_ERROR')
      let edit: EditState
      if (retryWithSameKey(error)) {
        scope.retry = attempt
        edit = { ...draft, status: 'ambiguous', error }
      } else if (error.code === 'VERSION_CONFLICT' || baseVersion !== scope.version) {
        scope.version = Math.max(scope.version, error.currentVersion ?? 0)
        edit = { ...draft, status: 'conflict', error, reloaded: false }
      } else if (error.code === 'ACKNOWLEDGEMENT_REQUIRED' && error.acknowledgement) {
        edit = { ...draft, status: 'acknowledgement', details: error.acknowledgement }
      } else {
        edit = { ...draft, status: 'failure', error }
      }
      const hide = error.code === 'AUTHENTICATION_REQUIRED'
      setLifecycle((previous) => ({
        ...previous, activity: 'idle',
        error: hide ? error : previous.error,
        saved: hide ? { status: 'error', error } : previous.saved,
        preview: hide ? null : previous.preview,
        edit: hide ? { status: 'idle' } : edit,
      }))
    } finally {
      if (scope.active === controller) scope.active = undefined
    }
    if (canonical) onCanonical(canonical)
  }

  function submitEdit(acknowledge = false) {
    const scope = idleScope()
    const edit = state.edit
    if (!scope || scope.retry || state.saved.status !== 'saved'
      || (edit.status !== 'draft' && edit.status !== 'failure' && edit.status !== 'acknowledgement')
      || edit.baseVersion !== scope.version || acknowledge !== (edit.status === 'acknowledgement')) return
    return sendEdit(scope, {
      kind: 'editing', key: crypto.randomUUID(),
      payload: {
        base_version: edit.baseVersion, operation: edit.operation,
        acknowledgement_token: edit.status === 'acknowledgement' ? edit.details.acknowledgement_token : undefined,
      },
    })
  }

  function retryEdit() {
    const scope = idleScope()
    if (scope?.retry?.kind === 'editing') return sendEdit(scope, scope.retry)
  }

  function reapplyEdit() {
    const scope = idleScope()
    const edit = state.edit
    if (!scope || scope.retry || edit.status !== 'conflict' || !edit.reloaded
      || state.saved.status !== 'saved' || state.saved.itinerary.trip_version !== scope.version) return
    const operation = edit.operation
    const refreshedOperation = operation.type === 'remove_activity' ? {
      ...operation,
      // Reapply returns to review, so a newly final removal still needs a click.
      confirm_empty_itinerary: state.saved.itinerary.days.reduce((count, day) => count + day.activities.length, 0) === 1,
    } : operation
    setLifecycle((previous) => ({
      ...previous, edit: { status: 'draft', operation: refreshedOperation, baseVersion: scope.version },
    }))
  }

  return { ...state, generate, accept, retry, reload, setEditDraft, discardEdit, submitEdit, retryEdit, reapplyEdit }
}

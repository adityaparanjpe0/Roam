import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { acceptItinerary, generateItinerary, getItinerary, ItineraryApiError } from '../../api/itineraries'
import type { AcceptItineraryRequest, GenerateItineraryRequest, ItineraryPreview, SavedItinerary } from '../../api/itineraries'

type Mutation =
  | { kind: 'generating'; key: string; payload: GenerateItineraryRequest }
  | { kind: 'accepting'; key: string; payload: AcceptItineraryRequest }

interface Scope {
  tripId: string
  active?: AbortController
  retry?: Mutation
  acceptedVersion?: number
}

type SavedState = { status: 'loading' } | { status: 'empty' }
  | { status: 'saved'; itinerary: SavedItinerary } | { status: 'error'; error: ItineraryApiError }
type Review = { status: 'reviewable' | 'expired'; itinerary: ItineraryPreview }

interface Lifecycle {
  tripId: string
  saved: SavedState
  preview: Review | null
  activity: 'idle' | 'loading' | Mutation['kind']
  error: ItineraryApiError | null
  canRetry: boolean
  retryOperation: Mutation['kind'] | null
}

function initial(tripId: string): Lifecycle {
  return { tripId, saved: { status: 'loading' }, preview: null, activity: 'loading', error: null, canRetry: false, retryOperation: null }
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

function load(scope: Scope, update: (apply: (state: Lifecycle) => Lifecycle) => void) {
  const controller = new AbortController()
  scope.active = controller
  void getItinerary(scope.tripId, controller.signal).then((itinerary) => {
    if (controller.signal.aborted) return
    update((state) => ({
      ...state, activity: 'idle',
      saved: itinerary ? { status: 'saved', itinerary } : { status: 'empty' },
    }))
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
    }))
  }).finally(() => { if (scope.active === controller) scope.active = undefined })
}

/**
 * Mount within the same account-keyed boundary as useSavedTrip. Pass its
 * syncItineraryVersion callback to update the trip snapshot after a save.
 */
export function useItinerary(tripId: string, tripVersion: number, onAccepted: (itinerary: SavedItinerary) => void) {
  const [lifecycle, setLifecycle] = useState(() => initial(tripId))
  const scopeRef = useRef<Scope | null>(null)
  const state = lifecycle.tripId === tripId ? lifecycle : initial(tripId)
  if (lifecycle.tripId !== tripId) setLifecycle(state)

  useLayoutEffect(() => {
    const scope: Scope = { tripId }
    scopeRef.current = scope
    load(scope, setLifecycle)
    return () => {
      scopeRef.current = null
      scope.active?.abort()
    }
  }, [tripId])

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

  async function mutate(scope: Scope, operation: Mutation) {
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
        accepted = await acceptItinerary(tripId, operation.payload, operation.key, controller.signal)
        if (controller.signal.aborted || scopeRef.current !== scope) return
        const itinerary = accepted
        scope.acceptedVersion = itinerary.trip_version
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
    if (!scope || scope.retry?.kind === 'accepting' || state.saved.status === 'error'
      || state.error?.code === 'VERSION_CONFLICT') return
    return mutate(scope, {
      kind: 'generating', key: crypto.randomUUID(),
      payload: { base_version: Math.max(tripVersion, scope.acceptedVersion ?? 0), replace_existing: replaceExisting },
    })
  }

  function accept(acknowledgeWarnings = false) {
    const scope = idleScope()
    if (!scope || scope.retry || !reviewed || state.saved.status === 'error' || state.error?.code === 'VERSION_CONFLICT') return
    const preview = reviewed.itinerary
    const error = reviewed.status === 'expired' || expired(preview) ? new ItineraryApiError('PREVIEW_EXPIRED')
      : preview.trip_version !== Math.max(tripVersion, scope.acceptedVersion ?? 0) ? new ItineraryApiError('VERSION_CONFLICT')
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
    load(scope, setLifecycle)
  }

  function retry() {
    const scope = idleScope()
    if (scope?.retry && state.error?.code !== 'AUTHENTICATION_REQUIRED') return mutate(scope, scope.retry)
    if (scope && state.saved.status === 'error') reload()
  }

  return { ...state, generate, accept, retry, reload }
}

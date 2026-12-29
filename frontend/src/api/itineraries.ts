import { AuthError, csrfCookie } from './auth'
import { integer, readJson, record, request, RequestTimeout } from './http'
import { isUuid, readCanonicalSaved, readPreview, readSaved } from './itineraryModels'
import type { AcceptItineraryRequest, GenerateItineraryRequest } from './itineraryModels'
import { manualPayload, readAcknowledgement, readMutation } from './manualItinerary'
import type { ManualAcknowledgementDetails, ManualItineraryMutationRequest } from './manualItinerary'

export type {
  AcceptItineraryRequest, EditedSavedItinerary, GenerateItineraryRequest, ItineraryActivity, ItineraryBudget,
  ItineraryDay, ItineraryPreview, ItineraryTravelLeg, ItineraryValidation, ItineraryWarning, SavedItinerary,
} from './itineraryModels'
export type { ManualAcknowledgementDetails, ManualItineraryMutationRequest, ManualItineraryMutationResponse, ManualOperation } from './manualItinerary'

const GENERATION_TIMEOUT_MS = 85_000
const REJECTED_PROPOSALS = [
  'GENERATION_REJECTED', 'INVALID_CONTEXT', 'INVALID_PROPOSAL',
  'INVALID_EVIDENCE', 'INVALID_POLICY', 'INVALID_REPAIR_CONSTRAINTS', 'REPAIR_FAILED',
  'NO_SUPPORTED_REPAIR', 'MISSING_EVIDENCE', 'NO_FITTING_WINDOW', 'REVALIDATION_FAILED',
  'FIXED_ACTIVITY_CONFLICT', 'UNSUPPORTED_LOCAL_TIME',
] as const
const CONFLICTS = [
  'IDEMPOTENCY_CONFLICT', 'GENERATION_IN_PROGRESS', 'VERSION_CONFLICT', 'PREVIEW_EXPIRED',
  'PREVIEW_NOT_READY', 'PREVIEW_NOT_ELIGIBLE', 'ACKNOWLEDGEMENT_REQUIRED', 'REPLACEMENT_REQUIRED',
  'LOCKED_ACTIVITY',
] as const
const MANUAL_VALIDATION_CODES = [
  'INVALID_LOCAL_TIME', 'INVALID_TIME_RANGE', 'OUTSIDE_DAILY_WINDOW', 'OUTSIDE_TRIP_DATES',
  'TRIP_LIMIT_EXCEEDED', 'FINAL_REMOVAL_CONFIRMATION_REQUIRED', 'NO_CHANGES', 'ITINERARY_INFEASIBLE',
] as const
const MESSAGES = {
  INVALID_LOCAL_TIME: 'Choose an unambiguous local time.',
  INVALID_TIME_RANGE: 'Check the activity duration and time range.',
  OUTSIDE_DAILY_WINDOW: 'Choose a time within the daily scheduling window.',
  OUTSIDE_TRIP_DATES: 'Choose a date within the trip.',
  TRIP_LIMIT_EXCEEDED: 'This day cannot hold more activities.',
  FINAL_REMOVAL_CONFIRMATION_REQUIRED: 'Confirm removal of the final activity.',
  NO_CHANGES: 'This edit does not change the itinerary.',
  ITINERARY_INFEASIBLE: 'The edit conflicts with itinerary constraints.',
  BUDGET_EXCEEDED: 'Confirmed costs exceed the trip budget. Review your budget or trip details before generating again.',
  ESTIMATED_BUDGET_EXCEEDED: 'Estimated costs exceed the trip budget. Review your budget or trip details before generating again.',
  DESTINATION_INVALID: 'Enter a valid destination.',
  DESTINATION_UNSUPPORTED: 'Choose a supported destination.',
  DESTINATION_AMBIGUOUS: 'Specify the destination’s region or country.',
  DESTINATION_TIMEZONE_MISMATCH: 'Use the destination’s local timezone.',
  DESTINATION_COVERAGE_UNAVAILABLE: 'Reviewed coverage is unavailable for this destination.',
  INSUFFICIENT_CANDIDATES: 'There are not enough reviewed places for this trip.',
  GENERATION_CONTEXT_TOO_LARGE: 'Shorten the trip or simplify its planning constraints.',
  ALLOWANCE_EXHAUSTED: 'The planning allowance is exhausted. Try again after it resets.',
  BUSY: 'Planning is busy. Try again later.',
  PROVIDER_RATE_LIMITED: 'The planning provider is rate limited. Try again later.',
  PROVIDER_INVALID_RESPONSE: 'The planning provider returned an unusable result.',
  PROVIDER_TRUNCATED: 'The planning provider returned an incomplete result.',
  PROVIDER_RESPONSE_LIMIT: 'The planning result exceeded the provider response limit.',
  PROVIDER_REFUSED: 'The planning provider could not fulfill the request.',
  PROVIDER_UNAVAILABLE: 'The planning provider is unavailable. Try again later.',
  CATALOG_UNAVAILABLE: 'The reviewed place catalog is unavailable.',
  PROVIDER_TIMEOUT: 'The planning provider timed out. Generate a new preview.',
  AUTHENTICATION_REQUIRED: 'Sign in to continue planning this trip.',
  CSRF_FAILED: 'Request verification failed. Refresh your session before trying again.',
  FORBIDDEN: 'This itinerary request is not permitted.',
  ITINERARY_NOT_FOUND: 'This trip has no saved itinerary.',
  RESOURCE_NOT_FOUND: 'The trip or preview could not be found.',
  VALIDATION_FAILED: 'Check the itinerary request before trying again.',
  IDEMPOTENCY_CONFLICT: 'This request key already belongs to a different request.',
  GENERATION_IN_PROGRESS: 'Generation is still in progress. Try the same request again shortly.',
  VERSION_CONFLICT: 'This trip changed. Reload it before planning again.',
  PREVIEW_EXPIRED: 'This preview expired. Generate a new one.',
  PREVIEW_NOT_READY: 'This generation has no preview to accept.',
  PREVIEW_NOT_ELIGIBLE: 'This preview cannot be saved.',
  ACKNOWLEDGEMENT_REQUIRED: 'Review and acknowledge the warnings before saving.',
  REPLACEMENT_REQUIRED: 'Generate a new preview with replacement enabled.',
  LOCKED_ACTIVITY: 'Locked activities prevent replacing this itinerary.',
  INVALID_GENERATION_OUTPUT: 'Planning returned an invalid result. Generate a new preview.',
  PROVIDER_CONFIGURATION: 'The planning provider is unavailable.',
  DATABASE_UNAVAILABLE: 'Itinerary storage is unavailable.',
  AUTH_NOT_CONFIGURED: 'Sign-in is unavailable.',
  GENERATION_TIMEOUT: 'Generation did not finish in time. Generate a new preview.',
  GENERATION_EXPIRED: 'The generation attempt expired. Generate a new preview.',
  INTERNAL_ERROR: 'The itinerary operation could not be confirmed.',
  UNAVAILABLE: 'The server did not confirm the itinerary operation.',
  HTTP_ERROR: 'The server returned an unexpected itinerary response.',
  NETWORK_ERROR: 'The connection was interrupted. The operation may still have completed.',
  TIMEOUT: 'The request timed out. The operation may still have completed.',
  INVALID_RESPONSE: 'The server response could not be verified.',
} as const

export type ItineraryErrorCode = keyof typeof MESSAGES | typeof REJECTED_PROPOSALS[number]

function hasMessage(code: ItineraryErrorCode): code is keyof typeof MESSAGES {
  return Object.hasOwn(MESSAGES, code)
}

export class ItineraryApiError extends Error {
  readonly code: ItineraryErrorCode
  readonly status?: number
  readonly requestId?: string
  readonly currentVersion?: number
  readonly acknowledgement?: ManualAcknowledgementDetails
  readonly feasibilityConflict?: string

  constructor(code: ItineraryErrorCode, status?: number, requestId?: string, currentVersion?: number,
    manual?: { acknowledgement?: ManualAcknowledgementDetails; feasibilityConflict?: string; message?: string }) {
    super(manual?.message ?? (hasMessage(code) ? MESSAGES[code] : 'No feasible preview could be generated.'))
    this.name = 'ItineraryApiError'
    this.code = code
    this.status = status
    this.requestId = requestId
    this.currentVersion = currentVersion
    this.acknowledgement = manual?.acknowledgement
    this.feasibilityConflict = manual?.feasibilityConflict
  }
}

const REVIEWED_ERRORS: Partial<Record<number, readonly ItineraryErrorCode[]>> = {
  422: ['DESTINATION_INVALID', 'DESTINATION_UNSUPPORTED', 'DESTINATION_AMBIGUOUS', 'DESTINATION_TIMEZONE_MISMATCH', 'DESTINATION_COVERAGE_UNAVAILABLE', 'INSUFFICIENT_CANDIDATES', 'GENERATION_CONTEXT_TOO_LARGE', 'BUDGET_EXCEEDED', 'ESTIMATED_BUDGET_EXCEEDED'],
  429: ['ALLOWANCE_EXHAUSTED', 'BUSY', 'PROVIDER_RATE_LIMITED'],
  502: ['PROVIDER_INVALID_RESPONSE', 'PROVIDER_TRUNCATED', 'PROVIDER_RESPONSE_LIMIT', 'PROVIDER_REFUSED'],
  503: ['PROVIDER_UNAVAILABLE', 'CATALOG_UNAVAILABLE'],
  504: ['PROVIDER_TIMEOUT'],
}

async function failure(response: Response, method?: string): Promise<ItineraryApiError> {
  let body: unknown
  try { body = await readJson(response) } catch { body = null }
  const error = record(body) && record(body.error) ? body.error : null
  const status = response.status
  const reported = error?.code
  const manual = method === 'PATCH'
  let code: ItineraryErrorCode
  switch (status) {
    case 401: code = 'AUTHENTICATION_REQUIRED'; break
    case 403: code = method === 'POST' || manual ? 'CSRF_FAILED' : 'FORBIDDEN'; break
    case 404: code = method !== 'POST' && reported === 'ITINERARY_NOT_FOUND' ? reported : 'RESOURCE_NOT_FOUND'; break
    case 409: code = CONFLICTS.find((item) => item === reported) ?? 'HTTP_ERROR'; break
    case 422: code = REJECTED_PROPOSALS.find((item) => item === reported) ?? 'VALIDATION_FAILED'; break
    case 500: code = reported === 'INTERNAL_ERROR' ? reported : 'UNAVAILABLE'; break
    case 502: code = reported === 'INVALID_GENERATION_OUTPUT' ? reported : 'UNAVAILABLE'; break
    case 503:
      code = reported === 'DATABASE_UNAVAILABLE' || reported === 'AUTH_NOT_CONFIGURED'
        || reported === 'PROVIDER_CONFIGURATION' ? reported : 'UNAVAILABLE'
      break
    case 504: code = reported === 'GENERATION_TIMEOUT' || reported === 'GENERATION_EXPIRED' ? reported : 'UNAVAILABLE'; break
    default: code = status >= 500 ? 'UNAVAILABLE' : 'HTTP_ERROR'
  }
  code = REVIEWED_ERRORS[status]?.find((known) => known === reported) ?? code
  if (manual && status === 422) code = MANUAL_VALIDATION_CODES.find((known) => known === reported) ?? 'VALIDATION_FAILED'
  const requestId = code === reported && isUuid(error?.request_id) ? error.request_id : undefined
  const details = record(error?.details) ? error.details : undefined
  const version = code === 'VERSION_CONFLICT' ? details?.current_version : undefined
  let acknowledgement: ManualAcknowledgementDetails | undefined
  if (manual && code === 'ACKNOWLEDGEMENT_REQUIRED') {
    try { acknowledgement = readAcknowledgement(details) } catch {
      return new ItineraryApiError('INVALID_RESPONSE', status, requestId)
    }
  }
  const feasibilityConflict = manual && code === 'ITINERARY_INFEASIBLE'
    && typeof details?.conflict === 'string' && /^[A-Z_]{1,64}$/.test(details.conflict) ? details.conflict : undefined
  return new ItineraryApiError(code, status, requestId,
    integer(version, 1) && version <= 2_147_483_647 ? version : undefined, manual ? {
      acknowledgement, feasibilityConflict,
      message: code === 'LOCKED_ACTIVITY' ? 'Unlock the activity before changing or removing it.' : undefined,
    } : undefined)
}

function tripPath(tripId: string): string {
  if (!isUuid(tripId)) throw new ItineraryApiError('VALIDATION_FAILED')
  return `/api/v1/trips/${tripId}`
}

function writeJson(method: 'POST' | 'PATCH', payload: GenerateItineraryRequest | AcceptItineraryRequest | ManualItineraryMutationRequest, key: string): RequestInit {
  if (!isUuid(key)) throw new ItineraryApiError('VALIDATION_FAILED')
  let csrf: string
  try { csrf = csrfCookie() } catch (error) {
    if (error instanceof AuthError && error.code === 'CSRF_FAILED') throw new ItineraryApiError('CSRF_FAILED')
    throw error
  }
  return {
    method, body: JSON.stringify(payload),
    headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-CSRF-Token': csrf, 'Idempotency-Key': key },
  }
}

async function itineraryRequest<T>(
  path: string, options: RequestInit, parse: (value: unknown) => T, signal?: AbortSignal, timeout?: number,
): Promise<T> {
  try {
    return await request(path, options, async (response) => {
      if (response.status !== 200) throw await failure(response, options.method)
      let value: unknown
      try { value = await readJson(response) } catch (error) {
        if (error instanceof SyntaxError) throw new ItineraryApiError('INVALID_RESPONSE', response.status)
        throw error
      }
      try { return parse(value) } catch {
        throw new ItineraryApiError('INVALID_RESPONSE', response.status)
      }
    }, signal, timeout)
  } catch (error) {
    if (signal?.aborted || error instanceof ItineraryApiError) throw error
    throw new ItineraryApiError(error instanceof RequestTimeout ? 'TIMEOUT' : 'NETWORK_ERROR')
  }
}

export async function generateItinerary(tripId: string, data: GenerateItineraryRequest, key: string, signal?: AbortSignal) {
  signal?.throwIfAborted()
  const payload = { base_version: data.base_version, replace_existing: data.replace_existing }
  return itineraryRequest(`${tripPath(tripId)}/generate`, writeJson('POST', payload, key),
    (value) => readPreview(value, tripId, payload.base_version), signal, GENERATION_TIMEOUT_MS)
}

export async function acceptItinerary(tripId: string, data: AcceptItineraryRequest, key: string, signal?: AbortSignal) {
  signal?.throwIfAborted()
  const payload = {
    base_version: data.base_version, generation_id: data.generation_id, acknowledge_warnings: data.acknowledge_warnings,
  }
  return itineraryRequest(`${tripPath(tripId)}/itinerary/accept`, writeJson('POST', payload, key), (value) => {
    const saved = readSaved(value, tripId)
    if (saved.generation_id.toLowerCase() !== payload.generation_id.toLowerCase()
      || saved.trip_version !== payload.base_version + 1) throw new Error('Unexpected acceptance result')
    return saved
  }, signal)
}

export async function mutateItinerary(tripId: string, data: ManualItineraryMutationRequest, key: string, signal?: AbortSignal) {
  signal?.throwIfAborted()
  const payload = manualPayload(data)
  try {
    return await itineraryRequest(`${tripPath(tripId)}/itinerary`, writeJson('PATCH', payload, key),
      (value) => readMutation(value, tripId, payload.base_version), signal)
  } catch (error) {
    if (error instanceof ItineraryApiError && error.acknowledgement
      && error.acknowledgement.base_version !== payload.base_version) {
      throw new ItineraryApiError('INVALID_RESPONSE', error.status, error.requestId)
    }
    throw error
  }
}

export async function getItinerary(tripId: string, signal?: AbortSignal) {
  try {
    return await itineraryRequest(`${tripPath(tripId)}/itinerary`, {
      method: 'GET', headers: { Accept: 'application/json' },
    }, (value) => readCanonicalSaved(value, tripId), signal)
  } catch (error) {
    if (error instanceof ItineraryApiError && error.code === 'ITINERARY_NOT_FOUND') return null
    throw error
  }
}

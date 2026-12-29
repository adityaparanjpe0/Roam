import { calendarDate, integer, record } from './http'
import { isUuid, readCanonicalSaved } from './itineraryModels'
import type { ItineraryActivity } from './itineraryModels'

type Category = ItineraryActivity['category']
type Cost = { amount_minor: number; basis: 'per_person' | 'group' }
type Schedule = { date: string; start_time: string; end_time: string }
type Changes = { title?: string; category?: Category; location_label?: string | null; cost?: Cost | null }

export type ManualOperation =
  | (Schedule & { type: 'add_activity'; title: string; category: Category; location_label?: string | null; cost?: Cost | null })
  | { type: 'edit_activity'; activity_id: string; changes: Changes }
  | (Schedule & { type: 'move_activity'; activity_id: string })
  | { type: 'remove_activity'; activity_id: string; confirm_empty_itinerary?: boolean }
  | { type: 'set_activity_lock'; activity_id: string; locked: boolean }

export interface ManualItineraryMutationRequest {
  base_version: number
  operation: ManualOperation
  acknowledgement_token?: string | null
}

function costFields(cost: Cost | null | undefined) {
  return cost == null ? cost : { amount_minor: cost.amount_minor, basis: cost.basis }
}

// Project the wire fields rather than forwarding arbitrary properties from callers.
export function manualPayload(request: ManualItineraryMutationRequest): ManualItineraryMutationRequest {
  const { operation, base_version, acknowledgement_token } = request
  const type = operation.type
  const envelope = { base_version, acknowledgement_token }
  switch (type) {
    case 'add_activity': {
      const { date, start_time, end_time, title, category, location_label, cost } = operation
      return { ...envelope, operation: { type, date, start_time, end_time, title, category, location_label, cost: costFields(cost) } }
    }
    case 'edit_activity': {
      const { title, category, location_label, cost } = operation.changes
      return { ...envelope, operation: { type, activity_id: operation.activity_id, changes: { title, category, location_label, cost: costFields(cost) } } }
    }
    case 'move_activity': {
      const { activity_id, date, start_time, end_time } = operation
      return { ...envelope, operation: { type, activity_id, date, start_time, end_time } }
    }
    case 'remove_activity':
      return { ...envelope, operation: { type, activity_id: operation.activity_id, confirm_empty_itinerary: operation.confirm_empty_itinerary } }
    case 'set_activity_lock':
      return { ...envelope, operation: { type, activity_id: operation.activity_id, locked: operation.locked } }
  }
}

function readFinding(value: unknown) {
  if (!record(value)) throw new Error('Invalid finding')
  const { code, date, activity_ids, includes_new_activity } = value
  if ((code !== 'ROUTE_UNVERIFIED' && code !== 'HOURS_UNKNOWN' && code !== 'SOURCE_STALE')
    || !calendarDate(date) || !Array.isArray(activity_ids) || activity_ids.length > 2
    || !activity_ids.every(isUuid) || typeof includes_new_activity !== 'boolean') throw new Error('Invalid finding')
  return { code, date, activity_ids, includes_new_activity }
}

export function readAcknowledgement(value: unknown) {
  if (!record(value)) throw new Error('Invalid acknowledgement')
  const { base_version, acknowledgement_token, findings } = value
  if (!integer(base_version, 1) || base_version > 2_147_483_647
    || typeof acknowledgement_token !== 'string' || !/^[a-f0-9]{64}$/.test(acknowledgement_token)
    || !Array.isArray(findings) || findings.length === 0) throw new Error('Invalid acknowledgement')
  return { base_version, acknowledgement_token, findings: findings.map(readFinding) }
}

export function readMutation(value: unknown, tripId: string, baseVersion: number) {
  if (!record(value)) throw new Error('Invalid mutation')
  const { applied_version, replayed } = value
  if (!integer(applied_version, 1) || applied_version !== baseVersion + 1
    || typeof replayed !== 'boolean') throw new Error('Invalid mutation')
  const itinerary = readCanonicalSaved(value.itinerary, tripId)
  if (itinerary.trip_version < applied_version || (!replayed
    && (itinerary.trip_version !== applied_version || itinerary.data_mode !== 'manual'))) {
    throw new Error('Unexpected mutation result')
  }
  return { applied_version, replayed, itinerary }
}

export type ManualAcknowledgementDetails = ReturnType<typeof readAcknowledgement>
export type ManualItineraryMutationResponse = ReturnType<typeof readMutation>

import { calendarDate, integer, record, text, timestamp, UUID_PATTERN } from './http'

export interface GenerateItineraryRequest {
  base_version: number
  replace_existing?: boolean
}

export interface AcceptItineraryRequest {
  base_version: number
  generation_id: string
  acknowledge_warnings?: boolean
}

const TRAVEL_MODES = ['walking', 'driving'] as const

class InvalidItinerary extends Error {}

function required<T>(value: unknown, check: (value: unknown) => value is T): T {
  if (!check(value)) throw new InvalidItinerary()
  return value
}

function oneOf<T extends string>(value: unknown, choices: readonly T[]): T {
  const match = choices.find((choice) => value === choice)
  if (match === undefined) throw new InvalidItinerary()
  return match
}

function arrayOf<T>(value: unknown, read: (item: unknown) => T, min: number, max: number): T[] {
  if (!Array.isArray(value) || value.length < min || value.length > max) throw new InvalidItinerary()
  return value.map(read)
}

function amount(value: unknown, min = 0, max = Number.MAX_SAFE_INTEGER): number {
  if (!integer(value, min) || value > max) throw new InvalidItinerary()
  return value
}

function label(value: unknown, max: number): string {
  if (!text(value, max)) throw new InvalidItinerary()
  return value
}

function boolean(value: unknown): boolean {
  if (typeof value !== 'boolean') throw new InvalidItinerary()
  return value
}

export function isUuid(value: unknown): value is string {
  return typeof value === 'string' && UUID_PATTERN.test(value)
}

function policy(value: unknown) {
  const item = required(value, record)
  return {
    daily_start_minute: amount(item.daily_start_minute, 0, 1439),
    daily_end_minute: amount(item.daily_end_minute, 1, 1440),
    min_activity_seconds: amount(item.min_activity_seconds, 1, 86_400),
    max_activity_seconds: amount(item.max_activity_seconds, 1, 86_400),
    travel_buffer_seconds: amount(item.travel_buffer_seconds, 0, 86_400),
    travel_mode: oneOf(item.travel_mode, TRAVEL_MODES),
  }
}

function travelLeg(value: unknown) {
  const item = required(value, record)
  const status = oneOf(item.status, ['available', 'unavailable'])
  const duration_seconds = item.duration_seconds === null ? null : amount(item.duration_seconds, 0, 604_800)
  if ((status === 'unavailable') !== (duration_seconds === null)) throw new InvalidItinerary()
  return {
    status, duration_seconds,
    mode: oneOf(item.mode, TRAVEL_MODES),
    buffer_seconds: amount(item.buffer_seconds, 0, 86_400),
  }
}

function activity(value: unknown) {
  const item = required(value, record)
  const starts_at = required(item.starts_at, timestamp)
  const ends_at = required(item.ends_at, timestamp)
  const cost_certainty = oneOf(item.cost_certainty, ['confirmed', 'estimated', 'unknown'])
  const estimated_cost_minor = item.estimated_cost_minor === null ? null : amount(item.estimated_cost_minor, 0, 100_000_000)
  if (Date.parse(starts_at) >= Date.parse(ends_at)
    || (cost_certainty === 'unknown') !== (estimated_cost_minor === null)) throw new InvalidItinerary()
  return {
    id: required(item.id, isUuid),
    title: label(item.title, 120),
    category: oneOf(item.category, ['sightseeing', 'food', 'culture', 'outdoors', 'shopping', 'other']),
    starts_at, ends_at,
    location_label: item.location_label === null ? null : label(item.location_label, 200),
    estimated_cost_minor, cost_certainty,
    cost_basis: oneOf(item.cost_basis, ['per_person', 'group']),
    travel_from_previous: item.travel_from_previous === null ? null : travelLeg(item.travel_from_previous),
  }
}

function day(value: unknown) {
  const item = required(value, record)
  return {
    id: required(item.id, isUuid),
    date: required(item.date, calendarDate),
    activities: arrayOf(item.activities, activity, 1, 4),
  }
}

function budget(value: unknown) {
  const item = required(value, record)
  return {
    currency: oneOf(item.currency, ['USD']),
    group_budget_minor: item.group_budget_minor === null ? null : amount(item.group_budget_minor),
    confirmed_group_minor: amount(item.confirmed_group_minor),
    estimated_group_minor: amount(item.estimated_group_minor),
    known_group_minor: amount(item.known_group_minor),
    unknown_cost_count: amount(item.unknown_cost_count, 0, 112),
  }
}

function warning(value: unknown) {
  const item = required(value, record)
  return {
    code: oneOf(item.code, ['HOURS_UNKNOWN', 'BUDGET_UNKNOWN', 'COST_UNKNOWN', 'COST_ESTIMATED',
      'PREFERENCES_NOT_VERIFIED', 'ROUTE_UNVERIFIED']),
    severity: oneOf(item.severity, ['warning']),
    activity_ids: arrayOf(item.activity_ids, (id) => required(id, isUuid), 0, 56),
    message: label(item.message, 300),
  }
}

function coverage(value: unknown) {
  const item = required(value, record)
  return {
    category: oneOf(item.category, ['temporal', 'overlap', 'travel', 'hours', 'budget', 'preferences']),
    status: oneOf(item.status, ['passed', 'unverified', 'not_applicable']),
  }
}

function validation(value: unknown) {
  const item = required(value, record)
  return {
    status: oneOf(item.status, ['FEASIBLE', 'UNVERIFIED']),
    repair_outcome: oneOf(item.repair_outcome, ['ALREADY_FEASIBLE', 'REPAIRED', 'UNVERIFIED']),
    save_eligible: boolean(item.save_eligible),
    acknowledgement_required: boolean(item.acknowledgement_required),
    coverage: arrayOf(item.coverage, coverage, 6, 6),
    issues: arrayOf(item.issues, warning, 0, 116),
  }
}

function itinerary(item: Record<string, unknown>, tripId: string) {
  const trip_id = required(item.trip_id, isUuid)
  if (trip_id.toLowerCase() !== tripId.toLowerCase()) throw new InvalidItinerary()
  // Copy only documented fields. This is wire validation, not feasibility revalidation.
  return {
    trip_id,
    trip_version: amount(item.trip_version, 1, 2_147_483_647),
    generation_id: required(item.generation_id, isUuid),
    data_mode: oneOf(item.data_mode, ['synthetic']),
    model_mode: oneOf(item.model_mode, ['mock']),
    timezone: label(item.timezone, 64),
    policy: policy(item.policy),
    validation: validation(item.validation),
    budget: budget(item.budget),
    days: arrayOf(item.days, day, 1, 14),
  }
}

export function readPreview(value: unknown, tripId: string, baseVersion: number) {
  const item = required(value, record)
  const plan = itinerary(item, tripId)
  if (plan.trip_version !== baseVersion) throw new InvalidItinerary()
  return { ...plan, state: oneOf(item.state, ['preview']), expires_at: required(item.expires_at, timestamp) }
}

export function readSaved(value: unknown, tripId: string) {
  const item = required(value, record)
  const plan = itinerary(item, tripId)
  if (!plan.validation.save_eligible) throw new InvalidItinerary()
  return { ...plan, state: oneOf(item.state, ['saved']), saved_at: required(item.saved_at, timestamp) }
}

export type ItineraryActivity = ReturnType<typeof activity>
export type ItineraryDay = ReturnType<typeof day>
export type ItineraryBudget = ReturnType<typeof budget>
export type ItineraryValidation = ReturnType<typeof validation>
export type ItineraryWarning = ReturnType<typeof warning>
export type ItineraryTravelLeg = ReturnType<typeof travelLeg>
export type ItineraryPreview = ReturnType<typeof readPreview>
export type SavedItinerary = ReturnType<typeof readSaved>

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

const CATEGORIES = ['sightseeing', 'food', 'culture', 'outdoors', 'shopping', 'other'] as const
const COST_BASES = ['per_person', 'group'] as const

function activityFields(value: unknown) {
  const item = required(value, record)
  const starts_at = required(item.starts_at, timestamp)
  const ends_at = required(item.ends_at, timestamp)
  const estimated_cost_minor = item.estimated_cost_minor === null ? null : amount(item.estimated_cost_minor, 0, 100_000_000)
  if (reviewedInstant(starts_at) >= reviewedInstant(ends_at)) throw new InvalidItinerary()
  return {
    id: required(item.id, isUuid),
    title: label(item.title, 120),
    category: oneOf(item.category, CATEGORIES),
    starts_at, ends_at,
    location_label: item.location_label === null ? null : label(item.location_label, 200),
    estimated_cost_minor,
  }
}

function activity(value: unknown) {
  const item = required(value, record)
  const fields = activityFields(item)
  const cost_certainty = oneOf(item.cost_certainty, ['confirmed', 'estimated', 'unknown'])
  if ((cost_certainty === 'unknown') !== (fields.estimated_cost_minor === null)) throw new InvalidItinerary()
  return {
    ...fields, cost_certainty,
    cost_basis: oneOf(item.cost_basis, COST_BASES),
    travel_from_previous: item.travel_from_previous === null ? null : travelLeg(item.travel_from_previous),
  }
}

function day<T>(value: unknown, readActivity: (value: unknown) => T, minimum = 1) {
  const item = required(value, record)
  return {
    id: required(item.id, isUuid),
    date: required(item.date, calendarDate),
    activities: arrayOf(item.activities, readActivity, minimum, 4),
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

function findings(value: unknown) {
  const item = required(value, record)
  return {
    status: oneOf(item.status, ['FEASIBLE', 'UNVERIFIED']),
    coverage: arrayOf(item.coverage, coverage, 6, 6),
    issues: arrayOf(item.issues, warning, 0, 116),
  }
}

function validation(value: unknown) {
  const item = required(value, record)
  return {
    ...findings(item),
    repair_outcome: oneOf(item.repair_outcome, ['ALREADY_FEASIBLE', 'REPAIRED', 'UNVERIFIED']),
    save_eligible: boolean(item.save_eligible),
    acknowledgement_required: boolean(item.acknowledgement_required),
  }
}

const SOURCE_VERSION = /^[A-Za-z0-9]+(?:[._-][A-Za-z0-9]+)*$/

function sourceToken(value: unknown, pattern: RegExp) {
  const token = label(value, 64)
  if (!pattern.test(token)) throw new InvalidItinerary()
  return token
}

function reviewedTravelLeg(value: unknown) {
  const item = required(value, record)
  const leg = { ...travelLeg(item), mode: oneOf(item.mode, ['walking']) }
  if (leg.status === 'unavailable') {
    if (item.classification !== null || item.source_version !== null || item.observed_at !== null) {
      throw new InvalidItinerary()
    }
    return { ...leg, classification: null, source_version: null, observed_at: null }
  }
  if (leg.duration_seconds === 0) throw new InvalidItinerary()
  return {
    ...leg,
    classification: oneOf(item.classification, ['observed', 'engine_estimate']),
    source_version: sourceToken(item.source_version, SOURCE_VERSION),
    observed_at: required(item.observed_at, timestamp),
  }
}

function reviewedSource(value: unknown) {
  const source = required(value, record)
  return {
    origin: oneOf(source.origin, ['wikidata', 'original_observation']),
    version: sourceToken(source.version, SOURCE_VERSION),
    observed_at: required(source.observed_at, timestamp),
  }
}

function reviewedActivity(value: unknown) {
  const item = required(value, record)
  return {
    ...activity(item),
    source: reviewedSource(item.source),
    hours_status: oneOf(item.hours_status, ['verified', 'unknown']),
    travel_from_previous: item.travel_from_previous === null ? null : reviewedTravelLeg(item.travel_from_previous),
  }
}

function reviewedInference(item: Record<string, unknown>) {
  const model_mode = oneOf(item.model_mode, ['mock', 'live'])
  if (model_mode === 'live') {
    return { model_mode, provider: oneOf(item.provider, ['groq']), model: oneOf(item.model, ['openai/gpt-oss-20b']) }
  }
  if (item.model !== null) throw new InvalidItinerary()
  return { model_mode, provider: oneOf(item.provider, ['mock']), model: null }
}

// The backend emits up to six fractional digits; Date.parse keeps only three.
function reviewedInstant(value: string) {
  const fraction = /\.(\d{1,6})/.exec(value)?.[1] ?? ''
  return BigInt(Date.parse(value)) * 1000n + BigInt(fraction.padEnd(6, '0').slice(3))
}

function reviewedFields(
  item: Record<string, unknown>,
  schedule: { policy: ReturnType<typeof policy>; validation: ReturnType<typeof validation> },
) {
  const evidence_as_of = required(item.evidence_as_of, timestamp)
  const evidence_fresh_until = required(item.evidence_fresh_until, timestamp)
  const reviewedAt = reviewedInstant(evidence_as_of)
  if (schedule.policy.travel_mode !== 'walking' || reviewedAt >= reviewedInstant(evidence_fresh_until)) {
    throw new InvalidItinerary()
  }
  const days = arrayOf(item.days, (value) => day(value, reviewedActivity), 1, 14)
  const unknownHours = new Set<string>()
  let unavailableTravel = false
  for (const day of days) {
    for (const [index, activity] of day.activities.entries()) {
      const leg = activity.travel_from_previous
      if ((index === 0) !== (leg === null)
        || reviewedInstant(activity.source.observed_at) > reviewedAt
        || (leg?.observed_at && reviewedInstant(leg.observed_at) > reviewedAt)
        || (leg && leg.buffer_seconds !== schedule.policy.travel_buffer_seconds)) {
        throw new InvalidItinerary()
      }
      if (activity.hours_status === 'unknown') unknownHours.add(activity.id.toLowerCase())
      unavailableTravel ||= leg?.status === 'unavailable'
    }
  }
  const { status, issues, coverage, save_eligible, acknowledgement_required, repair_outcome } = schedule.validation
  const unverified = status === 'UNVERIFIED'
  const checks = new Set(coverage.map((check) => check.category))
  const warningChecks = {
    HOURS_UNKNOWN: 'hours', BUDGET_UNKNOWN: 'budget', COST_UNKNOWN: 'budget',
    COST_ESTIMATED: 'budget', PREFERENCES_NOT_VERIFIED: 'preferences', ROUTE_UNVERIFIED: 'travel',
  } as const
  const warnedChecks = new Set<string>(issues.map((issue) => warningChecks[issue.code]))
  const reportedHours = new Set(issues.filter((issue) => issue.code === 'HOURS_UNKNOWN')
    .flatMap((issue) => issue.activity_ids.map((id) => id.toLowerCase())))
  if (checks.size !== 6
    || coverage.some((check) => (check.status === 'unverified') !== warnedChecks.has(check.category))
    || unverified !== (issues.length > 0)
    || unverified !== (repair_outcome === 'UNVERIFIED')
    || acknowledgement_required !== (unverified && save_eligible)
    || unavailableTravel !== warnedChecks.has('travel')
    || (unavailableTravel && save_eligible)
    || unknownHours.size !== reportedHours.size
    || [...unknownHours].some((id) => !reportedHours.has(id))) {
    throw new InvalidItinerary()
  }
  return {
    ...reviewedInference(item), days,
    destination_id: sourceToken(item.destination_id, /^[a-z0-9]+(?:[-_][a-z0-9]+)*$/),
    catalog_version: sourceToken(item.catalog_version, SOURCE_VERSION),
    attribution: label(item.attribution, 4096),
    evidence_as_of, evidence_fresh_until,
  }
}

function scheduleFields(item: Record<string, unknown>, tripId: string) {
  const trip_id = required(item.trip_id, isUuid)
  if (trip_id.toLowerCase() !== tripId.toLowerCase()) throw new InvalidItinerary()
  // Copy only documented fields. This is wire validation, not feasibility revalidation.
  return {
    trip_id,
    trip_version: amount(item.trip_version, 1, 2_147_483_647),
    generation_id: required(item.generation_id, isUuid),
    timezone: label(item.timezone, 64),
    policy: policy(item.policy),
    budget: budget(item.budget),
  }
}

function itinerary(item: Record<string, unknown>, tripId: string) {
  const schedule = { ...scheduleFields(item, tripId), validation: validation(item.validation) }
  const data_mode = oneOf(item.data_mode, ['synthetic', 'reviewed'])
  if (data_mode === 'synthetic') {
    if (item.provider !== undefined || item.model !== undefined) throw new InvalidItinerary()
    return {
      ...schedule, data_mode, model_mode: oneOf(item.model_mode, ['mock']),
      days: arrayOf(item.days, (value) => day(value, activity), 1, 14),
    }
  }
  return { ...schedule, data_mode, ...reviewedFields(item, schedule) }
}

export function readPreview(value: unknown, tripId: string, baseVersion: number) {
  const item = required(value, record)
  const plan = itinerary(item, tripId)
  if (plan.trip_version !== baseVersion) throw new InvalidItinerary()
  const expires_at = required(item.expires_at, timestamp)
  if (plan.data_mode === 'reviewed' && (
    reviewedInstant(expires_at) <= reviewedInstant(plan.evidence_as_of)
    || reviewedInstant(expires_at) > reviewedInstant(plan.evidence_fresh_until)
  )) throw new InvalidItinerary()
  return { ...plan, state: oneOf(item.state, ['preview']), expires_at }
}

export function readSaved(value: unknown, tripId: string) {
  const item = required(value, record)
  const plan = itinerary(item, tripId)
  if (!plan.validation.save_eligible) throw new InvalidItinerary()
  const saved_at = required(item.saved_at, timestamp)
  if (plan.data_mode === 'reviewed' && (
    reviewedInstant(saved_at) < reviewedInstant(plan.evidence_as_of)
    || reviewedInstant(saved_at) >= reviewedInstant(plan.evidence_fresh_until)
  )) throw new InvalidItinerary()
  return { ...plan, state: oneOf(item.state, ['saved']), saved_at }
}

function editedActivity(value: unknown) {
  const item = required(value, record)
  const fields = activityFields(item)
  const origin = oneOf(item.origin, ['synthetic', 'reviewed', 'user_entered'])
  const locked = boolean(item.locked)
  const source = item.source === null ? null : reviewedSource(item.source)
  const hours_status = oneOf(item.hours_status, ['unknown', 'verified'])
  const cost_certainty = oneOf(item.cost_certainty, ['confirmed', 'estimated', 'unknown', 'user'])
  const cost_basis = item.cost_basis === null ? null : oneOf(item.cost_basis, COST_BASES)
  const rawLeg = item.travel_from_previous
  const leg = rawLeg === null ? null : travelLeg(rawLeg)
  const sourcedLeg = record(rawLeg) && (
    'classification' in rawLeg || 'source_version' in rawLeg || 'observed_at' in rawLeg
  )
  if ((origin === 'reviewed') !== (source !== null)
    || (source === null && hours_status !== 'unknown')
    || (cost_certainty === 'unknown') !== (fields.estimated_cost_minor === null)
    || (origin !== 'user_entered' && cost_basis === null)
    || (origin === 'user_entered' && (leg?.status === 'available'
      || (cost_certainty !== 'user' && cost_certainty !== 'unknown')
      || (cost_certainty === 'unknown' && cost_basis !== null)))
    || (leg?.status === 'available' && sourcedLeg !== (origin === 'reviewed'))) {
    throw new InvalidItinerary()
  }
  return {
    ...fields, origin, locked, source, hours_status, cost_certainty, cost_basis,
    travel_from_previous: sourcedLeg ? reviewedTravelLeg(rawLeg) : leg,
  }
}

function generationHistory(value: unknown) {
  const item = required(value, record)
  const data_mode = oneOf(item.data_mode, ['synthetic', 'reviewed'])
  const saved_at = required(item.saved_at, timestamp)
  if (data_mode === 'synthetic') {
    if (item.model !== undefined && item.model !== null) throw new InvalidItinerary()
    const provider = item.provider == null ? item.provider : oneOf(item.provider, ['mock'])
    return { data_mode, saved_at, model_mode: oneOf(item.model_mode, ['mock']), provider, model: item.model }
  }
  const evidence_as_of = required(item.evidence_as_of, timestamp)
  const evidence_fresh_until = required(item.evidence_fresh_until, timestamp)
  if (reviewedInstant(saved_at) < reviewedInstant(evidence_as_of)
    || reviewedInstant(saved_at) >= reviewedInstant(evidence_fresh_until)) throw new InvalidItinerary()
  return {
    data_mode, saved_at, ...reviewedInference(item),
    destination_id: sourceToken(item.destination_id, /^[a-z0-9]+(?:[-_][a-z0-9]+)*$/),
    catalog_version: sourceToken(item.catalog_version, SOURCE_VERSION),
    attribution: label(item.attribution, 4096),
    evidence_as_of, evidence_fresh_until,
  }
}

function readEdited(item: Record<string, unknown>, tripId: string) {
  const schedule = scheduleFields(item, tripId)
  const historical_generation = generationHistory(item.historical_generation)
  const days = arrayOf(item.days, (value) => day(value, editedActivity, 0), 0, 14)
  const validation = findings(item.validation)
  const user_group_minor = amount(required(item.budget, record).user_group_minor)
  const stops = days.flatMap((day) => day.activities)
  const activityIds = new Set(stops.map((stop) => stop.id.toLowerCase()))
  const unknownCosts = stops.filter((stop) => stop.estimated_cost_minor === null || stop.cost_basis === null)
  if (new Set(days.map((item) => item.id.toLowerCase())).size !== days.length
    || activityIds.size !== stops.length
    || validation.issues.some((issue) => issue.activity_ids.some((id) => !activityIds.has(id.toLowerCase())))
    || unknownCosts.length !== schedule.budget.unknown_cost_count
    || days.some((item, index) => index > 0 && days[index - 1].date >= item.date)
    || user_group_minor > schedule.budget.confirmed_group_minor
    || schedule.budget.known_group_minor !== schedule.budget.confirmed_group_minor + schedule.budget.estimated_group_minor
    || (historical_generation.data_mode === 'reviewed' && schedule.policy.travel_mode !== 'walking')) {
    throw new InvalidItinerary()
  }
  const reviewedAt = historical_generation.data_mode === 'reviewed'
    ? reviewedInstant(historical_generation.evidence_as_of) : null
  for (const { activities } of days) {
    for (const [index, stop] of activities.entries()) {
      const leg = stop.travel_from_previous
      if ((stop.origin !== 'user_entered' && stop.origin !== historical_generation.data_mode)
        || (reviewedAt !== null && stop.source && reviewedInstant(stop.source.observed_at) > reviewedAt)
        || (reviewedAt !== null && leg && 'observed_at' in leg && typeof leg.observed_at === 'string'
          && reviewedInstant(leg.observed_at) > reviewedAt)
        || (index === 0) !== (leg === null)
        || (leg && (leg.mode !== schedule.policy.travel_mode || leg.buffer_seconds !== schedule.policy.travel_buffer_seconds))
        || (index > 0 && reviewedInstant(activities[index - 1].ends_at) > reviewedInstant(stop.starts_at))) {
        throw new InvalidItinerary()
      }
    }
  }
  return {
    ...schedule, days, historical_generation, validation,
    budget: { ...schedule.budget, user_group_minor },
    data_mode: oneOf(item.data_mode, ['manual']), state: oneOf(item.state, ['saved']),
  }
}

export function readCanonicalSaved(value: unknown, tripId: string) {
  const item = required(value, record)
  return item.data_mode === 'manual' ? readEdited(item, tripId) : readSaved(item, tripId)
}

export type ItineraryActivity = ItineraryDay['activities'][number] | ReturnType<typeof editedActivity>
export type ItineraryDay = ItineraryPreview['days'][number]
export type ItineraryBudget = ReturnType<typeof budget>
export type ItineraryValidation = ReturnType<typeof validation>
export type ItineraryWarning = ReturnType<typeof warning>
export type ItineraryTravelLeg = NonNullable<ItineraryActivity['travel_from_previous']>
export type ItineraryPreview = ReturnType<typeof readPreview>
export type SavedItinerary = ReturnType<typeof readCanonicalSaved>
export type EditedSavedItinerary = Extract<SavedItinerary, { data_mode: 'manual' }>

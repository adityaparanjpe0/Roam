import type { ItineraryPreview, SavedItinerary } from '../api/itineraries'

export const TRIP_ID = '77ed0371-c4c6-4a3d-a85a-8494a49f0a12'
export const OTHER_TRIP_ID = '401ec606-ab67-49a7-846c-42dc13945b16'
export const GENERATION_ID = 'ecd87e2c-24b2-44a8-a57d-1f8d7c722616'
export const REQUEST_KEY = 'b539122e-b09e-4897-a680-ac92f9a70c75'
export const TRIP_PATH = `/api/v1/trips/${TRIP_ID}`
export const CSRF = 'x'.repeat(43)

type SyntheticPreview = Extract<ItineraryPreview, { data_mode: 'synthetic' }>

export function previewFixture(expires_at = new Date(Date.now() + 30 * 60_000).toISOString()): SyntheticPreview {
  return {
    trip_id: TRIP_ID, trip_version: 1, generation_id: GENERATION_ID, state: 'preview', expires_at,
    data_mode: 'synthetic', model_mode: 'mock', timezone: 'America/New_York',
    policy: {
      daily_start_minute: 540, daily_end_minute: 1140, min_activity_seconds: 1800,
      max_activity_seconds: 10800, travel_buffer_seconds: 900, travel_mode: 'walking',
    },
    validation: {
      status: 'UNVERIFIED', repair_outcome: 'UNVERIFIED', save_eligible: true, acknowledgement_required: true,
      coverage: [
        { category: 'temporal', status: 'passed' }, { category: 'overlap', status: 'not_applicable' },
        { category: 'travel', status: 'not_applicable' }, { category: 'hours', status: 'passed' },
        { category: 'budget', status: 'unverified' }, { category: 'preferences', status: 'passed' },
      ],
      issues: [{ code: 'COST_UNKNOWN', severity: 'warning', activity_ids: [REQUEST_KEY], message: 'Cost is unknown.' }],
    },
    budget: {
      currency: 'USD', group_budget_minor: 20_000, confirmed_group_minor: 0,
      estimated_group_minor: 0, known_group_minor: 0, unknown_cost_count: 1,
    },
    days: [{
      id: OTHER_TRIP_ID, date: '2030-01-01',
      activities: [{
        id: REQUEST_KEY, title: 'Synthetic lunch', category: 'food',
        starts_at: '2030-01-01T15:00:00Z', ends_at: '2030-01-01T16:00:00Z',
        location_label: null, cost_basis: 'group', cost_certainty: 'unknown',
        estimated_cost_minor: null, travel_from_previous: null,
      }],
    }],
  }
}

export function savedFixture(trip_version = 2): SavedItinerary {
  const preview = previewFixture()
  return {
    trip_id: preview.trip_id, trip_version, generation_id: preview.generation_id,
    data_mode: preview.data_mode, model_mode: preview.model_mode, timezone: preview.timezone,
    policy: preview.policy, validation: preview.validation, budget: preview.budget, days: preview.days,
    state: 'saved', saved_at: '2030-01-01T12:00:00Z',
  }
}

/** Two-day demo for timeline and visual checks; no real places or route data. */
export function multiDayPreview(): SyntheticPreview {
  const plan = previewFixture()
  const base = plan.days[0].activities[0]
  const travel = { mode: 'walking', status: 'available', duration_seconds: 840, buffer_seconds: 900 } as const
  const dayOne = [
    { ...base, title: 'Lantern Market tasting', location_label: 'Lantern Market', starts_at: '2030-01-01T15:00:00Z', ends_at: '2030-01-01T16:00:00Z' },
    { ...base, id: '5863ad74-75f9-48cb-9cd2-16082dc33701', title: 'Juniper Print Studio', category: 'culture' as const,
      starts_at: '2030-01-01T16:45:00Z', ends_at: '2030-01-01T17:45:00Z',
      estimated_cost_minor: 1800, cost_certainty: 'estimated' as const, cost_basis: 'per_person' as const, travel_from_previous: travel },
    { ...base, id: 'dd2fd7d1-65df-465f-8eb6-ee778018b2db', title: 'Cedar Canal garden walk', category: 'outdoors' as const,
      starts_at: '2030-01-01T18:30:00Z', ends_at: '2030-01-01T19:15:00Z',
      estimated_cost_minor: 0, cost_certainty: 'confirmed' as const, travel_from_previous: travel },
  ]
  const dayTwo = [{
    ...base, id: 'e259972d-d03b-4c2d-9ac2-fc13753c9b01', title: 'Paper Harbor gallery', category: 'culture' as const,
    starts_at: '2030-01-02T15:30:00Z', ends_at: '2030-01-02T16:20:00Z',
    estimated_cost_minor: 1200, cost_certainty: 'confirmed' as const,
  }]
  return {
    ...plan,
    days: [{ ...plan.days[0], activities: dayOne }, {
      id: 'a5a06be7-0796-459e-8ee6-4e764046d621', date: '2030-01-02', activities: dayTwo,
    }],
    budget: { ...plan.budget, known_group_minor: 4800, confirmed_group_minor: 1200, estimated_group_minor: 3600 },
    validation: {
      ...plan.validation,
      coverage: plan.validation.coverage.map((check) => ({
        ...check,
        status: check.category === 'hours' ? 'unverified' : ['travel', 'overlap'].includes(check.category) ? 'passed' : check.status,
      })),
      issues: [...plan.validation.issues,
        { code: 'HOURS_UNKNOWN', activity_ids: [dayOne[0].id], severity: 'warning', message: 'Opening hours could not be verified.' },
        { code: 'COST_ESTIMATED', activity_ids: [dayOne[1].id], severity: 'warning', message: 'Some costs are estimated.' },
      ],
    },
  }
}

export function errorResponse(code: string, status: number, details: Record<string, unknown> = {}): Response {
  return Response.json({ error: { code, request_id: REQUEST_KEY, message: 'private upstream text', details } }, { status })
}

export function reviewedFixture() {
  const plan = multiDayPreview()
  const observed_at = '2029-12-31T12:00:00Z'
  return {
    ...plan,
    data_mode: 'reviewed', provider: 'mock', model: null,
    destination_id: 'fixture_city', catalog_version: 'fixture-v1',
    attribution: 'Fictional review fixture',
    evidence_as_of: '2030-01-01T12:00:00Z',
    evidence_fresh_until: '2030-01-02T12:00:00Z',
    expires_at: '2030-01-01T12:30:00Z',
    days: plan.days.map((day) => ({
      ...day,
      activities: day.activities.map((activity) => ({
        ...activity,
        hours_status: activity.id === REQUEST_KEY && day === plan.days[0] ? 'unknown' : 'verified',
        source: { origin: 'original_observation', version: 'fixture-v1', observed_at },
        travel_from_previous: activity.travel_from_previous && {
          ...activity.travel_from_previous,
          classification: 'engine_estimate', source_version: 'walk-v1', observed_at,
        },
      })),
    })),
  }
}

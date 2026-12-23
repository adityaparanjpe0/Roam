import type { ItineraryPreview, SavedItinerary } from '../api/itineraries'

export const TRIP_ID = '77ed0371-c4c6-4a3d-a85a-8494a49f0a12'
export const OTHER_TRIP_ID = '401ec606-ab67-49a7-846c-42dc13945b16'
export const GENERATION_ID = 'ecd87e2c-24b2-44a8-a57d-1f8d7c722616'
export const REQUEST_KEY = 'b539122e-b09e-4897-a680-ac92f9a70c75'
export const TRIP_PATH = `/api/v1/trips/${TRIP_ID}`
export const CSRF = 'x'.repeat(43)

export function previewFixture(expires_at = new Date(Date.now() + 30 * 60_000).toISOString()): ItineraryPreview {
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

export function errorResponse(code: string, status: number, details: Record<string, unknown> = {}): Response {
  return Response.json({ error: { code, request_id: REQUEST_KEY, message: 'private upstream text', details } }, { status })
}

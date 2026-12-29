import { useState } from 'react'
import type { ReactNode } from 'react'
import type { ItineraryActivity, ItineraryBudget, ItineraryPreview, ItineraryWarning, SavedItinerary } from '../../api/itineraries'
import { formatTripBudget, formatTripDate } from './tripFormatting'

type Plan = ItineraryPreview | SavedItinerary
const dayLabel = new Intl.DateTimeFormat('en-US', {
  weekday: 'short', month: 'short', day: 'numeric', timeZone: 'UTC',
})
const evidenceDate = new Intl.DateTimeFormat('en-US', {
  dateStyle: 'medium', timeStyle: 'short', timeZone: 'UTC',
})

function EvidenceTime({ value }: { value: string }) {
  return <time dateTime={value}>{evidenceDate.format(new Date(value))} UTC</time>
}
const WARNINGS: Record<ItineraryWarning['code'], string> = {
  HOURS_UNKNOWN: 'Opening hours could not be verified.',
  BUDGET_UNKNOWN: 'The trip budget was not specified.',
  COST_UNKNOWN: 'Some costs are unknown and excluded from the known subtotal.',
  COST_ESTIMATED: 'Some costs are estimates, not confirmed prices.',
  PREFERENCES_NOT_VERIFIED: 'Some preferences could not be verified.',
  ROUTE_UNVERIFIED: 'At least one travel segment could not be verified.',
}

function duration(seconds: number): string {
  const whole = Math.round(seconds)
  const hours = Math.floor(whole / 3600)
  const minutes = Math.floor(whole % 3600 / 60)
  const remainder = whole % 60
  return [hours ? `${hours} hr` : '', minutes ? `${minutes} min` : '',
    remainder ? `${remainder} sec` : ''].filter(Boolean).join(' ') || '0 min'
}

function tripClock(timeZone: string): Intl.DateTimeFormat {
  const options = { hour: 'numeric', minute: '2-digit' } as const
  try {
    return new Intl.DateTimeFormat('en-US', { ...options, timeZone })
  } catch {
    return new Intl.DateTimeFormat('en-US', { ...options, timeZone: 'UTC' })
  }
}

function Budget({ budget, synthetic }: { budget: ItineraryBudget; synthetic: boolean }) {
  const money = (minor: number | null) => formatTripBudget(minor, budget.currency)
  const remaining = synthetic && budget.group_budget_minor !== null ? budget.group_budget_minor - budget.known_group_minor : null
  return <aside className="itinerary-budget" aria-label="Trip budget">
    <h4>Trip budget</h4>
    <p className="itinerary-muted">Whole group · {budget.currency}</p>
    <dl>
      <div><dt>Budget</dt><dd>{money(budget.group_budget_minor)}</dd></div>
      <div><dt>{'user_group_minor' in budget ? 'Confirmed and user-provided costs' : 'Confirmed costs'}</dt><dd>{money(budget.confirmed_group_minor)}</dd></div>
      <div><dt>Estimated costs</dt><dd>{money(budget.estimated_group_minor)}</dd></div>
      <div className="itinerary-budget-total"><dt>Known subtotal</dt><dd>{money(budget.known_group_minor)}</dd></div>
      {remaining !== null && <div><dt>Budget less known costs</dt><dd>{money(remaining)}</dd></div>}
      <div><dt>Unknown costs</dt><dd>{budget.unknown_cost_count}</dd></div>
    </dl>
    {(budget.unknown_cost_count > 0 || budget.estimated_group_minor > 0)
      && <p className="itinerary-muted">The subtotal may include estimates and excludes any unknown costs.</p>}
  </aside>
}

function reviewedCost(activity: ItineraryActivity, currency: string) {
  const amount = activity.estimated_cost_minor
  if (amount === null) return 'Cost unknown'
  const basis = activity.cost_basis === 'group' ? 'whole group' : 'per person'
  if (amount === 0 && activity.cost_certainty === 'confirmed') return `Free · ${basis}`
  const price = formatTripBudget(amount, currency)
  return `${activity.cost_certainty === 'estimated' ? 'Estimated ' : ''}${price} · ${basis}`
}

function Warnings({ plan }: { plan: Plan }) {
  const { validation } = plan
  const repaired = 'repair_outcome' in validation && validation.repair_outcome === 'REPAIRED'
  const codes = [...new Set(validation.issues.map((issue) => issue.code))]
  if (!codes.length && !repaired) return null
  return <div className="itinerary-evidence">
    <h4>Planning notes</h4>
    {repaired && <p>Roam adjusted the schedule and checked it again against the available {plan.data_mode === 'synthetic' ? 'demo evidence' : 'reviewed evidence'}.</p>}
    {codes.length > 0 && <ul>{codes.map((code) => <li key={code}>{WARNINGS[code]}</li>)}</ul>}
  </div>
}

export default function ItineraryPlan({ plan, dayActions, activityActions }: {
  plan: Plan
  dayActions?: (date?: string) => ReactNode
  activityActions?: (stop: ItineraryActivity, date: string) => ReactNode
}) {
  const [dayId, setDayId] = useState(plan.days[0]?.id)
  const dayIndex = Math.max(0, plan.days.findIndex((day) => day.id === dayId))
  const day = plan.days[dayIndex]
  const clock = tripClock(plan.timezone)
  const zone = clock.resolvedOptions().timeZone
  const hoursChecked = plan.validation.coverage.some((check) => check.category === 'hours' && check.status === 'passed')
  const provenance = plan.data_mode === 'manual' ? plan.historical_generation : plan
  if (!day) return <>
    <p>No activities are saved in this itinerary.</p>
    {dayActions?.()}
  </>

  return <>
    {provenance.data_mode === 'reviewed' ? <div className="itinerary-sources">
      <p><strong>{plan.data_mode === 'manual' ? 'Original plan used reviewed places.' : 'Reviewed places.'}</strong> {provenance.model_mode === 'mock'
        ? 'The proposal was generated in demo mode, without live AI.'
        : 'The proposal was generated using live AI (Groq).'}</p>
      <p className="itinerary-muted">Attribution: {provenance.attribution}</p>
      <details>
        <summary>Evidence dates and limitations</summary>
        <dl>
          <div><dt>Evidence reviewed</dt><dd><EvidenceTime value={provenance.evidence_as_of} /></dd></div>
          <div><dt>Evidence valid until</dt><dd><EvidenceTime value={provenance.evidence_fresh_until} /></dd></div>
        </dl>
        <p className="itinerary-muted">These are historical evidence dates, not a live check of hours, prices, or availability.</p>
      </details>
    </div> : plan.data_mode === 'manual'
      ? <p className="itinerary-sources">The original itinerary used fictional demo data.</p>
      : <p className="itinerary-sources"><strong>Synthetic demonstration.</strong> Stops, routes, and costs are fictional, not destination recommendations.</p>}
    <div className="itinerary-plan-grid">
      <div className="itinerary-schedule">
        {plan.days.length > 1 && <nav className="itinerary-days" aria-label="Itinerary days">
          {plan.days.map((item, index) => <button type="button" key={item.id}
            aria-pressed={item.id === day.id} onClick={() => setDayId(item.id)}>
            <span>Day {index + 1}</span>
            <time dateTime={item.date}>{dayLabel.format(new Date(`${item.date}T00:00:00Z`))}</time>
          </button>)}
        </nav>}
        <div className="itinerary-day-heading" aria-live="polite" aria-atomic="true">
          <h4>Day {dayIndex + 1} <span>· <time dateTime={day.date}>{formatTripDate(day.date)}</time></span></h4>
          <p className="itinerary-muted">Times shown in {zone === plan.timezone || zone !== 'UTC' ? plan.timezone : 'UTC'}</p>
        </div>
        {dayActions?.(day.date)}
        {!day.activities.length && <p className="itinerary-muted">No activities on this day.</p>}
        <ol className="itinerary-timeline" aria-label={`Day ${dayIndex + 1} activities`}>
          {day.activities.map((activity, index) => {
            const next = day.activities[index + 1]
            const travel = next?.travel_from_previous
            const warnings = [...new Set(plan.validation.issues
              .filter((issue) => issue.activity_ids.includes(activity.id)
                && issue.code !== 'COST_UNKNOWN' && issue.code !== 'COST_ESTIMATED')
              .map((issue) => issue.code))]
            return <li key={activity.id}>
              <article className="itinerary-stop">
                <p className="itinerary-time">
                  <time dateTime={activity.starts_at}>{clock.format(new Date(activity.starts_at))}</time>
                  {' – '}
                  <time dateTime={activity.ends_at}>{clock.format(new Date(activity.ends_at))}</time>
                </p>
                <div className="itinerary-stop-detail">
                  <p className="itinerary-category">{activity.category}</p>
                  <h5>{activity.title}</h5>
                  {activity.location_label && <p className="itinerary-muted">{activity.location_label}</p>}
                  <p className="itinerary-stop-facts">
                    <span>{duration((Date.parse(activity.ends_at) - Date.parse(activity.starts_at)) / 1000)}</span>
                    <span>{plan.data_mode === 'reviewed' ? reviewedCost(activity, plan.budget.currency)
                      : activity.estimated_cost_minor === null ? 'Cost unknown'
                      : plan.data_mode === 'manual'
                        ? `${formatTripBudget(activity.estimated_cost_minor, plan.budget.currency)} · ${activity.cost_certainty === 'user' ? 'user-provided' : activity.cost_certainty} · ${activity.cost_basis === null ? 'basis unknown' : activity.cost_basis === 'group' ? 'whole group' : 'per person'}`
                        : `${formatTripBudget(activity.estimated_cost_minor, plan.budget.currency)} · ${activity.cost_certainty} ${activity.cost_basis === 'group' ? 'group cost' : 'per person'}`}</span>
                    {'hours_status' in activity
                      ? <span>{activity.hours_status === 'verified' ? 'Scheduled against reviewed hours' : 'Opening hours unknown'}</span>
                      : hoursChecked && <span>Demo hours checked</span>}
                  </p>
                  {'source' in activity && activity.source && <p className="itinerary-muted">
                    {activity.source.origin === 'wikidata' ? 'Wikidata' : 'Original observation'}
                    {' · Recorded '}<EvidenceTime value={activity.source.observed_at} />
                  </p>}
                  {warnings.length > 0 && <ul className="itinerary-stop-warnings">
                    {warnings.map((code) => <li key={code}>{WARNINGS[code]}</li>)}
                  </ul>}
                  {activityActions?.(activity, day.date)}
                </div>
              </article>
              {travel && <p className="itinerary-travel">
                <strong>To {next.title}:</strong>{' '}
                {travel.duration_seconds === null
                  ? ('classification' in travel ? 'Walking evidence unavailable' : 'Travel time unverified')
                  : <>{duration(travel.duration_seconds)} {travel.mode}
                    {'classification' in travel && <>{travel.classification === 'observed' ? ' · Observed walk' : ' · Estimated walk'}
                      {travel.observed_at && <> · Recorded <EvidenceTime value={travel.observed_at} /></>}</>}
                    {' · '}{duration(travel.buffer_seconds)} scheduling buffer</>}
              </p>}
            </li>
          })}
        </ol>
      </div>
      <Budget budget={plan.budget} synthetic={plan.data_mode === 'synthetic'} />
    </div>
    <Warnings plan={plan} />
  </>
}

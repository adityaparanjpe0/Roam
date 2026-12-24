import { useState } from 'react'
import type { ItineraryBudget, ItineraryPreview, ItineraryWarning, SavedItinerary } from '../../api/itineraries'
import { formatTripBudget, formatTripDate } from './tripFormatting'

type Plan = ItineraryPreview | SavedItinerary
const dayLabel = new Intl.DateTimeFormat('en-US', {
  weekday: 'short', month: 'short', day: 'numeric', timeZone: 'UTC',
})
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

function Budget({ budget }: { budget: ItineraryBudget }) {
  const money = (minor: number | null) => formatTripBudget(minor, budget.currency)
  const remaining = budget.group_budget_minor === null ? null : budget.group_budget_minor - budget.known_group_minor
  return <aside className="itinerary-budget" aria-label="Trip budget">
    <h4>Trip budget</h4>
    <p className="itinerary-muted">Whole group · {budget.currency}</p>
    <dl>
      <div><dt>Budget</dt><dd>{money(budget.group_budget_minor)}</dd></div>
      <div><dt>Confirmed costs</dt><dd>{money(budget.confirmed_group_minor)}</dd></div>
      <div><dt>Estimated costs</dt><dd>{money(budget.estimated_group_minor)}</dd></div>
      <div className="itinerary-budget-total"><dt>Known subtotal</dt><dd>{money(budget.known_group_minor)}</dd></div>
      {remaining !== null && <div><dt>Budget less known costs</dt><dd>{money(remaining)}</dd></div>}
      <div><dt>Unknown costs</dt><dd>{budget.unknown_cost_count}</dd></div>
    </dl>
    {(budget.unknown_cost_count > 0 || budget.estimated_group_minor > 0)
      && <p className="itinerary-muted">The subtotal may include estimates and excludes any unknown costs.</p>}
  </aside>
}

function Warnings({ plan }: { plan: Plan }) {
  const { validation } = plan
  const codes = [...new Set(validation.issues.map((issue) => issue.code))]
  if (!codes.length && validation.repair_outcome !== 'REPAIRED') return null
  return <div className="itinerary-evidence">
    <h4>Planning notes</h4>
    {validation.repair_outcome === 'REPAIRED' && <p>Roam adjusted the schedule and checked it again against the available demo evidence.</p>}
    {codes.length > 0 && <ul>{codes.map((code) => <li key={code}>{WARNINGS[code]}</li>)}</ul>}
  </div>
}

export default function ItineraryPlan({ plan }: { plan: Plan }) {
  const [dayId, setDayId] = useState(plan.days[0].id)
  const dayIndex = Math.max(0, plan.days.findIndex((day) => day.id === dayId))
  const day = plan.days[dayIndex]
  const clock = tripClock(plan.timezone)
  const zone = clock.resolvedOptions().timeZone
  const hoursChecked = plan.validation.coverage.some((check) => check.category === 'hours' && check.status === 'passed')

  return <>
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
                    <span>{activity.estimated_cost_minor === null ? 'Cost unknown'
                      : `${formatTripBudget(activity.estimated_cost_minor, plan.budget.currency)} · ${activity.cost_certainty} ${activity.cost_basis === 'group' ? 'group cost' : 'per person'}`}</span>
                    {hoursChecked && <span>Demo hours checked</span>}
                  </p>
                  {warnings.length > 0 && <ul className="itinerary-stop-warnings">
                    {warnings.map((code) => <li key={code}>{WARNINGS[code]}</li>)}
                  </ul>}
                </div>
              </article>
              {travel && <p className="itinerary-travel">
                <strong>To {next.title}:</strong>{' '}
                {travel.duration_seconds === null ? 'Travel time unverified'
                  : `${duration(travel.duration_seconds)} ${travel.mode}`}
                {' · '}{duration(travel.buffer_seconds)} scheduling buffer
              </p>}
            </li>
          })}
        </ol>
      </div>
      <Budget budget={plan.budget} />
    </div>
    <Warnings plan={plan} />
  </>
}

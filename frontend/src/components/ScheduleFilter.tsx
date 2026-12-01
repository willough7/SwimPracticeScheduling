import { useState } from 'react'
import type { Swimmer } from '../types'
import { fullName } from '../labels'
import NameSearch from './NameSearch'

type ScheduleFilterProps = {
  swimmers: Swimmer[]
  // The swimmer whose practices the schedule is showing, or null for everyone's
  selectedSwimmer: Swimmer | null
  onSelect: (swimmerId: number | null) => void
}

// The search box under the schedule. Picking a swimmer filters the schedule
// down to the practices they're assigned to, on every day tab, and shows
// their classes from their uploaded calendar alongside.
function ScheduleFilter({ swimmers, selectedSwimmer, onSelect }: ScheduleFilterProps) {
  const [search, setSearch] = useState('')

  // Once a swimmer is picked, show who it is with a button to clear it
  if (selectedSwimmer !== null) {
    return (
      <div className="schedule-filter">
        <span className="schedule-filter-label">
          Showing practices and <span className="schedule-filter-classes">classes</span> for{' '}
          <strong>{fullName(selectedSwimmer)}</strong>
          {!selectedSwimmer.has_schedule && (
            <span className="schedule-filter-note">No class schedule uploaded yet.</span>
          )}
        </span>
        <button className="button small" onClick={() => onSelect(null)}>
          Show all
        </button>
      </div>
    )
  }

  return (
    <div className="schedule-filter">
      <NameSearch
        swimmers={swimmers}
        value={search}
        onChange={setSearch}
        onPick={(swimmer) => {
          onSelect(swimmer.swimmer_id)
          setSearch('') // the box is replaced by the label; start empty next time
        }}
        placeholder="Filter schedule for one swimmer by name"
        className="schedule-filter-input"
      />
    </div>
  )
}

export default ScheduleFilter

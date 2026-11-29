import { formatTime, toMinutes } from '../time'
import type { Practice } from '../types'

// 1 pixel per minute = 60 pixels per hour
const PIXELS_PER_MINUTE = 1

// The grid always shows at least this range, and grows if a practice falls outside it.
const DEFAULT_FIRST_HOUR = 6
const DEFAULT_LAST_HOUR = 20

// How much a practice block shows depends on how tall it is (its length).
// These are the heights, in pixels, that each layout needs (see .practice in App.css):
const FULL_HEIGHT = 60 // title, time, and swimmer count on three lines
const TWO_LINE_HEIGHT = 40 // title and time on two lines
const ONE_LINE_HEIGHT = 24 // title and time side by side on one line
// Anything shorter gets one line in smaller text.

type BlockSize = 'full' | 'two-line' | 'one-line' | 'tiny'

function blockSize(height: number): BlockSize {
  if (height >= FULL_HEIGHT) return 'full'
  if (height >= TWO_LINE_HEIGHT) return 'two-line'
  if (height >= ONE_LINE_HEIGHT) return 'one-line'
  return 'tiny'
}

type ScheduleViewProps = {
  practices: Practice[]
  selectedPracticeId: number | null
  assignedCounts: Map<number, number> // practice_id -> number of swimmers assigned
  onSelectPractice: (practiceId: number) => void
  onOpenLanes: (practiceId: number) => void
  onPracticeContextMenu: (practiceId: number, x: number, y: number) => void
  // Clicking the schedule anywhere that isn't a practice
  onBackgroundClick: () => void
  // Shown instead of the default when there are no practices to draw
  emptyMessage?: string
}

// Puts overlapping practices in separate columns so they sit side by side
// (e.g. Saturday's lift 8-9 and swim 7-8:45). Each practice goes in the
// first column that is free by the time it starts.
function assignColumns(practices: Practice[]) {
  const sorted = [...practices].sort(
    (a, b) => toMinutes(a.start_time) - toMinutes(b.start_time),
  )
  const columnEnds: number[] = [] // columnEnds[i] = when the last practice in column i ends
  const columnOf = new Map<number, number>() // practice_id -> column

  for (const practice of sorted) {
    const start = toMinutes(practice.start_time)
    let column = columnEnds.findIndex((end) => end <= start)
    if (column === -1) {
      column = columnEnds.length
      columnEnds.push(0)
    }
    columnEnds[column] = toMinutes(practice.end_time)
    columnOf.set(practice.practice_id, column)
  }

  return { columnOf, columnCount: Math.max(columnEnds.length, 1) }
}

function ScheduleView({
  practices,
  selectedPracticeId,
  assignedCounts,
  onSelectPractice,
  onOpenLanes,
  onPracticeContextMenu,
  onBackgroundClick,
  emptyMessage = 'No practices on this day.',
}: ScheduleViewProps) {
  const startHours = practices.map((p) => Math.floor(toMinutes(p.start_time) / 60))
  const endHours = practices.map((p) => Math.ceil(toMinutes(p.end_time) / 60))
  const firstHour = Math.min(DEFAULT_FIRST_HOUR, ...startHours)
  const lastHour = Math.max(DEFAULT_LAST_HOUR, ...endHours)

  // [firstHour, firstHour + 1, ..., lastHour], one line per hour
  const hours = Array.from({ length: lastHour - firstHour + 1 }, (_, i) => firstHour + i)
  const { columnOf, columnCount } = assignColumns(practices)

  // How far down the grid a time of day is drawn
  function topFor(minutes: number) {
    return (minutes - firstHour * 60) * PIXELS_PER_MINUTE
  }

  return (
    <div
      className="schedule"
      onClick={(event) => {
        // Clicks on a practice bubble up to here too, so check what was actually
        // clicked: closest() looks from it up through its parents for a practice.
        if ((event.target as Element).closest('.practice') === null) {
          onBackgroundClick()
        }
      }}
    >
      {practices.length === 0 && <p className="schedule-empty">{emptyMessage}</p>}

      <div
        className="schedule-grid"
        style={{ height: (lastHour - firstHour) * 60 * PIXELS_PER_MINUTE }}
      >
        {hours.map((hour) => (
          <div key={hour} className="hour-line" style={{ top: topFor(hour * 60) }}>
            <span className="hour-label">{formatTime(hour * 60)}</span>
          </div>
        ))}

        <div className="practice-area">
          {practices.map((practice) => {
            const start = toMinutes(practice.start_time)
            const end = toMinutes(practice.end_time)
            const column = columnOf.get(practice.practice_id) ?? 0
            const isSelected = practice.practice_id === selectedPracticeId
            const count = assignedCounts.get(practice.practice_id) ?? 0
            const height = (end - start) * PIXELS_PER_MINUTE
            const size = blockSize(height)
            const timeText = `${formatTime(start)} – ${formatTime(end)}`
            const countText = `${count} ${count === 1 ? 'swimmer' : 'swimmers'}`

            return (
              <button
                key={practice.practice_id}
                className={`practice size-${size}${isSelected ? ' selected' : ''}`}
                // Hovering shows everything, even what a short block leaves out
                title={`${practice.practice_title}\n${timeText}\n${countText}`}
                style={{
                  top: topFor(start),
                  height,
                  left: `${(column / columnCount) * 100}%`,
                  width: `calc(${100 / columnCount}% - 4px)`,
                }}
                onClick={(event) => {
                  // A double-click also fires two clicks first. event.detail counts
                  // the clicks in a row, so ignore the second one; the double-click
                  // handler below takes over from there.
                  if (event.detail < 2) {
                    onSelectPractice(practice.practice_id)
                  }
                }}
                onDoubleClick={() => onOpenLanes(practice.practice_id)}
                onContextMenu={(event) => {
                  event.preventDefault() // don't show the browser's own menu
                  onPracticeContextMenu(practice.practice_id, event.clientX, event.clientY)
                }}
              >
                {size === 'full' || size === 'two-line' ? (
                  <>
                    <span className="practice-title">{practice.practice_title}</span>
                    <span className="practice-time">{timeText}</span>
                    {size === 'full' && <span className="practice-count">{countText}</span>}
                  </>
                ) : (
                  // Too short for stacked lines: title and time share one line
                  <span className="practice-line">
                    <span className="practice-title">{practice.practice_title}</span>
                    <span className="practice-time"> · {timeText}</span>
                  </span>
                )}
              </button>
            )
          })}
        </div>
      </div>
    </div>
  )
}

export default ScheduleView

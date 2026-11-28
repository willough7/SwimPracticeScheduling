import { LANES_LEFT_TO_RIGHT } from './labels'
import type { LaneTitle } from './types'

// Lane titles are saved by lane number (first_lane to last_lane), but drawn by
// column, and the columns run backwards (lane 8 is on the left). These helpers
// convert between the two, so the lanes view and the print page share one layout.

// A title by column: left and right are 0-based columns, both included
export type TitleSegment = { left: number; right: number; title: string }

// One cell of the titles row: a title (spanning its columns) or an untitled lane
export type TitleRowCell =
  | { kind: 'title'; index: number; segment: TitleSegment }
  | { kind: 'empty'; column: number }

export const LANE_COUNT = LANES_LEFT_TO_RIGHT.length

// Which column a lane is drawn in: lane 8 -> 0, ..., lane 1 -> 7
export function laneColumn(lane: number) {
  return LANES_LEFT_TO_RIGHT.indexOf(lane)
}

export function toSegment(title: LaneTitle): TitleSegment {
  const a = laneColumn(title.first_lane)
  const b = laneColumn(title.last_lane)
  return { left: Math.min(a, b), right: Math.max(a, b), title: title.title }
}

export function toLaneTitle(segment: TitleSegment): LaneTitle {
  const a = LANES_LEFT_TO_RIGHT[segment.left]
  const b = LANES_LEFT_TO_RIGHT[segment.right]
  return { first_lane: Math.min(a, b), last_lane: Math.max(a, b), title: segment.title }
}

// The titles as segments, left to right
export function toSegments(titles: LaneTitle[]): TitleSegment[] {
  return titles.map(toSegment).sort((a, b) => a.left - b.left)
}

// The titles row from left to right: one cell per title, and one for each
// lane no title covers, so together the cells fill every column exactly once.
export function titleRowCells(segments: TitleSegment[]): TitleRowCell[] {
  const cells: TitleRowCell[] = []
  let column = 0
  while (column < LANE_COUNT) {
    const index = segments.findIndex((segment) => segment.left === column)
    if (index !== -1) {
      cells.push({ kind: 'title', index, segment: segments[index] })
      column = segments[index].right + 1 // skip the columns it covers
    } else {
      cells.push({ kind: 'empty', column })
      column += 1
    }
  }
  return cells
}

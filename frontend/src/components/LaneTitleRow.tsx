import { useRef, useState } from 'react'
import type { KeyboardEvent, PointerEvent, RefObject } from 'react'
import { LANE_COUNT, titleRowCells, toLaneTitle, toSegments } from '../laneTitles'
import type { TitleSegment } from '../laneTitles'
import type { LaneTitle } from '../types'

type LaneTitleRowProps = {
  titles: LaneTitle[]
  canEdit: boolean
  // The lanes grid this row sits in, to work out which lane the pointer is over
  lanesRef: RefObject<HTMLDivElement | null>
  // Saves the whole list; resolves once the backend has answered
  onSave: (titles: LaneTitle[]) => Promise<void>
}

// A title's edge being dragged, and where that title would end up
type DragState = { index: number; edge: 'left' | 'right'; left: number; right: number }

// The title box that's open for typing. index is null for a new title
// on an untitled lane (column says which one).
type EditState = { index: number | null; column: number; text: string }

// The titles row above the lane numbers. Its cells are placed straight into the
// lanes grid (gridRow 1), so a title spanning 3 columns lines up exactly with
// those 3 lanes, and its text is centered across all of them.
//
// Admins click a lane's title spot to add a title, click a title to rename it
// (clearing the text removes it), and drag a title's left or right edge to
// stretch it over the lanes next to it.
function LaneTitleRow({ titles, canEdit, lanesRef, onSave }: LaneTitleRowProps) {
  const [drag, setDrag] = useState<DragState | null>(null)
  const [editing, setEditing] = useState<EditState | null>(null)
  // Set by Escape, so the blur that follows doesn't save
  const cancelEdit = useRef(false)

  const saved = toSegments(titles)
  // While an edge is being dragged, draw that title at its new size
  const segments =
    drag === null
      ? saved
      : saved.map((segment, i) =>
          i === drag.index ? { ...segment, left: drag.left, right: drag.right } : segment,
        )

  function save(next: TitleSegment[]) {
    return onSave(next.map(toLaneTitle))
  }

  // ---------- Stretching a title by dragging an edge ----------

  // The column under the pointer, from where it is across the lanes grid
  function columnAt(clientX: number): number | null {
    const rect = lanesRef.current?.getBoundingClientRect()
    if (rect === undefined) {
      return null
    }
    const column = Math.floor(((clientX - rect.left) / rect.width) * LANE_COUNT)
    return Math.min(Math.max(column, 0), LANE_COUNT - 1)
  }

  function handlePointerDown(event: PointerEvent<HTMLSpanElement>, index: number, edge: 'left' | 'right') {
    event.preventDefault() // don't start selecting text
    event.stopPropagation() // don't open the title for renaming
    // Pointer capture: keep sending this pointer's moves to the handle even
    // when it leaves it, which it will as soon as the drag starts
    event.currentTarget.setPointerCapture(event.pointerId)
    setDrag({ index, edge, left: saved[index].left, right: saved[index].right })
  }

  function handlePointerMove(event: PointerEvent<HTMLSpanElement>) {
    if (drag === null) {
      return
    }
    const column = columnAt(event.clientX)
    if (column === null) {
      return
    }
    // Stop at the neighboring titles instead of covering them,
    // and never shrink below one lane
    const min = drag.index > 0 ? saved[drag.index - 1].right + 1 : 0
    const max = drag.index < saved.length - 1 ? saved[drag.index + 1].left - 1 : LANE_COUNT - 1
    if (drag.edge === 'left') {
      setDrag({ ...drag, left: Math.min(Math.max(column, min), drag.right) })
    } else {
      setDrag({ ...drag, right: Math.max(Math.min(column, max), drag.left) })
    }
  }

  async function handlePointerUp() {
    if (drag === null) {
      return
    }
    const original = saved[drag.index]
    if (drag.left !== original.left || drag.right !== original.right) {
      // Keep showing the new size until the backend answers,
      // so the title doesn't jump back and forth
      await save(segments)
    }
    setDrag(null)
  }

  // ---------- Adding, renaming, and removing ----------

  function startEditing(index: number | null, column: number) {
    if (!canEdit || drag !== null) {
      return
    }
    setEditing({ index, column, text: index === null ? '' : saved[index].title })
  }

  // Runs when the box loses focus. Enter and Escape both just blur it,
  // so saving happens in exactly one place.
  async function finishEditing() {
    const current = editing
    setEditing(null)
    if (current === null || cancelEdit.current) {
      cancelEdit.current = false
      return
    }
    const text = current.text.trim()

    if (current.index === null) {
      if (text !== '') {
        await save([...saved, { left: current.column, right: current.column, title: text }])
      }
    } else if (text === '') {
      await save(saved.filter((_, i) => i !== current.index))
    } else if (text !== saved[current.index].title) {
      await save(saved.map((segment, i) => (i === current.index ? { ...segment, title: text } : segment)))
    }
  }

  function handleEditKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'Enter') {
      event.currentTarget.blur()
    } else if (event.key === 'Escape') {
      event.stopPropagation() // Escape would otherwise close an open dialog
      cancelEdit.current = true
      event.currentTarget.blur()
    }
  }

  return (
    <>
      {titleRowCells(segments).map((cell) => {
        const left = cell.kind === 'title' ? cell.segment.left : cell.column
        const right = cell.kind === 'title' ? cell.segment.right : cell.column
        const index = cell.kind === 'title' ? cell.index : null
        const isEditing =
          editing !== null &&
          editing.index === index &&
          (index !== null || editing.column === left)

        const classNames = ['lane-title']
        if (cell.kind === 'empty') classNames.push('empty')
        if (right === LANE_COUNT - 1) classNames.push('last')
        if (canEdit) classNames.push('editable')
        if (drag !== null && drag.index === index) classNames.push('dragging')

        return (
          <div
            key={cell.kind === 'title' ? `title-${cell.index}` : `empty-${cell.column}`}
            className={classNames.join(' ')}
            // Row 1 of the lanes grid, from this cell's first column across all it covers
            style={{ gridRow: 1, gridColumn: `${left + 1} / span ${right - left + 1}` }}
            role={canEdit && !isEditing ? 'button' : undefined}
            tabIndex={canEdit && !isEditing ? 0 : undefined}
            title={
              !canEdit
                ? undefined
                : cell.kind === 'title'
                  ? 'Click to rename (clear the text to remove). Drag an edge to cover more lanes.'
                  : 'Click to add a title'
            }
            onClick={() => !isEditing && startEditing(index, left)}
            onKeyDown={(event) => {
              if (!isEditing && (event.key === 'Enter' || event.key === ' ')) {
                event.preventDefault()
                startEditing(index, left)
              }
            }}
          >
            {isEditing ? (
              <input
                className="lane-title-input"
                value={editing.text}
                maxLength={60}
                autoFocus
                aria-label="Lane title"
                onChange={(event) => setEditing({ ...editing, text: event.target.value })}
                onKeyDown={handleEditKeyDown}
                onBlur={finishEditing}
                onClick={(event) => event.stopPropagation()}
              />
            ) : cell.kind === 'title' ? (
              <span className="lane-title-text">{cell.segment.title}</span>
            ) : (
              canEdit && <span className="lane-title-add">+ Title</span>
            )}

            {canEdit && cell.kind === 'title' && !isEditing && (
              <>
                {(['left', 'right'] as const).map((edge) => (
                  <span
                    key={edge}
                    className={`lane-title-handle ${edge}`}
                    aria-hidden="true"
                    onPointerDown={(event) => handlePointerDown(event, cell.index, edge)}
                    onPointerMove={handlePointerMove}
                    onPointerUp={handlePointerUp}
                    onPointerCancel={() => setDrag(null)}
                    onClick={(event) => event.stopPropagation()}
                  />
                ))}
              </>
            )}
          </div>
        )
      })}
    </>
  )
}

export default LaneTitleRow

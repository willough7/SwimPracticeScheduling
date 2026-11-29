import { useState } from 'react'
import type { KeyboardEvent } from 'react'
import { fullName } from '../labels'
import type { Swimmer } from '../types'

// The most names the drop-down list shows at once
const MAX_MATCHES = 8

type NameSearchProps = {
  swimmers: Swimmer[]
  value: string // the text in the box
  onChange: (text: string) => void
  onPick: (swimmer: Swimmer) => void // a name was chosen from the list
  placeholder: string
  className?: string // extra classes for the input, for sizing
}

// A search box that suggests swimmers' names as you type, used by both the
// schedule filter and the swimmer panel. The list opens upward (there's always
// room above both boxes). Arrow keys move through it, Enter or Tab picks the
// highlighted name, and Escape clears the box.
//
// The parent owns the text (value/onChange), so it decides what typing does:
// the swimmer panel filters its cards live, the schedule filter waits for a pick.
function NameSearch({ swimmers, value, onChange, onPick, placeholder, className }: NameSearchProps) {
  // Which name in the list the arrow keys are on
  const [highlighted, setHighlighted] = useState(0)
  // Whether the list is showing. It closes after a pick, even though the box
  // still has text in it (the swimmer panel leaves the picked name there).
  const [open, setOpen] = useState(false)

  const query = value.trim().toLowerCase()
  const matches =
    query === ''
      ? []
      : swimmers
          .filter((swimmer) => fullName(swimmer).toLowerCase().includes(query))
          .slice(0, MAX_MATCHES)
  const showList = open && query !== ''

  function pick(swimmer: Swimmer) {
    onPick(swimmer)
    setOpen(false)
    setHighlighted(0)
  }

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'Escape') {
      onChange('')
      setOpen(false)
      return
    }
    if (!showList || matches.length === 0) {
      return // nothing to choose from: every key does what it normally does
    }
    if (event.key === 'ArrowDown') {
      event.preventDefault() // don't move the cursor to the end of the text
      setHighlighted((i) => (i + 1) % matches.length)
    } else if (event.key === 'ArrowUp') {
      event.preventDefault()
      setHighlighted((i) => (i - 1 + matches.length) % matches.length)
    } else if (event.key === 'Enter' || event.key === 'Tab') {
      // Tab normally moves focus to the next element. Only stop that while
      // there's a name to pick; otherwise Tab works as usual.
      event.preventDefault()
      pick(matches[Math.min(highlighted, matches.length - 1)])
    }
  }

  return (
    <div className="name-search">
      {showList && (
        <ul className="name-search-matches" role="listbox">
          {matches.length === 0 && <li className="name-search-none">No swimmer by that name</li>}
          {matches.map((swimmer, i) => (
            <li key={swimmer.swimmer_id} role="option" aria-selected={i === highlighted}>
              <button
                className={i === highlighted ? 'highlighted' : undefined}
                // onMouseDown, not onClick: the input loses focus (and closes
                // the list) on mouse down, so the pick has to happen first
                onMouseDown={(event) => {
                  event.preventDefault()
                  pick(swimmer)
                }}
                onMouseEnter={() => setHighlighted(i)}
              >
                {fullName(swimmer)}
              </button>
            </li>
          ))}
        </ul>
      )}
      <input
        type="search"
        className={className ? `swimmer-search ${className}` : 'swimmer-search'}
        placeholder={placeholder}
        aria-label={placeholder}
        value={value}
        onChange={(event) => {
          onChange(event.target.value)
          setOpen(true)
          setHighlighted(0)
        }}
        onKeyDown={handleKeyDown}
        onBlur={() => setOpen(false)} // clicking anywhere else closes the list
      />
    </div>
  )
}

export default NameSearch

import { useState } from 'react'
import { UIStrings } from '../uiStrings'

const isFilled = ({ name, path }) => name.trim() || path.trim()

// Short names of folders. A row is saved when the user leaves it.
function Folders({ folders, onSave, onError }) {
  const [rows, setRows] = useState(folders)

  const change = (index, values) => setRows(rows.map((row, i) => i === index ? { ...row, ...values } : row))

  const save = (newRows) => {
    const filled = newRows.filter(isFilled)
    if (JSON.stringify(filled) === JSON.stringify(folders)) onError('')
    else onSave(filled)
  }

  const leaveRow = (e) => {
    // Another window, for example to copy the path, takes the focus away but not the active element
    const isInRow = e.currentTarget.contains(e.relatedTarget) || document.activeElement === e.target
    if (!isInRow) save(rows)
  }

  const remove = (index) => {
    const others = rows.filter((_, i) => i !== index)
    setRows(others)
    save(others)
  }

  return (
    <div className="mt-4 space-y-2.5">
      {rows.map((row, index) => (
        <div key={index} onBlur={leaveRow} className="flex gap-2">
          <input
            value={row.name}
            onChange={(e) => change(index, { name: e.target.value })}
            onKeyDown={(e) => { if (e.key === 'Enter') save(rows) }}
            placeholder={UIStrings.SETTINGS_FOLDER_NAME}
            aria-label={UIStrings.SETTINGS_FOLDER_NAME}
            className="field !w-36 flex-shrink-0"
          />
          <input
            value={row.path}
            onChange={(e) => change(index, { path: e.target.value })}
            onKeyDown={(e) => { if (e.key === 'Enter') save(rows) }}
            placeholder={UIStrings.SETTINGS_FOLDER_PATH}
            aria-label={UIStrings.SETTINGS_FOLDER_PATH}
            className="field"
          />
          <button type="button" onClick={() => remove(index)} className="btn btn-delete !h-[34px]">
            {UIStrings.SETTINGS_FOLDER_REMOVE}
          </button>
        </div>
      ))}
      <button type="button" onClick={() => setRows([...rows, { name: '', path: '' }])} className="btn btn-line">
        {UIStrings.SETTINGS_FOLDER_ADD}
      </button>
    </div>
  )
}

export default Folders

import { useState } from 'react'
import { Pencil, Plus, Trash2 } from 'lucide-react'
import { UIStrings } from '../uiStrings'

const DAY_MS = 24 * 60 * 60 * 1000

const lastUsed = (group) => group.updatedAt ?? group.createdAt ?? 0

// The heading that a chat belongs under
const describeDay = (time) => {
  const daysAgo = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(time).setHours(0, 0, 0, 0)) / DAY_MS)
  if (daysAgo <= 0) return UIStrings.CHATS_TODAY
  if (daysAgo === 1) return UIStrings.CHATS_YESTERDAY
  return daysAgo < 7 ? UIStrings.CHATS_WEEK : UIStrings.CHATS_OLDER
}

function ChatGroupList({
  groups,
  activeGroupId,
  onSelectGroup,
  onNewGroup,
  onRenameGroup,
  onDeleteGroup
}) {
  const [editingId, setEditingId] = useState(null)
  const [editName, setEditName] = useState('')

  const startEditing = (group) => {
    setEditingId(group.id)
    setEditName(group.name)
  }

  const saveEdit = (group) => {
    if (editName.trim() && editName.trim() !== group.name) onRenameGroup(group.id, editName)
    setEditingId(null)
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter') e.target.blur()
    if (e.key === 'Escape') setEditingId(null)
  }

  const renderGroup = (group) => {
    if (editingId === group.id) {
      return (
        <input
          type="text"
          value={editName}
          onChange={(e) => setEditName(e.target.value)}
          onKeyDown={handleKeyDown}
          onBlur={() => saveEdit(group)}
          aria-label={UIStrings.RENAME_CHAT}
          className="field !h-8 flex-shrink-0"
          autoFocus
        />
      )
    }
    const isActive = group.id === activeGroupId
    const needsAnswer = group.messages.at(-1)?.confirmation
    return (
      <div className={`item group !p-0 ${isActive ? 'bg-soft' : ''}`}>
        <button
          onClick={() => onSelectGroup(group.id)}
          aria-current={isActive ? 'page' : undefined}
          title={group.name}
          className="flex-1 min-w-0 h-full pl-2.5 rounded-lg text-left truncate"
        >
          {group.name}
        </button>
        {(needsAnswer || group.unread) && (
          <span
            title={needsAnswer ? undefined : UIStrings.UNREAD_CHAT}
            className={`mr-1.5 px-2 py-0.5 rounded-full text-xs font-medium group-hover:hidden group-focus-within:hidden ${needsAnswer ? 'bg-ask text-warn' : 'bg-mine text-accent'}`}
          >
            {needsAnswer ? UIStrings.CHAT_NEEDS_ANSWER : UIStrings.CHAT_NEW}
          </span>
        )}
        <span className="hidden group-hover:flex group-focus-within:flex pr-1">
          <button
            onClick={() => startEditing(group)}
            className="btn-icon !w-6 !h-6 !rounded"
            title={UIStrings.RENAME_CHAT}
            aria-label={UIStrings.RENAME_CHAT}
          >
            <Pencil className="w-3.5 h-3.5" />
          </button>
          <button
            onClick={() => onDeleteGroup(group.id)}
            className="btn-icon !w-6 !h-6 !rounded hover:!text-warn"
            title={UIStrings.DELETE_CHAT}
            aria-label={UIStrings.DELETE_CHAT}
          >
            <Trash2 className="w-3.5 h-3.5" />
          </button>
        </span>
      </div>
    )
  }

  const sorted = [...groups].sort((a, b) => lastUsed(b) - lastUsed(a))
  const days = sorted.map(group => describeDay(lastUsed(group)))

  return (
    <div className="flex flex-col flex-1 min-h-0">
      <button onClick={onNewGroup} className="item mb-2.5 font-medium">
        <span className="w-5 h-5 -ml-px rounded-full grid place-items-center bg-accent text-on-accent">
          <Plus className="w-3.5 h-3.5" strokeWidth={2.5} />
        </span>
        {UIStrings.NEW_CHAT_BUTTON}
      </button>

      <nav aria-label={UIStrings.CHAT_HISTORY_TITLE} className="flex-1 overflow-y-auto flex flex-col gap-px p-0.5 -m-0.5">
        {sorted.map((group, index) => (
          <div key={group.id} className="flex flex-col flex-shrink-0">
            {days[index] !== days[index - 1] && (
              <h2 className="mt-2.5 mb-1 px-2.5 text-xs text-mute">{days[index]}</h2>
            )}
            {renderGroup(group)}
          </div>
        ))}
      </nav>
    </div>
  )
}

export default ChatGroupList

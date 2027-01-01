import { useState } from 'react'
import SettingRow from './SettingRow'
import Switch from './Switch'
import { UIStrings } from '../uiStrings'

const describe = ({ time, days }) => UIStrings.SCHEDULE_WHEN
  .replace('{days}', days.map(day => UIStrings.SCHEDULE_DAYS[day]).join(', ') || UIStrings.SCHEDULE_EVERY_DAY)
  .replace('{time}', new Date(`2000-01-01T${time.padStart(5, '0')}`).toLocaleTimeString([], { timeStyle: 'short' }))

const describeNext = (next) => UIStrings.SCHEDULE_NEXT
  .replace('{day}', new Date(next).toLocaleDateString([], { weekday: 'short', month: 'short', day: 'numeric' }))

// Skills that run at set times. They are added in the chat.
// "onChange" gets the ID of a schedule and "on", "off" or "deleted".
function Schedules({ schedules, onChange }) {
  const [deletingId, setDeletingId] = useState(null)

  if (!schedules.length) return <p className="py-3.5">{UIStrings.SCHEDULES_NONE}</p>

  return schedules.map(schedule => (
    <SettingRow
      key={schedule.id}
      title={schedule.skill}
      help={describe(schedule) + (schedule.next ? describeNext(schedule.next) : '')}
    >
      {deletingId === schedule.id ? (
        // Clicking again deletes it, and leaving the button keeps it
        <button
          type="button"
          onClick={() => onChange(schedule.id, 'deleted')}
          onBlur={() => setDeletingId(null)}
          className="btn text-warn"
        >
          {UIStrings.SCHEDULE_DELETE_SURE}
        </button>
      ) : (
        <button
          type="button"
          onClick={() => setDeletingId(schedule.id)}
          aria-label={`${UIStrings.SCHEDULE_DELETE}: ${schedule.skill}`}
          className="btn btn-delete"
        >
          {UIStrings.SCHEDULE_DELETE}
        </button>
      )}
      <Switch
        on={Boolean(schedule.next)}
        label={schedule.skill}
        onChange={(on) => onChange(schedule.id, on ? 'on' : 'off')}
      />
    </SettingRow>
  ))
}

export default Schedules

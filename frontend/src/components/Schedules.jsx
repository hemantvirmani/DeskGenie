import { Trash2 } from 'lucide-react'
import { UIStrings } from '../uiStrings'

const describe = ({ time, days }) => UIStrings.SCHEDULE_WHEN
  .replace('{days}', days.map(day => UIStrings.SCHEDULE_DAYS[day]).join(', ') || UIStrings.SCHEDULE_EVERY_DAY)
  .replace('{time}', new Date(`2000-01-01T${time.padStart(5, '0')}`).toLocaleTimeString([], { timeStyle: 'short' }))

const describeNext = (next) => UIStrings.SCHEDULE_NEXT
  .replace('{day}', new Date(next).toLocaleDateString([], { weekday: 'short', month: 'short', day: 'numeric' }))

// Skills that run at set times. They are added in the chat.
// "changes" holds "on", "off" or "deleted" by schedule ID, until the form around this is saved.
function Schedules({ schedules, changes, onChange, styles }) {
  const set = (schedule, value) => onChange({ ...changes, [schedule.id]: value })

  return (
    <section className="space-y-2">
      <h3 className={styles.title}>{UIStrings.SCHEDULES_TITLE}</h3>
      <p className={styles.help}>{UIStrings.SCHEDULES_HELP}</p>
      {schedules.filter(({ id }) => changes[id] !== 'deleted').map(schedule => {
        const isOn = changes[schedule.id] ? changes[schedule.id] === 'on' : Boolean(schedule.next)
        return (
          <div key={schedule.id} className="flex items-center gap-3">
            <label className="flex-1 flex items-center justify-between gap-4 cursor-pointer">
              <span className={isOn ? '' : 'opacity-60'}>
                <span className="block text-sm">{schedule.skill}</span>
                <span className={styles.help}>
                  {describe(schedule)}{isOn && schedule.next && describeNext(schedule.next)}
                </span>
              </span>
              <input
                type="checkbox"
                role="switch"
                checked={isOn}
                onChange={(e) => set(schedule, e.target.checked ? 'on' : 'off')}
                className="w-5 h-5 flex-shrink-0 accent-blue-600"
              />
            </label>
            <button
              type="button"
              onClick={() => set(schedule, 'deleted')}
              title={UIStrings.SCHEDULE_DELETE}
              aria-label={`${UIStrings.SCHEDULE_DELETE}: ${schedule.skill}`}
              className="p-2 rounded-lg text-slate-400 hover:text-red-400 hover:bg-slate-700"
            >
              <Trash2 className="w-4 h-4" />
            </button>
          </div>
        )
      })}
    </section>
  )
}

export default Schedules

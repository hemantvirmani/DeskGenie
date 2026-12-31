import { useEffect, useRef, useState } from 'react'
import { Plus, Trash2 } from 'lucide-react'
import Accounts from './Accounts'
import Schedules from './Schedules'
import { UIStrings } from '../uiStrings'

const INPUT = 'w-full px-3 py-2 bg-slate-900 border border-slate-600 rounded-lg text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-blue-500'
const HELP = 'text-xs text-slate-400'
const TITLE = 'font-medium text-slate-200'
const BUTTON = 'px-3 py-1.5 rounded-lg text-sm font-medium bg-slate-600 hover:bg-slate-500 text-white disabled:opacity-50 whitespace-nowrap'
const SECTION_STYLES = { input: INPUT, help: HELP, title: TITLE, button: BUTTON }

// Returns the answer, or throws an error with a message for the user
const callSettings = async (path = '', body) => {
  let response
  try {
    response = await fetch(`/api/settings${path}`, body && {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    })
  } catch {
    throw new Error(UIStrings.SETTINGS_UNREACHABLE)
  }
  const answer = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(typeof answer.detail === 'string' ? answer.detail : response.statusText)
  }
  return answer
}

function Settings({ onClose }) {
  const dialogRef = useRef(null)
  const [saved, setSaved] = useState(null)
  const [form, setForm] = useState(null)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    callSettings().then(
      settings => {
        setSaved(settings)
        setForm({ ...settings, openrouterKey: '', googleClient: { clientId: '', clientSecret: '' }, scheduleChanges: {} })
      },
      err => setError(err.message)
    )
  }, [])

  // Open once there is something to show, with the cursor in the first field
  useEffect(() => {
    if ((form || error) && !dialogRef.current.open) {
      dialogRef.current.showModal()
      dialogRef.current.querySelector('input')?.focus()
    }
  }, [form, error])

  const change = (values) => setForm(prev => ({ ...prev, ...values }))

  const changeFolder = (index, values) => change({
    folders: form.folders.map((folder, i) => i === index ? { ...folder, ...values } : folder)
  })

  const openFile = async () => {
    setError('')
    try {
      await callSettings('/open-file', {})
    } catch (err) {
      setError(err.message)
    }
  }

  const save = async (e) => {
    e.preventDefault()
    // Send only what changed, so that edits made in config.json in the meantime stay
    const wanted = { ...form, folders: form.folders.filter(folder => folder.name.trim() || folder.path.trim()) }
    const changes = {}
    for (const key of ['folders', 'defaultOutputDir', 'memoryEnabled']) {
      if (JSON.stringify(wanted[key]) !== JSON.stringify(saved[key])) changes[key] = wanted[key]
    }
    const roles = Object.entries(wanted.roles).filter(([role, llm]) => llm !== saved.roles[role])
    if (roles.length) changes.roles = Object.fromEntries(roles)
    if (wanted.openrouterKey.trim()) changes.openrouterKey = wanted.openrouterKey
    if (wanted.googleClient.clientId.trim() || wanted.googleClient.clientSecret.trim()) {
      changes.googleClient = wanted.googleClient
    }
    setSaving(true)
    setError('')
    try {
      if (Object.keys(changes).length) await callSettings('', changes)
      if (Object.keys(form.scheduleChanges).length) await callSettings('/schedules', form.scheduleChanges)
      onClose()
    } catch (err) {
      setError(err.message)
      setSaving(false)
    }
  }

  return (
    <dialog
      ref={dialogRef}
      onClose={onClose}
      aria-labelledby="settings-title"
      className="w-full max-w-2xl max-h-[90vh] p-0 overflow-hidden rounded-xl bg-slate-800 text-white border border-slate-700 backdrop:bg-black/60"
    >
      <form onSubmit={save} className="flex flex-col max-h-[90vh]">
        <h2 id="settings-title" className="px-6 py-4 text-lg font-semibold border-b border-slate-700">
          {UIStrings.SETTINGS_TITLE}
        </h2>

        {form && (
          <div className="flex-1 overflow-y-auto px-6 py-5 space-y-7">
            <section className="space-y-2">
              <label htmlFor="settings-key" className={`block ${TITLE}`}>{UIStrings.SETTINGS_KEY}</label>
              <input
                id="settings-key"
                type="password"
                autoComplete="new-password"
                value={form.openrouterKey}
                onChange={(e) => change({ openrouterKey: e.target.value })}
                className={INPUT}
              />
              <p className={HELP}>
                {UIStrings.SETTINGS_KEY_STATUS[form.keyStatus]}{' '}
                <a href={UIStrings.SETTINGS_KEY_URL} target="_blank" rel="noreferrer" className="text-blue-400 hover:underline">
                  {UIStrings.SETTINGS_KEY_LINK}
                </a>
              </p>
            </section>

            <section className="space-y-3">
              <h3 className={TITLE}>{UIStrings.SETTINGS_MODELS}</h3>
              {Object.entries(UIStrings.SETTINGS_ROLES).map(([role, { name, help }]) => (
                <div key={role} className="grid grid-cols-[1fr_1.4fr] gap-4 items-center">
                  <label htmlFor={`settings-${role}`}>
                    <span className="block text-sm">{name}</span>
                    <span className={`block ${HELP}`}>{help}</span>
                  </label>
                  <select
                    id={`settings-${role}`}
                    value={form.roles[role]}
                    onChange={(e) => change({ roles: { ...form.roles, [role]: e.target.value } })}
                    className={INPUT}
                  >
                    {!form.llms.some(llm => llm.name === form.roles[role]) && (
                      <option value={form.roles[role]}>{form.roles[role]}</option>
                    )}
                    {form.llms.map(llm => (
                      <option key={llm.name} value={llm.name}>{llm.name} ({llm.model})</option>
                    ))}
                  </select>
                </div>
              ))}
            </section>

            <Accounts
              initial={saved}
              client={form.googleClient}
              onClientChange={(googleClient) => change({ googleClient })}
              callSettings={callSettings}
              onError={setError}
              styles={SECTION_STYLES}
            />

            <Schedules
              schedules={form.schedules}
              changes={form.scheduleChanges}
              onChange={(scheduleChanges) => change({ scheduleChanges })}
              styles={SECTION_STYLES}
            />

            <section className="space-y-2">
              <h3 className={TITLE}>{UIStrings.SETTINGS_FOLDERS}</h3>
              <p className={HELP}>{UIStrings.SETTINGS_FOLDERS_HELP}</p>
              {form.folders.map((folder, index) => (
                <div key={index} className="flex gap-2">
                  <input
                    value={folder.name}
                    onChange={(e) => changeFolder(index, { name: e.target.value })}
                    placeholder={UIStrings.SETTINGS_FOLDER_NAME}
                    aria-label={UIStrings.SETTINGS_FOLDER_NAME}
                    className={`${INPUT} !w-36 flex-shrink-0`}
                  />
                  <input
                    value={folder.path}
                    onChange={(e) => changeFolder(index, { path: e.target.value })}
                    placeholder={UIStrings.SETTINGS_FOLDER_PATH}
                    aria-label={UIStrings.SETTINGS_FOLDER_PATH}
                    className={INPUT}
                  />
                  <button
                    type="button"
                    onClick={() => change({ folders: form.folders.filter((_, i) => i !== index) })}
                    title={UIStrings.SETTINGS_FOLDER_REMOVE}
                    aria-label={UIStrings.SETTINGS_FOLDER_REMOVE}
                    className="p-2 rounded-lg text-slate-400 hover:text-red-400 hover:bg-slate-700"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              ))}
              <button
                type="button"
                onClick={() => change({ folders: [...form.folders, { name: '', path: '' }] })}
                className="flex items-center gap-1.5 px-2 py-1 -ml-2 rounded text-sm text-blue-400 hover:bg-slate-700"
              >
                <Plus className="w-4 h-4" />
                {UIStrings.SETTINGS_FOLDER_ADD}
              </button>
            </section>

            <section className="space-y-2">
              <label htmlFor="settings-output" className={`block ${TITLE}`}>{UIStrings.SETTINGS_OUTPUT_DIR}</label>
              <input
                id="settings-output"
                value={form.defaultOutputDir}
                onChange={(e) => change({ defaultOutputDir: e.target.value })}
                className={INPUT}
              />
              <p className={HELP}>{UIStrings.SETTINGS_OUTPUT_DIR_HELP}</p>
            </section>

            <label className="flex items-center justify-between gap-4 cursor-pointer">
              <span>
                <span className={`block ${TITLE}`}>{UIStrings.SETTINGS_MEMORY}</span>
                <span className={HELP}>{UIStrings.SETTINGS_MEMORY_HELP}</span>
              </span>
              <input
                type="checkbox"
                checked={form.memoryEnabled}
                onChange={(e) => change({ memoryEnabled: e.target.checked })}
                className="w-5 h-5 accent-blue-600"
              />
            </label>
          </div>
        )}

        {error && <p role="alert" className="px-6 py-3 text-sm text-red-400 break-words">{error}</p>}

        <div className="flex items-center gap-3 px-6 py-4 border-t border-slate-700">
          <button
            type="button"
            onClick={openFile}
            title={form?.configFile}
            className="text-sm text-blue-400 hover:underline"
          >
            {UIStrings.SETTINGS_OPEN_FILE}
          </button>
          <span className={`${HELP} flex-1`}>{UIStrings.SETTINGS_OPEN_FILE_HELP}</span>
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 rounded-lg font-medium bg-slate-600 hover:bg-slate-500 text-white"
          >
            {UIStrings.SETTINGS_CANCEL}
          </button>
          <button
            type="submit"
            disabled={!form || saving}
            className="px-4 py-2 rounded-lg font-medium bg-blue-600 hover:bg-blue-500 text-white disabled:opacity-50"
          >
            {UIStrings.SETTINGS_SAVE}
          </button>
        </div>
      </form>
    </dialog>
  )
}

export default Settings

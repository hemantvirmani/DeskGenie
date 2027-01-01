import { useEffect, useRef, useState } from 'react'
import Accounts from './Accounts'
import Folders from './Folders'
import Schedules from './Schedules'
import SettingRow from './SettingRow'
import Switch from './Switch'
import { api } from '../api'
import { setAppearance } from '../appearance'
import { UIStrings } from '../uiStrings'

// A text box that is saved when the user leaves it or presses Enter
function SavedInput({ value, onSave, ...props }) {
  const [text, setText] = useState(value)
  useEffect(() => setText(value), [value])

  const save = (e) => {
    // Another window takes the focus away too, but not the active element
    if (document.activeElement !== e.target && text !== value) onSave(text)
  }

  return (
    <input
      {...props}
      value={text}
      onChange={(e) => setText(e.target.value)}
      onBlur={save}
      onKeyDown={(e) => { if (e.key === 'Enter') e.target.blur() }}
      className="field"
    />
  )
}

// Every change is saved at once. "onError" gets a message for the user, or '' once there is no problem anymore.
function Settings({ onError }) {
  const [settings, setSettings] = useState(null)
  const [tab, setTab] = useState('general')
  const [savedCount, setSavedCount] = useState(0)
  const [newKey, setNewKey] = useState('')
  const lastChange = useRef(Promise.resolve())

  useEffect(() => {
    api.get_settings().then(setSettings, err => onError(err.message))
  }, [onError])

  const appearance = settings?.appearance
  useEffect(() => {
    if (appearance) setAppearance(appearance)
  }, [appearance])

  // Changes run one after another, so that an older answer never replaces a newer one.
  // "work" returns the new settings. Afterwards the page shows what is really saved.
  const run = (work) => {
    lastChange.current = lastChange.current.then(async () => {
      try {
        setSettings(await work())
        onError('')
        setSavedCount(count => count + 1)
        return true
      } catch (err) {
        onError(err.message)
        await api.get_settings().then(setSettings, () => {})
        return false
      }
    })
    return lastChange.current
  }

  const show = (values) => setSettings(prev => ({ ...prev, ...values }))

  const save = (changes) => {
    show(changes)
    return run(() => api.save_settings(changes))
  }

  const saveRole = (role, llm) => {
    show({ roles: { ...settings.roles, [role]: llm } })
    run(() => api.save_settings({ roles: { [role]: llm } }))
  }

  const saveKey = async (e) => {
    e.preventDefault()
    if (newKey.trim() && await run(() => api.save_settings({ openrouterKey: newKey }))) setNewKey('')
  }

  const changeSchedule = (id, change) => run(async () => {
    await api.change_schedules({ [id]: change })
    return api.get_settings()
  })

  const openFile = () => api.open_config_file().then(() => onError(''), err => onError(err.message))

  const openFileRow = (
    <SettingRow title={UIStrings.SETTINGS_OPEN_FILE_TITLE} help={UIStrings.SETTINGS_OPEN_FILE_HELP}>
      <button type="button" onClick={openFile} title={settings?.configFile} className="btn btn-line">
        {UIStrings.SETTINGS_OPEN_FILE}
      </button>
    </SettingRow>
  )

  const renderTab = () => {
    switch (tab) {
      case 'general':
        return (
          <>
            <SettingRow
              title={UIStrings.SETTINGS_APPEARANCE}
              help={UIStrings.SETTINGS_APPEARANCE_HELP}
              htmlFor="settings-appearance"
            >
              <select
                id="settings-appearance"
                value={settings.appearance}
                onChange={(e) => save({ appearance: e.target.value })}
                className="field"
              >
                {Object.entries(UIStrings.SETTINGS_APPEARANCES).map(([value, name]) => (
                  <option key={value} value={value}>{name}</option>
                ))}
              </select>
            </SettingRow>
            <SettingRow
              title={UIStrings.SETTINGS_OUTPUT_DIR}
              help={UIStrings.SETTINGS_OUTPUT_DIR_HELP}
              htmlFor="settings-output"
            >
              <SavedInput
                id="settings-output"
                value={settings.defaultOutputDir}
                onSave={(defaultOutputDir) => save({ defaultOutputDir })}
              />
            </SettingRow>
            <SettingRow title={UIStrings.SETTINGS_MEMORY} help={UIStrings.SETTINGS_MEMORY_HELP}>
              <Switch
                on={settings.memoryEnabled}
                label={UIStrings.SETTINGS_MEMORY}
                onChange={(memoryEnabled) => save({ memoryEnabled })}
              />
            </SettingRow>
            {openFileRow}
            <p className="pt-6 text-xs text-mute">{UIStrings.VERSION_INFO}</p>
          </>
        )
      case 'models':
        return (
          <>
            <SettingRow
              title={UIStrings.SETTINGS_KEY}
              help={
                <>
                  {UIStrings.SETTINGS_KEY_STATUS[settings.keyStatus]}{' '}
                  <a href={UIStrings.SETTINGS_KEY_URL} target="_blank" rel="noreferrer" className="link">
                    {UIStrings.SETTINGS_KEY_LINK}
                  </a>
                </>
              }
              htmlFor="settings-key"
            >
              <form onSubmit={saveKey} className="flex gap-2">
                <input
                  id="settings-key"
                  type="password"
                  autoComplete="new-password"
                  value={newKey}
                  onChange={(e) => setNewKey(e.target.value)}
                  className="field"
                />
                {newKey.trim() && (
                  <button type="submit" className="btn btn-main !h-[34px]">{UIStrings.SETTINGS_SAVE}</button>
                )}
              </form>
            </SettingRow>
            {Object.entries(UIStrings.SETTINGS_ROLES).map(([role, { name, help }]) => (
              <SettingRow key={role} title={name} help={help} htmlFor={`settings-${role}`}>
                <select
                  id={`settings-${role}`}
                  value={settings.roles[role]}
                  onChange={(e) => saveRole(role, e.target.value)}
                  className="field"
                >
                  {!settings.llms.some(llm => llm.name === settings.roles[role]) && (
                    <option value={settings.roles[role]}>{settings.roles[role]}</option>
                  )}
                  {settings.llms.map(llm => (
                    <option key={llm.name} value={llm.name}>{llm.name} ({llm.model})</option>
                  ))}
                </select>
              </SettingRow>
            ))}
          </>
        )
      case 'accounts':
        return <Accounts settings={settings} onSettings={setSettings} onError={onError} />
      case 'schedules':
        return <Schedules schedules={settings.schedules} onChange={changeSchedule} />
      default:
        return (
          <Folders
            folders={settings.folders}
            onSave={(folders) => run(() => api.save_settings({ folders }))}
            onError={onError}
          />
        )
    }
  }

  const { title, help } = UIStrings.SETTINGS_TABS[tab]

  return (
    <div className="h-full overflow-y-auto">
      <div className="flex gap-8 max-w-[900px] px-4 pt-3 pb-10 text-sm">
        <nav aria-label={UIStrings.SETTINGS_TITLE} className="w-[168px] flex-shrink-0 flex flex-col gap-px">
          {Object.entries(UIStrings.SETTINGS_TABS).map(([name, { title }]) => (
            <button
              key={name}
              onClick={() => setTab(name)}
              aria-current={tab === name ? 'page' : undefined}
              className={`item ${tab === name ? 'bg-soft' : ''}`}
            >
              {title}
            </button>
          ))}
        </nav>
        <section className="flex-1 min-w-0">
          <div className="flex items-baseline gap-3 mt-0.5 mb-1">
            <h2 className="text-lg font-semibold">{title}</h2>
            {savedCount > 0 && (
              <span key={savedCount} role="status" className="fade-away text-mute">{UIStrings.SETTINGS_SAVED}</span>
            )}
          </div>
          {help && <p className="text-mute">{help}</p>}
          <div>{settings ? renderTab() : openFileRow}</div>
        </section>
      </div>
    </div>
  )
}

export default Settings

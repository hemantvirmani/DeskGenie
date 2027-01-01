import { useRef, useState } from 'react'
import SettingRow from './SettingRow'
import { api } from '../api'
import { UIStrings } from '../uiStrings'

// Accounts of MCP servers, and the client that Google needs before its servers can be used.
function Accounts({ settings: { accounts, google }, onSettings, onError }) {
  const [client, setClient] = useState({ clientId: '', clientSecret: '' })
  const [waitingFor, setWaitingFor] = useState(null)
  const [connecting, setConnecting] = useState(false)
  const [copied, setCopied] = useState(false)
  const latest = useRef(0)

  const signIn = async (account) => {
    const attempt = ++latest.current
    onError('')
    setWaitingFor(account.key)
    try {
      await api.sign_in(account.key)
      onSettings(await api.get_settings())
    } catch (err) {
      // Trying again ends the attempt before it, which needs no message
      if (attempt === latest.current) onError(err.message)
    }
    if (attempt === latest.current) setWaitingFor(null)
  }

  const signOut = async (account) => {
    onError('')
    try {
      await api.sign_out(account.key)
      onSettings(await api.get_settings())
    } catch (err) {
      onError(err.message)
    }
  }

  const connect = async () => {
    onError('')
    setConnecting(true)
    try {
      onSettings(await api.save_settings({ googleClient: client }))
      setClient({ clientId: '', clientSecret: '' })
    } catch (err) {
      onError(err.message)
    }
    setConnecting(false)
  }

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(google.redirectUri)
      setCopied(true)
    } catch {
      onError(UIStrings.GOOGLE_COPY_FAILED)
    }
  }

  const setup = (
    <div className="pt-3 space-y-3">
      <ol className="list-decimal pl-5 space-y-2">
        <li>
          <a href={UIStrings.GOOGLE_SETUP_URL} target="_blank" rel="noreferrer" className="link">
            {UIStrings.GOOGLE_SETUP_LINK}
          </a>
          {UIStrings.GOOGLE_STEP_PROJECT}
        </li>
        <li>{UIStrings.GOOGLE_STEP_TYPE}</li>
        <li>
          {UIStrings.GOOGLE_STEP_ADDRESS}
          <span className="flex items-center gap-3 mt-1">
            <code className="text-xs break-all select-all">{google.redirectUri}</code>
            <button type="button" onClick={copy} className="link flex-shrink-0">
              {copied ? UIStrings.GOOGLE_COPIED : UIStrings.GOOGLE_COPY}
            </button>
          </span>
        </li>
        <li>{UIStrings.GOOGLE_STEP_PASTE}</li>
      </ol>
      <input
        value={client.clientId}
        onChange={(e) => setClient({ ...client, clientId: e.target.value })}
        placeholder={UIStrings.GOOGLE_CLIENT_ID}
        aria-label={UIStrings.GOOGLE_CLIENT_ID}
        autoComplete="off"
        className="field"
      />
      <div className="flex gap-2">
        <input
          type="password"
          value={client.clientSecret}
          onChange={(e) => setClient({ ...client, clientSecret: e.target.value })}
          placeholder={UIStrings.GOOGLE_CLIENT_SECRET}
          aria-label={UIStrings.GOOGLE_CLIENT_SECRET}
          autoComplete="new-password"
          className="field"
        />
        <button
          type="button"
          onClick={connect}
          disabled={connecting || !client.clientId.trim() || !client.clientSecret.trim()}
          className="btn btn-line !h-[34px]"
        >
          {UIStrings.GOOGLE_CONNECT}
        </button>
      </div>
    </div>
  )

  return (
    <>
      {accounts.map(account => (
        <SettingRow
          key={account.key}
          title={account.name}
          help={
            <span role="status">
              {waitingFor === account.key
                ? UIStrings.ACCOUNT_WAITING
                : account.signedIn ? UIStrings.ACCOUNT_SIGNED_IN : UIStrings.ACCOUNT_SIGNED_OUT}
            </span>
          }
        >
          {account.signedIn ? (
            <button type="button" onClick={() => signOut(account)} className="btn btn-line">
              {UIStrings.ACCOUNT_SIGN_OUT}
            </button>
          ) : (
            <button type="button" onClick={() => signIn(account)} className="btn btn-line">
              {waitingFor === account.key ? UIStrings.ACCOUNT_TRY_AGAIN : UIStrings.ACCOUNT_SIGN_IN}
            </button>
          )}
        </SettingRow>
      ))}
      {google.clientSaved ? (
        <details className="py-3.5 border-t border-line">
          <summary className="link cursor-pointer">{UIStrings.GOOGLE_CHANGE}</summary>
          {setup}
        </details>
      ) : (
        <div className="py-3.5">
          <p className="text-mute">{UIStrings.GOOGLE_HELP}</p>
          {setup}
        </div>
      )}
    </>
  )
}

export default Accounts

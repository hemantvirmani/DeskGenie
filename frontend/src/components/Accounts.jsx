import { useRef, useState } from 'react'
import { UIStrings } from '../uiStrings'

const LINK = 'text-blue-400 hover:underline'

// Accounts of MCP servers, and the client that Google needs before its servers can be used.
// The client boxes belong to the form around this, so that its Save button saves them too.
function Accounts({ initial, client, onClientChange, callSettings, onError, styles }) {
  const [{ accounts, google }, setSettings] = useState(initial)
  const [waitingFor, setWaitingFor] = useState(null)
  const [connecting, setConnecting] = useState(false)
  const [copied, setCopied] = useState(false)
  const latest = useRef(0)

  const signIn = async (account) => {
    const attempt = ++latest.current
    onError('')
    setWaitingFor(account.key)
    try {
      await callSettings(`/accounts/${encodeURIComponent(account.key)}/sign-in`, {})
      setSettings(await callSettings())
    } catch (err) {
      // Trying again ends the attempt before it, which needs no message
      if (attempt === latest.current) onError(err.message)
    }
    if (attempt === latest.current) setWaitingFor(null)
  }

  const signOut = async (account) => {
    onError('')
    try {
      await callSettings(`/accounts/${encodeURIComponent(account.key)}/sign-out`, {})
      setSettings(await callSettings())
    } catch (err) {
      onError(err.message)
    }
  }

  const connect = async () => {
    onError('')
    setConnecting(true)
    try {
      setSettings(await callSettings('', { googleClient: client }))
      onClientChange({ clientId: '', clientSecret: '' })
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
    <div className="space-y-3">
      <ol className="list-decimal pl-5 space-y-2 text-sm text-slate-300">
        <li>
          <a href={UIStrings.GOOGLE_SETUP_URL} target="_blank" rel="noreferrer" className={LINK}>
            {UIStrings.GOOGLE_SETUP_LINK}
          </a>
          {UIStrings.GOOGLE_STEP_PROJECT}
        </li>
        <li>{UIStrings.GOOGLE_STEP_TYPE}</li>
        <li>
          {UIStrings.GOOGLE_STEP_ADDRESS}
          <span className="flex items-center gap-3 mt-1">
            <code className="text-xs text-slate-200 break-all select-all">{google.redirectUri}</code>
            <button type="button" onClick={copy} className={`flex-shrink-0 ${LINK}`}>
              {copied ? UIStrings.GOOGLE_COPIED : UIStrings.GOOGLE_COPY}
            </button>
          </span>
        </li>
        <li>{UIStrings.GOOGLE_STEP_PASTE}</li>
      </ol>
      <input
        value={client.clientId}
        onChange={(e) => onClientChange({ ...client, clientId: e.target.value })}
        placeholder={UIStrings.GOOGLE_CLIENT_ID}
        aria-label={UIStrings.GOOGLE_CLIENT_ID}
        autoComplete="off"
        className={styles.input}
      />
      <div className="flex gap-2">
        <input
          type="password"
          value={client.clientSecret}
          onChange={(e) => onClientChange({ ...client, clientSecret: e.target.value })}
          placeholder={UIStrings.GOOGLE_CLIENT_SECRET}
          aria-label={UIStrings.GOOGLE_CLIENT_SECRET}
          autoComplete="new-password"
          className={styles.input}
        />
        <button
          type="button"
          onClick={connect}
          disabled={connecting || !client.clientId.trim() || !client.clientSecret.trim()}
          className={styles.button}
        >
          {UIStrings.GOOGLE_CONNECT}
        </button>
      </div>
    </div>
  )

  return (
    <section className="space-y-3">
      <h3 className={styles.title}>{UIStrings.ACCOUNTS_TITLE}</h3>
      {accounts.map(account => (
        <div key={account.key} className="flex items-center gap-3 text-sm">
          <span className="flex-1">{account.name}</span>
          <span className={styles.help} role="status">
            {waitingFor === account.key
              ? UIStrings.ACCOUNT_WAITING
              : account.signedIn ? UIStrings.ACCOUNT_SIGNED_IN : UIStrings.ACCOUNT_SIGNED_OUT}
          </span>
          {account.signedIn ? (
            <button type="button" onClick={() => signOut(account)} className={styles.button}>
              {UIStrings.ACCOUNT_SIGN_OUT}
            </button>
          ) : (
            <button type="button" onClick={() => signIn(account)} className={styles.button}>
              {waitingFor === account.key ? UIStrings.ACCOUNT_TRY_AGAIN : UIStrings.ACCOUNT_SIGN_IN}
            </button>
          )}
        </div>
      ))}
      {google.clientSaved ? (
        <details className="space-y-3">
          <summary className={`text-sm cursor-pointer ${LINK}`}>{UIStrings.GOOGLE_CHANGE}</summary>
          {setup}
        </details>
      ) : (
        <>
          <p className={styles.help}>{UIStrings.GOOGLE_HELP}</p>
          {setup}
        </>
      )}
    </section>
  )
}

export default Accounts

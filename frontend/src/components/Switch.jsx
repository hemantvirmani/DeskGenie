function Switch({ on, label, onChange }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      aria-label={label}
      onClick={() => onChange(!on)}
      className={`w-9 h-5 p-0.5 rounded-full flex-shrink-0 transition-colors ${on ? 'bg-accent' : 'bg-off'}`}
    >
      <span className={`block w-4 h-4 rounded-full bg-page transition-transform ${on ? 'translate-x-4' : ''}`} />
    </button>
  )
}

export default Switch

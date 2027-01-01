// The lamp of the genie
function Logo({ className = '' }) {
  return (
    <svg width="23" height="18" viewBox="0 0 26 20" className={`fill-accent ${className}`} aria-hidden="true">
      <path d="M1 7c3 .2 5 1.5 6.5 3.5C9 8.5 11.5 7.5 14 7.5h5.5c2.8 0 4.5-1 5.5-2.5-.2 4.5-3 8-7.5 9l-2 .5v1.5h3V18H9v-2h3v-1.5C6.5 14 4.5 10.5 1 9z" />
      <circle cx="14" cy="4.5" r="1.7" />
    </svg>
  )
}

export default Logo

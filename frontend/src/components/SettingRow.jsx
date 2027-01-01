// A setting: its name and explanation on the left, and what changes it on the right.
// "htmlFor" is the ID of a text box or list, which then gets a column of its own.
function SettingRow({ title, help, htmlFor, children }) {
  const Name = htmlFor ? 'label' : 'span'
  return (
    <div className={`py-3.5 border-t border-line first:border-t-0 ${
      htmlFor ? 'grid grid-cols-[minmax(0,1fr)_260px] gap-6 items-center' : 'flex items-center gap-3'}`}
    >
      <Name htmlFor={htmlFor} className="flex-1 min-w-0">
        <span className="block font-medium">{title}</span>
        <span className="block text-mute">{help}</span>
      </Name>
      {children}
    </div>
  )
}

export default SettingRow

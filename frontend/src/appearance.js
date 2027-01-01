// Shows the page in "light" or "dark", or as Windows does ("system"). Python adds the saved choice to the
// address of the page, so that the right colors are there from the start.
export const setAppearance = (appearance) => {
  window.location.hash = appearance
  document.documentElement.dataset.appearance = appearance
}

export const setSavedAppearance = () => setAppearance(window.location.hash.slice(1) || 'system')

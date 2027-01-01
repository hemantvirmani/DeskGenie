/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      // The values for light and dark are in src/index.css
      colors: Object.fromEntries(
        ['page', 'side', 'box', 'soft', 'mine', 'ask', 'ink', 'mute', 'line', 'edge', 'off', 'accent', 'on-accent', 'warn']
          .map(name => [name, `var(--${name})`])
      ),
      fontFamily: {
        sans: ['"Segoe UI Variable Text"', '"Segoe UI"', 'system-ui', 'sans-serif'],
        serif: ['"Sitka Heading"', 'Georgia', 'serif'],
      },
    },
  },
  plugins: [],
}

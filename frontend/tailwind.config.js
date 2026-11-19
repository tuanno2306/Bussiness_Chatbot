/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        background: '#09090b',
        card: '#121215',
        brand: {
          500: '#6366f1',
          600: '#4f46e5',
          700: '#4338ca',
        }
      },
      fontFamily: {
        sans: ['Inter', 'Geist', 'Plus Jakarta Sans', 'sans-serif'],
        mono: ['Space Grotesk', 'Fira Code', 'monospace'],
      },
    },
  },
  plugins: [],
}

/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        navy: {
          950: '#060d19',
          900: '#0a1524',
          850: '#0e1b2e',
          800: '#101f35',
          700: '#152944',
          600: '#1c3352',
          500: '#27466d',
        },
        sky: { 400: '#4e8fe0', 300: '#7fb0ec', 200: '#b6d2f5' },
        signal: { 400: '#f3b33d', 300: '#f8cc72' },
      },
      fontFamily: {
        sans: ['Inter', 'Segoe UI', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'Consolas', 'monospace'],
      },
    },
  },
  plugins: [],
}

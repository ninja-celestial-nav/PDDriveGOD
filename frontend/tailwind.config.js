/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        ink: { 950: '#07090d', 900: '#0c1017', 850: '#10151e', 800: '#151b26', 700: '#1f2735', 600: '#2b3547' },
        volt: { DEFAULT: '#c6f432', dim: '#9cc21f' },
        aqua: { DEFAULT: '#22d3ee' },
      },
      fontFamily: {
        sans: ['Inter', '"PingFang TC"', '"Microsoft JhengHei"', '"Noto Sans TC"', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace'],
      },
      boxShadow: {
        glow: '0 0 0 1px rgba(198,244,50,.25), 0 0 32px -8px rgba(198,244,50,.35)',
      },
    },
  },
  plugins: [],
}

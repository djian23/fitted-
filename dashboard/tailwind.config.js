/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        bg:    '#0E0E11',
        s1:    '#131318',
        s2:    '#16161C',
        s3:    '#1C1C24',
        line:  'rgba(255,255,255,0.08)',
        tx:    '#F4F5F8',
        tx2:   '#A3A7B4',
        tx3:   '#6E7385',
        blue:  '#2E44FF',
        'blue-h': '#4256FF',
        'blue-l': '#8D99FF',
        'blue-t': '#C9CEFF',
        green: '#10B981',
        amber: '#F59E0B',
        red:   '#EF4444',
      },
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'monospace'],
      },
      opacity: {
        8: '0.08',
      },
      borderRadius: {
        'r':  '16px',
        'r2': '20px',
      },
    },
  },
  plugins: [],
}

/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'Geist', 'system-ui', '-apple-system', 'sans-serif'],
      },
      colors: {
        canvas: '#F7F8FA',
        surface: '#FFFFFF',
        ink: '#192820',
        forest: {
          DEFAULT: '#245C47',
          hover: '#1D4B3A',
          soft: '#DDE9E1',
        },
        muted: '#64748B',
        line: '#E5E7EB',
        warn: {
          DEFAULT: '#9A6B1E',
          soft: '#FBF5E8',
          border: '#EBD8B2',
        },
        danger: {
          DEFAULT: '#9B3A3A',
          soft: '#FBEFEF',
          border: '#EBCBCB',
        },
      },
    },
  },
  plugins: [],
}

/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        brand: {
          bg: '#F8FAFC',
          sidebar: '#111827',
          primary: '#6366F1',
          primaryHover: '#4F46E5',
          secondary: '#8B5CF6',
          text: '#111827',
          textMuted: '#64748B',
          card: '#FFFFFF',
          border: '#E2E8F0',
          success: '#16A34A',
          warning: '#F59E0B',
          error: '#EF4444'
        }
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif']
      }
    },
  },
  plugins: [],
}

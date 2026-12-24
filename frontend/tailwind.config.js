/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        navy: { 50:'#f0f4fa',100:'#dce6f2',600:'#1d3a6b',700:'#162e57',800:'#102344',900:'#0b1a33' },
        brand: { 50:'#ecfdf5',100:'#d1fae5',500:'#10b981',600:'#059669',700:'#047857' }
      },
      fontFamily: { sans: ['Inter','system-ui','-apple-system','Segoe UI','Roboto','sans-serif'] },
      boxShadow: { card: '0 1px 3px rgba(11,26,51,.06), 0 8px 24px -12px rgba(11,26,51,.12)' }
    }
  },
  plugins: []
}

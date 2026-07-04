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
        clinicalBg: '#0b0f19',     // Rich deep black-blue
        clinicalPanel: '#131c2e',  // Slate blue-grey for cards
        clinicalBorder: '#222f47', // Muted blue border
        clinicalText: '#e2e8f0',   // High contrast soft white
        clinicalMuted: '#64748b',  // Slate gray
        clinicalGreen: '#10b981',  // Vibrant neon green
        clinicalYellow: '#f59e0b', // Vibrant neon yellow
        clinicalRed: '#ef4444',    // Vibrant neon red
      },
      animation: {
        'alarm-red-pulse': 'alarm-red-pulse 1.2s infinite ease-in-out',
        'alarm-yellow-pulse': 'alarm-yellow-pulse 1.8s infinite ease-in-out',
        'pulse-slow': 'pulse 3s infinite',
      },
      keyframes: {
        'alarm-red-pulse': {
          '0%, 100%': {
            boxShadow: '0 0 6px 1px rgba(239, 68, 68, 0.3)',
            borderColor: 'rgba(239, 68, 68, 0.4)',
            backgroundColor: 'rgba(239, 68, 68, 0.05)'
          },
          '50%': {
            boxShadow: '0 0 15px 3px rgba(239, 68, 68, 0.75)',
            borderColor: 'rgba(239, 68, 68, 0.95)',
            backgroundColor: 'rgba(239, 68, 68, 0.15)'
          }
        },
        'alarm-yellow-pulse': {
          '0%, 100%': {
            boxShadow: '0 0 4px 1px rgba(245, 158, 11, 0.2)',
            borderColor: 'rgba(245, 158, 11, 0.3)',
            backgroundColor: 'rgba(245, 158, 11, 0.02)'
          },
          '50%': {
            boxShadow: '0 0 10px 2px rgba(245, 158, 11, 0.55)',
            borderColor: 'rgba(245, 158, 11, 0.85)',
            backgroundColor: 'rgba(245, 158, 11, 0.08)'
          }
        }
      }
    },
  },
  plugins: [],
}

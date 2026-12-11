export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        ink: {
          950: "#070b10",
          900: "#0b1118",
          850: "#0f1720",
          800: "#131d28",
          700: "#1c2a38",
          600: "#2a3d50",
        },
        moss: {
          400: "#7fb69a",
          500: "#5fa887",
          600: "#478a6c",
          700: "#356b54",
        },
        ember: {
          400: "#e9a35b",
          500: "#dd8d3f",
          600: "#c4752b",
        },
        signal: {
          blue: "#69a6d8",
          violet: "#a794e0",
          red: "#d97b7b",
          amber: "#e0b25f",
          green: "#7cc4a2",
        },
      },
      fontFamily: {
        display: ["'Spectral'", "Georgia", "serif"],
        sans: ["'Inter'", "system-ui", "sans-serif"],
        mono: ["'JetBrains Mono'", "ui-monospace", "monospace"],
      },
      boxShadow: {
        panel: "0 20px 50px -30px rgba(0,0,0,0.7)",
      },
    },
  },
  plugins: [],
};

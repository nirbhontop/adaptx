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
        alabaster: "#F8F7F4",
        paper: "#F1EFEA",
        obsidian: "#0F1419",
        slatepanel: "#161D24",
        slateink: "#1E242B",
        amberochre: "#D97706",
        terracotta: "#C84B31",
        glacier: "#0284C7",
        moss: {
          DEFAULT: "#2D6A4F",
          light: "#40916C",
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
        display: ["'Newsreader'", "Georgia", "serif"],
        serif: ["'Newsreader'", "Georgia", "serif"],
        sans: ["'Plus Jakarta Sans'", "'Inter'", "system-ui", "sans-serif"],
        mono: ["'JetBrains Mono'", "ui-monospace", "monospace"],
      },
      boxShadow: {
        panel: "0 20px 50px -30px rgba(0,0,0,0.7)",
      },
    },
  },
  plugins: [],
};

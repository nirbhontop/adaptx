/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        forest: {
          50: "#f0f5f1",
          100: "#e6efe9",
          200: "#c9ddd2",
          300: "#a3c7b4",
          400: "#6cbd92",
          500: "#3f8e68",
          600: "#2a7050",
          700: "#1e5b43",
          800: "#174a36",
          900: "#123a2b",
        },
        paper: "#f5f4ef",
        charcoal: "#202723",
      },
      fontFamily: {
        sans: [
          "'Plus Jakarta Sans'",
          "'Inter'",
          "system-ui",
          "-apple-system",
          "BlinkMacSystemFont",
          "'Segoe UI'",
          "sans-serif",
        ],
        mono: ["'JetBrains Mono'", "ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
    },
  },
  plugins: [],
};

import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#10212f",
        surface: "#f6f3eb",
        panel: "#fffdf8",
        accent: "#0f766e",
        accentSoft: "#c7ebe6",
        line: "#d9d0bf"
      },
      boxShadow: {
        shell: "0 12px 48px rgba(16, 33, 47, 0.08)"
      }
    }
  },
  plugins: []
} satisfies Config;

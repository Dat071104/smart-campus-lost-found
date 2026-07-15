import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#0B1F33",
        navy: "#0B1F33",
        "navy-soft": "#1A3350",
        surface: "#F4F6F8",
        panel: "#FFFFFF",
        accent: "#0B1F33",
        accentSoft: "#E8EEF4",
        lavender: "#6B5B95",
        lavenderSoft: "#F0ECF8",
        line: "#D5DBE3",
        muted: "#5B6B7C"
      },
      boxShadow: {
        shell: "0 16px 48px rgba(11, 31, 51, 0.08)",
        card: "0 4px 20px rgba(11, 31, 51, 0.05)"
      },
      maxWidth: {
        shell: "28rem",
        desktop: "42rem"
      }
    }
  },
  plugins: []
} satisfies Config;

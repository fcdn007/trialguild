import type { Config } from "tailwindcss";

export default {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: { 900: "#0b0f14", 800: "#111721", 700: "#18212e", 600: "#22303f" },
        accent: { DEFAULT: "#5eead4", soft: "#2a7f76" },
      },
    },
  },
  plugins: [],
} satisfies Config;

import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#0b1020",
        panel: "#12182b",
        line: "#25304a",
        accent: "#7c3aed",
      },
    },
  },
  plugins: [],
};

export default config;

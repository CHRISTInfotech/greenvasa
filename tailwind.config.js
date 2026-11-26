module.exports = {
  content: [
    "./marketplace/templates/**/*.html",
    "./templates/**/*.html",
    "./static/js/**/*.js",
  ],
  theme: {
    extend: {
      colors: {
        emerald: {
          50: "#E8F5EC",
          100: "#D8EEDF",
          200: "#B7DEC3",
          300: "#91CDA5",
          400: "#5DB979",
          500: "#1E8E4E",
          600: "#1E8E4E",
          700: "#1E8E4E",
          800: "#14532D",
          900: "#14532D",
          950: "#0D3B20",
        },
        slate: {
          800: "#1F2937",
          900: "#1F2937",
        },
        stone: {
          50: "#FAFAF5",
        },
        lake: "#0EA5C6",
        amber: {
          500: "#F59E0B",
        },
        ink: "#1F2937",
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"],
        heading: ["Poppins", "Inter", "ui-sans-serif", "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
};

const { hairlineWidth } = require('nativewind/theme');

/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: 'class',
  content: ['./app/**/*.{ts,tsx}', './components/**/*.{ts,tsx}'],
  presets: [require('nativewind/preset')],
  theme: {
    extend: {
      // Barlow, a DIN-like engineering sans; its condensed cut sets the values, like a panel meter.
      fontFamily: {
        sans: ['Barlow_400Regular'],
        'sans-medium': ['Barlow_500Medium'],
        'sans-semibold': ['Barlow_600SemiBold'],
        display: ['BarlowCondensed_600SemiBold'],
        'display-bold': ['BarlowCondensed_700Bold'],
        mono: ['BarlowCondensed_500Medium'],
      },
      colors: {
        ok: { DEFAULT: 'hsl(var(--ok))', soft: 'hsl(var(--ok-soft))' },
        warn: { DEFAULT: 'hsl(var(--warn))', soft: 'hsl(var(--warn-soft))' },
        band: 'hsl(var(--band))',
        plate: { DEFAULT: 'hsl(var(--plate))', foreground: 'hsl(var(--plate-foreground))' },
        digit: { DEFAULT: 'hsl(var(--digit))', foreground: 'hsl(var(--digit-foreground))' },
        phase: {
          1: 'hsl(var(--phase-1))',
          2: 'hsl(var(--phase-2))',
          3: 'hsl(var(--phase-3))',
        },
        border: 'hsl(var(--border))',
        ring: 'hsl(var(--ring))',
        background: 'hsl(var(--background))',
        foreground: 'hsl(var(--foreground))',
        primary: {
          DEFAULT: 'hsl(var(--primary))',
          foreground: 'hsl(var(--primary-foreground))',
          soft: 'hsl(var(--primary-soft))',
        },
        destructive: {
          DEFAULT: 'hsl(var(--destructive))',
          foreground: 'hsl(var(--destructive-foreground))',
          soft: 'hsl(var(--destructive-soft))',
        },
        muted: {
          DEFAULT: 'hsl(var(--muted))',
          foreground: 'hsl(var(--muted-foreground))',
        },
        card: {
          DEFAULT: 'hsl(var(--card))',
          foreground: 'hsl(var(--card-foreground))',
        },
      },
      // Three steps, like the hardware: cards are 4px, tags, plates and controls 2px, and only
      // marks on a scale go square (no class).
      borderRadius: {
        lg: 'var(--radius)',
        md: 'calc(var(--radius) / 2)',
        sm: 'calc(var(--radius) / 4)',
      },
      // Row heights: one line, a line with a status under it, a tile with a value.
      minHeight: {
        row: '56px',
        'row-lg': '72px',
        tile: '104px',
      },
      borderWidth: {
        hairline: hairlineWidth(),
      },
    },
  },
  future: {
    hoverOnlyWhenSupported: true,
  },
  plugins: [require('tailwindcss-animate')],
};

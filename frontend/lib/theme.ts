import { DarkTheme, DefaultTheme, type Theme } from 'expo-router/react-navigation';

// Mirrors the CSS variables in global.css, for places that need a plain color string (navigation, SVG).
export const THEME = {
  light: {
    background: '#D5D8D3',
    foreground: '#1D1F1E',
    card: '#F4F5F2',
    primary: '#1F4E8C',
    primarySoft: '#DCE4EF',
    muted: '#E3E5E1',
    mutedForeground: '#4F5553',
    destructive: '#B3261E',
    destructiveForeground: '#FFFFFF',
    border: '#AEB3AD',
    ok: '#1F7434',
    band: '#58966A',
    phase1: '#7B4A27',
    phase2: '#2B2D2C',
    phase3: '#80858A',
  },
  dark: {
    background: '#212527',
    foreground: '#E9EBE7',
    card: '#2E3437',
    primary: '#93B4E4',
    primarySoft: '#26374D',
    muted: '#3A4145',
    mutedForeground: '#AAB0AE',
    destructive: '#F28B81',
    destructiveForeground: '#2A0E0B',
    border: '#4C5459',
    ok: '#72CC84',
    band: '#4E8C5A',
    phase1: '#C98B5A',
    phase2: '#E9EBE7',
    phase3: '#9CA2A6',
  },
};

export const NAV_THEME: Record<'light' | 'dark', Theme> = {
  light: {
    ...DefaultTheme,
    colors: {
      background: THEME.light.background,
      border: THEME.light.border,
      card: THEME.light.card,
      notification: THEME.light.destructive,
      primary: THEME.light.primary,
      text: THEME.light.foreground,
    },
  },
  dark: {
    ...DarkTheme,
    colors: {
      background: THEME.dark.background,
      border: THEME.dark.border,
      card: THEME.dark.card,
      notification: THEME.dark.destructive,
      primary: THEME.dark.primary,
      text: THEME.dark.foreground,
    },
  },
};

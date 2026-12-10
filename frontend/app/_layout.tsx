import '@/global.css';

import { MeterProvider } from '@/hooks/meter-context';
import { LABEL } from '@/lib/format';
import type { MeasurementId } from '@/lib/measurements';
import { NAV_THEME } from '@/lib/theme';
import {
  Barlow_400Regular,
  Barlow_500Medium,
  Barlow_600SemiBold,
  useFonts,
} from '@expo-google-fonts/barlow';
import {
  BarlowCondensed_500Medium,
  BarlowCondensed_600SemiBold,
  BarlowCondensed_700Bold,
} from '@expo-google-fonts/barlow-condensed';
import { ThemeProvider } from 'expo-router/react-navigation';
import { PortalHost } from '@rn-primitives/portal';
import { Stack, usePathname } from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import { StatusBar } from 'expo-status-bar';
import { useColorScheme } from 'nativewind';
import * as React from 'react';
import { LogBox, Platform } from 'react-native';

// react-native-web warns whenever a scroll wins a touch over a pressable inside it; the scroll
// behaves correctly, the warning is noise.
LogBox.ignoreLogs(["ScrollView doesn't take rejection well"]);

export {
  // Catch any errors thrown by the Layout component.
  ErrorBoundary,
} from 'expo-router';

SplashScreen.preventAutoHideAsync();

const APP_TITLE = 'Măsurători electrice';
const SCREEN_TITLES: Record<string, string> = {
  '/': 'Acasă',
  '/marimi': 'Mărimi',
  '/contoare': 'Contoare',
};

/** A path part as typed; a broken escape ("/marime/100%") is left as it is instead of throwing. */
function decoded(part: string) {
  try {
    return decodeURIComponent(part);
  } catch {
    return part;
  }
}

/** The browser tab's title, which screen readers also announce: the screen, then the app. */
function pageTitle(pathname: string) {
  const id = pathname.match(/^\/marime\/([^/]+)$/)?.[1];
  const known = id ? decoded(id) : null;
  const screen = known
    ? Object.prototype.hasOwnProperty.call(LABEL, known)
      ? LABEL[known as MeasurementId]
      : undefined
    : SCREEN_TITLES[pathname];
  return screen ? `${screen} · ${APP_TITLE}` : APP_TITLE;
}

export default function RootLayout() {
  const { colorScheme } = useColorScheme();
  const pathname = usePathname();
  const [loaded, error] = useFonts({
    Barlow_400Regular,
    Barlow_500Medium,
    Barlow_600SemiBold,
    BarlowCondensed_500Medium,
    BarlowCondensed_600SemiBold,
    BarlowCondensed_700Bold,
  });

  React.useEffect(() => {
    if (loaded || error) SplashScreen.hideAsync();
  }, [loaded, error]);

  // On web the colors come from the `dark` class; follow the scheme, including the system's at start.
  React.useEffect(() => {
    if (Platform.OS === 'web')
      document.documentElement.classList.toggle('dark', colorScheme === 'dark');
  }, [colorScheme]);

  React.useEffect(() => {
    if (Platform.OS === 'web') document.title = pageTitle(pathname);
  }, [pathname]);

  if (!loaded && !error) return null;

  return (
    <ThemeProvider value={NAV_THEME[colorScheme ?? 'light']}>
      <StatusBar style={colorScheme === 'dark' ? 'light' : 'dark'} />
      <MeterProvider>
        <Stack screenOptions={{ headerShown: false }} />
      </MeterProvider>
      <PortalHost />
    </ThemeProvider>
  );
}

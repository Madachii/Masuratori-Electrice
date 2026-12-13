import { Card } from '@/components/ui/card';
import { Text } from '@/components/ui/text';
import {
  checkSession,
  getApiPassword,
  setApiPassword,
  subscribeUnauthorized,
  verifyPassword,
} from '@/lib/api';
import { cn } from '@/lib/utils';
import * as React from 'react';
import { KeyboardAvoidingView, Platform, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

/** Full-screen password prompt shown until the backend accepts the entered password. */
export function PasswordGate({ children }: { children: React.ReactNode }) {
  const [unlocked, setUnlocked] = React.useState(() => getApiPassword() !== null);
  const [checkingSession, setCheckingSession] = React.useState(
    () => Platform.OS === 'web' && getApiPassword() === null
  );
  const [value, setValue] = React.useState('');
  const [checking, setChecking] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (Platform.OS !== 'web' || unlocked) return;
    let alive = true;
    checkSession().then((ok) => {
      if (!alive) return;
      if (ok) setUnlocked(true);
      setCheckingSession(false);
    });
    return () => {
      alive = false;
    };
  }, [unlocked]);

  React.useEffect(
    () =>
      subscribeUnauthorized(() => {
        setApiPassword(null);
        setUnlocked(false);
        setValue('');
        setError('Invalid password');
      }),
    []
  );

  const submit = React.useCallback(async () => {
    if (checking || !value.trim()) return;
    setChecking(true);
    setError(null);
    try {
      await verifyPassword(value);
      setValue('');
      setUnlocked(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setChecking(false);
    }
  }, [checking, value]);

  if (unlocked) return <>{children}</>;
  if (checkingSession) return <SafeAreaView className="flex-1 bg-background" />;

  return (
    <SafeAreaView className="flex-1 bg-background">
      <KeyboardAvoidingView
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        className="flex-1 items-center justify-center px-6">
        <Card className="w-full max-w-sm gap-4 px-6 py-6">
          <Text className="text-center font-display-bold text-2xl tracking-tight text-foreground">
            Password
          </Text>
          <View className="gap-2">
            <TextInput
              value={value}
              onChangeText={(text) => {
                setValue(text);
                if (error) setError(null);
              }}
              onSubmitEditing={submit}
              editable={!checking}
              secureTextEntry
              autoCapitalize="none"
              autoCorrect={false}
              autoFocus
              returnKeyType="go"
              accessibilityLabel="Password"
              className={cn(
                'w-full rounded-2xl border border-input bg-background px-4 py-3 font-mono text-base text-foreground',
                checking && 'opacity-60',
                error && 'border-destructive'
              )}
            />
            {error ? (
              <Text className="text-center text-sm text-destructive">{error}</Text>
            ) : null}
          </View>
        </Card>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

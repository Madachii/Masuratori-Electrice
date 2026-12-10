import { Screen, ScreenTitle } from '@/components/screen';
import { Card } from '@/components/ui/card';
import { Icon } from '@/components/ui/icon';
import { PRESS } from '@/components/ui/press';
import { Text } from '@/components/ui/text';
import { useMeterContext } from '@/hooks/meter-context';
import { useNow } from '@/hooks/use-meter';
import { NO_READINGS } from '@/lib/api';
import { ago } from '@/lib/format';
import { LOCATION, type Meter } from '@/lib/meters';
import { THEME } from '@/lib/theme';
import { cn } from '@/lib/utils';
import { router } from 'expo-router';
import { CheckIcon, GaugeIcon, SearchIcon } from 'lucide-react-native';
import { useColorScheme } from 'nativewind';
import * as React from 'react';
import { Pressable, TextInput, View } from 'react-native';

/** Below this many meters a search box is more clutter than help. */
const SEARCH_FROM = 6;

const normalize = (s: string) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();

export default function Meters() {
  const { meter: selected, meters, setMeter, readings } = useMeterContext();
  const [query, setQuery] = React.useState('');
  const { colorScheme } = useColorScheme();
  const q = normalize(query.trim());
  const shown = meters.filter((m) => normalize(m.name).includes(q) || normalize(m.id).includes(q));

  const choose = (m: Meter) => {
    setMeter(m);
    router.navigate('/');
  };

  return (
    <Screen>
      <ScreenTitle title="Contoare" subtitle={LOCATION} />

      {meters.length >= SEARCH_FROM ? (
        <View className="h-14 flex-row items-center gap-3 rounded-lg border border-border bg-card px-4">
          <Icon as={SearchIcon} className="size-5 text-muted-foreground" />
          <TextInput
            value={query}
            onChangeText={setQuery}
            placeholder="Caută după clădire"
            placeholderTextColor={THEME[colorScheme ?? 'light'].mutedForeground}
            className="flex-1 text-base text-foreground web:outline-none"
            autoCorrect={false}
            returnKeyType="search"
          />
        </View>
      ) : null}

      {shown.length === 0 ? (
        <Card className="items-center p-8">
          <Text className="text-center text-muted-foreground">
            {meters.length === 0 ? (readings.error ?? 'Se încarcă contoarele…') : 'Niciun contor găsit'}
          </Text>
        </Card>
      ) : (
        <Card className="gap-0 overflow-hidden p-0">
          {shown.map((m, i) => (
            <MeterRow
              key={m.id}
              meter={m}
              selected={m.id === selected.id}
              first={i === 0}
              onPress={() => choose(m)}
            />
          ))}
        </Card>
      )}
    </Screen>
  );
}

function MeterRow({
  meter,
  selected,
  first,
  onPress,
}: {
  meter: Meter;
  selected: boolean;
  first: boolean;
  onPress: () => void;
}) {
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="radio"
      // react-native-web no longer turns accessibilityState into aria-checked.
      aria-checked={selected}
      className={cn(
        'min-h-row-lg flex-row items-center gap-4 px-5 py-3',
        !first && 'border-t border-border',
        selected ? 'bg-primary-soft' : PRESS
      )}>
      <View className="size-12 items-center justify-center rounded-lg bg-primary-soft">
        <Icon as={GaugeIcon} className="size-6 text-primary" />
      </View>
      <View className="flex-1 gap-0.5">
        <Text className={cn('text-lg', selected && 'font-sans-semibold')}>{meter.name}</Text>
        {selected ? (
          <ReadStatus meter={meter} />
        ) : (
          <Text className="text-sm text-muted-foreground">{subtitle(meter)}</Text>
        )}
      </View>
      {selected ? <Icon as={CheckIcon} className="size-6 text-primary" /> : null}
    </Pressable>
  );
}

/** The model or the counter's code (when the name does not already say it), and the rated current. */
const subtitle = (m: Meter) => {
  const what = m.model ?? (normalize(m.name).includes(normalize(m.id)) ? null : m.id);
  return what ? `${what} · ${m.ratedCurrent} A` : `${m.ratedCurrent} A nominal`;
};

/** The selected meter also says when it was last read. */
function ReadStatus({ meter }: { meter: Meter }) {
  const { readings, live } = useMeterContext();
  const now = useNow(1000);
  const waiting = readings.error === NO_READINGS;
  const failed = !!readings.error && !waiting;
  return (
    <View className="flex-row items-center gap-1.5">
      <View
        className={cn(
          'size-2 rounded-full',
          failed ? 'bg-destructive' : live ? 'bg-ok' : 'bg-muted-foreground'
        )}
      />
      <Text className="shrink text-sm text-muted-foreground" numberOfLines={1}>
        {subtitle(meter)}
        {readings.updatedAt !== null ? ` · citit ${ago(readings.updatedAt, now)}` : ''}
        {/* Said in words too, not only by the dot's color. */}
        {failed
          ? ' · nu poate fi citit'
          : waiting
            ? ' · încă fără citiri'
            : !live && readings.updatedAt !== null
              ? ' · fără citiri recente'
              : ''}
      </Text>
    </View>
  );
}

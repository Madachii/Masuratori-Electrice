import { ErrorTag, Reading } from '@/components/meter/reading';
import { NoTrend, TrendChart } from '@/components/meter/trend-chart';
import { Card } from '@/components/ui/card';
import { PRESS_AREA } from '@/components/ui/press';
import { Text } from '@/components/ui/text';
import { clock, num } from '@/lib/format';
import type { History } from '@/hooks/use-meter';
import type { Snapshot } from '@/lib/measurements';
import { openMeasurement } from '@/lib/navigation';
import { cn } from '@/lib/utils';
import { Pressable, View } from 'react-native';

/** "5 min" or "40 s": a stretch of time, such as how far back a trend goes. */
export function span(ms: number) {
  const seconds = Math.round(ms / 1000);
  return seconds < 60 ? `${seconds} s` : `${Math.round(seconds / 60)} min`;
}

export function PowerCard({
  snapshot,
  history,
  live,
  className,
}: {
  snapshot: Snapshot;
  history: History;
  live: boolean;
  className?: string;
}) {
  const p = snapshot.P_ACTIVE;
  const points = history.P_ACTIVE ?? [];
  const kw = points.map((p) => p.v / 1000);
  const times = points.map((p) => p.at);
  // How far back the trend goes: from the first reading on it to the latest.
  const back = times.length > 1 ? span(times[times.length - 1] - times[0]) : '';
  return (
    <Card className={cn('gap-4 p-6', className)}>
      <Pressable
        onPress={() => openMeasurement('P_ACTIVE')}
        accessibilityRole="button"
        className={cn('gap-3', PRESS_AREA)}>
        <View className="flex-row items-start justify-between gap-3">
          <Text variant="cardTitle" className="flex-1">
            Putere activă
          </Text>
          {/* Whether readings are live is said once, by the lamp in the header. */}
          <ErrorTag m={p} />
        </View>
        <Reading m={p} size="xl" />
      </Pressable>

      {live && kw.length > 1 ? (
        <View className="gap-2">
          <TrendChart
            data={kw}
            times={times}
            decimals={1}
            unit="kW"
            when={(i) => `citit la ${clock(times[i])}`}
            summary={`Putere activă în ultimele ${back}: între ${num(Math.min(...kw), 1)} și ${num(
              Math.max(...kw),
              1
            )} kW, acum ${num(kw[kw.length - 1], 1)} kW`}
          />
          <View className="flex-row justify-between">
            <Text className="text-xs text-muted-foreground">−{back}</Text>
            <Text className="text-xs text-muted-foreground">acum</Text>
          </View>
        </View>
      ) : (
        <NoTrend text={live ? 'Graficul apare după câteva citiri' : 'Fără citiri recente'} />
      )}

      <View className="flex-row gap-8 border-t border-border pt-4">
        <View className="flex-1 gap-0.5">
          <Text className="text-sm text-muted-foreground">Cerere</Text>
          <Reading m={snapshot.DEMAND_ACTIVE} size="sm" />
        </View>
        <View className="flex-1 gap-0.5">
          <Text className="text-sm text-muted-foreground">Vârf</Text>
          <Reading m={snapshot.PEAK_ACTIVE} size="sm" />
        </View>
      </View>
    </Card>
  );
}

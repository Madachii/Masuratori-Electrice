import { ErrorTag, Reading } from '@/components/meter/reading';
import { NoTrend, TrendChart } from '@/components/meter/trend-chart';
import { Card } from '@/components/ui/card';
import { PRESS_AREA } from '@/components/ui/press';
import { Text } from '@/components/ui/text';
import { num } from '@/lib/format';
import type { History } from '@/hooks/use-meter';
import type { Snapshot } from '@/lib/measurements';
import { openMeasurement } from '@/lib/navigation';
import { cn } from '@/lib/utils';
import { Pressable, View } from 'react-native';

/** "5 min" or "40 s": how far back a trend of `points` readings goes. */
export function span(points: number, intervalMs: number) {
  const seconds = Math.round((points * intervalMs) / 1000);
  return seconds < 60 ? `${seconds} s` : `${Math.round(seconds / 60)} min`;
}

export function PowerCard({
  snapshot,
  history,
  intervalMs,
  live,
  className,
}: {
  snapshot: Snapshot;
  history: History;
  intervalMs: number;
  live: boolean;
  className?: string;
}) {
  const p = snapshot.P_ACTIVE;
  const kw = (history.P_ACTIVE ?? []).map((w) => w / 1000);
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
            decimals={1}
            unit="kW"
            when={(i) =>
              i === kw.length - 1 ? 'acum' : `acum ${span(kw.length - 1 - i, intervalMs)}`
            }
            summary={`Putere activă în ultimele ${span(kw.length, intervalMs)}: între ${num(
              Math.min(...kw),
              1
            )} și ${num(Math.max(...kw), 1)} kW, acum ${num(kw[kw.length - 1], 1)} kW`}
          />
          <View className="flex-row justify-between">
            <Text className="text-xs text-muted-foreground">−{span(kw.length, intervalMs)}</Text>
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

import { PanelMeter } from '@/components/meter/panel-meter';
import { ErrorTag, Pill, Reading } from '@/components/meter/reading';
import { LoadBar, PHASE_BG } from '@/components/meter/scales';
import { PRESS, PRESS_AREA } from '@/components/ui/press';
import { Text } from '@/components/ui/text';
import { openMeasurement } from '@/lib/navigation';
import type { Measurement, Snapshot } from '@/lib/measurements';
import { bandFor, bandSide } from '@/lib/ranges';
import { cn } from '@/lib/utils';
import { Pressable, View } from 'react-native';

type Phase = 1 | 2 | 3;

const PHASES = [
  { phase: 1, voltage: 'U_L1N', current: 'I_L1', line: 'U_L1L2' },
  { phase: 2, voltage: 'U_L2N', current: 'I_L2', line: 'U_L2L3' },
  { phase: 3, voltage: 'U_L3N', current: 'I_L3', line: 'U_L3L1' },
] as const;

const valueOf = (m?: Measurement) => (m?.valid && m.value !== null ? m.value : null);

const lineLabel = (phase: number) => `L${phase}–L${(phase % 3) + 1}`;

/**
 * The three phases as a row of panel meters, side by side on every screen as on a switchboard
 * door. Each is topped by its conductor's colour and shows the phase voltage on the dial, then
 * the current against the rated current. A voltage outside its band turns red and says on which
 * side it is, so it does not rest on the needle's colour alone.
 * On phones the line voltages leave the meters for one row under them, to keep the meters short.
 */
export function PhasesCard({
  snapshot: s,
  ratedCurrent,
  wide,
  className,
}: {
  snapshot: Snapshot;
  ratedCurrent: number;
  wide: boolean;
  className?: string;
}) {
  const meters = (
    <View className={cn('flex-row', wide ? 'gap-4' : 'gap-2')}>
      {PHASES.map((p) => {
        const band = bandFor(p.voltage)!;
        const voltage = valueOf(s[p.voltage]);
        const side = voltage === null ? null : bandSide(band, voltage);
        return (
          <View
            key={p.phase}
            className="flex-1 overflow-hidden rounded-lg border border-border bg-card">
            <View className={cn('h-1.5', PHASE_BG[p.phase as Phase])} />
            <View className={cn(wide ? 'gap-4 p-5' : 'gap-3 px-2.5 pb-3 pt-2')}>
              <Pressable
                onPress={() => openMeasurement(p.voltage)}
                accessibilityRole="button"
                className={cn('gap-1', PRESS_AREA)}>
                <Text className={cn('font-display-bold', wide ? 'text-2xl' : 'text-lg')}>
                  L{p.phase}
                </Text>
                <PanelMeter band={band} value={voltage} compact={!wide} />
                <Reading m={s[p.voltage]} size={wide ? 'xl' : 'lg'} alarm={!!side} />
                {side ? <Pill tone="bad">{`${side} bandă`}</Pill> : null}
                <ErrorTag m={s[p.voltage]} />
              </Pressable>

              <View className="border-t border-border pt-3">
                <Pressable
                  onPress={() => openMeasurement(p.current)}
                  accessibilityRole="button"
                  className={cn('gap-1', PRESS_AREA)}>
                  <Reading m={s[p.current]} size={wide ? 'lg' : 'md'} />
                  <ErrorTag m={s[p.current]} />
                  <LoadBar
                    value={valueOf(s[p.current])}
                    rated={ratedCurrent}
                    phase={p.phase as Phase}
                    bare={!wide}
                  />
                </Pressable>
              </View>

              {wide ? (
                <Pressable
                  onPress={() => openMeasurement(p.line)}
                  accessibilityRole="button"
                  className={cn('flex-row items-baseline gap-2', PRESS_AREA)}>
                  <Text className="text-sm text-muted-foreground">{lineLabel(p.phase)}</Text>
                  <Reading m={s[p.line]} size="sm" />
                </Pressable>
              ) : null}
            </View>
          </View>
        );
      })}
    </View>
  );

  if (wide) return <View className={className}>{meters}</View>;

  return (
    <View className={cn('gap-2', className)}>
      {meters}
      <View className="flex-row overflow-hidden rounded-lg border border-border bg-card">
        {PHASES.map((p, i) => (
          <Pressable
            key={p.line}
            onPress={() => openMeasurement(p.line)}
            accessibilityRole="button"
            className={cn('flex-1 gap-0.5 px-2.5 py-2', i > 0 && 'border-l border-border', PRESS)}>
            <Text className="text-xs text-muted-foreground">{lineLabel(p.phase)}</Text>
            <Reading m={s[p.line]} size="sm" />
          </Pressable>
        ))}
      </View>
    </View>
  );
}

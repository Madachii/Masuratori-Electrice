import { PanelMeter } from '@/components/meter/panel-meter';
import { ErrorTag, Reading } from '@/components/meter/reading';
import { LoadBar, PHASE_BG } from '@/components/meter/scales';
import { Text } from '@/components/ui/text';
import { openMeasurement } from '@/lib/navigation';
import type { Measurement, Snapshot } from '@/lib/measurements';
import { bandFor } from '@/lib/ranges';
import { cn } from '@/lib/utils';
import { Pressable, View } from 'react-native';

type Phase = 1 | 2 | 3;

const PHASES = [
  { phase: 1, voltage: 'U_L1N', current: 'I_L1', line: 'U_L1L2' },
  { phase: 2, voltage: 'U_L2N', current: 'I_L2', line: 'U_L2L3' },
  { phase: 3, voltage: 'U_L3N', current: 'I_L3', line: 'U_L3L1' },
] as const;

const valueOf = (m?: Measurement) => (m?.valid && m.value !== null ? m.value : null);

/**
 * The three phases as a row of panel meters, side by side on every screen as on a switchboard
 * door. Each is topped by its conductor's colour and shows the phase voltage on the dial, then
 * the current against the rated current and the line voltage to the next phase.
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
  return (
    <View className={cn('flex-row', wide ? 'gap-4' : 'gap-2', className)}>
      {PHASES.map((p) => (
        <View
          key={p.phase}
          className="flex-1 overflow-hidden rounded-lg border border-border bg-card">
          <View className={cn('h-1.5', PHASE_BG[p.phase as Phase])} />
          <View className={cn(wide ? 'gap-4 p-5' : 'gap-3 px-2.5 pb-3 pt-2')}>
            <Pressable
              onPress={() => openMeasurement(p.voltage)}
              accessibilityRole="button"
              className="gap-1">
              <Text className={cn('font-display-bold', wide ? 'text-2xl' : 'text-lg')}>
                L{p.phase}
              </Text>
              <PanelMeter
                band={bandFor(p.voltage)!}
                value={valueOf(s[p.voltage])}
                compact={!wide}
              />
              <Reading m={s[p.voltage]} size={wide ? 'xl' : 'lg'} />
              <ErrorTag m={s[p.voltage]} />
            </Pressable>

            <Pressable
              onPress={() => openMeasurement(p.current)}
              accessibilityRole="button"
              className="gap-1 border-t border-border pt-3">
              <Reading m={s[p.current]} size={wide ? 'lg' : 'md'} />
              <ErrorTag m={s[p.current]} />
              <LoadBar
                value={valueOf(s[p.current])}
                rated={ratedCurrent}
                phase={p.phase as Phase}
              />
            </Pressable>

            <Pressable
              onPress={() => openMeasurement(p.line)}
              accessibilityRole="button"
              className={cn('gap-0.5', wide && 'flex-row items-baseline gap-2')}>
              <Text className="text-sm text-muted-foreground">
                L{p.phase}–L{(p.phase % 3) + 1}
              </Text>
              <Reading m={s[p.line]} size="sm" />
            </Pressable>
          </View>
        </View>
      ))}
    </View>
  );
}

import { ErrorTag } from '@/components/meter/reading';
import { Icon } from '@/components/ui/icon';
import { PRESS_FILLED } from '@/components/ui/press';
import { Text } from '@/components/ui/text';
import { LABEL, de, display, rawText } from '@/lib/format';
import type { MeasurementId, Snapshot } from '@/lib/measurements';
import { bandFor, bandSide } from '@/lib/ranges';
import { cn } from '@/lib/utils';
import { ChevronRightIcon } from 'lucide-react-native';
import { Pressable, View } from 'react-native';

/** "L2–N: 258,0 V, peste banda normală" */
function outsideText(id: MeasurementId, snapshot: Snapshot) {
  const m = snapshot[id]!;
  const { value, unit } = display(m);
  const side = bandSide(bandFor(id)!, m.value!);
  return `${LABEL[id]}: ${value}${unit ? ` ${unit}` : ''}, ${side} banda normală`;
}

/**
 * Says what needs attention in the last reading: readings that failed validation (red), or else
 * valid values outside their band (yellow). When everything is fine it stays out of the way;
 * the lamp in the header already says the meter is read.
 */
export function ValidationBanner({
  snapshot,
  errors,
  outside,
  onPress,
}: {
  snapshot: Snapshot;
  errors: MeasurementId[];
  outside: MeasurementId[];
  onPress: () => void;
}) {
  const total = Object.keys(snapshot).length;
  if (total === 0) return null;
  const failed = errors.length > 0;
  if (!failed && outside.length === 0) return null;

  const listed = failed ? errors : outside;
  const title = failed
    ? errors.length === 1
      ? 'O mărime nu a trecut verificarea'
      : `${errors.length} ${de(errors.length)}mărimi nu au trecut verificarea`
    : outside.length === 1
      ? outsideText(outside[0], snapshot)
      : `${outside.length} ${de(outside.length)}mărimi în afara benzii normale`;

  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      className={cn(
        'gap-4 rounded-lg border p-4',
        PRESS_FILLED,
        failed ? 'border-destructive/30 bg-destructive-soft' : 'border-warn/30 bg-warn-soft'
      )}>
      <View className="flex-row items-center gap-3">
        <View
          className={cn(
            'size-9 items-center justify-center rounded-full',
            failed ? 'bg-destructive' : 'bg-warn'
          )}>
          <Text className="font-display-bold text-base text-card">!</Text>
        </View>
        <View className="flex-1 gap-0.5">
          <Text className="font-sans-semibold">{title}</Text>
          {failed ? (
            <Text className="text-sm text-muted-foreground">
              {total - errors.length} din {total} sunt valide
            </Text>
          ) : outside.length === 1 ? (
            <Text className="text-sm text-muted-foreground">
              Citirea e corectă; valoarea iese din banda de funcționare normală.
            </Text>
          ) : null}
        </View>
        <Icon as={ChevronRightIcon} className="size-5 text-muted-foreground" />
      </View>

      {failed || outside.length > 1 ? (
        <View className="gap-3">
          {listed.slice(0, 3).map((id) => (
            <View key={id} className="flex-row items-center gap-3 rounded-md bg-card px-4 py-3">
              {failed ? (
                <>
                  <View className="flex-1 gap-0.5">
                    <Text className="font-sans-semibold">{LABEL[id]}</Text>
                    <Text className="text-sm text-muted-foreground">
                      raw {rawText(snapshot[id]!)}
                    </Text>
                  </View>
                  <ErrorTag m={snapshot[id]} className="self-center" />
                </>
              ) : (
                <Text className="flex-1">{outsideText(id, snapshot)}</Text>
              )}
            </View>
          ))}
          {listed.length > 3 ? (
            <Text className="text-sm text-muted-foreground">și încă {listed.length - 3}</Text>
          ) : null}
        </View>
      ) : null}
    </Pressable>
  );
}

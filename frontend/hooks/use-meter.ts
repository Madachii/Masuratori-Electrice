import {
  MEASUREMENTS,
  crossCheck,
  toMeasurement,
  passedBasicChecks,
  validate,
  type MeasurementId,
  type PreviousReading,
  type Snapshot,
} from '@/lib/measurements';
import type { MeterSource } from '@/lib/source';
import * as React from 'react';

const HISTORY_LENGTH = 90;

/** A valid value and when the meter read it (ms), so a trend can say when each point is from. */
export type HistoryPoint = { v: number; at: number };

export type History = Partial<Record<MeasurementId, HistoryPoint[]>>;

export interface MeterState {
  snapshot: Snapshot;
  /** Recent valid values of each measurement, oldest first, for the trend lines. */
  history: History;
  /** When the meter was read (from the source). */
  updatedAt: number | null;
  /** When we last asked the source, successfully; the countdown to the next poll starts here. */
  polledAt: number | null;
  error: string | null;
}

const EMPTY: MeterState = {
  snapshot: {},
  history: {},
  updatedAt: null,
  polledAt: null,
  error: null,
};

/**
 * Polls `source` and validates every measurement. Starts over when `source` changes, so the
 * readings of one meter never carry over to another; with no source it waits, empty.
 * `maxPowerW` is the most the meter can carry; energy growing faster than that is flagged.
 * A new `maxPowerW` applies from the next reading and does not start over.
 */
export function useMeter(
  source: MeterSource | null,
  intervalMs: number,
  maxPowerW?: number
): MeterState {
  // Tagged with the source it was read from, so a render after a switch never shows the
  // previous meter's readings, not even for the one render before the effect runs.
  const [state, setState] = React.useState<{ source: MeterSource | null; value: MeterState }>({
    source: null,
    value: EMPTY,
  });
  // The previous reading of each measurement that made sense on its own; checks over time compare with it.
  const previous = React.useRef<Partial<Record<MeasurementId, PreviousReading>>>({});
  const lastReadAt = React.useRef<number | null>(null);
  const maxPower = React.useRef(maxPowerW);
  React.useEffect(() => {
    maxPower.current = maxPowerW;
  }, [maxPowerW]);

  React.useEffect(() => {
    let alive = true;
    // A poll still waiting for its answer: the next one is skipped, so answers never cross.
    let busy = false;
    previous.current = {};
    lastReadAt.current = null;
    if (!source) return;

    // Updates the state of this source; what was left from another source counts as empty.
    const update = (fn: (prev: MeterState) => MeterState) =>
      setState((prev) => ({
        source,
        value: fn(prev.source === source ? prev.value : EMPTY),
      }));

    const tick = async () => {
      if (busy) return;
      busy = true;
      try {
        const { frame, readAt, previous: before } = await source();
        if (!alive) return;

        // The backend repeats the latest reading until the reader sends a new one: nothing to redo.
        // An older reading than the last one (a late answer) is not applied either.
        if (lastReadAt.current !== null && readAt <= lastReadAt.current) {
          update((prev) => ({ ...prev, polledAt: Date.now(), error: null }));
          return;
        }
        // First reading since the app opened: what the meter read before comes from the source.
        if (lastReadAt.current === null && before) {
          for (const def of MEASUREMENTS) {
            const item = before.frame[def.id];
            if (item && validate(def, item.raw, item.unit, { at: before.readAt }).ok)
              previous.current[def.id] = { raw: item.raw, at: before.readAt };
          }
        }
        lastReadAt.current = readAt;

        const next: Snapshot = {};
        for (const def of MEASUREMENTS) {
          const item = frame[def.id];
          if (!item) continue;
          const m = toMeasurement(def, item.raw, item.unit, {
            at: readAt,
            previous: previous.current[def.id],
            maxPowerW: maxPower.current,
          });
          if (passedBasicChecks(m)) previous.current[def.id] = { raw: m.raw, at: readAt };
          next[def.id] = m;
        }
        for (const id of crossCheck(next)) {
          next[id] = { ...next[id]!, valid: false, value: null, error: 'cross_check_failed' };
        }

        update((prev) => ({
          snapshot: next,
          history: extend(prev.history, next, readAt),
          updatedAt: readAt,
          polledAt: Date.now(),
          error: null,
        }));
      } catch (e) {
        if (alive)
          update((prev) => ({ ...prev, error: e instanceof Error ? e.message : String(e) }));
      } finally {
        busy = false;
      }
    };

    tick();
    const id = setInterval(tick, intervalMs);
    return () => {
      alive = false;
      clearInterval(id);
      // Forget this source's readings when leaving it. Coming back to it later (A, then B, then
      // A again before B answered) would otherwise show A's old readings as current, and join
      // its old trend to the new one.
      setState({ source: null, value: EMPTY });
    };
  }, [source, intervalMs]);

  return source && state.source === source ? state.value : EMPTY;
}

/** Adds each valid value to its trend line, keeping the last HISTORY_LENGTH. */
function extend(history: History, snapshot: Snapshot, at: number): History {
  const out: History = { ...history };
  for (const m of Object.values(snapshot)) {
    if (m?.valid && m.value !== null)
      out[m.id] = [...(history[m.id] ?? []), { v: m.value, at }].slice(-HISTORY_LENGTH);
  }
  return out;
}

/** Re-renders every `ms` so time labels stay current. */
export function useNow(ms = 1000) {
  const [now, setNow] = React.useState(Date.now);
  React.useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), ms);
    return () => clearInterval(id);
  }, [ms]);
  return now;
}

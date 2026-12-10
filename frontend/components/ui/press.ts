import { cn } from '@/lib/utils';

/**
 * How everything that can be pressed answers the finger or the pointer: the muted grey of the
 * board behind it. One look for every row, cell and area, so "this can be pressed" reads the same
 * everywhere.
 */

/** A row or cell that fills its container edge to edge. */
export const PRESS = 'active:bg-muted web:hover:bg-muted/50';

/**
 * An area inside a card's padding. The highlight reaches 8px past the content on every side,
 * with the same corners as a control, without moving the content.
 */
export const PRESS_AREA = cn('-m-2 rounded-md p-2', PRESS);

/** A filled, coloured surface (a warning banner), where grey would hide its colour: it dims. */
export const PRESS_FILLED = 'active:opacity-80 web:hover:opacity-90';

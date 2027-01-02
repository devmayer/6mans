// A match, moment by moment, as the 3D view gets it. Row by row: the ball's place, then eight numbers for each car.
export interface Player { id: string; name: string; team: number }
export interface Frames { n: number; stride: number; data: Int16Array; t: number[]; play: number[]; live: number[]; players: string[]; pads: [x: number, y: number, big: number][]; taken: [pad: number, ms: number][] }
export interface Event { k: string; rt: number; t: number; team: number; p: string; v?: string; score?: [number, number]; speed?: number }
export const NONE = -32768;
/** Where v would go in a list that only goes up. */
export const search = (a: number[], v: number) => { let lo = 0, hi = a.length - 1; while (lo < hi) { const mid = lo + hi >> 1; if (a[mid]! < v) lo = mid + 1; else hi = mid; } return lo; };

/**
 * Deterministic seeded PRNG (Mulberry32 + FNV-1a hashing)
 * Forking streams by string key ensures identical output regardless of worker count.
 */

export function hashStringToSeed(input: string, baseSeed = 0): number {
  let h = (2166136261 ^ (baseSeed >>> 0)) >>> 0;
  for (let i = 0; i < input.length; i++) {
    h ^= input.charCodeAt(i);
    h = Math.imul(h, 16777619) >>> 0;
  }
  return h >>> 0;
}

export function derivePageSeed(baseSeed: number, pageIndex: number, salt = 'page'): number {
  return hashStringToSeed(`${salt}:${pageIndex}`, baseSeed);
}

export class SeededRandom {
  private state: number;

  constructor(seed: number) {
    this.state = (seed >>> 0) || 0x9e3779b9;
  }

  /** Returns float in [0, 1) */
  next(): number {
    this.state = (this.state + 0x6d2b79f5) >>> 0;
    let t = Math.imul(this.state ^ (this.state >>> 15), 1 | this.state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  }

  /** Returns float in [min, max) */
  float(min: number, max: number): number {
    return min + (max - min) * this.next();
  }

  /** Returns integer in [min, max] inclusive */
  int(min: number, max: number): number {
    return Math.floor(this.float(min, max + 1));
  }

  /** Returns true with probability p */
  bool(p = 0.5): boolean {
    return this.next() < p;
  }

  /** Pick one element from a non-empty array */
  pick<T>(items: readonly T[]): T {
    if (items.length === 0) {
      throw new Error('SeededRandom.pick called on empty array');
    }
    return items[Math.floor(this.next() * items.length)];
  }

  /** Weighted pick */
  pickWeighted<T>(entries: ReadonlyArray<{ item: T; weight: number }>): T {
    const total = entries.reduce((sum, e) => sum + Math.max(0, e.weight), 0);
    if (total <= 0) return entries[0].item;
    let r = this.next() * total;
    for (const entry of entries) {
      r -= Math.max(0, entry.weight);
      if (r <= 0) return entry.item;
    }
    return entries[entries.length - 1].item;
  }

  /** Deterministic Fisher-Yates shuffle (returns new array) */
  shuffle<T>(items: readonly T[]): T[] {
    const arr = [...items];
    for (let i = arr.length - 1; i > 0; i--) {
      const j = Math.floor(this.next() * (i + 1));
      [arr[i], arr[j]] = [arr[j], arr[i]];
    }
    return arr;
  }

  /** Sample k distinct elements */
  sample<T>(items: readonly T[], k: number): T[] {
    return this.shuffle(items).slice(0, Math.min(k, items.length));
  }

  /** Fork an independent deterministic sub-stream */
  fork(label: string): SeededRandom {
    const nextSeed = hashStringToSeed(label, Math.floor(this.next() * 0xffffffff));
    return new SeededRandom(nextSeed);
  }
}

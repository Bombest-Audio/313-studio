// The boot-screen logo: 32 rows of 32 pixels. Each row is one whole number; the top bit is the left-most pixel.
export const LOGO_SIZE = 32;

export type Logo = number[];

export function blankLogo(): Logo {
  return new Array<number>(LOGO_SIZE).fill(0);
}

function bit(x: number): number {
  return 2 ** (LOGO_SIZE - 1 - x);
}

export function isLit(logo: Logo, x: number, y: number): boolean {
  return Math.floor(logo[y] / bit(x)) % 2 === 1;
}

export function togglePixel(logo: Logo, x: number, y: number): Logo {
  const next = [...logo];
  next[y] = isLit(logo, x, y) ? logo[y] - bit(x) : logo[y] + bit(x);
  return next;
}

export function isBlank(logo: Logo | null | undefined): boolean {
  return !logo || logo.every((row) => row === 0);
}

/** True when the value is something the box will accept (the same test as lib/box/project.py). */
export function isValidLogo(value: unknown): value is Logo {
  return (
    Array.isArray(value) &&
    value.length === LOGO_SIZE &&
    value.every((row) => Number.isInteger(row) && row >= 0 && row < 2 ** LOGO_SIZE)
  );
}

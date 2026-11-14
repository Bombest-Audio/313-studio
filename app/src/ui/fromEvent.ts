// Small helpers so inputs read as onInput={(e) => setThing(textOf(e))} instead of repeating a type cast.
export const textOf = (e: Event) => (e.target as HTMLInputElement).value;
export const checkedOf = (e: Event) => (e.target as HTMLInputElement).checked;

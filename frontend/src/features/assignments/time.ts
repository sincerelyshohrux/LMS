/** Tashkent is UTC+5 all year (no DST), so a fixed offset is exact. */
const OFFSET_MS = 5 * 3600_000

/** ISO instant -> value for <input type="datetime-local"> in Tashkent time. */
export function toTashkentInput(iso: string): string {
  return new Date(new Date(iso).getTime() + OFFSET_MS).toISOString().slice(0, 16)
}

/** <input type="datetime-local"> value typed in Tashkent time -> ISO instant with offset. */
export function fromTashkentInput(value: string): string {
  return `${value}:00+05:00`
}

export function isOverdue(deadline: string): boolean {
  return new Date(deadline).getTime() < Date.now()
}

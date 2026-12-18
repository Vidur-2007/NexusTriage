/** 9 -> "09:00". */
export const hh = (h: number) => `${String(h).padStart(2, '0')}:00`

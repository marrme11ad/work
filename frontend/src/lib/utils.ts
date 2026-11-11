// Joins class names and lets a later Tailwind class win over an earlier one (the shadcn/ui helper).
import { clsx, type ClassValue } from 'clsx'
import type { CSSProperties } from 'react'
import { twMerge } from 'tailwind-merge'

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

/** A badge's or icon tile's colour: its dot, tinted background and outline all derive from it (styles.css --tone). */
export const tone = (color: string) => ({ '--tone': color }) as CSSProperties

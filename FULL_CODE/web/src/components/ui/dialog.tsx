import * as D from '@radix-ui/react-dialog'
import { X } from 'lucide-react'
import type { ReactNode } from 'react'
import { cn } from '@/lib/cn'

export const Dialog = D.Root
export const DialogTrigger = D.Trigger
export const DialogClose = D.Close

export function DialogContent({
  title,
  description,
  children,
  className,
  onCloseAutoFocus,
}: {
  title: string
  description?: string
  children: ReactNode
  className?: string
  /** Radix returns focus to the trigger on close; call event.preventDefault() to focus something else. */
  onCloseAutoFocus?: (event: Event) => void
}) {
  return (
    <D.Portal>
      <D.Overlay className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm data-[state=open]:animate-in" />
      <D.Content
        onCloseAutoFocus={onCloseAutoFocus}
        className={cn(
          'fixed left-1/2 top-1/2 z-50 w-[min(92vw,28rem)] -translate-x-1/2 -translate-y-1/2 rounded-[14px] border hairline bg-surface p-6 shadow-2xl',
          className,
        )}
      >
        <D.Title className="font-display text-xl font-semibold">{title}</D.Title>
        {description && <D.Description className="mt-1 text-sm text-muted">{description}</D.Description>}
        <div className="mt-4">{children}</div>
        <D.Close aria-label="Close" className="absolute right-4 top-4 rounded-full p-1 text-muted hover:text-text">
          <X className="size-4" />
        </D.Close>
      </D.Content>
    </D.Portal>
  )
}

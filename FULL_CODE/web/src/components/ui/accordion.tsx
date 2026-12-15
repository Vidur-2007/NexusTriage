import * as A from '@radix-ui/react-accordion'
import { ChevronDown } from 'lucide-react'
import type { ReactNode } from 'react'
import { cn } from '@/lib/cn'

export const Accordion = A.Root

export function AccordionItem({ value, title, children, className }: { value: string; title: ReactNode; children: ReactNode; className?: string }) {
  return (
    <A.Item value={value} className={cn('border-b hairline last:border-b-0', className)}>
      <A.Header>
        <A.Trigger className="group flex w-full items-center justify-between gap-3 py-3 text-left text-sm font-medium hover:text-accent">
          {title}
          <ChevronDown aria-hidden className="size-4 text-muted transition-transform duration-200 group-data-[state=open]:rotate-180" />
        </A.Trigger>
      </A.Header>
      <A.Content className="pb-4">{children}</A.Content>
    </A.Item>
  )
}

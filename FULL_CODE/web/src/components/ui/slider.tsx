import * as S from '@radix-ui/react-slider'
import { cn } from '@/lib/cn'

export function Slider({ className, label, ...props }: S.SliderProps & { label: string }) {
  return (
    <S.Root className={cn('relative flex h-6 w-full touch-none select-none items-center', className)} {...props}>
      <S.Track className="relative h-1.5 grow overflow-hidden rounded-full bg-track-strong">
        <S.Range className="absolute h-full rounded-full bg-accent" />
      </S.Track>
      <S.Thumb aria-label={label} className="block size-4 rounded-full border-2 border-accent bg-bg shadow transition-transform focus-visible:scale-125 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-accent/30" />
    </S.Root>
  )
}

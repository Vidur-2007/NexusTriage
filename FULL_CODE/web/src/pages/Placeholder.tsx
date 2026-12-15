export function Placeholder({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <section>
      <h1 className="font-display text-display-md font-semibold">{title}</h1>
      <p className="mt-2 max-w-prose text-muted">{children}</p>
    </section>
  )
}

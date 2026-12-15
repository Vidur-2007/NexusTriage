import { demoResults } from './demo'

// Every highlighted span in the demo fixtures must cover exactly the phrase it names.
test('demo spans point at their phrases', () => {
  for (const r of demoResults) {
    const text = r.text.original
    for (const s of r.explanation?.shap_top ?? []) {
      const m = /word: '(.+)'/.exec(s.feature)
      if (!m || !s.span) continue
      expect(text.slice(s.span[0], s.span[1]).toLowerCase()).toBe(m[1]!.toLowerCase())
    }
    for (const f of r.text.flags) if (f.span) expect(text.slice(f.span[0], f.span[1]).toLowerCase()).toBe(f.phrase.toLowerCase())
  }
})

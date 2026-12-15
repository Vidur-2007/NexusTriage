import { render, screen } from '@testing-library/react'
import type { Decision, FlagHit, RuleFloor, ShapItem } from '@/api/types'
import { LEVELS } from '@/design/levels'
import { segments, marksFrom } from '@/lib/spans'
import { CostChart } from './CostChart'
import { HighlightedComplaint } from './HighlightedComplaint'
import { LevelBadge } from './LevelBadge'
import { RuleBanner } from './RuleBanner'
import { VitalChip } from './VitalChip'

describe('LevelBadge', () => {
  it.each([1, 2, 3, 4, 5] as const)('level %i shows number, name, target time and its colour', (level) => {
    const { container } = render(<LevelBadge level={level} />)
    const meta = LEVELS[String(level) as '1']
    const badge = screen.getByRole('img')
    expect(badge).toHaveAccessibleName(`Level ${level}, ${meta.name}, ${meta.target.toLowerCase()}`)
    expect(badge).toHaveTextContent(String(level))
    expect(badge).toHaveTextContent(meta.name)
    expect(badge).toHaveTextContent(meta.target)
    expect(container.querySelector('[data-level]')).toHaveAttribute('data-level', String(level))
    expect(container.querySelector('svg')).toBeInTheDocument() // icon, never colour alone
  })
  it('ABSTAIN reads "send to nurse now" with the hand icon', () => {
    render(<LevelBadge level="ABSTAIN" />)
    expect(screen.getByRole('img')).toHaveAccessibleName('Send to nurse now')
    expect(screen.getByRole('img').querySelector('svg')).toBeInTheDocument()
  })
  it('small badge keeps the number', () => {
    render(<LevelBadge level={3} size="sm" />)
    expect(screen.getByText('L3')).toBeInTheDocument()
  })
})

const floor = (hits: RuleFloor['hits']): RuleFloor => ({ max_allowed_level: hits.length ? (Math.min(...hits.map((h) => h.max_level)) as 1) : 5, hits, level1_fired: hits.some((h) => h.max_level === 1) })

describe('RuleBanner', () => {
  it('renders nothing when no rule fired', () => {
    const { container } = render(<RuleBanner floor={floor([])} />)
    expect(container).toBeEmptyDOMElement()
  })
  it('shows every rule with its primer reference, most urgent first', () => {
    render(
      <RuleBanner
        floor={floor([
          { rule_id: 'B.SPO2_LT_92', max_level: 2, reason: 'SpO2 87 < 92 → at least Level 2', primer_ref: 'Primer 3B', inputs: {} },
          { rule_id: 'A.SBP_LT_80', max_level: 1, reason: 'Systolic BP 66 < 80 at age ≥ 10 → Level 1', primer_ref: 'Primer 3A', inputs: {} },
        ])}
      />,
    )
    expect(screen.getByText('Hard rule: Level 1 now')).toBeInTheDocument()
    const items = screen.getAllByRole('listitem')
    expect(items[0]).toHaveTextContent('Systolic BP 66 < 80')
    expect(items[0]).toHaveTextContent('Primer 3A · A.SBP_LT_80')
    expect(items[1]).toHaveTextContent('SpO2 87 < 92')
  })
  it('names the floor when no level-1 rule fired', () => {
    render(<RuleBanner floor={floor([{ rule_id: 'B.SPO2_LT_92', max_level: 2, reason: 'SpO2 88 < 92 → at least Level 2', primer_ref: 'Primer 3B', inputs: {} }])} />)
    expect(screen.getByText('Hard rule: at least Level 2')).toBeInTheDocument()
  })
})

describe('HighlightedComplaint', () => {
  const text = 'mujhe subah se pet mein gas hai, thanda pasina aa raha hai, chakkar aa rahe hain'
  const flags: FlagHit[] = [{ code: 'RF_CHEST_PAIN_CARDIAC', source: 'lexicon', phrase: 'pet mein gas hai, thanda pasina', span: [15, 46], context_rule: 'cardiac equivalent', score: 1 }]
  const shap: ShapItem[] = [{ feature: "word: 'pasina'", value: 0.92, span: [40, 46] }]

  it('splits at every span boundary and keeps the text intact', () => {
    const segs = segments(text, marksFrom(flags, shap))
    expect(segs.map((s) => s.text).join('')).toBe(text)
    expect(segs.find((s) => s.text === 'pasina')?.kinds).toEqual(['flag', 'shap-up'])
    expect(segs.find((s) => s.text === 'pet mein gas hai, thanda ')?.kinds).toEqual(['flag'])
  })
  it('marks flag and SHAP spans in the DOM', () => {
    const { container } = render(<HighlightedComplaint text={text} flags={flags} shap={shap} />)
    const marks = container.querySelectorAll('mark')
    expect(marks).toHaveLength(2)
    expect(marks[1]).toHaveTextContent('pasina')
    expect(marks[1]).toHaveAttribute('data-kinds', 'flag shap-up')
    expect(container).toHaveTextContent(text)
  })
  it('ignores out-of-range spans', () => {
    const segs = segments('short', [{ span: [2, 99], kind: 'flag', title: 'x' }])
    expect(segs).toEqual([{ text: 'short', kinds: [], titles: [] }])
  })
})

describe('VitalChip', () => {
  it.each([
    ['ok', ''],
    ['recovered', '102.7 read as °F → 39.3 °C'],
    ['implausible', '722 bpm outside 25–250: re-measure'],
    ['missing', 'BP not measured (blank or 0)'],
  ] as const)('%s state shows its label and note', (state, note) => {
    const { container } = render(<VitalChip reading={{ state, note }} />)
    expect(container.firstChild).toHaveAttribute('data-state', state)
    expect(container).toHaveTextContent(state)
    if (note) expect(container).toHaveTextContent(note)
  })
})

describe('CostChart', () => {
  it('marks the chosen option and orders levels', () => {
    const decision: Decision = { level: 5, expected_costs: { ABSTAIN: 1.47, '5': 0.07, '4': 0.31 }, allowed_options: ['4', '5', 'ABSTAIN'], reason: 'Level 5 cheapest: 0.07 vs Level 4 at 0.31' }
    const { container } = render(<CostChart decision={decision} />)
    const rows = container.querySelectorAll('li')
    expect([...rows].map((r) => r.textContent)).toEqual(['Level 40.31', 'Level 50.07', 'Nurse1.47'])
    expect(container.querySelector('[data-chosen]')).toHaveTextContent('Level 5')
    expect(screen.getByLabelText('chosen')).toBeInTheDocument()
    expect(screen.getByText(decision.reason)).toBeInTheDocument()
  })
  it('explains when there is nothing to compare', () => {
    render(<CostChart decision={{ level: 'ABSTAIN', expected_costs: {}, allowed_options: ['ABSTAIN'], reason: 'Cannot assess' }} />)
    expect(screen.getByText(/No cost comparison/)).toBeInTheDocument()
  })
})

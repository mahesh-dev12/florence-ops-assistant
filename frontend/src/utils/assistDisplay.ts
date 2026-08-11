import type { Risk } from '../types/assist'

export function riskClassName(risk: Risk): string {
  return `risk risk-${risk}`
}

export function modeLabel(mode: 'llm' | 'deterministic' | undefined): string {
  if (!mode) return 'Ready'
  return mode === 'llm' ? 'LLM ReAct' : 'Deterministic planner'
}

export function candidateHighlight(candidate: {
  blockers: string[]
  warnings: string[]
  strengths: string[]
}): { kind: 'block' | 'warn' | 'good'; text: string } | null {
  if (candidate.blockers[0]) return { kind: 'block', text: candidate.blockers[0] }
  if (candidate.warnings[0]) return { kind: 'warn', text: candidate.warnings[0] }
  if (candidate.strengths[0]) return { kind: 'good', text: candidate.strengths[0] }
  return null
}

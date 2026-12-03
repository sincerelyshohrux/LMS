// Checks that ru.ts mirrors uz.ts: same keys (a {{count}} key may be split into Russian
// plural forms), same array lengths and the same {{placeholders}}. Run: npm run i18n:check
import { ru } from '../src/shared/i18n/ru.ts'
import { uz } from '../src/shared/i18n/uz.ts'

type Tree = { readonly [key: string]: unknown }

const PLURALS = ['one', 'few', 'many', 'other'] as const

function leaves(tree: Tree, prefix = '', out = new Map<string, unknown>()): Map<string, unknown> {
  for (const [key, value] of Object.entries(tree)) {
    const path = prefix ? `${prefix}.${key}` : key
    if (value !== null && typeof value === 'object' && !Array.isArray(value)) leaves(value as Tree, path, out)
    else out.set(path, value)
  }
  return out
}

function placeholders(value: unknown): string {
  const text = Array.isArray(value) ? value.join(' ') : String(value)
  return [...new Set(text.match(/\{\{\s*\w+\s*\}\}/g) ?? [])]
    .map((p) => p.replace(/\s/g, ''))
    .sort()
    .join(',')
}

const source = leaves(uz)
const target = leaves(ru)
const problems: string[] = []
const used = new Set<string>()

for (const [key, value] of source) {
  if (target.has(key)) {
    used.add(key)
    const other = target.get(key)
    if (Array.isArray(value) !== Array.isArray(other)) problems.push(`${key}: array vs string`)
    else if (Array.isArray(value) && Array.isArray(other) && value.length !== other.length)
      problems.push(`${key}: ${value.length} items in uz, ${other.length} in ru`)
    if (placeholders(value) !== placeholders(other)) problems.push(`${key}: placeholders differ`)
    continue
  }
  const forms = PLURALS.map((form) => `${key}_${form}`)
  const present = forms.filter((f) => target.has(f))
  if (present.length === 0) {
    problems.push(`${key}: missing in ru`)
    continue
  }
  if (!placeholders(value).includes('{{count}}')) problems.push(`${key}: plural forms without {{count}} in uz`)
  for (const form of forms) {
    if (!target.has(form)) problems.push(`${form}: missing plural form`)
    else if (placeholders(target.get(form)) !== placeholders(value)) problems.push(`${form}: placeholders differ`)
    used.add(form)
  }
}
for (const key of target.keys()) if (!used.has(key)) problems.push(`${key}: only in ru`)

if (problems.length) {
  console.error(`i18n: ${problems.length} problem(s)\n  ${problems.join('\n  ')}`)
  process.exit(1)
}
console.log(`i18n: ru matches uz (${source.size} keys)`)

import { EXAMPLE_CATEGORIES, getExampleCategory } from '../data/examples'
import type { ExampleItem } from '../types/examples'

type ExampleSwitcherProps = {
  activeCategoryId: string
  activeExampleId: string
  disabled?: boolean
  onCategoryChange: (categoryId: string) => void
  onExampleSelect: (example: ExampleItem) => void
}

export function ExampleSwitcher({
  activeCategoryId,
  activeExampleId,
  disabled = false,
  onCategoryChange,
  onExampleSelect,
}: ExampleSwitcherProps) {
  const category = getExampleCategory(activeCategoryId)

  return (
    <div className={`example-switcher${disabled ? ' is-disabled' : ''}`}>
      <div className="example-tabs" role="tablist" aria-label="Example categories">
        {EXAMPLE_CATEGORIES.map((item) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={activeCategoryId === item.id}
            className={`example-tab${activeCategoryId === item.id ? ' active' : ''}`}
            disabled={disabled}
            onClick={() => onCategoryChange(item.id)}
          >
            {item.title}
          </button>
        ))}
      </div>

      <p className="example-blurb">{category.blurb}</p>

      <div className="examples">
        {category.items.map((example) => (
          <button
            key={example.id}
            type="button"
            className={`chip${activeExampleId === example.id ? ' active' : ''}`}
            title={example.query}
            disabled={disabled}
            onClick={() => onExampleSelect(example)}
          >
            <span className="chip-label">{example.label}</span>
            <span className="chip-query">{example.query}</span>
          </button>
        ))}
      </div>
    </div>
  )
}

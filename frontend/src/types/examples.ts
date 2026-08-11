export type ExampleItem = {
  id: string
  label: string
  query: string
}

export type ExampleCategory = {
  id: string
  title: string
  blurb: string
  items: ExampleItem[]
}

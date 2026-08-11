import type { ExampleCategory, ExampleItem } from '../types/examples'

export const EXAMPLE_CATEGORIES: ExampleCategory[] = [
  {
    id: 'staffing',
    title: 'Shift staffing',
    blurb: 'Match clinicians to open shifts + draft outreach',
    items: [
      {
        id: 'bayview-icu',
        label: 'Bayview ICU night',
        query:
          'Fill Bayview ICU night shift on Aug 14 — who is eligible and draft outreach',
      },
      {
        id: 'harborview-medsurg',
        label: 'Harborview Med-Surg day',
        query: 'Compare candidates for Harborview Med-Surg day shift Aug 13',
      },
      {
        id: 'pacific-ed',
        label: 'Pacific ED evening',
        query:
          'Who can cover Pacific Emergency Center ED evening shift on Aug 15? Draft outreach for the top fit',
      },
      {
        id: 'bayview-rank-only',
        label: 'Bayview rank only',
        query:
          'Match candidates against Bayview ICU facility requirements for the Aug 14 night shift',
      },
    ],
  },
  {
    id: 'credentials',
    title: 'Credential risk',
    blurb: 'Find expiring / expired licenses and certs',
    items: [
      {
        id: 'expiry-14',
        label: 'Expiring in 14 days',
        query: 'Which clinicians have credentials expiring within 14 days?',
      },
      {
        id: 'expiry-7',
        label: 'High risk · 7 days',
        query: 'Show clinicians with credentials expiring within 7 days',
      },
      {
        id: 'expired-acls',
        label: 'Expired ACLS sweep',
        query: 'Find clinicians with expired or high-risk ACLS credentials',
      },
      {
        id: 'ca-license-risk',
        label: 'CA license renewals',
        query:
          'Which CA-licensed clinicians need license renewal confirmation soon?',
      },
    ],
  },
  {
    id: 'risks',
    title: 'Conflicts & escalations',
    blurb: 'Summarize blockers and incident escalations',
    items: [
      {
        id: 'bayview-conflicts',
        label: 'Bayview conflicts',
        query: 'Summarize scheduling conflicts and escalations for Bayview ICU',
      },
      {
        id: 'harborview-conflicts',
        label: 'Harborview conflicts',
        query:
          'Summarize scheduling conflicts and escalations for Harborview Med-Surg',
      },
      {
        id: 'pacific-escalations',
        label: 'Pacific escalations',
        query:
          'Summarize credential blockers and incident escalations for Pacific ED',
      },
      {
        id: 'marcus-incidents',
        label: 'Incident review',
        query:
          'Summarize scheduling conflicts and escalations for Bayview ICU and flag anyone needing manager review',
      },
    ],
  },
  {
    id: 'policy',
    title: 'Policy / RAG',
    blurb: 'Retrieve facility credentialing rules',
    items: [
      {
        id: 'pacific-requirements',
        label: 'Pacific ED requirements',
        query: 'What are Pacific ED credential requirements for agency staff?',
      },
      {
        id: 'bayview-icu-policy',
        label: 'Bayview ICU policy',
        query:
          'What credentialing policy applies to Bayview ICU agency staffing, including ACLS and license expiry rules?',
      },
      {
        id: 'harborview-policy',
        label: 'Harborview Med-Surg policy',
        query:
          'What are Harborview Med-Surg staffing requirements for RN shifts and is ACLS mandatory?',
      },
      {
        id: 'network-expiry-rules',
        label: 'Network expiry rules',
        query:
          'What are the network-wide credential expiry rules for high and medium risk?',
      },
    ],
  },
  {
    id: 'outreach',
    title: 'Outreach drafting',
    blurb: 'Draft grounded SMS/email updates',
    items: [
      {
        id: 'outreach-bayview',
        label: 'Bayview outreach',
        query:
          'Draft outreach messages for eligible Bayview ICU night shift candidates on Aug 14',
      },
      {
        id: 'outreach-pacific',
        label: 'Pacific ED outreach',
        query:
          'Draft an outreach SMS for the best Pacific ED evening shift candidate and ask about PALS currency',
      },
      {
        id: 'outreach-harborview',
        label: 'Harborview outreach',
        query:
          'Draft outreach for Harborview Med-Surg day shift Aug 13 top eligible candidates',
      },
    ],
  },
]

export const ALL_EXAMPLES: ExampleItem[] = EXAMPLE_CATEGORIES.flatMap(
  (category) => category.items,
)

export function getExampleCategory(categoryId: string) {
  return (
    EXAMPLE_CATEGORIES.find((item) => item.id === categoryId) ??
    EXAMPLE_CATEGORIES[0]
  )
}

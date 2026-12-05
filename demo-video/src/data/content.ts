// Single source for every number and label shown on screen. Values come from technical_report.md,
// README.md and artefacts/test/*.jsonl in the repository.

// Illustrative routine invoice used in the explainer scenes (not a real document).
export const ILLUSTRATIVE = {
  supplier: 'Alpenblick Druck AG',
  street: 'Seestrasse 41',
  city: '8002 Zürich',
  number: 'AD-2025-0412',
  issued: '2025-03-14',
  due: '2025-04-13',
  currency: 'CHF',
  uid: 'CHE-109.322.551',
  iban: 'CH44 3199 9123 0008 8901 2',
  reference: '21 00000 00003 13947 14300 09017',
  subtotal: '1,000.00',
  vat: '81.00',
  total: '1,081.00',
};

// Real test invoice doc-ea01ca4f3e81: fields as extracted by the shipped pipeline
// (submission.csv / artefacts/test/preds_test.jsonl), findings and reason from artefacts/test/audit_trail.jsonl.
export const REAL_CASE = {
  id: 'doc-ea01ca4f3e81',
  supplier: 'Logistique Dufour SARL',
  street: 'Rue Anatole France 129',
  city: '69007 Lyon, FR',
  number: '0030/2025',
  issued: '2025-10-18',
  due: '2025-11-07',
  currency: 'EUR',
  uid: 'CHE-519.428.354',
  iban: 'FR76 4597 9659 2954 4978 3106 697',
  subtotal: '2,893.50',
  total: '3,125.57',
  findings: ['UNKNOWN_VENDOR', 'IBAN_BELONGS_TO_OTHER_VENDOR'],
  final: 'not_pay',
  reason:
    "The invoice cannot be paid automatically because the issuer's UID is not in Elsinore's vendor list, even though the name matches a registered vendor.",
};

export const QUESTIONS = [
  'Complete?',
  'Identifiers valid?',
  'Known vendor?',
  'Not blacklisted?',
  'Trusted bank details?',
  'Not already paid?',
  'Amounts add up?',
];

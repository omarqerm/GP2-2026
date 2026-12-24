// How far a section is. The server says how many characters are written so far; the usual length
// of that section turns this into a percentage.

const USUAL_CHARS = {
  profile: 1800,
  ats_score: 900,
  improvement_tips: 1700,
  professional_summary: 1300,
  career_fields: 1700,
  salary_estimate: 1300,
  interview_questions: 2600,
  career_trajectory: 1800,
  skill_half_life: 1700,
  automation_risk: 1500,
  cognitive_style: 1200,
};

// Added by the server after the model has finished, so not part of what is being written.
const ADDED_LATER = ['sources', 'disclaimer'];

const sizeOf = (value) => JSON.stringify(value, (k, v) => (ADDED_LATER.includes(k) ? undefined : v)).length;

/** Usual length per section, taken from earlier reports in the same language when there are any. */
export function usualLengths(history, language) {
  const sizes = {};
  for (const a of history) {
    if (a.output_language !== language) continue;
    for (const [key, value] of Object.entries({ ...a.result, profile: a.profile })) {
      if (value) (sizes[key] ??= []).push(sizeOf(value));
    }
  }
  const usual = { ...USUAL_CHARS };
  for (const [key, list] of Object.entries(sizes)) {
    usual[key] = list.sort((a, b) => a - b)[Math.floor(list.length / 2)];
  }
  return usual;
}

/** 0 to 97. A section longer than usual slows down near the end; only a finished one is 100. */
export function percentWritten(chars, usual) {
  if (!chars) return 0;
  const ratio = chars / (usual || 1500);
  const share = ratio <= 0.8 ? ratio : 0.8 + 0.17 * (1 - Math.exp((0.8 - ratio) / 0.3));
  return Math.max(1, Math.round(share * 100));
}

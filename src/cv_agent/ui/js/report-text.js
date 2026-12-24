// The fixed words of a report (titles, labels, levels) in Arabic, keyed by their English text.
// The words the model writes arrive in the report's language already.
const AR = {
  // Report header and profile
  'Candidate report': 'تقرير المرشّح',
  'Your CV report': 'تقرير سيرتك الذاتية',
  'Waiting to start': 'بانتظار البدء',
  'Waiting in line, {n} ahead': 'في الانتظار، قبلك: {n}',
  'Reading and analysing': 'جارٍ القراءة والتحليل',
  'Analysis complete': 'اكتمل التحليل',
  'Finished with some sections missing': 'اكتمل التحليل مع نقص بعض الأقسام',
  'Analysis failed': 'تعذّر التحليل',
  Arabic: 'العربية',
  English: 'الإنجليزية',
  Stop: 'إيقاف',
  'Copy all': 'نسخ الكل',
  'Download PDF report': 'تنزيل التقرير PDF',
  '{done} of {total}': '{done} من {total}',
  'sections complete': 'أقسام مكتملة',
  '{n} failed': 'أقسام لم تكتمل: {n}',
  '{time} elapsed': 'الوقت المستغرق: {time}',
  '{s}s': '{s} ث',
  '{m}m {s}s': '{m} د {s} ث',
  'Candidate at a glance': 'لمحة عن المرشّح',
  'Your profile at a glance': 'لمحة عن ملفك المهني',
  'Reading the CV': 'قراءة السيرة الذاتية',
  'Whole report': 'التقرير كاملًا',
  'Written from top to bottom': 'تُكتب الأقسام من الأعلى إلى الأسفل',
  'Open a section to read it': 'افتح أي قسم لقراءته',
  'Open all': 'فتح الكل',
  'Close all': 'إغلاق الكل',
  '{n} years': 'سنوات الخبرة: {n}',
  'read with {p} confidence': 'دقة القراءة: {p}',
  'This section could not be written ({why}).': 'تعذّرت كتابة هذا القسم ({why}).',
  Retry: 'إعادة المحاولة',

  // Card frame
  Waiting: 'في الانتظار',
  'Starting…': 'يبدأ الآن…',
  Writing: 'جارٍ الكتابة',
  Failed: 'تعذّر',
  'Not produced': 'لم يُكتب',
  'Copy {label}': 'نسخ {label}',
  'Expand {label}': 'توسيع {label}',
  'Collapse {label}': 'طيّ {label}',
  'Confidence {p}': 'درجة الثقة {p}',
  'Evidence from the CV ({n})': 'أدلة من السيرة الذاتية ({n})',

  // Section titles
  'Professional summary': 'الملخص المهني',
  'Career field suggestions': 'المجالات المهنية المقترحة',
  'Improvement tips': 'نصائح لتحسين السيرة',
  'Career trajectory': 'المسار المهني',
  'Skill half-life': 'عمر المهارات',
  'Interview questions': 'أسئلة المقابلة',
  'AI automation risk': 'مخاطر الأتمتة بالذكاء الاصطناعي',
  'Cognitive style': 'أسلوب التفكير',
  'ATS match score': 'درجة التوافق مع أنظمة التوظيف (ATS)',
  'Jordan salary estimate': 'تقدير الراتب في الأردن',
  'Candidate summary': 'ملخص المرشّح',
  'Job match score': 'درجة ملاءمة الوظيفة',
  'Interview guide': 'دليل المقابلة',
  'Salary benchmark': 'الراتب المرجعي',
  'Work style': 'أسلوب العمل',
  'Career direction': 'الاتجاه المهني',
  'Skill shelf life': 'مدة صلاحية المهارات',

  // The one-line result of a finished section
  '{n} tips': 'عدد النصائح: {n}',
  '{n} questions': 'عدد الأسئلة: {n}',
  'Next role:': 'الوظيفة التالية:',
  'Risk level:': 'مستوى الخطر:',
  'per month': 'شهريًا',

  // Professional summary and career fields
  '{n} yrs': 'سنوات الخبرة: {n}',
  'Key strengths': 'أبرز نقاط القوة',
  'Best fit:': 'الأنسب:',
  'e.g. {titles}': 'أمثلة: {titles}',
  'low transition': 'انتقال سهل',
  'medium transition': 'انتقال متوسط الصعوبة',
  'high transition': 'انتقال صعب',

  // Improvement tips
  'CV score': 'درجة السيرة',
  'Your overall CV score out of 100. The most useful changes come first.':
    'الدرجة الكلية لسيرتك من 100. التعديلات الأكثر فائدة تأتي أولًا.',
  Qualifications: 'المؤهلات',
  Experience: 'الخبرة',
  Achievements: 'الإنجازات',
  Presentation: 'العرض والتنظيم',
  'Missing ATS keywords': 'كلمات مفتاحية ناقصة',
  'priority.high': 'أولوية عالية',
  'priority.medium': 'أولوية متوسطة',
  'priority.low': 'أولوية منخفضة',
  content: 'المحتوى',
  structure: 'البنية',
  impact: 'الأثر',
  skills: 'المهارات',
  keywords: 'الكلمات المفتاحية',
  formatting: 'التنسيق',

  // Career trajectory
  'slow velocity': 'تقدّم بطيء',
  'steady velocity': 'تقدّم ثابت',
  'fast velocity': 'تقدّم سريع',
  'Progression so far': 'التدرّج حتى الآن',
  'Next roles': 'الوظائف التالية',
  'in ~{n} months': 'المدة المتوقعة بالأشهر: {n} تقريبًا',
  '{n}% ready': 'الجاهزية {n}%',
  'Five-year paths': 'مسارات خمس سنوات',
  Risks: 'المخاطر',
  Accelerators: 'عوامل التسريع',

  // Skill half-life
  durable: 'طويلة الأمد',
  evolving: 'متطوّرة',
  perishable: 'سريعة التقادم',
  'Share of skills that stay valuable for years. Median half-life:': 'نسبة المهارات التي تبقى مطلوبة لسنوات. وسيط عمر المهارة بالسنوات:',
  '{n} years.': '{n}.',
  'median half-life {n} years': 'وسيط عمر المهارة بالسنوات: {n}',
  Skill: 'المهارة',
  Type: 'النوع',
  'Half-life': 'العمر بالسنوات',
  Relevance: 'الأهمية',
  Decay: 'سرعة التقادم',
  Refresh: 'التحديث',
  '{n} y': '{n}',

  // Interview questions
  '{n} min': '{n} د',
  behavioral: 'سلوكي',
  technical: 'تقني',
  situational: 'موقفي',
  case: 'دراسة حالة',
  motivational: 'تحفيزي',
  easy: 'سهل',
  'difficulty.medium': 'متوسط',
  hard: 'صعب',
  'probes: {what}': 'يقيس: {what}',
  'What a strong answer includes': 'ما تتضمنه الإجابة القوية',
  'Red flags:': 'مؤشرات سلبية:',

  // Automation risk
  risk: 'الخطر',
  low: 'منخفض',
  medium: 'متوسط',
  moderate: 'متوسط',
  elevated: 'فوق المتوسط',
  high: 'مرتفع',
  'risk that AI automates parts of your role over the next {n} years.':
    'احتمال أن يؤتمت الذكاء الاصطناعي أجزاءً من وظيفتك. المدة بالسنوات: {n}.',
  'Task exposure': 'المهام المعرّضة للأتمتة',
  '{n}% of role': '{n}% من الوظيفة',
  'Resilient strengths': 'نقاط قوة يصعب استبدالها',
  'Augmentation opportunities': 'فرص الاستفادة من الذكاء الاصطناعي',
  'Mitigation plan': 'خطة العمل',

  // ATS score
  'Match score': 'درجة التوافق',
  'Strong match': 'توافق قوي',
  'Good match': 'توافق جيد',
  'Partial match': 'توافق جزئي',
  'Weak match': 'توافق ضعيف',
  for: 'مع وظيفة',
  'Scored against the job description you gave.': 'حُسبت الدرجة مقارنةً بالوصف الوظيفي الذي أدخلته.',
  'General score; add a job description to score against a specific job.':
    'درجة عامة؛ أضف وصفًا وظيفيًا لحسابها مقارنةً بوظيفة محددة.',
  Keywords: 'الكلمات المفتاحية',
  Skills: 'المهارات',
  Education: 'التعليم',
  Formatting: 'التنسيق',
  'Could get the CV rejected': 'قد يؤدي إلى رفض السيرة',
  'Quick fixes': 'تحسينات سريعة',

  // Salary
  '{n} JOD': '{n} دينار',
  Low: 'الحد الأدنى',
  Typical: 'المتوقع',
  High: 'الحد الأعلى',
  'Gross per month, before tax and social security.': 'الراتب الشهري الإجمالي قبل الضريبة والضمان الاجتماعي.',
  'By employer type': 'حسب نوع جهة العمل',
  Employer: 'جهة العمل',
  'Monthly range': 'النطاق الشهري',
  'Pushes it up': 'ما يرفع الراتب',
  'Holds it down': 'ما يخفض الراتب',
  'Negotiation tips': 'نصائح للتفاوض',
  'Based on': 'المصادر',

  // Cognitive style
  Analytical: 'تحليلي',
  Intuitive: 'حدسي',
  Structured: 'منظّم',
  Exploratory: 'استكشافي',
  Detail: 'التفاصيل',
  'Big picture': 'الصورة الكاملة',
  Independent: 'مستقل',
  Collaborative: 'تعاوني',
  Execution: 'التنفيذ',
  Strategy: 'الاستراتيجية',
  'Ideal environment': 'بيئة العمل المناسبة',
  'Potential blind spots': 'جوانب قد تغيب عنه',

  // Seniority levels
  intern: 'متدرب',
  junior: 'مستوى مبتدئ',
  mid: 'مستوى متوسط',
  senior: 'مستوى متقدم',
  lead: 'قيادة فريق',
  manager: 'مستوى إداري',
  director: 'إدارة عليا',
  executive: 'قيادة تنفيذية',
  unknown: 'غير محدد',
};

let arabic = false;

export function setReportLanguage(lang) {
  arabic = lang === 'ar';
}

export const isArabic = () => arabic;

// A label in the report's language. {name} parts are filled from `values`.
export function t(text, values = {}) {
  const found = (arabic && AR[text]) || text;
  return String(found ?? '').replace(/\{(\w+)\}/g, (_, key) => values[key] ?? '');
}

// A fixed value from the server such as "high". `group` picks wording that depends on its use.
export function term(value, group) {
  return (arabic && (AR[`${group}.${value}`] ?? AR[value])) || String(value ?? '');
}

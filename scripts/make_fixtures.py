"""Generate synthetic CV fixtures (English and Arabic) in PDF, DOCX and TXT. Run: make fixtures."""

from __future__ import annotations

from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "tests" / "fixtures"

EN = """Jane Doe
Senior Software Engineer | Amman, Jordan | jane.doe@example.com | +962 7 0000 0000

PROFESSIONAL SUMMARY
Backend engineer with 7 years of experience designing Python services, data pipelines and
cloud infrastructure for HR technology and fintech products. Led a team of four engineers
and cut API latency by 45% through caching and query optimisation.

EXPERIENCE
Senior Software Engineer, Nimbus HR Systems, Amman (2021 - present)
- Designed a multi-tenant payroll API in FastAPI serving 300 enterprise customers
- Introduced PostgreSQL partitioning and reduced monthly reporting time from 6 hours to 20 minutes
- Mentored four engineers; ran the hiring loop for backend roles
- Technologies: Python, FastAPI, PostgreSQL, Redis, Docker, Kubernetes, AWS, Terraform

Software Engineer, Levant Payments, Amman (2018 - 2021)
- Built transaction reconciliation services processing 2 million records per day
- Migrated a Django monolith to containerised services on AWS ECS
- Implemented PCI-DSS logging and audit controls
- Technologies: Python, Django, Celery, RabbitMQ, MySQL, AWS

Junior Developer, Petra Digital Agency, Amman (2017 - 2018)
- Developed client websites and internal tools in PHP and JavaScript

EDUCATION
BSc Computer Science, University of Jordan, 2017

SKILLS
Python, SQL, FastAPI, Django, PostgreSQL, Redis, Docker, Kubernetes, AWS, Terraform,
system design, data modelling, mentoring, technical writing

CERTIFICATIONS
AWS Certified Solutions Architect - Associate (2022)

LANGUAGES
Arabic (native), English (fluent)
"""

AR = """أحمد خالد
مهندس برمجيات أول | عمّان، الأردن | ahmad.khaled@example.com | 0000 0000 7 962+

الملخص المهني
مهندس برمجيات بخبرة سبع سنوات في تصميم خدمات بايثون وأنظمة البيانات والبنية السحابية لمنتجات
الموارد البشرية والتقنية المالية. قاد فريقاً من أربعة مهندسين وخفّض زمن استجابة الواجهات البرمجية
بنسبة خمسة وأربعين بالمئة.

الخبرة العملية
مهندس برمجيات أول، شركة نيمبوس لأنظمة الموارد البشرية، عمّان (2021 - حتى الآن)
- تصميم واجهة برمجية للرواتب متعددة المستأجرين باستخدام FastAPI تخدم ثلاثمئة عميل
- إدخال تقسيم الجداول في PostgreSQL وتقليص زمن التقارير الشهرية من ست ساعات إلى عشرين دقيقة
- توجيه أربعة مهندسين وإدارة مقابلات التوظيف للأدوار الخلفية
- التقنيات: Python, FastAPI, PostgreSQL, Redis, Docker, Kubernetes, AWS

مهندس برمجيات، شركة بلاد الشام للمدفوعات، عمّان (2018 - 2021)
- بناء خدمات تسوية المعاملات التي تعالج مليوني سجل يومياً
- ترحيل نظام Django أحادي الكتلة إلى خدمات حاويات على AWS ECS
- تطبيق ضوابط التدقيق والتسجيل وفق معيار PCI-DSS

التعليم
بكالوريوس علوم الحاسوب، الجامعة الأردنية، 2017

المهارات
بايثون، SQL، تصميم الأنظمة، نمذجة البيانات، الإرشاد المهني، الكتابة التقنية

اللغات
العربية (اللغة الأم)، الإنجليزية (بطلاقة)
"""


def write_txt() -> None:
    (OUT / "cv_en.txt").write_text(EN, encoding="utf-8")
    (OUT / "cv_ar.txt").write_text(AR, encoding="utf-8")


def write_docx() -> None:
    from docx import Document

    for name, text in (("cv_en.docx", EN), ("cv_ar.docx", AR)):
        doc = Document()
        for line in text.splitlines():
            doc.add_paragraph(line)
        table = doc.add_table(rows=2, cols=2)
        table.cell(0, 0).text = "Skill" if name.startswith("cv_en") else "المهارة"
        table.cell(0, 1).text = "Years" if name.startswith("cv_en") else "السنوات"
        table.cell(1, 0).text = "Python"
        table.cell(1, 1).text = "7"
        doc.save(OUT / name)


def _arabic_font() -> str | None:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    candidates = [
        "/Library/Fonts/Arial Unicode.ttf",
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        "/System/Library/Fonts/Supplemental/Tahoma.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                pdfmetrics.registerFont(TTFont("ArabicFixture", path))
                return "ArabicFixture"
            except Exception:
                continue
    return None


def write_pdf() -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    def render(path: Path, text: str, font: str) -> None:
        c = canvas.Canvas(str(path), pagesize=A4)
        _, height = A4
        y = height - 50
        c.setFont(font, 10)
        for line in text.splitlines():
            if y < 50:
                c.showPage()
                c.setFont(font, 10)
                y = height - 50
            c.drawString(40, y, line)
            y -= 14
        c.save()

    render(OUT / "cv_en.pdf", EN, "Helvetica")
    font = _arabic_font()
    if font:
        render(OUT / "cv_ar.pdf", AR, font)
    else:
        print("no Arabic-capable font found; skipping cv_ar.pdf")

    c = canvas.Canvas(str(OUT / "blank.pdf"), pagesize=A4)
    c.rect(100, 100, 300, 500, fill=0)
    c.showPage()
    c.save()


def write_scan() -> None:
    from PIL import Image, ImageDraw, ImageFont, features

    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    if not (features.check("raqm") and Path(font_path).exists()):
        print("Pillow without raqm or no DejaVu font; skipping cv_ar_scan.pdf")
        return
    font = ImageFont.truetype(font_path, 34)
    image = Image.new("L", (1654, 900), 255)
    draw = ImageDraw.Draw(image)
    y = 80
    for line in AR.splitlines()[:12]:
        if line.strip():
            draw.text((1554, y), line, font=font, fill=0, anchor="ra", direction="rtl")
        y += 56
    image.save(OUT / "cv_ar_scan.pdf", "PDF", resolution=200)


def write_misc() -> None:
    (OUT / "legacy.doc").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 512)
    (OUT / "binary.bin").write_bytes(bytes(range(256)) * 8)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    write_txt()
    write_docx()
    write_pdf()
    write_scan()
    write_misc()
    print("fixtures written to", OUT)
    for p in sorted(OUT.iterdir()):
        print(f"  {p.name:14} {p.stat().st_size:>7} bytes")

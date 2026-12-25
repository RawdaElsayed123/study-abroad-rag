"""Answer essential questions directly from the guide's country profiles.

The local language model drops conditions and swaps figures when it rewrites
the guide's long mixed passages. Every rule below instead looks for one
sentence in the *retrieved* text and restates it in Arabic and English. Numbers
are always captured from that text, so a rule can only state what the retrieved
evidence says; when a sentence is absent its rule stays silent, and when an
essential sentence is absent the caller falls back to normal generation.

Rule: (topics, tags, pattern, English, Arabic)
  pattern  the guide's own words. ``#`` captures a number, ``~`` skips a short
           stretch. Spaces, punctuation and the letter alef are ignored because
           PDF extraction splits words and reorders lam-alef. Some patterns
           follow the extracted word order, which differs from the printed one.
           ``None`` marks a scope note, shown only beside matched evidence.
  tags     ``!`` marks a sentence every topic listed beside it depends on; the others narrow a rule to
           a subject, level, sector, city, stage or visa aspect.
"""

import re
from functools import lru_cache

from src.query_normalization import COUNTRY_ALIASES, normalize_query_text


_NUMBER = r"(\d+(?:\.\d+)?)"


def _compact(text: str) -> str:
    """Reduce guide text to letters and numbers that survive PDF extraction."""
    text = normalize_query_text(text)
    text = re.sub(r"(?<=\d),\s*(?=\d{3}(?!\d))", "", text)
    text = re.sub(r"(?<=\d)\.\s*(?=\d)", ".", text)
    # Keep neighbouring numbers apart once spaces are gone.
    text = re.sub(r"(?<=[\d#])[^\w.%/+#~]+(?=[\d#])", ";", text)
    text = re.sub(r"\.(?!\d)|(?<!\d)\.", "", text)
    text = re.sub(r"[^\w.%/+;#~]|_", "", text)
    return text.replace("ا", "")


@lru_cache(maxsize=None)
def _compile(pattern: str) -> re.Pattern:
    escaped = re.escape(_compact(pattern))
    escaped = escaped.replace(re.escape("#"), _NUMBER)
    return re.compile(escaped.replace(re.escape("~"), ".{0,90}?"))


def _format_number(value: str) -> str:
    whole, _, fraction = value.partition(".")
    grouped = f"{int(whole):,}"
    return f"{grouped}.{fraction}" if fraction else grouped


TOPIC_LABELS = {
    "admission": ("Admission", "القبول"),
    "dates": ("Application dates", "مواعيد التقديم"),
    "masters": ("Master's admission", "القبول في الماجستير"),
    "language": ("Language requirements", "متطلبات اللغة"),
    "documents": ("Required documents", "المستندات المطلوبة"),
    "tuition": ("Tuition fees", "الرسوم الدراسية"),
    "scholarship": ("Scholarships and fee reductions", "المنح وتخفيضات الرسوم"),
    "living": ("Living costs", "تكاليف المعيشة"),
    "housing": ("Accommodation", "السكن"),
    "visa": ("Student visa", "تأشيرة الدراسة"),
    "funds": ("Proof of funds", "إثبات القدرة المالية"),
    "insurance": ("Health insurance", "التأمين الصحي"),
    "work": ("Work", "العمل"),
    "residence": ("Residence permit", "تصريح الإقامة"),
}

RULES = {
    "ألمانيا": (
        ("dates", "!", "فصل الشتاء بيبدأ أكتوبر (آخر موعد تقديم عادة # يوليو) وفصل الصيف أبريل (# يناير). الماجستير في بعض الجامعات # مايو و # نوفمبر",
         "Winter semester (starts October): the usual deadline is {0} July. Summer semester (starts April): {1} January. Some universities' master's deadlines are {2} May and {3} November.",
         "الفصل الشتوي (يبدأ في أكتوبر): آخر موعد عادة {0} يوليو. الفصل الصيفي (يبدأ في أبريل): {1} يناير. ومواعيد الماجستير في بعض الجامعات {2} مايو و{3} نوفمبر."),
        ("admission", "!", "الثانوية المصرية بمجموع # % فأكتر بتدي الحق في دخول السنة التحضيرية (Studienkolleg) ثم امتحان التثبيت، ومش بتدي قبول مباشر",
         "An Egyptian secondary certificate with {0}% or higher qualifies you for the preparatory year (Studienkolleg), followed by the assessment exam (Feststellungsprüfung). It does not give direct university admission.",
         "الثانوية العامة المصرية بمجموع {0}% فأكثر تتيح دخول السنة التحضيرية (Studienkolleg) ثم امتحان التثبيت (Feststellungsprüfung)، ولا تمنح قبولًا مباشرًا في الجامعة."),
        ("admission", "", "القبول المباشر بيتطلب سنة دراسية ناجحة في جامعة مصرية",
         "Direct admission requires one successfully completed year at an Egyptian university after secondary school.",
         "القبول المباشر يتطلب إتمام سنة دراسية ناجحة في جامعة مصرية بعد الثانوية."),
        ("admission", "", "شعبة علمي علوم بتفتح كل مسارات السنة التحضيرية، وعلمي رياضة المسار التقني (T)، والأدبي المسار الإنساني",
         "Tracks by school stream: Science-Biology opens all preparatory tracks, Science-Math opens the technical track (T), and Literary opens the humanities track (G).",
         "المسارات حسب الشعبة: علمي علوم يفتح كل مسارات السنة التحضيرية، وعلمي رياضة المسار التقني (T)، والأدبي المسار الإنساني (G)."),
        ("admission", "", "السنة التحضيرية في المعاهد الحكومية بدون مصاريف دراسة (رسوم تسجيل حوالي # يورو للفصل في ميونخ مثال)، ومدتها فصلين، ومواعيدها # يناير و # يوليو",
         "The public preparatory year has no tuition (registration is about €{0} per semester in Munich, for example), lasts two semesters, and has deadlines on 15 January and 15 July.",
         "السنة التحضيرية في المعاهد الحكومية بدون رسوم دراسية (رسوم التسجيل نحو {0} يورو للفصل في ميونخ مثلًا)، ومدتها فصلان، ومواعيد التقديم {1} يناير و{2} يوليو."),
        ("admission documents", "", "uni-assist لمعظم الجامعات: # يورو لأول برنامج و # لكل برنامج إضافي، ولازم التقديم قبل الموعد بـ # أسابيع",
         "Most universities take applications through uni-assist: €{0} for the first programme and €{1} for each additional one. Apply at least {2} weeks before the deadline.",
         "التقديم لمعظم الجامعات عبر uni-assist: ‏{0} يورو لأول برنامج و{1} يورو لكل برنامج إضافي، ويلزم التقديم قبل الموعد بـ{2} أسابيع على الأقل."),
        ("masters", "!", "الماجستير بالإنجليزي متاح على نطاق واسع بشهادة IELTS",
         "The guide does not state which prior degree or grades a master's in Germany requires.",
         "لا يذكر الدليل المؤهل السابق أو المعدل المطلوب للقبول في الماجستير في ألمانيا."),
        ("language", "! bach", "البكالوريوس في الحكومي بالألماني تقريبا بالكامل ~ المطلوب B2 وقت التقديم، وأغلب الجامعات بتطلب DSH-2 أو C1 للتسجيل",
         "Public bachelor's programmes are almost entirely in German: B2 when applying, and most universities require DSH-2 or C1 to enrol. English-taught bachelor's programmes are very rare.",
         "برامج البكالوريوس الحكومية بالألمانية بالكامل تقريبًا: مستوى B2 عند التقديم، وأغلب الجامعات تطلب DSH-2 أو C1 للتسجيل الفعلي. وبرامج البكالوريوس بالإنجليزية نادرة جدًا."),
        ("language masters", "mast", "الماجستير بالإنجليزي متاح على نطاق واسع بشهادة IELTS # أو TOEFL من # لـ #",
         "English-taught master's programmes are widely available with IELTS {0} or TOEFL of about {1}–{2}; each university sets its own score.",
         "الماجستير بالإنجليزية متاح على نطاق واسع بشهادة IELTS ‏{0} أو TOEFL من {1} إلى {2} تقريبًا، وكل جامعة تحدد درجتها."),
        ("language visa documents", "", "شهادة لغة: ألماني B1 على الأقل من مركز معتمد، أو إثبات إنجليزي",
         "For the visa: a German certificate of at least B1 from an approved centre, or proof of English if the programme is taught in English.",
         "للتأشيرة: شهادة ألمانية B1 على الأقل من مركز معتمد، أو إثبات الإنجليزية إذا كان البرنامج بالإنجليزية."),
        ("documents visa", "!", "جواز (أقل من # سنين ومعاه # شهور بعد السفر وصفحتين فاضيين)، استمارة VIDEX، صورتين بيومتريتين، سيرة ذاتية، خطاب دوافع، الشهادة والدرجات موثقين ومترجمين، خطاب القبول (بيحدد لغة الدراسة)، وإقرارين",
         "Passport (issued less than {0} years ago, valid {1} months after travel, two blank pages); VIDEX form; two biometric photos; CV; motivation letter; authenticated and translated certificate and transcript; admission letter stating the language of study; and two signed embassy declaration forms.",
         "جواز سفر (عمره أقل من {0} سنوات وساري {1} أشهر بعد السفر وبه صفحتان فارغتان)، استمارة VIDEX، صورتان بيومتريتان، سيرة ذاتية، خطاب دوافع، الشهادة والدرجات موثقة ومترجمة، خطاب القبول محددًا لغة الدراسة، وإقراران موقعان من نماذج السفارة."),
        ("documents", "", "ترجمة ألمانية معتمدة + توثيق كامل قبل موعد السفارة. مش مطلوب شهادة APS",
         "Certified German translations and full authentication must be finished before the embassy appointment. Egyptians do not need an APS certificate.",
         "يلزم إتمام الترجمة الألمانية المعتمدة والتوثيق الكامل قبل موعد السفارة. ولا تُطلب شهادة APS من المصريين."),
        ("visa", "! fee", "التقديم عبر TLScontact بموعد، والرسوم # يورو تتدفع كاش بالجنيه (# للأقل من #)، والبصمات إجبارية لكل متقدم فوق # سنين",
         "National study visa: apply through TLScontact by appointment. The fee is €{0}, paid in cash in Egyptian pounds (€{1} for applicants under {2}). Fingerprints are mandatory for applicants over {3}.",
         "تأشيرة وطنية للدراسة: التقديم عبر TLScontact بموعد، والرسوم {0} يورو تُدفع نقدًا بالجنيه ({1} يورو لمن هم أقل من {2} عامًا)، والبصمات إلزامية لمن فوق {3} سنوات."),
        ("visa", "time", "التأشيرة بتاخد من # لـ # أسابيع من موعد السفارة",
         "Processing takes {0}–{1} weeks from the embassy appointment, sometimes longer because the local foreigners' office must approve first.",
         "تستغرق التأشيرة من {0} إلى {1} أسابيع من موعد السفارة، وأحيانًا أكثر لأن مكتب الأجانب في المدينة يجب أن يوافق أولًا."),
        ("funds visa documents", "!", "Sperrkonto ~ # يورو للسنة = # يورو شهريا، بيتفتح قبل التقديم، والطالب بيسحب منه شهريا بعد الوصول. البديل: تعهد كفالة من مقيم في ألمانيا أو خطاب منحة رسمية",
         "Blocked account (Sperrkonto) of €{0} for the year (€{1} per month), opened before applying and withdrawn monthly after arrival. Alternatives: a sponsorship commitment from a resident of Germany, or an official scholarship letter.",
         "حساب مغلق (Sperrkonto) بمبلغ {0} يورو للسنة ({1} يورو شهريًا)، يُفتح قبل التقديم ويسحب منه الطالب شهريًا بعد الوصول. البديل: تعهد كفالة من مقيم في ألمانيا أو خطاب منحة رسمية."),
        ("insurance visa documents", "!", "تأمين صحي ساري في كل دول شنجن بتغطية # يورو بدون استثناءات لحد ما التأمين الحكومي يبدأ بعد التسجيل في الجامعة",
         "Required: health insurance valid across Schengen with €{0} cover and no exclusions, until public insurance starts after university enrolment.",
         "مطلوب: تأمين صحي ساري في كل دول شنغن بتغطية {0} يورو وبدون استثناءات، إلى أن يبدأ التأمين الحكومي بعد التسجيل في الجامعة."),
        ("insurance living", "", "التأمين الحكومي # يورو شهريا لحد سن # و # بعدها",
         "Public student insurance costs €{0} per month up to age {1} and €{2} after that.",
         "التأمين الحكومي للطلاب {0} يورو شهريًا حتى سن {1}، و{2} يورو بعدها."),
        ("living", "!", "متوسط مصاريف الطالب الشهرية حوالي # يورو بدون المساهمة الفصلية (رقم رسمي بس من بيانات 2021",
         "The average student spends about €{0} per month, excluding the semester contribution. This is an official figure from 2021 data; the guide says current costs are a little higher.",
         "متوسط مصاريف الطالب نحو {0} يورو شهريًا بدون المساهمة الفصلية. الرقم رسمي لكنه من بيانات 2021، ويشير الدليل إلى أن الواقع الحالي أعلى قليلًا."),
        ("living", "", "معيشة شهريا إ: # – # يورو",
         "The guide's country comparison table gives €{0}–{1} per month.",
         "جدول مقارنة الدول في الدليل يذكر من {0} إلى {1} يورو شهريًا."),
        ("housing living", "!", "السكن الجامعي (Studentenwerk) متوسطه # يورو شامل المرافق، لكن عليه قوائم انتظار",
         "Student residence (Studentenwerk): €{0} per month on average, utilities included, but with long waiting lists at the start of winter.",
         "السكن الجامعي (Studentenwerk): متوسطه {0} يورو شهريًا شامل المرافق، لكن عليه قوائم انتظار طويلة في بداية الشتاء."),
        ("housing living", "", "غرفة في شقة مشتركة متوسطها # يورو على مستوى # مدينة جامعية، وفي ميونخ بتوصل #",
         "Room in a shared flat: €{0} per month on average across {1} university cities, reaching €{2} in Munich.",
         "غرفة في شقة مشتركة: متوسطها {0} يورو شهريًا في {1} مدينة جامعية، وتصل إلى {2} يورو في ميونخ."),
        ("work", "! during", "# يوم كامل أو # نصف يوم في السنة بدون تصريح",
         "Yes. Students may work {0} full days or {1} half days per year without a work permit.",
         "نعم، يمكن للطالب العمل {0} يومًا كاملًا أو {1} نصف يوم في السنة بدون تصريح."),
        ("work", "during", "والحد الأدنى للأجر # يورو للساعة في 2026 (# في 2027",
         "The minimum wage is €{0} per hour in 2026 and €{1} in 2027.",
         "الحد الأدنى للأجر {0} يورو للساعة في 2026، و{1} يورو في 2027."),
        ("work", "during", "شغل المساعد الطالبي داخل الجامعة بدون حد أيام",
         "Student-assistant jobs inside the university have no day limit.",
         "العمل كمساعد طلابي داخل الجامعة بدون حد أقصى للأيام."),
        ("work", "after", "إقامة بحث عن عمل لحد # شهر مع حق الشغل خلالها، ثم البطاقة الزرقاء",
         "After graduation: a job-search residence permit for up to {0} months with the right to work, then the EU Blue Card with a first suitable contract.",
         "بعد التخرج: إقامة بحث عن عمل حتى {0} شهرًا مع حق العمل خلالها، ثم البطاقة الزرقاء الأوروبية مع أول عقد مناسب."),
        # The order is from the Germany row of the table on page 15, which is not
        # in the search index; the text names that page itself.
        ("residence", "! nopage", "والطالب بيسحب منه شهريا بعد الوصول",
         "After arrival, register your address with the municipality, then register with the immigration office (Ausländerbehörde), according to the table on page 15. The guide does not state the fee or deadline for this.",
         "بعد الوصول: سجّل عنوانك في البلدية، ثم سجّل في مكتب الأجانب (Ausländerbehörde)، وفقًا لجدول الصفحة 15. ولا يذكر الدليل رسوم ذلك أو مهلته."),
        ("residence", "", "لحد ما التأمين الحكومي يبدأ بعد التسجيل في الجامعة",
         "The guide also says this about arrival: public health insurance starts after university enrolment, and the blocked account is then withdrawn monthly.",
         "ويذكر الدليل أيضًا عن فترة الوصول: يبدأ التأمين الصحي الحكومي بعد التسجيل في الجامعة، ويُسحب من الحساب المغلق شهريًا."),
        ("tuition", "! pub", "معظم الولايات ما بتاخدش مصاريف دراسة من الطالب الأجنبي، بس مساهمة فصلية بتغطي المواصلات والخدمات من # لـ # يورو كل فصل",
         "Public universities: most states charge no tuition, only a semester contribution of €{0}–{1} per semester covering transport and services.",
         "الجامعات الحكومية: معظم الولايات بدون رسوم دراسية، فقط مساهمة فصلية من {0} إلى {1} يورو كل فصل تغطي المواصلات والخدمات."),
        ("tuition", "pub", "بادن - فورتمبرج بتاخد # يورو كل فصل من غير الأوروبيين",
         "Exception, Baden-Württemberg: €{0} per semester for non-EU students.",
         "استثناء، ولاية بادن-فورتمبرج: {0} يورو كل فصل لغير الأوروبيين."),
        ("tuition", "pub", "بافاريا (ميونخ وغيرها) بدأت تاخد من # لـ # يورو كل فصل",
         "Exception, Bavarian universities (Munich and others): €{0}–{1} per semester.",
         "استثناء، جامعات بافاريا (ميونخ وغيرها): من {0} إلى {1} يورو كل فصل."),
        ("tuition", "pub", "جامعة ميونخ التقنية بتاخد من # لـ # يورو للبكالوريوس ومن # لـ # للماجستير في الفصل، وهتزيد من 2027",
         "Technical University of Munich: €{0}–{1} per semester for a bachelor's and €{2}–{3} for a master's, rising from 2027/2028.",
         "جامعة ميونخ التقنية: من {0} إلى {1} يورو للفصل للبكالوريوس، ومن {2} إلى {3} يورو للماجستير، وستزيد من 2027/2028."),
        ("tuition", "priv", "خاص: من حوالي # لـ # يورو في السنة ~ برنامج بيزنس في ميونخ بـ # يورو للفصل",
         "Private universities: about €{0}–{1} per year (example: a business programme in Munich at €{2} per semester).",
         "الجامعات الخاصة: من {0} إلى {1} يورو سنويًا تقريبًا (مثال: برنامج بيزنس في ميونخ بـ{2} يورو للفصل)."),
        ("tuition", "med", "طب سنويا: حكومي بالألماني",
         "Medicine: taught in German at public universities. The guide gives no separate medicine tuition figure for Germany.",
         "الطب: في الجامعات الحكومية وبالألمانية. ولا يذكر الدليل رقمًا منفصلًا لرسوم الطب في ألمانيا."),
    ),
    "إسبانيا": (
        ("dates", "!", "التقديم للجامعات الحكومية من أوائل يونيو لأوائل يوليو (مدريد # يونيو لـ # يوليو، نتائج # يوليو، ودورة ثانية أواخر يوليو بنتائج أوائل سبتمبر",
         "Public universities take applications from early June to early July. Madrid: {0} June to {1} July, results {2} July, with a second round in late July and results in early September. Valencia is about the same period.",
         "التقديم للجامعات الحكومية من أوائل يونيو إلى أوائل يوليو. مدريد: من {0} يونيو إلى {1} يوليو والنتائج {2} يوليو، مع دورة ثانية أواخر يوليو ونتائجها أوائل سبتمبر. وفالنسيا في نفس الفترة تقريبًا."),
        ("dates", "", "تقييم UNEDasiss فتح في # فبراير في دورة 2026",
         "The UNEDasiss assessment opened on {0} February in the 2026 round.",
         "فُتح تقييم UNEDasiss في {0} فبراير في دورة 2026."),
        ("admission", "!", "الثانوية المصرية بتتعادل بشهادة البكاليريا الإسبانية من وزارة التعليم، بشهادة موثقة ومترجمة ترجمة محلفة، ورسوم Tasa 079",
         "Step 1, equivalency (Homologación): the Ministry of Education equates the Egyptian certificate to the Spanish Bachillerato. You need an authenticated certificate with a sworn translation and pay the administrative fee called Tasa 079.",
         "الخطوة 1، المعادلة (Homologación): تعادل وزارة التعليم الثانوية المصرية بالبكالوريا الإسبانية، بشهادة موثقة ومترجمة ترجمة محلفة مع دفع الرسم الإداري المسمى Tasa 079."),
        ("admission", "", "بمجرد تقديم طلب المعادلة (مش انتظار نتيجتها) ~ الثانوية المصرية لوحدها بتدي من # لـ # من #، وده بيدخل بس التخصصات اللي فيها أماكن فاضية",
         "Step 2, assessment (UNEDasiss): apply as soon as the equivalency request is filed. The Egyptian certificate alone gives {0}–{1} out of {2}, enough only for programmes with vacant places.",
         "الخطوة 2، التقييم (UNEDasiss): يُقدَّم بمجرد تقديم طلب المعادلة. الثانوية المصرية وحدها تعطي من {0} إلى {1} من {2}، وهذا يكفي فقط للتخصصات التي بها أماكن شاغرة."),
        ("admission", "", "الطالب بيمتحن لحد # مواد وبيتحسب له أعلى # (# في فالنسيا)، وبترفع الدرجة لحد #، أو # بالمواد المرجحة",
         "Step 3, PCE exams: up to {0} subjects with the best {1} counted ({2} in Valencia). They raise the score to as much as {3}, or {4} with weighted subjects, which is what opens medicine and engineering.",
         "الخطوة 3، امتحانات PCE: حتى {0} مواد تُحسب أعلى {1} منها ({2} في فالنسيا)، وترفع الدرجة حتى {3} أو {4} بالمواد المرجحة، وهو ما يفتح الطب والهندسة."),
        ("admission", "", "الدورة العادية: التقديم مارس وأبريل والامتحان أواخر مايو. الاستثنائية: التقديم يوليو والامتحان أوائل سبتمبر",
         "PCE sessions: ordinary (apply March–April, exam late May) and extraordinary (apply July, exam early September).",
         "دورات PCE: العادية (التقديم مارس وأبريل والامتحان أواخر مايو)، والاستثنائية (التقديم يوليو والامتحان أوائل سبتمبر)."),
        ("admission", "", "الرسوم: # يورو تقييم + من # لـ # يورو حسب عدد المواد + رسوم ملف # يورو",
         "Fees: €{0} for the assessment, €{1}–{2} depending on the number of subjects, and a €{3} file fee.",
         "الرسوم: {0} يورو للتقييم، ومن {1} إلى {2} يورو حسب عدد المواد، و{3} يورو رسوم ملف."),
        ("admission", "", "الجامعات الخاصة بتحدد قبولها بنفسها لكن بتطلب تقييم UNEDasiss",
         "Private universities set their own admission rules but still ask for the UNEDasiss assessment.",
         "الجامعات الخاصة تحدد شروط قبولها بنفسها لكنها تطلب تقييم UNEDasiss أيضًا."),
        ("masters", "!", "الماجستير بالإنجليزي: B2 في المهارات الأربع",
         "The guide does not state which prior degree or grades a master's in Spain requires.",
         "لا يذكر الدليل المؤهل السابق أو المعدل المطلوب للقبول في الماجستير في إسبانيا."),
        ("language", "! bach", "البرامج الإسبانية بتطلب B2 بشهادة DELE أو SIELE (معهد سرفانتس)، و B1 مش كفاية",
         "Spanish-taught programmes require B2 with a DELE or SIELE certificate (Instituto Cervantes). B1 is not enough.",
         "البرامج الإسبانية تتطلب مستوى B2 بشهادة DELE أو SIELE (معهد سرفانتس)، ومستوى B1 لا يكفي."),
        ("language", "bach", "كارلوس الثالث بتقول إن معظم برامجها بالإنجليزي أو ثنائية مع إثبات B2 إنجليزي خلال السنة الأولى",
         "Carlos III University says most of its programmes are in English or bilingual, with B2 English to be proven during the first year.",
         "جامعة كارلوس الثالث تذكر أن معظم برامجها بالإنجليزية أو ثنائية اللغة، مع إثبات B2 في الإنجليزية خلال السنة الأولى."),
        ("language masters", "mast", "الماجستير بالإنجليزي: B2 في المهارات الأربع (TOEFL من # لـ #، IELTS من # لـ #",
         "English-taught master's programmes: B2 in all four skills (TOEFL {0}–{1}, IELTS {2}–{3} depending on the programme).",
         "الماجستير بالإنجليزية: مستوى B2 في المهارات الأربع (TOEFL من {0} إلى {1}، أو IELTS من {2} إلى {3} حسب البرنامج)."),
        ("documents visa", "!", "إثبات دفع مصاريف الجامعة قبل التقديم (شرط قانوني)، وإثبات دراسة # ساعة أسبوعيا على الأقل",
         "Proof that university fees were paid before applying (a legal requirement), and proof of at least {0} hours of study per week.",
         "إثبات دفع رسوم الجامعة قبل التقديم (شرط قانوني)، وإثبات دراسة {0} ساعة أسبوعيًا على الأقل."),
        ("documents visa", "", "جواز ساري سنة على الأقل. الحد الأدنى للسن # سنة، والقاصر محتاج موافقة الوالدين موثقة",
         "Passport valid for at least one year. The minimum age is {0}, and minors need notarized parental consent.",
         "جواز سفر ساري لمدة سنة على الأقل. الحد الأدنى للسن {0} عامًا، ويحتاج القاصر إلى موافقة الوالدين موثقة."),
        ("documents visa", "", "صحيفة حالة جنائية (للبالغ لإقامة أكتر من # شهور، عن دول الإقامة في آخر # سنين) وشهادة طبية، موثقتين من الخارجية المصرية والسفارة",
         "Criminal record certificate (adults staying more than {0} months, covering countries of residence in the last {1} years) and a medical certificate, both authenticated by the Egyptian Foreign Ministry and the embassy.",
         "صحيفة حالة جنائية (للبالغ عند الإقامة أكثر من {0} أشهر، عن دول الإقامة في آخر {1} سنوات) وشهادة طبية، موثقتان من الخارجية المصرية والسفارة."),
        ("documents visa", "", "الأوراق التعليمية موثقة من الخارجية المصرية ومترجمة ترجمة محلفة",
         "Educational documents authenticated by the Egyptian Foreign Ministry, with a sworn translation.",
         "الأوراق التعليمية موثقة من الخارجية المصرية ومترجمة ترجمة محلفة."),
        ("visa", "! fee", "التقديم عبر مركز BLS بالقاهرة، رسوم حوالي # دولار كاش + رسوم المركز، والجواز بيترد بعد # يوم على الأقل",
         "Long-stay study visa: apply through the BLS centre in Cairo. The fee is about US${0} in cash plus the centre's fee; the passport is returned after at least {1} days.",
         "تأشيرة إقامة طويلة للدراسة: التقديم عبر مركز BLS بالقاهرة، والرسوم نحو {0} دولارًا نقدًا إضافة إلى رسوم المركز، ويُعاد الجواز بعد {1} يومًا على الأقل."),
        ("visa", "time", "التأشيرة بتتقدم قبل الدراسة بشهرين على الأقل: مكتب الهجرة بيقرر خلال # أيام من طلب القنصلية، والقنصلية بتصدر خلال شهر كحد أقصى",
         "Apply at least two months before studies start. The immigration office decides within {0} days of the consulate's request, and the consulate issues the visa within one month at most. Cairo applications also need prior approval from Madrid.",
         "يُقدَّم الطلب قبل الدراسة بشهرين على الأقل. يقرر مكتب الهجرة خلال {0} أيام من طلب القنصلية، وتصدر القنصلية التأشيرة خلال شهر كحد أقصى، وتحتاج طلبات القاهرة إلى موافقة مسبقة من مدريد."),
        ("funds visa documents", "!", "إثبات مالي # يورو شهريا (# % من مؤشر IPREM 2026) بحد أقصى # شهر، بكشف حساب # شهور، ومصاريف الجامعة مش بتتحسب منهم. لو السكن مدفوع لكل المدة المبلغ بيقل",
         "Proof of funds: €{0} per month ({1}% of the 2026 IPREM index) for up to {2} months, shown with a {3}-month bank statement. University fees do not count toward it, and the amount is lower if housing is prepaid for the whole stay.",
         "إثبات القدرة المالية: {0} يورو شهريًا ({1}% من مؤشر IPREM لعام 2026) لمدة أقصاها {2} شهرًا، بكشف حساب {3} أشهر. لا تُحتسب رسوم الجامعة ضمنه، ويقل المبلغ إذا كان السكن مدفوعًا لكل المدة."),
        ("funds", "!", "للتأشيرة من أقل الدول (# يورو",
         "The guide puts the full-year total at €{0}.",
         "يذكر الدليل أن إجمالي السنة الكاملة {0} يورو."),
        ("insurance visa documents", "!", "تأمين صحي من شركة معتمدة في إسبانيا بتغطية شبيهة بالنظام العام لكل المدة",
         "Required: health insurance from a company authorised in Spain, with cover similar to the public system, for the whole stay.",
         "مطلوب: تأمين صحي من شركة معتمدة في إسبانيا بتغطية شبيهة بالنظام الصحي العام وطوال مدة الإقامة."),
        ("insurance", "", None,
         "The guide does not state a price for this insurance in Spain.",
         "لا يذكر الدليل سعر هذا التأمين في إسبانيا."),
        ("residence", "!", "بطاقة TIE من الشرطة خلال شهر، والتجديد سنوي بشهادة القيد وإثبات الدفع، ولحد تمديدين",
         "After arrival, get the TIE card from the police within one month. It is renewed yearly with proof of enrolment and payment, for up to two extensions.",
         "بعد الوصول تُستخرج بطاقة TIE من الشرطة خلال شهر، وتُجدد سنويًا بشهادة القيد وإثبات الدفع، وحتى تمديدين."),
        ("housing", "! madrid", "السكن الجامعي بإقامة كاملة من # لـ # يورو شهريا، وغرفة في شقة مشتركة حوالي # في المركز",
         "Madrid: student residence with full board €{0}–{1} per month; a room in a shared flat in the centre is about €{2}.",
         "مدريد: السكن الجامعي بإقامة كاملة من {0} إلى {1} يورو شهريًا، وغرفة في شقة مشتركة في المركز نحو {2} يورو."),
        ("housing", "barcelona", "برشلونة: غرفة من # لـ #",
         "Barcelona: a room costs €{0}–{1} per month.",
         "برشلونة: غرفة من {0} إلى {1} يورو شهريًا."),
        ("living", "! madrid", "مدريد من # لـ # يورو شهريا شاملة (تقدير جامعة كومبلوتنسي)، واشتراك المواصلات # يورو",
         "Madrid: €{0}–{1} per month all-inclusive (Complutense University estimate); a transport pass is €{2}.",
         "مدريد: من {0} إلى {1} يورو شهريًا شاملة (تقدير جامعة كومبلوتنسي)، واشتراك المواصلات {2} يورو."),
        ("living", "barcelona", "برشلونة: غرفة من # لـ #، أكل #، مواصلات #، يعني من # لـ # شهريا",
         "Barcelona: €{4}–{5} per month in total (room €{0}–{1}, food €{2}, transport €{3}).",
         "برشلونة: من {4} إلى {5} يورو شهريًا إجمالًا (غرفة من {0} إلى {1}، طعام {2}، مواصلات {3})."),
        ("housing living", "", "المدن الأصغر في كتالونيا من # لـ # حسب تقدير حكومة الإقليم",
         "Smaller cities in Catalonia: €{0}–{1} per the regional government. The guide does not say whether this is rent only or total costs.",
         "المدن الأصغر في كتالونيا: من {0} إلى {1} يورو حسب تقدير حكومة الإقليم، ولا يوضح الدليل هل هو للسكن فقط أم لإجمالي المعيشة."),
        ("work", "! during", "الطالب الجامعي يقدر يشتغل تلقائيا بدون إجراء إضافي لحد # ساعة أسبوعيا، بشرط التوافق مع الدراسة وفي نفس الإقليم، والتجاوز بينهي الإقامة",
         "University students may work up to {0} hours per week automatically, with no extra procedure, if the work is compatible with their studies and in the same region. Exceeding the limit ends the residence.",
         "يمكن للطالب الجامعي العمل تلقائيًا دون إجراء إضافي حتى {0} ساعة أسبوعيًا، بشرط التوافق مع الدراسة وأن يكون العمل في نفس الإقليم. وتجاوز الحد ينهي الإقامة."),
        ("work", "after", "إقامة بحث عن عمل أو مشروع # شهر غير قابلة للتمديد (بدون شغل خلالها)، أو التحويل المباشر لإقامة عمل بعقد",
         "After graduation: a {0}-month residence to look for work or start a project (non-extendable, and working is not allowed during it), or a direct switch to a work residence with a contract.",
         "بعد التخرج: إقامة {0} شهرًا للبحث عن عمل أو بدء مشروع (غير قابلة للتمديد وبدون عمل خلالها)، أو التحويل المباشر إلى إقامة عمل بعقد."),
        ("tuition", "! pub bach", "في مدريد (جامعة مدريد التقنية، جامعة كارلوس الثالث) البكالوريوس من # لـ # يورو في السنة لـ # ساعة معتمدة",
         "Public bachelor's in Madrid (Technical University of Madrid, Carlos III): €{0}–{1} per year for {2} credits, plus small file fees. Non-EU students pay a higher rate than citizens.",
         "البكالوريوس الحكومي في مدريد (جامعة مدريد التقنية وجامعة كارلوس الثالث): من {0} إلى {1} يورو سنويًا لـ{2} ساعة معتمدة، إضافة إلى رسوم ملف بسيطة. ويدفع غير الأوروبي سعرًا أعلى من المواطن."),
        ("tuition", "pub mast", "الماجستير العادي # يورو، والماجستير المهني ~ # يورو",
         "Public master's in Madrid: €{0} for a standard master's and €{1} for a professional (qualifying) master's.",
         "الماجستير الحكومي في مدريد: {0} يورو للماجستير العادي، و{1} يورو للماجستير المهني المؤهل لمهنة."),
        ("tuition", "pub mast", "بوليتكنيكو كتالونيا خفض الماجستير لغير الأوروبيين لحوالي # يورو",
         "In Catalonia universities set their own non-EU price; the Polytechnic University of Catalonia cut its master's to about €{0}. Valencia varies by university.",
         "في كتالونيا تحدد الجامعات سعر غير الأوروبي بنفسها، وخفضت جامعة كتالونيا التقنية الماجستير إلى نحو {0} يورو. وفي فالنسيا يختلف السعر حسب الجامعة."),
        ("tuition", "pub biz eng", "(بيزنس / هندسة سنويا: # – # يورو)(مدريد",
         "Public business or engineering in Madrid: about €{0}–{1} per year (country comparison table).",
         "البيزنس أو الهندسة في الجامعات الحكومية بمدريد: من {0} إلى {1} يورو سنويًا تقريبًا (جدول مقارنة الدول)."),
        ("tuition", "priv biz", "جامعة IE الأشهر في البيزنس والتقنية )( # يورو للسنة الأولى",
         "Private: IE University (best known for business and technology) charges €{0} for the first year.",
         "الجامعات الخاصة: جامعة IE (الأشهر في البيزنس والتقنية) {0} يورو للسنة الأولى."),
        ("tuition", "priv", "الجامعة الأوروبية (Universidad Europea) بتاخد # يورو اختبار قبول و # يورو رسوم حجز",
         "Private: Universidad Europea charges €{0} for the admission test and a €{1} reservation fee; its tuition depends on campus and programme.",
         "الجامعات الخاصة: الجامعة الأوروبية (Universidad Europea) تأخذ {0} يورو لاختبار القبول و{1} يورو رسوم حجز، وتختلف رسومها الدراسية حسب الحرم والبرنامج."),
        ("tuition", "med", "طب سنويا: حكومي بالإسباني بامتحاناتPCE",
         "Medicine: taught in Spanish at public universities through PCE exams. The guide gives no separate medicine tuition figure for Spain.",
         "الطب: في الجامعات الحكومية بالإسبانية وعبر امتحانات PCE. ولا يذكر الدليل رقمًا منفصلًا لرسوم الطب في إسبانيا."),
    ),
    "إيطاليا": (
        ("dates", "!", "كل جامعة بتفتح التسجيل المبدئي بمواعيدها (من أكتوبر ليونيو حسب الجامعة: سابينزا قفلت # يونيو 2026، وبوليتكنيكو ميلانو ماجستير سبتمبر 2027 بيفتح من أكتوبر 2026 لـ ديسمبر 2026 ثم يناير لـ فبراير 2027",
         "Each university sets its own pre-enrolment dates, between October and June. Sapienza closed on {0} June 2026. Politecnico di Milano master's for September 2027: October to December 2026, then January to February 2027.",
         "كل جامعة تحدد مواعيد التسجيل المبدئي بين أكتوبر ويونيو. أغلقت سابينزا في {0} يونيو 2026. وماجستير بوليتكنيكو ميلانو لدخول سبتمبر 2027: من أكتوبر إلى ديسمبر 2026، ثم من يناير إلى فبراير 2027."),
        ("dates", "", "آخر موعد رسمي لطلب التأشيرة للعام 2027 / 2028 هو # أكتوبر 2027",
         "The official last date to apply for the 2027/2028 visa is {0} October 2027; universities may set an earlier date.",
         "آخر موعد رسمي لطلب التأشيرة للعام 2027/2028 هو {0} أكتوبر 2027، وقد تحدد الجامعات موعدًا أبكر."),
        ("admission", "!", "الثانوية العامة والأزهرية والدبلوم الفني # سنوات مقبولين في البكالوريوس في جامعات حكومية",
         "The Egyptian general secondary, Azhari secondary and {0}-year technical diploma certificates are accepted for a bachelor's at public universities (Sapienza names them explicitly).",
         "الثانوية العامة والثانوية الأزهرية والدبلوم الفني ({0} سنوات) مقبولة للبكالوريوس في جامعات حكومية (وتنص عليها جامعة سابينزا بالاسم)."),
        ("admission", "", "والشرط العام في إيطاليا هو # سنة دراسة قبل الجامعة. مفيش حد أدنى وطني للمجموع",
         "The general condition is {0} years of schooling before university. There is no national minimum score.",
         "الشرط العام هو {0} سنة دراسة قبل الجامعة، ولا يوجد حد أدنى وطني للمجموع."),
        ("admission documents", "", "التسجيل المبدئي على منصة Universitaly الرسمية إجباري لكل طالب محتاج تأشيرة، والجامعة لازم تعتمده",
         "Pre-enrolment on the official Universitaly platform is mandatory for every student who needs a visa, and the university must approve it before the embassy accepts the visa application.",
         "التسجيل المبدئي على منصة Universitaly الرسمية إلزامي لكل طالب يحتاج تأشيرة، ويجب أن تعتمده الجامعة قبل أن تقبل السفارة طلب التأشيرة."),
        ("admission", "", "اختبارات القبول: الهندسة (TOL بـ # يورو في بوليتكنيكو)، العمارة امتحان قومي، الطب بنظام جديد (فصل مفتوح ثم ترتيب)",
         "Entrance tests: engineering uses the TOL (€{0} at the Politecnico), architecture has a national exam, and medicine has a new system (an open semester, then a ranking) whose rules for international students are set yearly.",
         "اختبارات القبول: الهندسة باختبار TOL ‏({0} يورو في البوليتكنيكو)، والعمارة بامتحان قومي، والطب بنظام جديد (فصل مفتوح ثم ترتيب) تتحدد قواعده للطلاب الدوليين سنويًا."),
        ("masters", "!", "الماجستير بيتطلب بكالوريوس # سنين، وبعض الجامعات بتحدد حد أدنى (بوليتكنيكو ميلانو # من #",
         "A master's requires a {0}-year bachelor's degree. Some universities set a minimum grade, such as {1} out of {2} for Egyptians at Politecnico di Milano.",
         "الماجستير يتطلب بكالوريوس {0} سنوات. وبعض الجامعات تحدد حدًا أدنى للمعدل، مثل {1} من {2} للمصريين في بوليتكنيكو ميلانو."),
        ("language", "! bach", "البرامج الإيطالية بتطلب B2 بامتحان الجامعة (أو شهادة معتمدة بتعفي منه)",
         "Italian-taught programmes require B2, through the university's own test or an approved certificate that exempts you from it. Most public bachelor's programmes are in Italian.",
         "البرامج الإيطالية تتطلب مستوى B2 بامتحان الجامعة أو بشهادة معتمدة تعفي منه. وأغلب البكالوريوس الحكومي بالإيطالية."),
        ("language", "", "البرامج الإنجليزية: السفارة بتقبل بس شهادة B2 في المهارات الأربع من جهة دولية أو من الجامعة نفسها",
         "English-taught programmes: the embassy accepts only a B2 certificate covering all four skills, from an international body or from the university itself.",
         "البرامج الإنجليزية: تقبل السفارة فقط شهادة B2 في المهارات الأربع من جهة دولية أو من الجامعة نفسها."),
        ("documents visa", "!", "جواز ساري # شهور بعد التأشيرة ~ عائلي، تذكرة ذهاب، سكن مؤكد، خطاب تسجيل الجامعة ~ خطاب التسجيل المبدئي من Universitaly، شهادة لغة B2، الشهادات السابقة، وكلها مترجمة",
         "Photo; passport valid {0} months after the visa; family record; outbound ticket; confirmed accommodation; university enrolment letter; Universitaly pre-enrolment letter; B2 language certificate; and previous certificates. All must be translated into Italian.",
         "صورة، جواز سفر ساري {0} أشهر بعد التأشيرة، قيد عائلي، تذكرة ذهاب، سكن مؤكد، خطاب تسجيل الجامعة، خطاب التسجيل المبدئي من Universitaly، شهادة لغة B2، والشهادات السابقة، وكلها مترجمة إلى الإيطالية."),
        ("documents", "", "شهادة مقارنة وتحقق من CIMEA أو إعلان القيمة (Dichiarazione di Valore) من القنصلية، بعد توثيق الخارجية المصرية",
         "The secondary certificate must come with a CIMEA comparability and verification statement, or a Declaration of Value from the consulate, after authentication by the Egyptian Foreign Ministry.",
         "يجب أن ترافق الشهادة الدراسية شهادة مقارنة وتحقق من CIMEA أو إعلان القيمة (Dichiarazione di Valore) من القنصلية، بعد توثيق الخارجية المصرية."),
        ("documents", "", "فملف ولي الأمر المالي جزء من القرار",
         "The embassy also assesses \"migration risk\", including the family's finances, so the parent's financial file is part of the decision.",
         "تقيّم السفارة أيضًا «خطر الهجرة» بما فيه الوضع الاقتصادي للأسرة، لذلك فالملف المالي لولي الأمر جزء من القرار."),
        ("visa", "! fee", "مراكز التقديم في الدقي والإسكندرية بموعد أونلاين، والرسوم # يورو (حوالي # جنيه) + رسوم المركز",
         "Type D study visa: apply at the visa centres in Dokki or Alexandria with an online appointment. The fee is €{0} (about EGP {1}) plus the centre's fee, and fingerprints are mandatory.",
         "تأشيرة دراسة من النوع D: التقديم في مراكز التقديم بالدقي أو الإسكندرية بموعد إلكتروني، والرسوم {0} يورو (نحو {1} جنيهًا) إضافة إلى رسوم المركز، والبصمات إلزامية."),
        ("visa", "time", "التأشيرة بتاخد لحد # يوم رسميا، وصلاحيتها سنة بدخول متعدد",
         "Processing officially takes up to {0} days. The visa is valid for one year with multiple entries.",
         "تستغرق التأشيرة رسميًا حتى {0} يومًا، وصلاحيتها سنة بدخول متعدد."),
        ("visa housing", "", "السكن المؤكد شرط للتأشيرة، فلازم يتحجز قبل التقديم",
         "Confirmed accommodation is a visa condition, so it must be booked before applying.",
         "السكن المؤكد شرط للتأشيرة، لذلك يجب حجزه قبل التقديم."),
        ("funds visa documents", "!", "إثبات مالي # يورو للسنة في حساب الطالب أو أحد أقاربه لحد الدرجة الرابعة، بكشف حساب أصلي # شهور مختوم من البنك. طلب السكن الجامعي أو المنحة لوحده مش بيتقبل",
         "Proof of funds: €{0} for the year in the account of the student or a relative up to the fourth degree, with an original {1}-month bank statement stamped by the bank. A housing or scholarship application alone is not accepted.",
         "إثبات القدرة المالية: {0} يورو للسنة في حساب الطالب أو أحد أقاربه حتى الدرجة الرابعة، بكشف حساب أصلي لآخر {1} أشهر مختوم من البنك. ولا يُقبل طلب السكن الجامعي أو المنحة وحده كإثبات."),
        ("insurance visa documents", "!", "تأمين سفر طبي # يورو لكل المدة",
         "Required: medical travel insurance of €{0} for the whole period.",
         "مطلوب: تأمين سفر طبي بقيمة {0} يورو لكل المدة."),
        ("insurance", "", "التسجيل الاختياري في النظام الصحي الوطني بـ # يورو عن السنة الميلادية",
         "After arrival you can optionally join the national health system for €{0} per calendar year.",
         "بعد الوصول يمكن التسجيل اختياريًا في النظام الصحي الوطني مقابل {0} يورو عن السنة الميلادية."),
        ("residence", "!", "طلب تصريح الإقامة خلال # أيام عمل من مكتب البريد (حوالي # يورو)، والبطاقة بتوصل بعد # لـ # شهور",
         "After arrival, apply for the residence permit at the post office within {0} working days (about €{1}). The card arrives after {2}–{3} months.",
         "بعد الوصول يُقدَّم طلب تصريح الإقامة من مكتب البريد خلال {0} أيام عمل (نحو {1} يورو)، وتصل البطاقة بعد {2} إلى {3} أشهر."),
        ("residence", "", "التجديد قبل الانتهاء بـ # يوم بشرط امتحان ناجح واحد على الأقل",
         "Renew {0} days before it expires; you must have passed at least one exam.",
         "يكون التجديد قبل الانتهاء بـ{0} يومًا، بشرط النجاح في امتحان واحد على الأقل."),
        ("housing", "! milan", "سكن بوليتكنيكو من # لـ # يورو شهريا",
         "Milan (the most expensive city): Politecnico residence €{0}–{1} per month.",
         "ميلانو (الأغلى): سكن البوليتكنيكو من {0} إلى {1} يورو شهريًا."),
        ("housing", "turin", "تورينو أرخص بكتير: غرفة من # لـ #",
         "Turin (much cheaper): a room costs €{0}–{1} per month.",
         "تورينو (أرخص بكثير): غرفة من {0} إلى {1} يورو شهريًا."),
        ("living", "! milan", "والميزانية الشهرية الكاملة في ميلانو حوالي # يورو حسب تقدير بوكوني",
         "Milan: a full monthly budget of about €{0} (Bocconi estimate).",
         "ميلانو: الميزانية الشهرية الكاملة نحو {0} يورو (تقدير جامعة بوكوني)."),
        ("living", "turin", "تورينو أرخص بكتير: غرفة من # لـ #، أكل من # لـ #، مواصلات طلابية # يورو، يعني حوالي # لـ # يورو شهريا",
         "Turin: about €{5}–{6} per month (room €{0}–{1}, food €{2}–{3}, student transport €{4}).",
         "تورينو: من {5} إلى {6} يورو شهريًا تقريبًا (غرفة من {0} إلى {1}، طعام من {2} إلى {3}، مواصلات طلابية {4})."),
        ("work", "! during", "# ساعة أسبوعيا بحد أقصى # ساعة في السنة",
         "Students may work {0} hours per week, up to {1} hours per year.",
         "يمكن للطالب العمل {0} ساعة أسبوعيًا بحد أقصى {1} ساعة في السنة."),
        ("work", "after", "إقامة بحث عن عمل أو تأسيس مشروع لحد # شهر، بشرط تأمين صحي وإثبات مالي وسكن",
         "After graduation: a residence of up to {0} months to look for work or start a project, on condition of health insurance, proof of funds and accommodation.",
         "بعد التخرج: إقامة للبحث عن عمل أو تأسيس مشروع حتى {0} شهرًا، بشرط التأمين الصحي والإثبات المالي والسكن."),
        ("tuition", "! pub", "جامعة روما لا سابينزا # يورو في السنة",
         "Public, Sapienza University of Rome: €{0} per year (Egypt is in the first band).",
         "حكومي، جامعة روما لا سابينزا: {0} يورو سنويًا (مصر في الشريحة الأولى)."),
        ("tuition", "pub", "جامعة تورينو # يورو + # رسوم إقليمية",
         "Public, University of Turin: €{0} plus €{1} in regional fees.",
         "حكومي، جامعة تورينو: {0} يورو إضافة إلى {1} يورو رسومًا إقليمية."),
        ("tuition", "pub", "جامعة بولونيا من # لـ # يورو + # رسوم",
         "Public, University of Bologna: €{0}–{1} plus €{2} in fees (reduced non-EU list, if the family's income and property are outside Italy).",
         "حكومي، جامعة بولونيا: من {0} إلى {1} يورو إضافة إلى {2} يورو رسومًا (بشرط أن يكون دخل الأسرة وأملاكها خارج إيطاليا)."),
        ("tuition", "pub", "جامعة بادوفا من # لـ # يورو + رسوم إقليمية",
         "Public, University of Padua: €{0}–{1} plus regional fees.",
         "حكومي، جامعة بادوفا: من {0} إلى {1} يورو إضافة إلى رسوم إقليمية."),
        ("tuition", "pub eng", "بوليتكنيكو ميلانو لحد # يورو (طالب الماجستير الأجنبي بيدفع الحد الأقصى)",
         "Public, Politecnico di Milano: up to €{0} (international master's students pay the maximum).",
         "حكومي، بوليتكنيكو ميلانو: حتى {0} يورو (طالب الماجستير الأجنبي يدفع الحد الأقصى)."),
        ("tuition", "pub eng", "وبوليتكنيكو تورينو للمصريين من # لـ # يورو",
         "Public, Politecnico di Torino: €{0}–{1} for Egyptians (2025/2026 rules).",
         "حكومي، بوليتكنيكو تورينو: من {0} إلى {1} يورو للمصريين (لائحة 2025/2026)."),
        ("tuition", "pub eng biz", "(بيزنس / هندسة سنويا: # – # يورو للمصريين حسب الجامعة",
         "Public business or engineering overall: €{0}–{1} per year for Egyptians, depending on the university.",
         "إجمالي نطاق البيزنس والهندسة في الجامعات الحكومية: من {0} إلى {1} يورو سنويًا للمصريين حسب الجامعة."),
        ("tuition", "priv biz", "جامعة بوكوني في ميلانو (الأشهر في البيزنس) # يورو للبكالوريوس و # للماجستير في السنة الأولى",
         "Private, Bocconi University (Milan, best known for business): €{0} for a bachelor's and €{1} for a master's in the first year. Other large private universities vary by programme.",
         "خاص، جامعة بوكوني في ميلانو (الأشهر في البيزنس): {0} يورو للبكالوريوس و{1} يورو للماجستير في السنة الأولى. وباقي الجامعات الخاصة الكبيرة حسب البرنامج."),
        ("tuition", "med", "طب سنويا: نظام قومي جديد (قواعد)الدوليين بتتحدد",
         "Medicine: under a new national system whose rules for international students are still being set. The guide gives no separate medicine tuition figure for Italy.",
         "الطب: بنظام قومي جديد ما زالت قواعده للطلاب الدوليين تتحدد. ولا يذكر الدليل رقمًا منفصلًا لرسوم الطب في إيطاليا."),
    ),
    "المجر": (
        ("dates", "!", "ديبريسن لحد # مايو 2027. ELTE من # نوفمبر 2026 لـ # مايو 2027. سيملفايس طب لحد # مايو 2027. بيتش طب التقديم من # نوفمبر وآخر موعد # يونيو وآخر امتحان # يوليو 2027. كورفينوس قبول متدرج من أكتوبر بدون موعد نهائي",
         "September 2027 intake: Debrecen until {0} May 2027; ELTE {1} November 2026 to {2} May 2027; Semmelweis medicine until {3} May 2027; Pécs medicine from {4} November with a {5} June deadline and the last exam on {6} July 2027; Corvinus has rolling admission from October with no final deadline.",
         "دخول سبتمبر 2027: ديبريسن حتى {0} مايو 2027، وELTE من {1} نوفمبر 2026 إلى {2} مايو 2027، وطب سيملفايس حتى {3} مايو 2027، وطب بيتش من {4} نوفمبر وآخر موعد {5} يونيو وآخر امتحان {6} يوليو 2027، وكورفينوس قبول متدرج من أكتوبر بدون موعد نهائي."),
        ("dates", "", "دخول فبراير: BME من # أكتوبر لـ # نوفمبر، وديبريسن لحد # نوفمبر للبرامج التحضيرية والماجستير",
         "February intake: BME {0} October to {1} November; Debrecen until {2} November for preparatory and master's programmes.",
         "دخول فبراير: BME من {0} أكتوبر إلى {1} نوفمبر، وديبريسن حتى {2} نوفمبر للبرامج التحضيرية والماجستير."),
        ("admission", "!", "مفيش حد أدنى موحد معلن لمجموع الثانوية، وكل جامعة بتقرر: IBS بتطلب متوسط # % على الأقل، كورفينوس بدون حد أدنى، وبيتش للطب بتفضل درجات عالية في الكيمياء والبيولوجي",
         "There is no announced national minimum secondary-school score; each university decides. IBS asks for an average of at least {0}%, Corvinus has no minimum, and Pécs prefers high chemistry and biology grades for medicine.",
         "لا يوجد حد أدنى وطني موحد معلن لمجموع الثانوية، وكل جامعة تقرر شروطها: IBS تطلب متوسط {0}% على الأقل، وكورفينوس بدون حد أدنى، وجامعة بيتش تفضّل للطب درجات عالية في الكيمياء والأحياء."),
        ("admission", "", "والقبول بالإنجليزي مباشر بدون سنة تحضيرية",
         "Admission to English-taught programmes is direct, without a preparatory year.",
         "القبول في البرامج الإنجليزية مباشر بدون سنة تحضيرية."),
        ("admission", "med", "سيملفايس امتحان أونلاين في البيولوجي الطبي والكيمياء الطبية والإنجليزي ثم مقابلة (النتيجة خلال أسبوعين)، وديبريسن بيولوجي إجباري + كيمياء أو فيزياء",
         "Medicine has an entrance exam. Semmelweis: online exam in medical biology, medical chemistry and English, then an interview (result within two weeks). Debrecen: compulsory biology plus chemistry or physics, written and oral.",
         "الطب بامتحان قبول. سيملفايس: امتحان إلكتروني في الأحياء الطبية والكيمياء الطبية والإنجليزية ثم مقابلة (النتيجة خلال أسبوعين). ديبريسن: الأحياء إلزامية مع الكيمياء أو الفيزياء، تحريري وشفهي."),
        ("admission", "prep", "هندسة تحضيرية في BME بدون امتحان، تحضيري كورفينوس # يورو للفصل أو # للفصلين، تأسيسي IBS # + # يورو",
         "Optional preparatory programmes: pre-engineering at BME without an exam; Corvinus €{0} for one semester or €{1} for two; IBS foundation €{2} + €{3}.",
         "برامج تحضيرية اختيارية: هندسة تحضيرية في BME بدون امتحان، وتحضيري كورفينوس {0} يورو للفصل أو {1} للفصلين، وتأسيسي IBS ‏{2} + {3} يورو."),
        ("masters", "!", "المطلوب B2: BME بتقبل IELTS",
         "The guide does not state which prior degree or grades a master's in Hungary requires.",
         "لا يذكر الدليل المؤهل السابق أو المعدل المطلوب للقبول في الماجستير في المجر."),
        ("language masters", "!", "المطلوب B2: BME بتقبل IELTS # أو ELTE، TOEFL # وكورفينوس IBS # IELTS، IELTS # للبكالوريوس و # للماجستير",
         "English at B2 level. BME accepts IELTS {0} or TOEFL {1}; ELTE and Corvinus ask for IELTS {2}; IBS asks for IELTS {3} for a bachelor's and {4} for a master's.",
         "الإنجليزية بمستوى B2. تقبل BME ‏IELTS {0} أو TOEFL {1}، وتطلب ELTE وكورفينوس IELTS {2}، وتطلب IBS ‏IELTS {3} للبكالوريوس و{4} للماجستير."),
        ("language", "", "جامعات كتير بتقبل بديل للشهادة: سيملفايس وبيتش بيختبروا الإنجليزي في امتحان القبول والمقابلة، وسيجد بامتحان داخلي",
         "Many universities accept an alternative to a certificate: Semmelweis and Pécs test English in the entrance exam and interview, and Szeged has an internal test.",
         "جامعات كثيرة تقبل بديلًا للشهادة: سيملفايس وبيتش تختبران الإنجليزية في امتحان القبول والمقابلة، وسيجد بامتحان داخلي."),
        ("documents visa", "!", "استمارة التأشيرة وملحقها، جواز، صورة، خطاب القبول، شهادة لغة، إثبات دفع المصاريف أو رسوم التسجيل، عنوان سكن حقيقي في المجر، تذكرة عودة أو إثبات القدرة على شرائها، سيرة ذاتية، خطاب دوافع، وكل الأوراق مترجمة إنجليزي أو مجري",
         "Visa form and its annex; passport; photo; admission letter; language certificate; proof of paid tuition or registration fees; a real accommodation address in Hungary; return ticket or proof you can afford one; CV; and motivation letter. All documents must be translated into English or Hungarian.",
         "استمارة التأشيرة وملحقها، جواز السفر، صورة، خطاب القبول، شهادة لغة، إثبات دفع الرسوم الدراسية أو رسوم التسجيل، عنوان سكن حقيقي في المجر، تذكرة عودة أو إثبات القدرة على شرائها، سيرة ذاتية، وخطاب دوافع. وكل الأوراق مترجمة إلى الإنجليزية أو المجرية."),
        ("documents", "", "تصديق قنصلية الخارجية المصرية ثم موعد في السفارة للتصديق على الأوراق",
         "Under current instructions, documents need Egyptian Foreign Ministry consular authentication, then an embassy appointment for legalisation.",
         "حسب التعليمات الحالية يلزم تصديق قنصلية الخارجية المصرية ثم موعد في السفارة للتصديق على الأوراق."),
        ("documents", "", "موافقة الوالدين موثقة (VFS بتطلب توقيع الوالدين الاتنين",
         "Minors: notarized consent signed by both parents.",
         "القاصر: موافقة موثقة موقعة من الوالدين معًا."),
        ("visa residence", "! fee", "التقديم عبر VFS Global بموعد ~ الرسوم # يورو",
         "Residence permit for study with a D visa: apply through VFS Global by appointment. The fee is €{0}.",
         "تصريح إقامة للدراسة مع تأشيرة D: التقديم عبر VFS Global بموعد، والرسوم {0} يورو."),
        ("visa", "time", "تصريح الإقامة رسميا # يوم إداري + قرار خلال # يوم، والجامعات بتقول عمليا من # لـ # أسابيع",
         "Officially {0} administrative days plus a decision within {1} days; universities say {2}–{3} weeks in practice.",
         "رسميًا {0} يومًا إداريًا ثم قرار خلال {1} يومًا، وتقول الجامعات إنها عمليًا من {2} إلى {3} أسابيع."),
        ("visa", "", "التظلم من الرفض خلال # أيام للسفارة",
         "A refusal can be appealed to the embassy within {0} days.",
         "يمكن التظلم من الرفض لدى السفارة خلال {0} أيام."),
        ("funds visa documents", "!", "الإثبات المالي: مفيش مبلغ رسمي معلن. بيتقبل: شهادة بنكية باسم الطالب، أو إقرار كفالة موثق من ولي الأمر مع إثبات القرابة وقدرته المالية، أو مستندات دخل منتظم. بعض الجامعات بتنصح بإثبات حوالي # يورو للسنة، وكشف حساب # شهور",
         "Proof of funds: no official amount is announced. Accepted: a bank certificate in the student's name, a notarized parental sponsorship with proof of kinship and means, or evidence of regular income. Some universities advise showing about €{0} for the year with a {1}-month bank statement.",
         "إثبات القدرة المالية: لا يوجد مبلغ رسمي معلن. يُقبل: شهادة بنكية باسم الطالب، أو إقرار كفالة موثق من ولي الأمر مع إثبات القرابة وقدرته المالية، أو مستندات دخل منتظم. وتنصح بعض الجامعات بإثبات نحو {0} يورو للسنة وكشف حساب {1} أشهر."),
        ("insurance visa documents", "!", "الهيئة بتقبل تأمين اجتماعي مجري أو خطة خاصة أو إثبات القدرة على تحمل العلاج. خطة خاصة حوالي # يورو سنويا، وديبريسن بتدمجه في المصاريف",
         "Health insurance: the authority accepts Hungarian social insurance, a private plan, or proof you can pay for treatment. A private plan is about €{0} per year; Debrecen includes insurance in its tuition.",
         "التأمين الصحي: تقبل الهيئة التأمين الاجتماعي المجري أو خطة خاصة أو إثبات القدرة على تحمل تكاليف العلاج. الخطة الخاصة نحو {0} يورو سنويًا، وتدمجه جامعة ديبريسن في رسومها."),
        ("insurance", "", "بعض الجامعات بتتيح بطاقة التأمين الحكومي (TAJ",
         "Some universities offer the public insurance card (TAJ) for a monthly contribution.",
         "بعض الجامعات تتيح بطاقة التأمين الحكومي (TAJ) مقابل مساهمة شهرية."),
        ("residence", "!", "التصريح من سنة لـ # سنين وما يتجاوزش صلاحية الجواز، وبيسقط لو ما دخلش المجر خلال # شهور من إصداره",
         "The study residence permit is applied for from Cairo with the D visa. It lasts one to {0} years, cannot exceed the passport's validity, and lapses if you do not enter Hungary within {1} months of issue.",
         "تصريح الإقامة للدراسة يُطلب من القاهرة مع تأشيرة D. مدته من سنة إلى {0} سنوات ولا يتجاوز صلاحية الجواز، ويسقط إذا لم يدخل الطالب المجر خلال {1} أشهر من إصداره."),
        ("residence", "", None,
         "The guide does not describe a separate residence application after arrival in Hungary.",
         "لا يذكر الدليل طلب إقامة منفصلًا بعد الوصول إلى المجر."),
        ("housing", "!", "تقدير كورفينوس: سكن جامعي من # لـ # يورو، شقة من # لـ #",
         "Corvinus estimate: student residence €{0}–{1}, flat €{2}–{3} per month.",
         "تقدير جامعة كورفينوس: سكن جامعي من {0} إلى {1} يورو، وشقة من {2} إلى {3} يورو شهريًا."),
        ("housing", "budapest", "إيجار الشقة في بودابست من # لـ # يورو",
         "Budapest: ELTE estimates flat rent at €{0}–{1}.",
         "بودابست: تقدّر جامعة ELTE إيجار الشقة من {0} إلى {1} يورو."),
        ("housing", "pecs", "بيتش: سكن جامعي من # لـ # يورو، وشقة مشتركة من حوالي # يورو",
         "Pécs: student residence €{0}–{1}; a shared flat from about €{2}. University cities such as Debrecen, Szeged and Pécs are clearly cheaper than Budapest.",
         "بيتش: سكن جامعي من {0} إلى {1} يورو، وشقة مشتركة من نحو {2} يورو. والمدن الجامعية (ديبريسن وسيجد وبيتش) أرخص من بودابست بشكل ملحوظ."),
        ("housing", "", "الملاك بيطلبوا شهرين إيجار مقدم",
         "Landlords ask for two months' rent in advance.",
         "يطلب الملاك إيجار شهرين مقدمًا."),
        ("living", "!", "شقة من # لـ #، أكل ومصاريف من # لـ #، يعني من # لـ # يورو شهريا",
         "Corvinus estimates €{4}–{5} per month in total, including food and other expenses of €{2}–{3}.",
         "تقدّر جامعة كورفينوس الإجمالي من {4} إلى {5} يورو شهريًا، منها طعام ومصاريف من {2} إلى {3} يورو."),
        ("work", "! during", "# ساعة أسبوعيا أثناء الدراسة، ودوام كامل لحد # يوم في السنة خارج فترة الدراسة، بكارنيه طالب ساري",
         "Students may work {0} hours per week during the study period, and full-time for up to {1} days per year outside it, with a valid student card.",
         "يمكن للطالب العمل {0} ساعة أسبوعيًا أثناء فترة الدراسة، ودوامًا كاملًا حتى {1} يومًا في السنة خارجها، ببطاقة طالب سارية."),
        ("work", "after", "إقامة بحث عن عمل أو تأسيس مشروع # شهور كحد أقصى، غير قابلة للتمديد، والتقديم من داخل المجر قبل انتهاء الإقامة بـ # يوم",
         "After graduation: a residence of up to {0} months to look for work or start a business, non-extendable. Apply from inside Hungary at least {1} days before the current permit expires.",
         "بعد التخرج: إقامة للبحث عن عمل أو تأسيس مشروع {0} أشهر كحد أقصى وغير قابلة للتمديد، ويكون التقديم من داخل المجر قبل انتهاء الإقامة بـ{1} يومًا على الأقل."),
        ("tuition", "! pub biz eng cs", "جامعة ديبريسن: بيزنس وهندسة وعلوم حاسب # دولار في السنة (مدني وميكاترونكس #)، ماجستير #",
         "Public, Debrecen: business, engineering and computer science US${0} per year (civil and mechatronics US${1}); master's US${2}.",
         "حكومي، ديبريسن: البيزنس والهندسة وعلوم الحاسب {0} دولار سنويًا (المدني والميكاترونكس {1})، والماجستير {2} دولار."),
        ("tuition", "pub med dent pharm", "ماجستير #، طب #، أسنان #، صيدلة #، مع رسوم تقديم # وامتحان # دولار",
         "Public, Debrecen: medicine US${1}, dentistry US${2}, pharmacy US${3} per year, plus a US${4} application fee and US${5} exam fee. Health insurance is included.",
         "حكومي، ديبريسن: الطب {1} دولار، والأسنان {2}، والصيدلة {3} دولار سنويًا، إضافة إلى {4} دولارًا رسوم تقديم و{5} دولارًا للامتحان. والتأمين الصحي مشمول."),
        ("tuition", "pub bach med dent", "جامعة سيجد (2025 / 2026): بكالوريوس من # لـ # يورو للفصل، طب # وأسنان # للفصل",
         "Public, Szeged (2025/2026): bachelor's €{0}–{1}, medicine €{2}, dentistry €{3}, all per semester.",
         "حكومي، سيجد (2025/2026): البكالوريوس من {0} إلى {1} يورو، والطب {2}، والأسنان {3} يورو، وكلها للفصل الواحد."),
        ("tuition", "pub biz med dent pharm", "جامعة بيتش: بيزنس # يورو للفصل، طب # وأسنان # دولار في السنة، صيدلة # يورو",
         "Public, Pécs: business €{0} per semester; medicine US${1} and dentistry US${2} per year; pharmacy €{3}.",
         "حكومي، بيتش: البيزنس {0} يورو للفصل، والطب {1} والأسنان {2} دولار سنويًا، والصيدلة {3} يورو."),
        ("tuition", "pub eng", "جامعة بودابست التقنية (BME): هندسة # يورو للفصل، ماجستير من # لـ #",
         "Public, BME (Budapest): engineering €{0} per semester; master's €{1}–{2}.",
         "حكومي، جامعة بودابست التقنية (BME): الهندسة {0} يورو للفصل، والماجستير من {1} إلى {2} يورو."),
        ("tuition", "pub biz hum", "جامعة ELTE: آداب # للفصل، يورو بيزنس # للفصل",
         "Public, ELTE: humanities €{0} and business €{1} per semester.",
         "حكومي، ELTE: الآداب {0} يورو والبيزنس {1} يورو للفصل."),
        ("tuition", "pub biz", "كورفينوس (الأقوى في البيزنس): من # لـ # يورو في السنة للبكالوريوس ومن # لـ # للماجستير",
         "Public, Corvinus (strongest in business): €{0}–{1} per year for a bachelor's and €{2}–{3} for a master's.",
         "حكومي، كورفينوس (الأقوى في البيزنس): من {0} إلى {1} يورو سنويًا للبكالوريوس، ومن {2} إلى {3} للماجستير."),
        ("tuition", "pub med dent pharm", "سيملفايس (الأشهر في الطب:) # للفصل للطب والأسنان، دولار # للصيدلة، مع # دولار رسوم تقديم و # دولار عربون",
         "Public, Semmelweis (best known for medicine): US${0} per semester for medicine and dentistry, US${1} for pharmacy, plus a US${2} application fee and a US${3} deposit deducted from tuition.",
         "حكومي، سيملفايس (الأشهر في الطب): {0} دولار للفصل للطب والأسنان، و{1} للصيدلة، إضافة إلى {2} دولار رسوم تقديم و{3} دولار عربونًا يُخصم من الرسوم."),
        ("tuition", "priv biz", "كلية IBS بودابست # يورو للفصل (بكالوريوس # فصول بشهادة من جامعة بريطانية) و #، للماجستير + # يورو رسوم تسجيل مرة واحدة لغير الأوروبي، ولازم دفع السنة كاملة (# يورو) قبل خطاب القبول",
         "Private, IBS Budapest: €{0} per semester for a bachelor's ({1} semesters, UK degree) and €{2} for a master's, plus a one-time €{3} registration fee for non-EU students. The full year (€{4}) is due before the admission letter.",
         "خاص، IBS بودابست: {0} يورو للفصل للبكالوريوس ({1} فصول بشهادة من جامعة بريطانية) و{2} للماجستير، إضافة إلى {3} يورو رسوم تسجيل لمرة واحدة لغير الأوروبي. ويلزم دفع السنة كاملة ({4} يورو) قبل خطاب القبول."),
    ),
    "بولندا": (
        ("dates", "!", "جامعة وارسو: التسجيل من # يونيو لـ # يوليو، النتائج # يوليو، الأوراق # لـ # يوليو. كوزمينسكي: دفعة أولى من مارس لمايو ودفعة تانية من مايو لمنتصف يوليو",
         "On the 2026 pattern: University of Warsaw registration {0} June to {1} July, results {2} July, documents {3} to {4} July. Kozminski: first round March to May, second round May to mid-July.",
         "حسب نمط 2026: جامعة وارسو التسجيل من {0} يونيو إلى {1} يوليو، والنتائج {2} يوليو، والأوراق من {3} إلى {4} يوليو. كوزمينسكي: دفعة أولى من مارس إلى مايو، وثانية من مايو إلى منتصف يوليو."),
        ("dates", "", "الطب: جلسات امتحان من مارس لأوائل يوليو. دخول فبراير متاح في الخاص (Vistula لحد # يناير). العام الدراسي بيبدأ أكتوبر",
         "Medicine exam sessions run from March to early July. A February intake is available at private universities (Vistula until {0} January). The academic year starts in October.",
         "جلسات امتحان الطب من مارس إلى أوائل يوليو. ودخول فبراير متاح في الجامعات الخاصة (Vistula حتى {0} يناير). ويبدأ العام الدراسي في أكتوبر."),
        ("admission", "!", "من يوليو 2025 هيئة NAWA هي اللي بتصدر بيان الاعتراف مجانا بنظام إلكتروني (ترجمة إنجليزية بدون توثيق في المرحلة دي",
         "Recognition of the Egyptian secondary certificate: since July 2025 NAWA issues a \"recognition statement\" free of charge through an online system. At this stage an English translation is enough, without authentication; minors need a parental declaration.",
         "الاعتراف بالثانوية المصرية: منذ يوليو 2025 تصدر هيئة NAWA «بيان الاعتراف» مجانًا بنظام إلكتروني. تكفي في هذه المرحلة ترجمة إنجليزية بدون توثيق، مع إقرار من ولي الأمر للقاصر."),
        ("admission", "", "والجامعات بتقول إنه بياخد حوالي # يوم، والتوثيق الكامل والترجمة المحلفة بيتطلبوا وقت التسجيل",
         "Universities say it takes about {0} days. Full authentication and a sworn translation are required at enrolment.",
         "تقول الجامعات إنه يستغرق نحو {0} يومًا، ويُطلب التوثيق الكامل والترجمة المحلفة وقت التسجيل."),
        ("admission", "med", "وارسو الطبية # سؤال (بيولوجي وكيمياء واتخاذ قرار) في # دقيقة بنتيجة خلال # يوم عمل، وياجيلونيان # سؤال في # دقيقة",
         "Medicine has an online entrance exam. Medical University of Warsaw: {0} questions (biology, chemistry, decision-making) in {1} minutes, result within {2} working days. Jagiellonian: {3} questions in {4} minutes.",
         "الطب بامتحان قبول إلكتروني. جامعة وارسو الطبية: {0} سؤالًا (أحياء وكيمياء واتخاذ قرار) في {1} دقيقة والنتيجة خلال {2} يوم عمل. ياجيلونيان: {3} سؤال في {4} دقيقة."),
        ("admission", "", "رسوم التقديم من # زلوتي (الحكومي والخاص) لـ # يورو (Vistula",
         "Application fees range from PLN {0} to €{1} (Vistula).",
         "رسوم التقديم من {0} زلوتي إلى {1} يورو (Vistula)."),
        ("admission", "", None,
         "The Poland section does not state a national minimum secondary-school score.",
         "لا يذكر قسم بولندا حدًا أدنى وطنيًا لمجموع الثانوية."),
        ("masters", "!", "B2 إنجليزي: جامعة وارسو بتقبل IELTS",
         "The guide does not state which prior degree or grades a master's in Poland requires.",
         "لا يذكر الدليل المؤهل السابق أو المعدل المطلوب للقبول في الماجستير في بولندا."),
        ("language masters", "!", "B2 إنجليزي: جامعة وارسو بتقبل IELTS # أو TOEFL # أو FCE، كوزمينسكي وياجيلونيان (طب) IELTS # أو TOEFL #، و Vistula و WSB عندهم امتحان إنجليزي داخلي بديل",
         "English at B2 level. University of Warsaw accepts IELTS {0}, TOEFL {1} or FCE; Kozminski and Jagiellonian (medicine) ask for IELTS {2} or TOEFL {3}; Vistula and WSB offer an internal English test instead.",
         "الإنجليزية بمستوى B2. تقبل جامعة وارسو IELTS {0} أو TOEFL {1} أو FCE، وتطلب كوزمينسكي وياجيلونيان (للطب) IELTS {2} أو TOEFL {3}، ولدى Vistula وWSB امتحان إنجليزي داخلي بديل."),
        ("documents visa", "!", "استمارة e-Konsulat، صورة، جواز ساري # شهور بعد السفر ~ حجز عودة أو إقرار بشرائه",
         "e-Konsulat form; photo; passport valid {0} months after travel with two blank pages; return booking or a declaration to buy one; and proof of accommodation.",
         "استمارة e-Konsulat، صورة، جواز سفر ساري {0} أشهر بعد السفر وبه صفحتان فارغتان، حجز عودة أو إقرار بشرائه، وإثبات سكن."),
        ("documents visa", "", "إثبات مالي، خطاب القبول الأصلي (الصور مش مقبولة)، إثبات دفع المصاريف، شهادة لغة الدراسة، شهادة سجل المسافرين من المجمع لآخر # سنين للمسافر لأول مرة، وقرار الاعتراف بالشهادة، والأوراق العربية مترجمة",
         "Proof of funds; the original admission letter (copies are not accepted); proof of paid tuition; certificate in the language of study; a travel-history certificate for the last {0} years for first-time travellers; and the certificate recognition decision. Arabic documents must be translated.",
         "إثبات مالي، خطاب القبول الأصلي (لا تُقبل الصور)، إثبات دفع الرسوم، شهادة لغة الدراسة، شهادة سجل المسافرين لآخر {0} سنوات للمسافر لأول مرة، وقرار الاعتراف بالشهادة. والأوراق العربية مترجمة."),
        ("documents", "", "موافقة الوالدين موثقة + صور جوازاتهم + شهادة الميلاد",
         "Minors: notarized parental consent, copies of the parents' passports, and a birth certificate.",
         "القاصر: موافقة الوالدين موثقة وصور جوازيهما وشهادة الميلاد."),
        ("visa", "! fee", "الرسوم # دولار كاش غير مستردة. القرار خلال # يوم ولحد #، والتظلم خلال # يوم",
         "National D visa: apply at the Polish embassy in Zamalek with an e-Konsulat appointment. The fee is US${0} in cash, non-refundable. A decision takes {1} days and up to {2}; appeals must be filed within {3} days.",
         "تأشيرة وطنية D: التقديم في السفارة البولندية بالزمالك بموعد من نظام e-Konsulat، والرسوم {0} دولارًا نقدًا غير مستردة. القرار خلال {1} يومًا وحتى {2}، والتظلم خلال {3} يومًا."),
        ("visa", "", "السفارة ما بتتعاملش مع وسطاء",
         "The embassy does not deal with visa intermediaries.",
         "لا تتعامل السفارة مع وسطاء التأشيرات."),
        ("funds visa documents", "!", "# زلوتي لكل يوم إقامة + # زلوتي لو مفيش تذكرة عودة. المقبول: شهادة حد ائتماني لبطاقة، أو شهادة من حساب في بولندا أو دولة شنجن. كشوف البنوك المصرية مش مقبولة",
         "Proof of funds: PLN {0} for each day of stay, plus PLN {1} if you have no return ticket. Accepted: a card credit-limit certificate, or a certificate from an account in Poland or a Schengen country. Egyptian bank statements are not accepted.",
         "إثبات القدرة المالية: {0} زلوتي لكل يوم إقامة، إضافة إلى {1} زلوتي إذا لم توجد تذكرة عودة. يُقبل: شهادة حد ائتماني لبطاقة، أو شهادة من حساب في بولندا أو دولة شنغن. ولا تُقبل كشوف البنوك المصرية."),
        ("insurance visa documents", "!", "تأمين سفر # يورو ساري في شنجن من شركة على قائمة الخارجية البولندية",
         "Required: travel insurance of €{0}, valid in Schengen, from a company on the Polish Foreign Ministry's list.",
         "مطلوب: تأمين سفر بقيمة {0} يورو ساري في شنغن من شركة على قائمة الخارجية البولندية."),
        ("insurance", "", "التأمين الطوعي الحكومي حوالي # زلوتي شهريا",
         "Voluntary public insurance in Poland costs about PLN {0} per month.",
         "التأمين الحكومي الطوعي في بولندا نحو {0} زلوتي شهريًا."),
        ("residence", "", "التأشيرة من القاهرة (تأشيرة وطنية D) • التقديم في السفارة",
         "Before travel you need a national D visa from the Polish embassy in Cairo; the residence card is a separate step after arrival.",
         "قبل السفر تلزم تأشيرة وطنية D من السفارة البولندية في القاهرة، أما بطاقة الإقامة فخطوة منفصلة بعد الوصول."),
        ("residence", "!", "بطاقة إقامة مؤقتة (أول تصريح # شهر) بإثبات # زلوتي شهريا + الإيجار + # للعودة، رسوم # زلوتي + # للبطاقة، وتأمين",
         "After arrival, apply for a temporary residence card (the first permit lasts {0} months). You need proof of PLN {1} per month plus rent plus PLN {2} for the return trip, and insurance. The fees are PLN {3} plus PLN {4} for the card.",
         "بعد الوصول تُطلب بطاقة إقامة مؤقتة (أول تصريح {0} شهرًا) بإثبات {1} زلوتي شهريًا إضافة إلى الإيجار و{2} زلوتي للعودة، مع تأمين. والرسوم {3} زلوتي إضافة إلى {4} زلوتي للبطاقة."),
        ("residence", "", "الجامعة لازم تكون معتمدة لقبول الأجانب",
         "The university must be approved to admit foreigners; public universities are approved automatically.",
         "يجب أن تكون الجامعة معتمدة لقبول الأجانب، والجامعات الحكومية معتمدة تلقائيًا."),
        ("housing", "!", "الميزانية الرسمية للطالب من # لـ # زلوتي شهريا (حوالي # لـ # يورو): سكن جامعي من # لـ #",
         "Student residence: PLN {4}–{5} per month in the official student budget.",
         "السكن الجامعي: من {4} إلى {5} زلوتي شهريًا في الميزانية الرسمية للطالب."),
        ("housing", "warsaw", "الواقع في وارسو أعلى: سكن جامعي من # لـ # زلوتي، غرفة في شقة مشتركة من # لـ #",
         "Warsaw is higher in practice: student residence PLN {0}–{1}; a room in a shared flat PLN {2}–{3}.",
         "وارسو أعلى في الواقع: سكن جامعي من {0} إلى {1} زلوتي، وغرفة في شقة مشتركة من {2} إلى {3} زلوتي."),
        ("housing", "krakow", "كراكوف: غرفة من # لـ #",
         "Kraków: a room costs PLN {0}–{1}.",
         "كراكوف: غرفة من {0} إلى {1} زلوتي."),
        ("housing", "wroclaw", "فروتسواف: سكن جامعي من # لـ #، غرفة من # لـ #",
         "Wrocław: student residence PLN {0}–{1}; a room PLN {2}–{3}.",
         "فروتسواف: سكن جامعي من {0} إلى {1} زلوتي، وغرفة من {2} إلى {3} زلوتي."),
        ("housing", "gdansk", "جدانسك: سكن جامعي من # لـ #",
         "Gdańsk: student residence PLN {0}–{1}.",
         "جدانسك: سكن جامعي من {0} إلى {1} زلوتي."),
        ("living", "!", "الميزانية الرسمية للطالب من # لـ # زلوتي شهريا (حوالي # لـ # يورو): سكن جامعي من # لـ #، أكل من # لـ #، مواصلات # لـ #، تأمين # لـ #",
         "Official student budget: PLN {0}–{1} per month (about €{2}–{3}), made up of residence PLN {4}–{5}, food PLN {6}–{7}, transport PLN {8}–{9} and insurance PLN {10}–{11}.",
         "الميزانية الرسمية للطالب: من {0} إلى {1} زلوتي شهريًا (نحو {2} إلى {3} يورو)، وتشمل السكن الجامعي من {4} إلى {5}، والطعام من {6} إلى {7}، والمواصلات من {8} إلى {9}، والتأمين من {10} إلى {11} زلوتي."),
        ("living", "warsaw", "وميزانية كاملة من # لـ # زلوتي حسب تقدير إحدى الجامعات",
         "Warsaw is higher in practice: a full budget of PLN {0}–{1} per month (one university's estimate).",
         "وارسو أعلى في الواقع: ميزانية كاملة من {0} إلى {1} زلوتي شهريًا (تقدير إحدى الجامعات)."),
        ("living", "krakow", "كراكوف: غرفة من # لـ # وميزانية من # لـ #",
         "Kraków: a budget of PLN {2}–{3} per month.",
         "كراكوف: ميزانية من {2} إلى {3} زلوتي شهريًا."),
        ("work", "! during", "الطالب المنتظم على تأشيرة طالب أو إقامة طالب مش محتاج تصريح عمل خالص، وبيقدر يشتغل حتى أثناء انتظار تصريح الإقامة، ومفيش حد رسمي للساعات",
         "A full-time student on a student visa or student residence needs no work permit, can work even while waiting for the residence permit, and has no official limit on hours.",
         "الطالب المنتظم بتأشيرة أو إقامة طالب لا يحتاج تصريح عمل، ويمكنه العمل حتى أثناء انتظار تصريح الإقامة، ولا يوجد حد رسمي للساعات."),
        ("work", "after", "إقامة مؤقتة # شهور للبحث عن عمل أو تأسيس مشروع (مرة واحدة)، وخريج الدراسة المنتظمة مش محتاج تصريح عمل",
         "After graduation: a one-time {0}-month temporary residence to look for work or start a business. Graduates of full-time study do not need a work permit.",
         "بعد التخرج: إقامة مؤقتة {0} أشهر للبحث عن عمل أو تأسيس مشروع (مرة واحدة)، ولا يحتاج خريج الدراسة المنتظمة تصريح عمل."),
        ("tuition", "! pub", "المتوسط الرسمي للبرامج الإنجليزية حوالي # يورو في السنة، والنطاق العام من # لـ #",
         "Public universities: the official average for English programmes is about €{0} per year, with a general range of €{1}–{2}.",
         "الجامعات الحكومية: المتوسط الرسمي للبرامج الإنجليزية نحو {0} يورو سنويًا، والنطاق العام من {1} إلى {2} يورو."),
        ("tuition", "pub biz cs hum", "جامعة وارسو: بيزنس وإدارة #، بيزنس دولي #، علوم بيانات #، علاقات دولية #، آثار #",
         "Public, University of Warsaw: business and management €{0}, international business €{1}, data science €{2}, international relations €{3}, archaeology €{4}.",
         "حكومي، جامعة وارسو: البيزنس والإدارة {0} يورو، والبيزنس الدولي {1}، وعلوم البيانات {2}، والعلاقات الدولية {3}، والآثار {4}."),
        ("tuition", "pub eng cs arch", "جامعة وارسو التقنية (قرار 2026 / 2027): علوم حاسب # للبكالوريوس و # للماجستير، هندسة كهربية #، عمارة #",
         "Public, Warsaw University of Technology (2026/2027): computer science €{0} for a bachelor's and €{1} for a master's, electrical engineering €{2}, architecture €{3}.",
         "حكومي، جامعة وارسو التقنية (2026/2027): علوم الحاسب {0} يورو للبكالوريوس و{1} للماجستير، والهندسة الكهربية {2}، والعمارة {3}."),
        ("tuition", "pub med dent", "جامعة وارسو الطبية # يورو في السنة (# سنين) وأسنان # (# سنين) + # يورو رسوم تأكيد بتتخصم",
         "Public, Medical University of Warsaw: medicine €{0} per year ({1} years) and dentistry €{2} ({3} years), plus a €{4} confirmation fee that is deducted later.",
         "حكومي، جامعة وارسو الطبية: الطب {0} يورو سنويًا ({1} سنوات)، والأسنان {2} ({3} سنوات)، إضافة إلى {4} يورو رسوم تأكيد تُخصم لاحقًا."),
        ("tuition", "pub med dent", "وجامعة ياجيلونيان في كراكوف # للطب و # للأسنان",
         "Public, Jagiellonian University (Kraków): medicine €{0} and dentistry €{1}.",
         "حكومي، جامعة ياجيلونيان (كراكوف): الطب {0} يورو والأسنان {1} يورو."),
        ("tuition", "priv biz", "كوزمينسكي في وارسو (الأقوى في البيزنس) # للفصل في السنة الأولى وبتزيد كل سنة، زلوتي",
         "Private, Kozminski (Warsaw, strongest in business): PLN {0} per semester in the first year, rising each year.",
         "خاص، كوزمينسكي (وارسو، الأقوى في البيزنس): {0} زلوتي للفصل في السنة الأولى وتزيد كل سنة."),
        ("tuition", "priv", "Civitas حوالي # في السنة، زلوتي Vistula # يورو في السنة + # تسجيل، يورو WSB Merito حوالي # يورو في السنة",
         "Private, per year: Civitas about PLN {0}; Vistula €{1} plus €{2} registration; WSB Merito about €{3}.",
         "خاص، سنويًا: Civitas نحو {0} زلوتي، وVistula ‏{1} يورو إضافة إلى {2} يورو تسجيل، وWSB Merito نحو {3} يورو."),
        ("tuition", "priv", "الخاص بيطلب دفع سنة أو فصل كامل قبل خطاب القبول وبيرده لو التأشيرة اترفضت",
         "Private universities ask for a full year or semester before issuing the admission letter, and refund it if the visa is refused.",
         "تطلب الجامعات الخاصة دفع سنة أو فصل كامل قبل خطاب القبول، وترده إذا رُفضت التأشيرة."),
    ),
    "تركيا": (
        ("dates", "!", "جامعة إسطنبول تقديم الرغبات # لـ # يوليو، نتائج # أغسطس، خطابات القبول # و # أغسطس، امتحانات اللغة # و # سبتمبر. الخاص: على مدار السنة لحد أغسطس، وبعضها دخول ربيعي",
         "On the 2026 pattern: Istanbul University (public) takes preferences {0} to {1} July, results {2} August, admission letters {3} and {4} August, language exams {5} and {6} September. Private universities accept applications all year until August, and some have a spring intake.",
         "حسب نمط 2026: جامعة إسطنبول (حكومية) تقديم الرغبات من {0} إلى {1} يوليو، والنتائج {2} أغسطس، وخطابات القبول {3} و{4} أغسطس، وامتحانات اللغة {5} و{6} سبتمبر. والجامعات الخاصة تقبل على مدار السنة حتى أغسطس، ولبعضها دخول ربيعي."),
        ("admission", "!", "كل جامعة بتحدد شروطها وبتقبل YÖS-TR أو YÖS الخاص بها أو SAT أو مجموع الثانوية مباشرة",
         "There is no central application. Each university sets its own conditions and may accept the YÖS-TR exam, its own YÖS exam, the SAT, or the secondary-school score directly.",
         "لا يوجد تقديم مركزي. كل جامعة تحدد شروطها، وقد تقبل امتحان YÖS-TR أو امتحان YÖS الخاص بها أو SAT أو مجموع الثانوية مباشرة."),
        ("admission", "", "# من # كحد أدنى، والثانوية العربية # من # علمي و # أدبي في بعض الجامعات",
         "Published example of score minimums at some universities: {0} out of {1}; for Arab secondary certificates, {2} out of {3} (science) and {4} (literary).",
         "مثال معلن للحد الأدنى في بعض الجامعات: {0} من {1}، وللثانوية العربية {2} من {3} للعلمي و{4} للأدبي."),
        ("admission", "", "# سؤال قدرات ورياضيات في # دقيقة، بيتعقد في القاهرة، رسومه # ليرة، والنتيجة صالحة سنتين",
         "YÖS-TR exam: {0} aptitude and maths questions in {1} minutes, held in Cairo, fee {2} Turkish lira, result valid for two years.",
         "امتحان YÖS-TR: ‏{0} سؤال قدرات ورياضيات في {1} دقيقة، يُعقد في القاهرة، ورسومه {2} ليرة تركية، والنتيجة صالحة سنتين."),
        ("admission", "", "في الربيع (التقديم يناير وفبراير) والخريف (التقديم يوليو وأغسطس",
         "It is held in spring (apply January–February) and autumn (apply July–August).",
         "يُعقد في الربيع (التقديم يناير وفبراير) وفي الخريف (التقديم يوليو وأغسطس)."),
        ("admission", "", "للتسجيل لازم شهادة معادلة (Denklik",
         "Enrolment requires an equivalency certificate (Denklik) from the Turkish embassy's education attaché or the online system.",
         "يلزم للتسجيل شهادة معادلة (Denklik) من الملحقية التعليمية في السفارة التركية أو بالنظام الإلكتروني."),
        ("masters", "!", "كل جامعة بتحدد شروطها وبتقبل YÖS-TR",
         "The guide does not state which prior degree or grades a master's in Turkey requires.",
         "لا يذكر الدليل المؤهل السابق أو المعدل المطلوب للقبول في الماجستير في تركيا."),
        ("language admission", "!", "كل جامعة بتعمل امتحان إنجليزي أو تركي داخلي في سبتمبر، واللي ما ينجحش بيدخل سنة تحضيرية (Hazırlık) بمصاريف كاملة في الخاص",
         "Language: each university holds its own English or Turkish test in September. Students who do not pass enter a preparatory year (Hazırlık), charged at full fees in private universities.",
         "اللغة: كل جامعة تعقد امتحانًا داخليًا في الإنجليزية أو التركية في سبتمبر، ومن لا ينجح يدخل سنة تحضيرية (Hazırlık) برسوم كاملة في الجامعات الخاصة."),
        ("language", "", None,
         "The Turkey section does not state a required IELTS or TOEFL score.",
         "لا يذكر قسم تركيا درجة محددة مطلوبة في IELTS أو TOEFL."),
        ("documents visa", "!", "خطاب القبول، إيصال سداد المصاريف، كشف حساب # ~ خطاب كفالة من ولي الأمر، تأمين صحي، فحص طبي، صحيفة حالة جنائية، خطاب دوافع",
         "Usual documents (the visa centre confirms the final list): admission letter, tuition payment receipt, {0}-month bank statement or a parental sponsorship letter, health insurance, medical check, criminal record certificate, and motivation letter.",
         "المستندات المعتادة (تتأكد القائمة النهائية من مركز التقديم): خطاب القبول، إيصال سداد الرسوم، كشف حساب {0} أشهر أو خطاب كفالة من ولي الأمر، تأمين صحي، فحص طبي، صحيفة حالة جنائية، وخطاب دوافع."),
        ("documents visa", "", "جواز ساري # شهور. الأوراق المصرية بتحتاج تصديق الخارجية المصرية والسفارة + ترجمة تركية موثقة",
         "Passport valid for {0} months. Egyptian documents need authentication by the Foreign Ministry and the embassy, plus a notarized Turkish translation.",
         "جواز سفر ساري {0} أشهر. وتحتاج الأوراق المصرية إلى تصديق الخارجية المصرية والسفارة وترجمة تركية موثقة."),
        ("documents visa", "", "مطلوب من مصلحة الجوازات المصرية للمسافرين لتركيا من سن # لـ # سنة",
         "Egyptian travel permit from the Passports Authority for travellers to Turkey aged {0}–{1}, male and female.",
         "تصريح سفر من مصلحة الجوازات المصرية للمسافرين إلى تركيا من سن {0} إلى {1} سنة، ذكورًا وإناثًا."),
        ("documents", "", "شهادة ميلاد موثقة، موافقة الوالدين موثقة، وتعهد موثق من شخص مقيم في تركيا",
         "Minors: authenticated birth certificate, notarized parental consent, and a notarized undertaking from a resident of Turkey.",
         "القاصر: شهادة ميلاد موثقة، وموافقة الوالدين موثقة، وتعهد موثق من شخص مقيم في تركيا."),
        ("visa", "! fee", "المصري بيحتاج تأشيرة طالب (التأشيرة الإلكترونية للسياحة بس). التقديم أونلاين أولا ثم موعد في مركز التقديم بالدقي أو الإسكندرية، مع # دولار رسوم خدمة فوق رسوم التأشيرة، والرسوم بتتحدث سنويا",
         "Egyptians need a student visa; the e-visa is for tourism only. Apply online, then attend an appointment at the visa centre in Dokki or Alexandria. There is a US${0} service fee on top of the visa fee, which is updated yearly; the guide does not give the visa fee itself.",
         "يحتاج المصري إلى تأشيرة طالب، فالتأشيرة الإلكترونية للسياحة فقط. التقديم إلكترونيًا أولًا ثم موعد في مركز التقديم بالدقي أو الإسكندرية، مع {0} دولارًا رسوم خدمة إضافة إلى رسوم التأشيرة التي تتغير سنويًا ولا يحدد الدليل قيمتها."),
        ("visa", "time", "التقديم فور استلام القبول، لأن إدارة الهجرة لازم توافق، وبتاخد حوالي شهر",
         "Apply as soon as you receive admission: the migration authority must approve, which takes about a month.",
         "يكون التقديم فور استلام القبول لأن إدارة الهجرة يجب أن توافق، ويستغرق ذلك نحو شهر."),
        ("funds", "!", "الإثبات المالي للتأشيرة: كشف # شهور أو كفالة",
         "A {0}-month bank statement or a sponsorship letter from a parent.",
         "كشف حساب {0} أشهر أو خطاب كفالة من ولي الأمر."),
        ("funds", "", None,
         "The guide does not state a fixed official amount for Turkey.",
         "لا يذكر الدليل مبلغًا رسميًا محددًا لتركيا."),
        ("insurance", "!", "لو قدم خلال # شهور من بداية العام الدراسي بيقدر يدخل التأمين الصحي الحكومي، وإلا تأمين خاص",
         "Students who apply within {0} months of the start of the academic year can join public health insurance; otherwise they need private insurance. Health insurance is also among the visa documents.",
         "من يقدّم خلال {0} أشهر من بداية العام الدراسي يمكنه دخول التأمين الصحي الحكومي، وإلا يلزمه تأمين خاص. والتأمين الصحي أيضًا ضمن مستندات التأشيرة."),
        ("insurance", "", None,
         "The Turkey section does not state an insurance price.",
         "لا يذكر قسم تركيا سعر التأمين."),
        ("residence", "!", "التسجيل في الجامعة بيدي رقم أجنبي (YKN) تلقائي، ثم طلب الإقامة عبر e-ikamet من خلال مكتب الطلاب الدوليين",
         "After arrival: university enrolment automatically gives you a foreigner number (YKN). Then apply for residence through e-ikamet via the international student office, without booking an appointment yourself.",
         "بعد الوصول: التسجيل في الجامعة يمنح رقمًا أجنبيًا (YKN) تلقائيًا، ثم يُطلب تصريح الإقامة عبر e-ikamet من خلال مكتب الطلاب الدوليين دون حجز موعد بنفسك."),
        ("residence", "", "رسوم البطاقة # ليرة والطالب معفي من الضريبة. القرار خلال #",
         "The card fee is {0} Turkish lira and students are exempt from the tax. The decision takes up to {1} days, and the permit covers the length of study.",
         "رسوم البطاقة {0} ليرة والطالب معفى من الضريبة. القرار خلال {1} يومًا كحد أقصى، والتصريح بمدة الدراسة."),
        ("residence", "", "وتسجيل العنوان خلال # يوم عمل من استلام البطاقة",
         "Register your address within {0} working days of receiving the card.",
         "يجب تسجيل العنوان خلال {0} يوم عمل من استلام البطاقة."),
        ("housing", "!", "سكن الجامعة، سكن KYK الحكومي (بيحتاج الرقم الأجنبي أولا، ومفصول بين الطلاب والطالبات، وأسعاره حسب السكن)، سكن خاص، أو شقة. إسطنبول أغلى بكتير من أنقرة وإزمير",
         "Options: university residence, state KYK residence (needs the foreigner number first; separate for men and women), private residence, or a flat. Istanbul is much more expensive than Ankara and Izmir.",
         "الخيارات: سكن الجامعة، أو سكن KYK الحكومي (يحتاج الرقم الأجنبي أولًا ومفصول بين الطلاب والطالبات)، أو سكن خاص، أو شقة. وإسطنبول أغلى بكثير من أنقرة وإزمير."),
        ("housing", "", None,
         "The guide does not state accommodation prices for Turkey.",
         "لا يذكر الدليل أسعارًا محددة للسكن في تركيا."),
        ("living", "!", "مفيش تقدير رسمي موحد للمعيشة الشهرية",
         "The guide does not state a monthly amount: there is no unified official estimate for Turkey, and costs depend on the city and housing.",
         "لا يذكر الدليل مبلغًا شهريًا: لا يوجد تقدير رسمي موحد للمعيشة في تركيا، وتختلف التكلفة حسب المدينة والسكن."),
        ("living", "", "إسطنبول أغلى بكتير من أنقرة وإزمير",
         "Istanbul is much more expensive than Ankara and Izmir.",
         "إسطنبول أغلى بكثير من أنقرة وإزمير."),
        ("work", "! during", "إقامة الطالب لوحدها ما بتسمحش بالشغل. طالب البكالوريوس يقدر يقدم على تصريح عمل جزئي بعد إتمام السنة الأولى، وطالب الماجستير من البداية، عبر نظام e-İzin",
         "Not with student residence alone; a work permit is required. Bachelor's students can apply for a part-time work permit after completing the first year, and master's students from the start, through the e-İzin system.",
         "إقامة الطالب وحدها لا تسمح بالعمل ويلزم تصريح عمل. يمكن لطالب البكالوريوس التقديم على تصريح عمل جزئي بعد إتمام السنة الأولى، ولطالب الماجستير من البداية، عبر نظام e-İzin."),
        ("work", "after", "التقديم خلال # شهور على إقامة لمدة سنة كحد أقصى، مرة واحدة فقط",
         "After graduation: apply within {0} months for a residence of up to one year, once only.",
         "بعد التخرج: التقديم خلال {0} أشهر على إقامة لمدة سنة كحد أقصى، ومرة واحدة فقط."),
        ("scholarship", "! priv", "ميديبول بتدي # % لجنسيات معينة ومنها المصرية، ومن # % لـ # % حسب درجة SAT، و # % للأشقاء، و # % للدفع مقدم",
         "Medipol (private): {0}% off for certain nationalities including Egyptian, {1}–{2}% depending on SAT score, {3}% for siblings and {4}% for advance payment.",
         "ميديبول (خاصة): خصم {0}% لجنسيات معينة منها المصرية، ومن {1}% إلى {2}% حسب درجة SAT، و{3}% للأشقاء، و{4}% للدفع المقدم."),
        ("scholarship", "priv", "سابانجي بتدي إعفاءات تفوق من # % لـ # % من المصاريف، وكوتش إعفاءات تفوق جزئية أو كاملة",
         "Merit waivers (private): Sabancı waives {0}–{1}% of tuition, and Koç gives partial or full waivers under its own conditions.",
         "إعفاءات التفوق (خاصة): سابانجي من {0}% إلى {1}% من الرسوم، وكوتش إعفاءات جزئية أو كاملة حسب شروطها."),
        ("scholarship", "pub", "مع خصم # % للأشقاء لو الأسرة مقيمة",
         "Public universities: {0}% off for siblings if the family is resident in Turkey.",
         "الجامعات الحكومية: خصم {0}% للأشقاء إذا كانت الأسرة مقيمة في تركيا."),
        ("tuition", "! pub eng", "جامعة الشرق الأوسط التقنية (METU) في أنقرة # دولار للفصل للهندسة والعلوم و # للعلوم الاجتماعية والإدارية و # للدراسات العليا",
         "Public, METU (Ankara): US${0} per semester for engineering and science, US${1} for social and administrative sciences, and US${2} for graduate study, payable in lira at the central bank rate.",
         "حكومي، جامعة الشرق الأوسط التقنية METU (أنقرة): {0} دولار للفصل للهندسة والعلوم، و{1} للعلوم الاجتماعية والإدارية، و{2} للدراسات العليا، وتُحوَّل إلى الليرة بسعر البنك المركزي."),
        ("tuition", "pub", "ضعف التكلفة الحكومية على الأقل، والبرامج بلغة أجنبية #",
         "Public universities must charge foreign students at least double the state cost, and {0} times for programmes in a foreign language. Istanbul Technical, Istanbul and Hacettepe universities publish their figures each year.",
         "يلزم القانون الجامعات الحكومية بتحصيل ضعف التكلفة الحكومية على الأقل من الطالب الأجنبي، و{0} مرة للبرامج بلغة أجنبية. وتعلن جامعات إسطنبول التقنية وإسطنبول وحجة تبه أرقامها سنويًا."),
        ("tuition", "priv med dent pharm", "ميديبول: طب #، أسنان #، صيدلة #",
         "Private, Medipol: medicine US${0}, dentistry US${1}, pharmacy US${2}.",
         "خاص، ميديبول: الطب {0} دولار، والأسنان {1}، والصيدلة {2} دولار."),
        ("tuition", "priv eng biz law", "صيدلة #، هندسة حاسبات #، هندسة مدنية #، بيزنس #، اقتصاد #، حقوق #",
         "Private, Medipol: computer engineering US${1}, civil engineering US${2}, business US${3}, economics US${4}, law US${5}.",
         "خاص، ميديبول: هندسة الحاسبات {1} دولار، والهندسة المدنية {2}، والبيزنس {3}، والاقتصاد {4}، والحقوق {5} دولار."),
        ("tuition", "priv med dent pharm eng biz arch", "بهتشه شهير (BAU): طب #، أسنان #، صيدلة #، هندسة #، بيزنس وعمارة #، ماجستير بالرسالة # للبرنامج كله",
         "Private, Bahçeşehir (BAU): medicine US${0}, dentistry US${1}, pharmacy US${2}, engineering US${3}, business and architecture US${4}, master's with thesis US${5} for the whole programme.",
         "خاص، بهتشه شهير (BAU): الطب {0} دولار، والأسنان {1}، والصيدلة {2}، والهندسة {3}، والبيزنس والعمارة {4}، والماجستير بالرسالة {5} دولار للبرنامج كله."),
        ("tuition", "priv med", "كوتش # والطب # (2025 / 2026",
         "Private, Koç (2025/2026): US${0}, and US${1} for medicine.",
         "خاص، كوتش (2025/2026): {0} دولار، والطب {1} دولار."),
        ("tuition", "priv", "بيلكنت # شامل الضريبة، سابانجي #",
         "Private: Bilkent US${0} including tax; Sabancı US${1}.",
         "خاص: بيلكنت {0} دولار شاملة الضريبة، وسابانجي {1} دولار."),
        ("tuition", "priv biz eng", "جامعات أخرى في إسطنبول من # لـ # دولار للبيزنس والهندسة",
         "Private, other Istanbul universities: US${0}–{1} for business and engineering.",
         "خاص، جامعات أخرى في إسطنبول: من {0} إلى {1} دولار للبيزنس والهندسة."),
        ("tuition", "priv med dent", "وسنة اللغة للطب والأسنان # وللباقي بسعر سنة دراسية",
         "Private, Medipol language year: US${0} for medicine and dentistry; for other subjects it costs the same as an academic year.",
         "خاص، سنة اللغة في ميديبول: {0} دولار للطب والأسنان، ولباقي التخصصات بسعر سنة دراسية."),
    ),
    "جورجيا": (
        ("dates", "!", "دخولين في السنة: الخريف (التقديم لحد # يوليو في إيليا) والربيع (لحد # ديسمبر). أغلب الجامعات الخاصة بتقبل على مدار السنة بشرط التقديم قبل الفصل بشهرين أو تلاتة",
         "Two intakes a year: autumn (apply by {0} July at Ilia State University) and spring (by {1} December). Most private universities accept applications all year if you apply two or three months before the semester.",
         "دخولان في السنة: الخريف (التقديم حتى {0} يوليو في جامعة إيليا) والربيع (حتى {1} ديسمبر). وأغلب الجامعات الخاصة تقبل على مدار السنة بشرط التقديم قبل الفصل بشهرين أو ثلاثة."),
        ("admission", "!", "الثانوية المصرية مقبولة بالاسم في قوائم جامعات، ومفيش حد أدنى معلن للمجموع",
         "The Egyptian secondary certificate is accepted by name in universities' lists, and there is no announced minimum score.",
         "الثانوية المصرية مقبولة بالاسم في قوائم الجامعات، ولا يوجد حد أدنى معلن للمجموع."),
        ("admission", "", "التقديم للجامعة (رسوم من # يورو لـ # دولار",
         "Step 1: apply to the university (fees from €{0} to US${1}) and receive a preliminary admission letter.",
         "الخطوة 1: التقديم للجامعة (رسوم من {0} يورو إلى {1} دولارًا) والحصول على خطاب قبول مبدئي."),
        ("admission", "", "المركز الوطني لجودة التعليم (EQE) بترجمة جورجية موثقة ورسوم من # لاري في شهر لـ # لاري في يوم واحد",
         "Step 2: have the certificate recognised by the National Center for Educational Quality (EQE) with a notarized Georgian translation; fees run from {0} GEL (one month) to {1} GEL (one day).",
         "الخطوة 2: الاعتراف بالشهادة من المركز الوطني لجودة التعليم (EQE) بترجمة جورجية موثقة، والرسوم من {0} لاري (خلال شهر) إلى {1} لاري (خلال يوم واحد)."),
        ("admission", "", "قرار من وزارة التعليم الجورجية بحق الدراسة بدون الامتحانات الوطنية (# لـ # أسابيع)، ثم عقد التسجيل",
         "Step 3: a Ministry of Education decision granting the right to study without the national exams ({0}–{1} weeks), then the enrolment contract.",
         "الخطوة 3: قرار وزارة التعليم الجورجية بحق الدراسة بدون الامتحانات الوطنية (من {0} إلى {1} أسابيع)، ثم عقد التسجيل."),
        ("masters", "!", "المطلوب من B1 لـ B2",
         "The guide does not state which prior degree or grades a master's in Georgia requires.",
         "لا يذكر الدليل المؤهل السابق أو المعدل المطلوب للقبول في الماجستير في جورجيا."),
        ("language", "!", "الإنجليزي هو لغة الطلاب الدوليين. المطلوب من B1 لـ B2، وكتير من الجامعات بتقبل مقابلة أونلاين أو امتحان داخلي بدل الشهادة",
         "International students study in English. The required level is B1 to B2, and many universities accept an online interview or an internal test instead of a certificate.",
         "الإنجليزية هي لغة الطلاب الدوليين. المستوى المطلوب من B1 إلى B2، وكثير من الجامعات تقبل مقابلة إلكترونية أو امتحانًا داخليًا بدل الشهادة."),
        ("language", "", "إيليا: IELTS # أو خطاب من المدرسة أو اختبار إلكتروني",
         "Example, Ilia State University: IELTS {0}, a letter from the school, or an online test, plus exams in English, maths and a science subject.",
         "مثال، جامعة إيليا: IELTS {0} أو خطاب من المدرسة أو اختبار إلكتروني، إضافة إلى امتحانات في الإنجليزية والرياضيات ومادة علمية."),
        ("language", "", "بيطلب شهادة لغة معترف بيها من الحكومة، وتطبيقه بيتحدد",
         "A new law from June 2026 requires a government-recognised language certificate; how it will be applied is still being settled.",
         "قانون جديد من يونيو 2026 يطلب شهادة لغة معترفًا بها من الحكومة، وما زال تطبيقه قيد التحديد."),
        ("documents visa", "!", "أوراق D3: جواز، خطاب القبول، قرار وزارة التعليم الجورجية بقبول الطالب، قرار اعتماد الجامعة وقائمة كلياتها الإنجليزية، حجز طيران، تأمين سفر يغطي حوادث فوق # لاري، خطاب كفالة أو كشف حساب # شهور، إثبات سكن، صورة، إيصال الرسوم",
         "D3 visa documents: passport; admission letter; the Georgian Ministry of Education's admission decision; the university's accreditation decision and list of its English faculties; flight booking; travel insurance covering accidents above {0} GEL; sponsorship letter or {1}-month bank statement; proof of accommodation; photo; and fee receipt.",
         "مستندات تأشيرة D3: جواز السفر، خطاب القبول، قرار وزارة التعليم الجورجية بقبول الطالب، قرار اعتماد الجامعة وقائمة كلياتها الإنجليزية، حجز طيران، تأمين سفر يغطي الحوادث فوق {0} لاري، خطاب كفالة أو كشف حساب {1} أشهر، إثبات سكن، صورة، وإيصال الرسوم."),
        ("documents visa", "", "مطلوب من مصلحة الجوازات المصرية للمسافرين لجورجيا من سن # لـ # سنة",
         "Egyptian travel permit from the Passports Authority for travellers to Georgia aged {0}–{1}, male and female.",
         "تصريح سفر من مصلحة الجوازات المصرية للمسافرين إلى جورجيا من سن {0} إلى {1} سنة، ذكورًا وإناثًا."),
        ("documents", "", "خطاب كفيل + كشف حساب أو شهادة راتب ولي الأمر + موافقة الوالدين",
         "Minors: a sponsor's letter, the parent's bank statement or salary certificate, and parental consent.",
         "القاصر: خطاب كفيل، وكشف حساب أو شهادة راتب ولي الأمر، وموافقة الوالدين."),
        ("visa", "! fee", "والدراسة بتأشيرة هجرة نوع D3 (رسومها حوالي # دولار) من السفارة الجورجية في القاهرة",
         "Study requires a D3 immigration visa from the Georgian embassy in Cairo, with a fee of about US${0}. The e-visa is only for short visits.",
         "الدراسة بتأشيرة هجرة من نوع D3 من السفارة الجورجية في القاهرة، ورسومها نحو {0} دولارًا. أما التأشيرة الإلكترونية فللزيارات القصيرة فقط."),
        ("visa", "time", "والتأشيرة طويلة المدة لحد # يوم",
         "The long-stay visa takes up to {0} days.",
         "تستغرق التأشيرة طويلة المدة حتى {0} يومًا."),
        ("funds", "!", "الإثبات المالي للتأشيرة: كشف # شهور أو كفالة",
         "A {0}-month bank statement or a sponsorship letter.",
         "كشف حساب {0} أشهر أو خطاب كفالة."),
        ("funds", "", None,
         "The guide does not state a fixed official amount for the Georgian visa.",
         "لا يذكر الدليل مبلغًا رسميًا محددًا لتأشيرة جورجيا."),
        ("insurance", "!", "التأمين الصحي مطلوب عند التسجيل، حوالي # لـ # دولار شهريا، وبعض الجامعات بتدمجه",
         "Health insurance is required at enrolment, at about US${0}–{1} per month; some universities include it in their fees.",
         "التأمين الصحي مطلوب عند التسجيل، بنحو {0} إلى {1} دولارًا شهريًا، وبعض الجامعات تدمجه في رسومها."),
        ("insurance", "", "تأمين سفر يغطي حوادث فوق # لاري",
         "The visa also needs travel insurance covering accidents above {0} GEL.",
         "تحتاج التأشيرة أيضًا إلى تأمين سفر يغطي الحوادث فوق {0} لاري."),
        ("residence", "!", "تصريح إقامة للدراسة من وكالة الخدمات العامة (للبالغ)، التقديم قبل انتهاء الإقامة القانونية بـ # يوم، بشهادة من الجامعة وإثبات دخل برصيد شهري لا يقل عن ضعف الحد الأدنى للمعيشة",
         "After arrival, adults apply to the Public Service agency for a study residence permit {0} days before their legal stay ends, with a university certificate and proof of income with a monthly balance of at least twice the subsistence minimum.",
         "بعد الوصول يُطلب تصريح إقامة للدراسة (للبالغ) من وكالة الخدمات العامة قبل انتهاء الإقامة القانونية بـ{0} يومًا، بشهادة من الجامعة وإثبات دخل برصيد شهري لا يقل عن ضعف الحد الأدنى للمعيشة."),
        ("residence", "", "ورسوم # لاري (# يوم) أو # (# يوم) أو # (# أيام). المدة من # شهور لسنة",
         "Fees: {0} GEL ({1} days), {2} GEL ({3} days) or {4} GEL ({5} days). The permit lasts from {6} months to one year and is renewable.",
         "الرسوم: {0} لاري ({1} يومًا) أو {2} لاري ({3} يومًا) أو {4} لاري ({5} أيام). والمدة من {6} أشهر إلى سنة قابلة للتجديد."),
        ("residence", "", "لازم ينجح في ثلث الساعات المقررة كل سنة، والانقطاع أكتر من # يوم أو الغياب بره جورجيا أكتر من # يوم بيلغي التصريح",
         "New rules from 2026: pass a third of the required credits each year. Interrupting study for more than {0} days, or being outside Georgia for more than {1} days, cancels the permit.",
         "قواعد جديدة من 2026: النجاح في ثلث الساعات المقررة كل سنة، والانقطاع أكثر من {0} يومًا أو الغياب خارج جورجيا أكثر من {1} يومًا يلغي التصريح."),
        ("housing", "!", "تقدير جامعي من # لـ # دولار شهريا (سكن من # لـ #",
         "Housing costs US${2}–{3} per month (a university estimate).",
         "السكن من {2} إلى {3} دولار شهريًا (تقدير جامعي)."),
        ("housing", "", "السكن الجامعي محدود جدا للأجانب",
         "University residence is very limited for foreigners, so most students rent private flats in Tbilisi or Batumi; universities help find them.",
         "السكن الجامعي محدود جدًا للأجانب، لذلك فالأساس شقق خاصة في تبليسي أو باتومي، وتساعد الجامعات في إيجادها."),
        ("living", "!", "تقدير جامعي من # لـ # دولار شهريا (سكن من # لـ #، أكل من # لـ #، مواصلات من # لـ #",
         "US${0}–{1} per month (a university estimate): housing US${2}–{3}, food US${4}–{5}, transport US${6}–{7}.",
         "من {0} إلى {1} دولار شهريًا (تقدير جامعي): السكن من {2} إلى {3}، والطعام من {4} إلى {5}، والمواصلات من {6} إلى {7} دولارًا."),
        ("living", "", "من # لـ # دولار بيكفي",
         "Another estimate quoted in the guide says US${0}–{1} is enough.",
         "ويذكر الدليل تقديرًا آخر بأن من {0} إلى {1} دولار تكفي."),
        ("work", "! during", "مفيش قاعدة رسمية بتسمح لحامل إقامة الطالب بالشغل، والشغل بدون حق عمل عليه غرامة",
         "The guide is clear: no official rule allows holders of student residence to work, and working without the right to do so is fined.",
         "يوضح الدليل أنه لا توجد قاعدة رسمية تسمح لحامل إقامة الطالب بالعمل، والعمل بدون حق عمل عليه غرامة."),
        ("work", "after", "بعد التخرج مفيش تصريح إقامة مخصص للخريجين؛ اللي عايز يفضل بيحتاج عقد عمل لتصريح عمل بشروط دخل، وسنين الدراسة ما بتتحسبش في الإقامة الدائمة",
         "After graduation: there is no dedicated graduate residence. Staying requires a job contract for a work permit with income conditions, and study years do not count toward permanent residence.",
         "بعد التخرج: لا يوجد تصريح إقامة مخصص للخريجين. البقاء يتطلب عقد عمل لتصريح عمل بشروط دخل، ولا تُحتسب سنوات الدراسة في الإقامة الدائمة."),
        ("tuition", "! med", "طب سنويا: # – # دولار",
         "Medicine overall: US${0}–{1} per year (country comparison table).",
         "نطاق الطب إجمالًا: من {0} إلى {1} دولار سنويًا (جدول مقارنة الدول)."),
        ("tuition", "pub med dent pharm", "جامعة تبليسي الطبية الحكومية: طب بالإنجليزي #، أسنان #، صيدلة #، صحة عامة #، والطب الأمريكي #",
         "Public, Tbilisi State Medical University, per year: medicine in English US${0}, dentistry US${1}, pharmacy US${2}, public health US${3}, US-style medicine programme US${4}.",
         "حكومي، جامعة تبليسي الطبية الحكومية، سنويًا: الطب بالإنجليزية {0} دولار، والأسنان {1}، والصيدلة {2}، والصحة العامة {3}، والطب الأمريكي {4} دولار."),
        ("tuition", "pub med", "جامعة باتومي الحكومية: طب بالإنجليزي #",
         "Public, Batumi State University: medicine in English US${0} per year.",
         "حكومي، جامعة باتومي الحكومية: الطب بالإنجليزية {0} دولار سنويًا."),
        ("tuition", "pub eng cs", "جامعة إيليا الحكومية: هندسة حاسبات #، علوم حاسب #، مدني وكهربا #، ماجستير #",
         "Public, Ilia State University, per year: computer engineering US${0}, computer science US${1}, civil and electrical engineering US${2}, master's US${3}.",
         "حكومي، جامعة إيليا الحكومية، سنويًا: هندسة الحاسبات {0} دولار، وعلوم الحاسب {1}، والمدني والكهرباء {2}، والماجستير {3} دولار."),
        ("tuition", "pub biz", "جامعة كوتايسي الدولية: إدارة # يورو",
         "Public, Kutaisi International University: management €{0} (2025/2026).",
         "حكومي، جامعة كوتايسي الدولية: الإدارة {0} يورو (2025/2026)."),
        ("tuition", "priv biz cs eng pharm", "جامعة جورجيا (UG): بيزنس #، علوم حاسب وذكاء اصطناعي #، هندسة وصيدلة #، أمن سيبراني #",
         "Private, University of Georgia (UG), per year: business US${0}, computer science and AI US${1}, engineering and pharmacy US${2}, cybersecurity US${3}.",
         "خاص، جامعة جورجيا (UG)، سنويًا: البيزنس {0} دولار، وعلوم الحاسب والذكاء الاصطناعي {1}، والهندسة والصيدلة {2}، والأمن السيبراني {3} دولار."),
        ("tuition", "priv med dent", "أمن سيبراني #، أسنان #، طب #",
         "Private, University of Georgia (UG): dentistry US${1} and medicine US${2} per year.",
         "خاص، جامعة جورجيا (UG): الأسنان {1} دولار والطب {2} دولار سنويًا."),
        ("tuition", "priv biz med", "(GAU): بيزنس #، تقنية #، طب #",
         "Private, Georgian American University (GAU): business US${0}, technology US${1}, medicine US${2} per year.",
         "خاص، الجامعة الجورجية الأمريكية (GAU): البيزنس {0} دولار، والتقنية {1}، والطب {2} دولار سنويًا."),
        ("tuition", "priv biz arch med", "جامعة القوقاز: بيزنس وحاسبات #، عمارة وعلاقات دولية #، طب #",
         "Private, Caucasus University: business and computing US${0}, architecture and international relations US${1}, medicine US${2} per year.",
         "خاص، جامعة القوقاز: البيزنس والحاسبات {0} دولار، والعمارة والعلاقات الدولية {1}، والطب {2} دولار سنويًا."),
        ("tuition", "priv biz med dent", "جامعة القوقاز الدولية: بيزنس وتقنية #، طب #، أسنان #",
         "Private, Caucasus International University: business and technology US${0}, medicine US${1}, dentistry US${2} per year.",
         "خاص، جامعة القوقاز الدولية: البيزنس والتقنية {0} دولار، والطب {1}، والأسنان {2} دولار سنويًا."),
        ("tuition", "priv biz med", "جامعة أوروبا الشرقية: بيزنس #، طب # شاملة التأمين",
         "Private, East European University: business US${0} and medicine US${1} per year, insurance included.",
         "خاص، جامعة أوروبا الشرقية: البيزنس {0} دولار والطب {1} دولار سنويًا شاملة التأمين."),
    ),
}


# --------------------------------------------------------------------------
# Reading the question
# --------------------------------------------------------------------------

_AFTER_GRADUATION = re.compile(
    r"after (?:i |my |the )?(?:graduat|degree|finish)|after stud(?:y|ies|ying)|"
    r"post[- ]?(?:study|graduation|graduate residence)|"
    r"(?<!school )\bgraduates?\b(?=.*\b(?:stay|remain|seek|residence|do after|work)\b)|"
    r"(?:residence|stay|work|options?)\b.*(?<!school )\bgraduates?\b|"
    r"graduate residence|بعد (?:ما )?(?:ال)?(?:تخرج|اتخرج)|بعد ما اخلص|الخريج|خريجين"
)
# Other ways to say it. These also need a word about working or staying:
# "when he graduates, is the degree recognised?" is another question.
_AFTER_GRADUATION_WORDS = re.compile(
    r"\b(?:after|once|when|as soon as) (?:\w+ ){0,3}(?:graduat\w*|(?:finish|complet)\w* (?:\w+ )?(?:universit\w*|college|studies|degree|course))|"
    r"\bafter (?:university|college)\b|"
    r"\bgraduates?\b(?! (?:stud|school|program|degree|course|level|tuition|admission))|"
    r"\b(?:بعد|لما|اول ما|بمجرد)(?: ما)? (?:\w+ ){0,2}(?:ال|ي|ا|ت|ن)?تخرج\w*|"
    r"\b(?:بعد|لما|اول ما)(?: ما)? (?:\w+ ){0,2}(?:ي|ا|ت|ن)?خلص\w* (?:\w+ )?(?:ال)?(?:جامعه|كليه|دراسه|دراسته|دراستها|دراستي)\b|"
    r"\bبعد (?:انهاء|انتهاء|اكمال|اتمام|نهايه) (?:ال)?(?:دراسه|دراسته|دراستها|دراستي|جامعه|كليه)\b|"
    r"\b(?:ال|لل)?خريج(?:ين|ي)?\b"
)
_JOB_OR_STAY = re.compile(
    r"\bjobs?\b|\bwork|\bemploy|\bstay|\bremain|\bresiden|"
    r"شغل|اشتغل|يشتغل|\b(?:ال|لل)?عمل\b|يعمل|وظيف|يقعد|اقعد|تقعد|يفضل (?!مصر)|افضل (?:هناك|قاعد|ادور)|البقاء|يبقي|اقام"
)
_FROM_SCHOOL = re.compile(
    r"\b(?:finish|complet|graduat)\w* (?:from )?(?:\w+ )?(?:high|secondary) school|"
    r"(?:خلص\w*|تخرج\w*|انهاء|انتهاء|اتمام|خريج\w*)(?: من)? (?:ال)?(?:ثانوي|مدرسه)"
)
_DURING_STUDY = re.compile(
    r"\bwhile\b|\bduring\b|\bstudents?\b|\bhours?\b|part[- ]?time|"
    r"اثناء|بدرس|وانا ب|جنب الدراسه|للطالب|للطلاب|الطالب|الطلاب|ساعه|ساعات|جزيي"
)
_MASTERS = re.compile(r"\bmaster|\bpostgraduate\b|\bmsc?\b|ماجستير")

_TOPIC_CUES = (
    ("scholarship", re.compile(r"scholarship|waiver|discount|fee reduction|\bمنح|المنح|\bمنحه|اعفاء|خصم|خصومات|تخفيض")),
    ("funds", re.compile(
        r"proof of (?:funds|financ)|financial (?:proof|requirement|means|evidence)|blocked[- ]account|sperrkonto|bank statement|sponsorship|"
        r"(?:money|funds|balance).{0,40}\b(?:show|prove|bank|visa|account)|\b(?:show|prove|proof).{0,40}(?:money|funds|afford)|"
        r"اثبات (?:القدره|مالي|الفلوس|فلوس)|(?:الاثبات|الضمان|القدره) المالي|الاثبات المالي|حساب (?:ال)?مغلق|الحساب المغلق|كشف حساب|"
        r"اثبت.{0,20}(?:فلوس|ماليه|مبلغ)|كفاله|كشوف|معايا (?:كام|قد ايه)\b.{0,12}(?:حساب|بنك)|(?:فلوس|مبلغ|رصيد).{0,30}(?:البنك|للفيزا|للتاشيره|في الحساب)")),
    ("insurance", re.compile(r"insurance|(?:health|medical|private) cover|تامين")),
    ("documents", re.compile(r"\bdocuments?\b|paperwork|\bpapers?\b|checklist|مستند|وثاي?ق|\btranslat|ترجمه|مترجم|قاصر|\bminors?\b|\bورق|الورق|اوراق|الاوراق|ملف التقديم|ملف الفيزا")),
    ("language", re.compile(
        r"\blanguage|\bielts\b|\btoefl\b|\bdele\b|\bdsh\b|\b[abc][12]\b|\bin english\b|english[- ]taught|\benglish (?:level|score|certificate|test|requirement)|"
        r"\b(?:speak|know|need|learn) (?:the )?(?:english|local language)|لغه|اللغه|لغوي|ايلتس|ايلتز|توفل|انجليزي|انكليزي")),
    ("housing", re.compile(r"accommodation|\bhous(?:e|ing)\b|\bdorm|\brent\b|\brental|\bflats?\b|\bapartments?\b|shared[- ]room|\brooms?\b|student residences?\b(?! (?:permit|card|process|duration))|سكن|ايجار|شقه|شقق|غرفه|اوضه")),
    ("living", re.compile(r"cost of living|living (?:cost|expense|budget)|living[- ]cost|living estimate|to live\b|\bmonthly (?:student |living )?(?:cost|budget|expense|living)|student'?s? (?:monthly )?budget|معيشه|اعيش|ميزانيه (?:الطالب )?(?:ال)?شهريه|الميزانيه الشهريه|ميزانيه الطالب")),
)
_MONTHLY = re.compile(r"per month|each month|every month|a month\b|monthly|شهريا|شهريه|في الشهر|كل شهر|بالشهر")
_WORK = re.compile(
    r"\bwork(?:ing|s)?\b|\bjobs?\b|\bemploy|\bearn\b|شغل|اشتغل|يشتغل|نشتغل|تشتغل|\bالعمل\b|\bوالعمل\b|\bعمل (?:الطلاب|الطالب|للطلاب)|تصريح عمل|(?:يمكنني|اقدر|ينفع|هل|يستطيع).{0,25}\bاعمل\b(?! ايه)"
)
_VISA = re.compile(r"\bvisas?\b|تاشيره|تاشيرات|فيزا|\bembassy\b|consulate|السفاره|القنصليه")
_VISA_ITSELF = re.compile(
    r"visas? (?:requirement|fee|cost|process|type|condition|appl|take|/|and resid|does)|student visa\??$|(?:which|what|type of|need a|get a|apply for a?|national|kind of|study) (?:\w+ ){0,2}visa|"
    r"(?:requirements?|conditions?|fees?|cost|price|process|apply|long).{0,30}\bvisa|visa.{0,30}(?:how long|how much|fee|cost|take)|"
    r"(?:نوع|رسوم|شروط|متطلبات|تكلفه|سعر|مده|اقدم علي|محتاج|محتاجه|يحتاج|اجراءات|قارن|بين).{0,20}(?:تاشيره|فيزا)|(?:تاشيره|فيزا).{0,40}(?:بكام|كام|نوع|رسوم|قد ايه|بتاخد|تاخذ|تستغرق|واقامه|واثبات)"
)
_RESIDENCE = re.compile(r"residen[cs]e (?:permit|card|after|process|requested)|residence-permit|study-residence|apply for residence|get residen[cs]e|temporary residence|visa/residence|after (?:i |my )?arriv|when i arrive|"
                        r"اقامه|بعد (?:ما )?(?:ا)?(?:وصول|لوصول|الوصول|اوصل|وصل)|لما اوصل")
_LODGING_SENSE = re.compile(r"(?:تكاليف|تكلفه|سعر|اسعار|سكن و)ا?ل?اقامه|السكن والاقامه")
_TUITION = re.compile(
    r"tuition|(?:university|college|study|semester|school|programme|program) fees?|\bfees\b(?=.*\b(?:universit|study|bachelor|master))|(?:universit|bachelor|master|degree).{0,25}(?:cost|price|fees?)|(?:cost|price|fees?).{0,30}(?:universit|bachelor|master|degree)|"
    r"الرسوم الدراسيه|رسوم (?:ال)?(?:دراسه|دراسيه|جامع|بكالوريوس|ماجستير)|مصاريف (?:ال)?(?:جامع|دراس|كلي|بكالوريوس|ماجستير)|تكلفه (?:ال)?(?:جامع|بكالوريوس|ماجستير)|تيوشن|جامع\w*.{0,30}(?:بكام|بكم)"
)
_BROAD_COST = re.compile(
    r"cost of study|costs? of studying|study(?:ing)? costs?|cost to study|studying.{0,30}\bcosts?\b|how much (?:to|does it cost to|is it to) study|(?:all|total|full|every)\b.{0,25}(?:cost|expense|budget|fees)|"
    r"(?:تكلفه|تكاليف|مصاريف) (?:ال)?دراسه|الدراسه.{0,25}(?:بكام|بكم|كام|تكلف)|(?:كل|جميع|اجمالي) (?:ال)?(?:تكاليف|مصاريف)|(?:التكلفه|الميزانيه) (?:الكليه|الاجماليه|الكامله)"
)
_COST = re.compile(r"\bfor free\b|\bcosts?\b|\bprices?\b|\bfees?\b|how much|expensive|cheap|بكام|بكم|\bكام\b|\bكم\b|تكلف|تكلفه|تكاليف|مصاريف|رسوم|سعر|اسعار|قد ايه")
_ADMISSION = re.compile(
    r"admission|\badmit|high[- ]?school|secondary|thanaweya|\bapply (?:to|for|at|in)\b|\bget into\b|\benter\b.{0,20}universit|entry (?:requirement|criteria)|qualif|\bsat\b|\by[öo]s\b|\bpce\b|unedasiss|homologac|recogni[szt]|"
    r"preparatory|foundation year|studienkolleg|minimum (?:[a-z-]+ ){0,3}(?:score|grade)|\d ?(?:%|percent)|direct entry|قبول|ثانويه|الازهر|الدبلوم الفني|مجموع|اقدم (?:علي|بكالوريوس|في)|التقديم (?:علي|ل|في)|معادله|تحضيري|م[ؤو]هل|دبلوم|\bdiploma|central(?:i[sz]ed)? application|application system|تقديم مركزي|certificates?\b.{0,40}\baccept|\baccept(?:ed|s)?\b.{0,40}(?:universit|certificate)|universit\w*.{0,40}\baccept|\bيوس|\bسات\b|تدخلني"
)
_GENERIC_REQUIREMENTS = re.compile(
    r"what (?:do i need|is required|are the requirements).{0,25}\bstudy|requirements? (?:for|to) study|study requirements|"
    r"(?:متطلبات|شروط) (?:السفر لل)?(?:ال)?دراسه|(?:محتاج|لازم|المطلوب|اعمل|ازاي).{0,20}(?:ادرس|للدراسه|ندرس)|(?:عايز|عاوز|نفسي) (?:اسافر )?ادرس"
)
_EXCHANGE_RATE = re.compile(r"exchange rate|سعر (?:ال)?صرف")
_DATES = re.compile(
    r"deadline|last date|application (?:dates?|period|window)|\bintakes?\b|when (?:can|should|do|does|is|are)\b.{0,30}\b(?:apply|applications?|admission)|"
    r"(?:موعد|مواعيد) (?:ال)?(?:تقديم|قبول|تسجيل)|اخر (?:موعد|ميعاد)|(?:امتي|متي|ميعاد).{0,20}(?:قدم|تقديم|يفتح|بيفتح)"
)
_OVERVIEW = re.compile(
    r"^(?:please |can you )?(?:tell me (?:more )?about|(?:give me )?(?:information|info|overview) (?:about|on|of))(?: (?:the )?stud(?:y|ying))?(?: in)?\W*$|"
    r"^(?:عايز |عاوز |اريد |محتاج )?(?:معلومات عن|كلمني عن|احكيلي عن|قولي عن|عرفني (?:علي|عن)|حدثني عن)(?: (?:ال)?دراسه)?(?: في)?\W*$"
)

_FOCUS_CUES = {
    "med": r"\bmedic(?:ine|al (?:school|degree|stud|programme|program))|\bmbbs\b|(?<!سنين )\b(?:ال|لل|بال|و)?طب\b",
    "dent": r"dentist|dental|اسنان", "pharm": r"pharmac|صيدل", "eng": r"engineer|هندس",
    "cs": r"computer science|\bcs\b|software|علوم (?:ال)?حاسب|حاسبات|برمج", "biz": r"\bbusiness\b|\bmanagement\b|بيزنس|اداره (?:ال)?اعمال",
    "arch": r"architect|عماره", "law": r"\blaw\b(?! )|law school|حقوق|قانون",
    "bach": r"bachelor|undergraduate|بكالوريوس", "mast": r"\bmaster|\bpostgraduate\b|ماجستير",
    "pub": r"\bpublic (?:universit|tuition|school)|state universit|حكومي", "priv": r"\bprivate (?:universit|tuition|school)|(?:جامع\w*|ال)خاصه|\bخاصه\b",
    "milan": r"\bmilan|ميلان", "turin": r"\bturin|\btorino|تورين", "madrid": r"madrid|مدريد", "barcelona": r"barcelona|برشلون",
    "warsaw": r"warsaw|وارس", "krakow": r"krak|cracow|كراكوف", "wroclaw": r"wroc[lł]aw|فروتسواف", "gdansk": r"gda[nń]sk|جدانسك",
    "budapest": r"budapest|بودابست", "pecs": r"\bp[eé]cs\b|بيتش",
}
_FOCUS_CUES = {tag: re.compile(cue) for tag, cue in _FOCUS_CUES.items()}
_SUBJECTS = {"med", "dent", "pharm", "eng", "cs", "biz", "arch", "law"}
_LEVELS = {"bach", "mast"}
_SECTORS = {"pub", "priv"}
_CITIES = {"milan", "turin", "madrid", "barcelona", "warsaw", "krakow", "wroclaw", "gdansk", "budapest", "pecs"}
_SUBJECT_NAMES = {
    "med": ("medicine", "الطب"), "dent": ("dentistry", "طب الأسنان"), "pharm": ("pharmacy", "الصيدلة"),
    "eng": ("engineering", "الهندسة"), "cs": ("computer science", "علوم الحاسب"), "biz": ("business", "البيزنس"),
    "arch": ("architecture", "العمارة"), "law": ("law", "الحقوق"),
}
_CLARIFIED_CATEGORIES = (
    (("tuition fees", "الرسوم الدراسيه"), ("tuition",)),
    (("living and housing", "المعيشه والسكن"), ("living", "housing")),
    (("visa and insurance", "التاشيره والتامين"), ("visa_fee", "insurance")),
    (("financial proof", "اثبات القدره الماليه"), ("funds",)),
    (("additional expenses", "المصاريف الاضافيه"), ("visa_fee", "residence")),
)
_OVERVIEW_TOPICS = ("admission", "language", "tuition", "living", "work")
_ALL_COSTS = ("tuition", "living", "housing", "visa_fee", "insurance", "funds", "residence")

_COUNTRY_WORDS = re.compile(
    "|".join(
        rf"(?<!\w)(?:و|ل|ب|لل|بال|ال)?{re.escape(alias)}(?:n|ية|ه)?(?!\w)"
        for alias in sorted(
            {normalize_query_text(a) for values in COUNTRY_ALIASES.values() for a in values}
            - {"milan", "ميلانو"},
            key=len, reverse=True,
        )
    )
)


def _question_text(query: str) -> tuple[str, str]:
    """Return the user's own words and any lines appended by the UI or API."""
    lines = [
        line for line in (query or "").splitlines()
        if not line.strip().startswith("Student profile context")
    ]
    normalized = [normalize_query_text(line) for line in lines]
    question = _COUNTRY_WORDS.sub(" ", normalized[0]) if normalized else ""
    return re.sub(r"\s+", " ", question).strip(), "\n".join(normalized[1:])


# Looked up in the full question: "Spanish" is otherwise removed with "Spain".
_NATIONAL_LANGUAGE = re.compile(
    r"\b(?:spanish|italian|german|turkish|polish|hungarian|georgian) (?:is |be |language )?(?:requir|need|necessary|mandatory|enough)|"
    r"(?:الاسبانيه|الايطاليه|الالمانيه|التركيه|البولنديه|المجريه|الجورجيه) (?:مطلوب|لازم|شرط|ضروري)"
)


def detect_topics(query: str) -> list[str]:
    """List every essential topic the question asks about, most specific first."""
    question, appended = _question_text(query)
    if question.startswith("طب"):
        question = _question_text(without_leading_so(query.splitlines()[0]))[0]

    marker = re.search(r"(?:requested cost categories|في?[اي]?ي?ات التكاليف المطلوبه):(.*)", appended)
    if marker:
        requested = marker.group(1)
        if re.search(r"all available|كل في?[اي]?ي?ات", requested):
            return list(_ALL_COSTS)
        topics = [
            topic for cues, names in _CLARIFIED_CATEGORIES
            if any(cue in requested for cue in cues) for topic in names
        ]
        if topics:
            return list(dict.fromkeys(topics))

    if _EXCHANGE_RATE.search(question):
        return []
    if _OVERVIEW.search(question):
        return list(_OVERVIEW_TOPICS)

    if "topic:" in appended or "موضوع" in appended:
        inherited = re.search(r"(?:topic|موضوع (?:المقارنه|المتابعه)): (.*)", appended)
        if inherited and not _specific_topics(question):
            question = f"{question} {inherited.group(1)}"
    topics = _specific_topics(question)
    if not topics and _NATIONAL_LANGUAGE.search(normalize_query_text(query.splitlines()[0])):
        return ["language"]
    return topics


def _after_graduation(question: str) -> bool:
    """True for a normalized question about life after university."""
    if _FROM_SCHOOL.search(question):
        return False
    return bool(_AFTER_GRADUATION.search(question)) or bool(
        _AFTER_GRADUATION_WORDS.search(question)
        and _JOB_OR_STAY.search(question) and not _MASTERS.search(question)
    )


def _specific_topics(question: str) -> list[str]:
    # "How does admission work" is not about employment.
    question = re.sub(
        r"(how (?:do|does)\b(?! i\b| we\b| students?\b).{0,70}?)\bwork\b", r"\1", question
    )
    after = _after_graduation(question)
    topics = [name for name, cue in _TOPIC_CUES if cue.search(question)]
    subject = any(_FOCUS_CUES[tag].search(question) for tag in _SUBJECTS)
    cost = bool(_COST.search(question))

    if _BROAD_COST.search(question) and not subject:
        explicit = [t for t in topics if t in {"living", "housing", "insurance", "funds"}]
        if not explicit and not _TUITION.search(question) and not _WORK.search(question):
            return list(_ALL_COSTS)
        topics.append("tuition")
    if _TUITION.search(question) and "scholarship" not in topics:
        topics.append("tuition")
    elif subject and cost and not ({"living", "housing", "insurance"} & set(topics)):
        topics.append("tuition")
    elif subject and cost and re.search(r"(?:medicine|dentistry|engineering|pharmacy|business)\b.{0,12}\b(?:tuition|cost|fees|and)|\bالطب و", question):
        topics.append("tuition")

    if _WORK.search(question) or after:
        topics.append("work")
    if _RESIDENCE.search(question) and not after and not _LODGING_SENSE.search(question):
        topics.append("residence")
    if _VISA.search(question):
        specific = {"documents", "insurance", "funds", "residence", "housing"} & set(topics)
        if not specific or _VISA_ITSELF.search(question):
            # "documents for a student visa" is a document question, not two.
            if "documents" not in topics:
                topics.append("visa")
    if "scholarship" in topics and "funds" in topics:
        topics.remove("scholarship")
    if _MONTHLY.search(question) and (not topics or re.search(r"monthly costs|مصاريف.{0,12}شهري", question)):
        topics.append("living")

    if not topics and _GENERIC_REQUIREMENTS.search(question):
        if cost or re.search(r"فلوس|مبلغ|ميزانيه|money|budget", question):
            return list(_ALL_COSTS)
        return ["admission", "language", "documents"]
    if _ADMISSION.search(question) and not ({"insurance", "funds", "documents", "work"} & set(topics)):
        if not (_VISA.search(question) or "residence" in topics) or re.search(r"admission|قبول", question):
            topics.append("admission")
    if _DATES.search(question):
        topics = [t for t in topics if t != "admission"] + ["dates"]
    if _MASTERS.search(question) and (
        "admission" in topics
        or not topics and re.search(r"degree|requir|criteria|شروط|متطلبات|م[ؤو]هل|محتاج|بكالوريوس", question)
    ):
        topics = [t for t in topics if t != "admission"] + ["masters"]
    return list(dict.fromkeys(topics))


# Cities, regions, universities and official systems the guide names. Each belongs
# to one country only; names that are also ordinary words ("IE", "سيجد") are left
# out. "بولونيا" alone is not listed: it is Bologna, but also a common Egyptian
# name for Poland.
_PLACES = {
    "ألمانيا": r"munich|münchen|berlin|bavaria|baden[- ]w[uü]rttemberg|\btum\b|studienkolleg|uni-?assist|\baps\b|ميونخ|ميونيخ|برلين|بافاريا|بادن",
    "إسبانيا": r"madrid|barcelona|valencia|catalonia|carlos iii|complutense|uned(?:asiss)?\b|\bpce\b|universidad europea|مدريد|برشلون[هة]|فالنسيا|كتالونيا|كارلوس الثالث|كومبلوتنسي",
    "إيطاليا": r"sapienza|\brome\b|\bmilano?\b|turin|torino|bologna|padua|padova|politecnico|bocconi|universitaly|\bcimea\b|سابينزا|\bروما\b|ميلانو|تورينو|(?:جامعه|مدينه) بولونيا|بادوفا|بوليتكنيكو|بوكوني",
    "المجر": r"budapest|debrecen|szeged|\bp[eé]cs\b|corvinus|semmelweis|\belte\b|\bbme\b|بودابست|ديبريسن|بيتش|كورفينوس|سيملفايس",
    "بولندا": r"warsaw|krak[oó]w|cracow|wroc[lł]aw|gda[nń]sk|jagiellonian|kozminski|vistula|civitas|\bnawa\b|وارسو|كراكوف|فروتسواف|جدانسك|ياجيلونيان|كوزمينسكي",
    "تركيا": r"istanbul|ankara|izmir|\bmetu\b|bilkent|sabanc[iı]|\bko[cç] univ|medipol|\by[oö]s\b|ikamet|bah[cç]e[sş]ehir|[ااإ]سطنبول|انقره|ازمير|بيلكنت|سابانجي|جامعه كوتش|ميديبول|بهتشه",
    "جورجيا": r"tbilisi|batumi|kutaisi|ilia state|تبليسي|باتومي|كوتايسي|جامعه ايليا",
}
_PLACES = {country: re.compile(names) for country, names in _PLACES.items()}

# Questions about every country, or about the Egyptian side of the journey.
_NOT_ONE_COUNTRY = re.compile(
    r"\bcountr(?:y|ies)\b|\beverywhere\b|\beach\b|\ball (?:the )?(?:seven|destinations)|"
    r"\b(?:ال)?(?:دول|دوله|بلد|بلاد)\b|(?:ال)?سبعه|"
    r"\bhow many universit|كام جامعه|كم جامعه|difference between|\bالفرق بين\b|"
    r"معادل|تجنيد|تحويل فلوس|احول|المجلس الاعلي|supreme council|military|transfer money|equivalen"
)
_NO_SUBJECT = re.compile(
    r"^(?:(?:and|so|ok) )?(?:how much(?: (?:is|are|does|do|will|would))?(?: (?:it|that|this|they))?(?: (?:cost|be))?|"
    r"what(?:'s| is) the (?:price|cost)|"
    r"(?:(?:ال)?(?:تكلفه|سعر|رسوم|مصاريف) )?(?:بكام|كام|بكم|كم)(?: (?:ال)?(?:تكلفه|سعر|رسوم|مصاريف))?)\W*$|"
    r"^(?:hi |hello )?i(?:'d| would)? (?:want|like|plan|need|hope|wish) to (?:go )?study(?:ing)?(?: (?!abroad|overseas|outside|online)[a-z]+){0,3}(?: abroad| overseas| outside(?: of)? egypt)?\W*$|"
    r"^(?:انا )?(?:اريد|اود|ارغب في|عايز|عاوز|عايزه|عاوزه|نفسي|ناوي)(?: ان)?(?: اسافر)? "
    r"(?:ادرس|الدراسه|دراسه)(?: في)?(?: (?:ال)?خارج| بره| برا)?\W*$"
)


_IE_UNIVERSITY = re.compile(r"\bie university\b|جامعه ie\b")


def place_countries(query: str) -> list[str]:
    """Countries identified by a city, region or university in the question."""
    lines = (query or "").splitlines()
    question = normalize_query_text(lines[0]) if lines else ""
    countries = [country for country, names in _PLACES.items() if names.search(question)]
    # IE's full name means Spain only in a question about its fees; "IE" alone never does.
    if (
        not countries and _IE_UNIVERSITY.search(question)
        and (_PRICE.search(question) or "tuition" in question)
        and not _NOT_ONLY_THIS_PRICE.search(question) and not _NOT_TUITION.search(question)
        and not _COUNTRY_WORDS.search(question)
        and not _NAMED_PLACE.search(_IE_UNIVERSITY.sub(" ", question))
    ):
        return ["إسبانيا"]
    return countries


_OFFICIAL_SYSTEM = re.compile(
    r"studienkolleg|uni-?assist|aps|uned(?:asiss)?|pce|universitaly|cimea|nawa|y[oö]s|ikamet"
)


def without_places(text: str) -> str:
    """Remove city, region and university names, but not systems such as APS."""
    for names in _PLACES.values():
        text = names.sub(
            lambda match: match[0] if _OFFICIAL_SYSTEM.fullmatch(match[0]) else " ", text
        )
    return text


def names_subject_or_level(query: str) -> bool:
    """ "medicine", "engineering", "a master's"..."""
    return bool(_focus(query) & (_SUBJECTS | _LEVELS))


def concerns_one_country(query: str) -> bool:
    """False for "in which country..." and for matters settled in Egypt."""
    return not _NOT_ONE_COUNTRY.search(normalize_query_text((query or "").splitlines()[0]))


def lacks_a_subject(query: str) -> bool:
    """"How much is it?" or "I want to study abroad": nothing to look up yet."""
    return bool(_NO_SUBJECT.search(normalize_query_text((query or "").splitlines()[0])))


def is_specific_question(query: str) -> bool:
    """Tell a question with a clear topic from an open-ended cost question."""
    if _EXCHANGE_RATE.search(_question_text(query)[0]):
        return True
    topics = detect_topics(query)
    return bool(topics) and topics != list(_ALL_COSTS)


# "طب" also opens a sentence: "so, what if...". These words can only follow that
# sense; "طب في جورجيا" and "طب وهندسة" may really be about medicine.
_SO = re.compile(
    r"^طب[،,]? +(?=(?:و?(?:لو|هل|ايه|ازاي|امتي|فين|ليه|ماذا|بالنسبه)|وفي|وعن|ينفع|ممكن|عايز\w*|عاوز\w*|انا|احنا|ابني|بنتي)\b)"
)


def without_leading_so(query: str) -> str:
    """Drop an opening "طب" that means "so", not "medicine"."""
    question = normalize_query_text(query)
    match = re.match(r"^طب[،,]? +و(?:(?:ال)?(?:جامعه|مدينه) )?(.*)", question)
    if match and (
        _COUNTRY_WORDS.match(match[1])
        or any(names.match(match[1]) for names in _PLACES.values())
    ):
        return match[1]
    return _SO.sub("", question)


def _focus(query: str) -> set[str]:
    question, appended = _question_text(query)
    if question.startswith("طب"):
        question = _question_text(without_leading_so(query.splitlines()[0]))[0]
    focus = {tag for tag, cue in _FOCUS_CUES.items() if cue.search(question)}
    level = re.search(r"(?:study level|المرحله الدراسيه)[^:]*:(.*)", appended)
    if level and not focus & _LEVELS:
        focus |= {tag for tag in _LEVELS if _FOCUS_CUES[tag].search(level.group(1))}
    if focus >= _LEVELS:
        focus -= _LEVELS
    if focus >= _SECTORS:
        focus -= _SECTORS
    if "dent" in focus and re.search(r"طب (?:ال)?اسنان", question):
        focus.discard("med")
    if _after_graduation(question):
        focus.add("after")
        if re.search(r"\bwhile\b|\bduring\b|اثناء|بدرس", question):
            focus.add("during")
    elif _DURING_STUDY.search(question):
        focus.add("during")
    elif re.search(r"topic: work after graduation|(?:المتابعه|المقارنه): العمل بعد التخرج", appended):
        # "And in Spain?" after a question about graduates.
        focus.add("after")
    if re.search(r"how long|processing|duration|\btakes?\b|قد ايه|كم (?:تستغرق|تاخذ|مده)|مده|بتاخد|تستغرق", question):
        focus.add("time")
    if _COST.search(question) and not re.search(r"قد ايه", question):
        focus.add("fee")
    if re.search(r"appeal|refus|reject|اترفض|رفض|مرفوض|اعترض|تظلم", question):
        # Appeals are neither the usual duration nor the fee.
        focus -= {"time", "fee"}
    return focus


def subject_names(query: str) -> list[tuple[str, str]]:
    """Name the subjects a question is limited to, in English and Arabic."""
    return [_SUBJECT_NAMES[tag] for tag in sorted(_focus(query) & _SUBJECTS)]


def asks_after_graduation(query: str) -> bool:
    focus = _focus(query)
    return "after" in focus and "during" not in focus


def asks_which_country_after_graduation(query: str) -> bool:
    """"Which country gives graduates longest?", with no country named."""
    question = normalize_query_text((query or "").splitlines()[0])
    return (
        asks_after_graduation(query) and detect_topics(query) == ["work"]
        and bool(re.search(r"\bcountr(?:y|ies)\b|\b(?:ال)?(?:دول|دوله|بلد|بلاد)\b", question))
        and not re.search(r"egypt|\bgulf\b|equivalen|recogni|military|مصر|خليج|معادل|معترف|تجنيد|جيش", question)
    )


def asks_during_and_after(query: str) -> bool:
    return {"during", "after"} <= _focus(query)


def _job_search_stay(answer: str) -> dict | None:
    """Read one country's verified after-graduation fact."""
    line = next((
        item for item in answer.splitlines()
        if re.search(r"after graduation:|بعد التخرج:", item, re.IGNORECASE)
    ), "")
    text = normalize_query_text(line)
    stay = {
        "months": 0, "up_to": bool(re.search(r"up to|حتي|كحد اقصي", text)), "apply": None,
        "blocked": bool(re.search(r"working is not allowed|بدون عمل", text)),
        "allowed": bool(re.search(r"with the right to work|مع حق العمل", text)),
    }
    if re.search(r"no dedicated graduate residence|لا يوجد تصريح اقامه مخصص", text):
        return stay
    # "Apply within 6 months" is a deadline, not the length of the stay.
    deadline = re.search(r"apply within (\d+) months|التقديم خلال (\d+) (?:اشهر|شهرا|شهور)", text)
    if deadline:
        if not re.search(r"residence of up to one year|اقامه لمده سنه", text):
            return None
        return {**stay, "months": 12, "up_to": True, "apply": int(deadline[1] or deadline[2])}
    length = re.search(r"(\d+)[- ]months?\b|(\d+) (?:شهرا|اشهر|شهور|شهر)\b", text)
    return {**stay, "months": int(length[1] or length[2])} if length else None


def longer_stay_lead(query: str, sections: list[tuple[str, str]], language: str) -> str | None:
    """Say which country gives graduates longer, from the facts listed below it.

    None unless the fact of every country can be read.
    """
    if "after" not in _focus(query):
        return None
    stays = [(label, _job_search_stay(answer)) for label, answer in sections]
    if len(stays) < 2 or any(stay is None for _, stay in stays):
        return None
    english = language == "en"

    def joined(items):
        if english:
            return ", ".join(items[:-1]) + " and " + items[-1] if len(items) > 1 else items[0]
        return " و".join(items)

    def span(stay, up_to=None):
        months, up_to = stay["months"], stay["up_to"] if up_to is None else up_to
        if english:
            return ("up to " if up_to else "") + f"{months} months"
        return ("حتى " if up_to else "") + (f"{months} أشهر" if months <= 10 else f"{months} شهرًا")

    given = sorted((item for item in stays if item[1]["months"]), key=lambda item: -item[1]["months"])
    none = [label for label, stay in stays if not stay["months"]]
    if not given:
        return None
    best = [item for item in given if item[1]["months"] == given[0][1]["months"]]
    rest = given[len(best):]
    names = joined([label for label, _ in best])
    length = span(best[0][1], all(stay["up_to"] for _, stay in best))
    if len(best) > 1 and not rest and not none:
        lead = (f"The stay to look for work after graduation is equally long in {names}: {length}." if english
                else f"مدة الإقامة للبحث عن عمل بعد التخرج متساوية في {names}: {length}.")
    else:
        if english:
            longer = "longest" if len(stays) > 2 else "longer"
            lead = f"{names} {'give' if len(best) > 1 else 'gives'} the {longer} stay to look for work after graduation: {length}"
        else:
            lead = f"المدة الأطول للإقامة والبحث عن عمل بعد التخرج في {names}: {length}"
        if rest:
            others = [f"{span(stay)} {'in' if english else 'في'} {label}" for label, stay in rest]
            lead += (", compared with " if english else "، مقابل ") + joined(others)
        lead += "."
    if none:
        lead += (f" {joined(none)} has no job-search residence for graduates." if english
                 else f" ولا يوجد في {joined(none)} تصريح إقامة مخصص للخريجين.")
    blocked = [label for label, stay in given if stay["blocked"]]
    allowed = [label for label, stay in given if stay["allowed"]]
    if blocked:
        lead += (f" However, working is not allowed during that stay in {joined(blocked)}" if english
                 else f" لكن العمل غير مسموح خلال هذه المدة في {joined(blocked)}")
        if allowed:
            lead += (f", while {joined(allowed)} allows it" if english else f"، بينما هو مسموح في {joined(allowed)}")
        lead += "."
    for label, stay in given:
        if stay["apply"]:
            lead += (f" In {label}, the graduate must apply within {stay['apply']} months; that is the deadline, not the length of the stay."
                     if english else
                     f" وفي {label} يجب التقديم خلال {stay['apply']} أشهر، وهذا موعد التقديم وليس مدة الإقامة.")
    return lead


def names_tuition_only(query: str) -> bool:
    """Tell "tuition fees" from "study costs", which also means living costs."""
    question = _question_text(query)[0]
    return bool(_TUITION.search(question)) and not _BROAD_COST.search(question)


def study_level(query: str) -> tuple[str, str] | None:
    levels = _focus(query) & _LEVELS
    if levels == {"bach"}:
        return "Bachelor's", "بكالوريوس"
    if levels == {"mast"}:
        return "Master's", "ماجستير"
    return None


def _allowed(topic: str, tags: set[str], focus: set[str]) -> bool:
    def fits(group, strict=False):
        wanted, offered = focus & group, tags & group
        return not wanted or bool(wanted & offered) or (not offered and not strict)

    if topic == "tuition":
        # A rule covering one level excludes the other; subjects are strict so
        # a medicine question never lists unrelated programmes.
        return fits(_SUBJECTS, strict=True) and fits(_LEVELS) and fits(_SECTORS)
    if topic == "language":
        return fits(_LEVELS)
    if topic in {"housing", "living"}:
        return fits(_CITIES, strict=True)
    if topic == "work":
        return fits({"during", "after"})
    if topic == "scholarship":
        return fits(_SECTORS)
    if topic == "admission":
        return "prep" not in tags or not focus & _SUBJECTS
    return True


def _ranges_are_ordered(template: str, values: tuple) -> bool:
    """Reject numbers that extraction has shuffled ("1,100–850")."""
    return all(
        float(values[int(low)]) <= float(values[int(high)])
        for low, high in re.findall(r"\{(\d+)\}–\{(\d+)\}", template)
    )


def _matched_rules(country: str, topic: str, chunks: list[dict]) -> list[dict]:
    texts = [(chunk, _compact(chunk.get("text", ""))) for chunk in chunks]
    matched, essential = [], []
    for topics, tags, pattern, english, arabic in RULES[country]:
        if topic not in topics.split():
            continue
        tags = set(tags.split())
        found = False
        if pattern is None:
            matched.append({"tags": tags, "values": (), "chunk": None, "text": (english, arabic)})
            continue
        for chunk, text in texts:
            hit = _compile(pattern).search(text)
            if hit and _ranges_are_ordered(english, hit.groups()):
                values = tuple(_format_number(v) for v in hit.groups())
                matched.append({"tags": tags, "values": values, "chunk": chunk, "text": (english, arabic)})
                found = True
                break
        if "!" in tags:
            essential.append(found)
    return matched if essential and all(essential) else []


# Germany's other topics already have dedicated formatters that cover the
# guide's much longer Germany chapters.
_GERMANY_TOPICS = {"dates", "visa", "funds", "language", "documents", "living", "housing", "work", "residence", "masters"}

_AMOUNT = re.compile(r"(€|US\$|PLN |EGP )(\{\d+\}(?:–\{\d+\})?)")
_CURRENCY_CODES = {"€": "EUR", "US$": "USD", "PLN ": "PLN", "EGP ": "EGP"}


# Questions the guide cannot answer. Saying so directly is more reliable than
# asking the model to notice that the evidence is missing.
_NOT_STATED = {
    "exchange": (
        "The guide does not state today's exchange rate. Please check a bank or an official source.",
        "لا يذكر الدليل سعر الصرف اليوم. يُرجى الرجوع إلى بنك أو مصدر رسمي.",
    ),
    "scholarship": (
        "The guide does not describe any specific scholarship programme or its conditions for this country.",
        "لا يذكر الدليل برنامج منح دراسية محددًا أو شروطه لهذه الدولة.",
    ),
}


def _render(rule: dict, index: int) -> str:
    template = rule["text"][index]
    if index == 0:
        # Match the "600 EUR" style used by the application's other answers.
        template = _AMOUNT.sub(
            lambda m: f"{m.group(2)} {_CURRENCY_CODES[m.group(1)]}", template
        )
    return template.format(*rule["values"])


# Repair P1: a question about one named university, or about one step, is
# answered with that fact. Each pattern must match; everything else is untouched.
# The key is the name as it appears in the English facts.
_ONE_UNIVERSITY = {
    "إيطاليا": {
        "Sapienza": r"sapienza|سابينزا", "University of Turin": r"university of turin|جامعه تورينو",
        "University of Bologna": r"universit\w* (?:of|in) bologna|bologna universit|جامعه بولونيا", "University of Padua": r"padua|padova|بادوفا",
        "Politecnico di Milano": r"politecnico di milano|polimi|بوليتكنيكو ميلانو",
        "Politecnico di Torino": r"politecnico di torino|polito\b|بوليتكنيكو تورينو", "Bocconi": r"bocconi|بوكوني",
    },
    "المجر": {
        "Debrecen": r"debrecen|ديبريسن|ديبرسن", "Szeged": r"szeged|سيجد", "Pécs": r"\bp[eé]cs\b|بيتش", "BME": r"\bbme\b",
        "ELTE": r"\belte\b", "Corvinus": r"corvinus|كورفينوس", "Semmelweis": r"semmelweis|سيملفايس|سيميلفايس", "IBS": r"\bibs\b",
    },
    "تركيا": {
        "METU": r"\bmetu\b|middle east technical|الشرق الاوسط التقنيه", "Medipol": r"medipol|ميديبول",
        "BAU": r"\bbau\b|bah[cç]e[sş]ehir|بهتشه", "Koç": r"\bko[cç]\b|كوتش", "Bilkent": r"bilkent|بيلكنت", "Sabancı": r"sabanc[iı]|سابانجي",
    },
    "إسبانيا": {"IE University": r"\bie\b", "Universidad Europea": r"universidad europea|الجامعه الاوروبيه"},
    # "A Warsaw university" and "a university in Warsaw" are any university there.
    "بولندا": {
        "Public, University of Warsaw": r"(?<!medical )\buniversity of warsaw\b|(?<!\ba )\bwarsaw university\b(?! of\b)|"
                                        r"جامعه وارسو\b(?! (?:التقنيه|الطبيه|لعلوم الحياه|للاقتصاد|الاقتصاديه))",
        "Warsaw University of Technology": r"warsaw university of technology|وارسو التقنيه",
        "Medical University of Warsaw": r"medical university of warsaw|warsaw medical university|وارسو الطبيه",
        "Jagiellonian": r"jagiellonian|ياجيلونيان", "Kozminski": r"ko[zź]mi[nń]ski|كوزمينسكي",
    },
    # "جامعة جورجيا" may mean any university in the country, so UG is left out.
    "جورجيا": {
        "Tbilisi State Medical University": r"tbilisi state medical|\btsmu\b|تبليسي الطبيه",
        "Batumi State University": r"batumi state university|جامعه باتومي", "Ilia State University": r"\bilia\b|ايليا",
        "Kutaisi International University": r"kutaisi international|جامعه كوتايسي",
        "Caucasus University": r"caucasus university|جامعه القوقاز\b(?! الدوليه)",
        "Caucasus International University": r"caucasus international|القوقاز الدوليه",
        "East European University": r"east european university|جامعه اوروبا الشرقيه",
    },
}
# The universities with a fact of their own under another topic than tuition.
_ONE_UNIVERSITY_ELSEWHERE = {
    ("تركيا", "scholarship"): {"Medipol", "Sabancı", "Koç"},
    ("جورجيا", "language"): {"Ilia State University"},
}
# One university's part of the shared Hungarian IELTS fact, same numbers.
_ONE_UNIVERSITY_ENGLISH = {
    "BME": ("BME accepts IELTS {0} or TOEFL {1}.", "تقبل جامعة BME ‏IELTS {0} أو TOEFL {1}."),
    "ELTE": ("ELTE asks for IELTS {2}.", "تطلب جامعة ELTE ‏IELTS {2}."),
    "Corvinus": ("Corvinus asks for IELTS {2}.", "تطلب جامعة كورفينوس IELTS {2}."),
    "IBS": ("IBS asks for IELTS {3} for a bachelor's and {4} for a master's.", "تطلب IBS ‏IELTS {3} للبكالوريوس و{4} للماجستير."),
}
_GENERAL_ENGLISH = ("The general requirement is English at B2 level.", "المستوى العام المطلوب هو B2 في الإنجليزية.")
_KOC_MEDICINE = (
    "Private, Koç (2025/2026): US${1} for medicine; the general fee is US${0}.",
    "خاص، كوتش (2025/2026): {1} دولار للطب، والرسوم العامة {0} دولار.",
)
_MORE_THAN_ONE = re.compile(
    r"\bother\b|\bothers\b|\bcompar|\bthan\b|\bcheap|\bbest\b|\ball\b|\bvs\b|\bversus\b|\balternativ|\blist\b|\bwhich\b|\buniversities\b|"
    r"قارن|مقارن|غيرها|باقي|ارخص|اغلي|افضل|احسن|انهي|\bالجامعات\b|\bجامعات\b|بديل"
)
_SPAIN_EQUIVALENCY = re.compile(
    r"homologa|(?:equivalen|equate|recogni[sz])\w*.{0,60}(?:secondary|high school|school certificate|thanaweya)|"
    r"(?:secondary|high school|school certificate|thanaweya).{0,60}(?:equivalen|equate|recogni[sz])|"
    r"(?:عادل|معادل).{0,30}ثانوي|ثانوي.{0,30}(?:عادل|معادل)"
)
_PCE_SCORE = re.compile(
    r"how many (?:pce )?(?:subjects|exams)|number of subjects|\bscore|\bgrade|\bmarks?\b|(?:كم|كام) ماده|عدد المواد|درجه|درجات|درجتي|مجموع"
)
_ASKS_ANOTHER_THING = re.compile(
    r"\bwhen\b|\bdates?\b|\bdeadline|\bhow long\b|\bfees?\b|\bcosts?\b|\bhow much\b|\bsessions?\b|\badmission|\bdocuments?\b|"
    r"امتي|\bمتي\b|موعد|مواعيد|مده|قد ايه|رسوم|تكلف|بكام|دوره|دورات|القبول|شروط|الاوراق|المستندات"
)


def _requested_facts(query: str, country: str, topic: str, chosen: list[dict]) -> list[dict] | None:
    """The facts of the one university or step asked about, most direct first.

    None unless the question matches exactly and its fact was found.
    """
    question = normalize_query_text((query or "").splitlines()[0])
    if _asks_yes_no(query) or _MORE_THAN_ONE.search(question):
        return None

    def named(text):
        return [rule for rule in chosen if text in rule["text"][0]]

    if country == "إسبانيا" and topic == "admission" and not _ASKS_ANOTHER_THING.search(question):
        equivalency, pce = bool(_SPAIN_EQUIVALENCY.search(question)), bool(re.search(r"\bpce\b", question))
        if equivalency == pce or re.search(r"uned", question) or (pce and not _PCE_SCORE.search(question)):
            return None
        first = named("Step 1, equivalency") if equivalency else named("Step 3, PCE exams")
        # The assessment is the next step, and the score the exams add to.
        return first + named("Step 2, assessment") if first else None
    elsewhere = _ONE_UNIVERSITY_ELSEWHERE.get((country, topic))
    if topic not in {"tuition", "language"} and elsewhere is None:
        return None
    names = [name for name, cue in _ONE_UNIVERSITY.get(country, {}).items() if re.search(cue, question)]
    if len(names) != 1:
        return None
    if elsewhere is not None:
        facts = named(names[0]) if names[0] in elsewhere else []
        if facts and topic == "language":
            # The guide states this law right after Ilia's rule.
            facts += named("A new law from June 2026")
        return facts or None
    if topic == "tuition":
        facts = named(names[0])
        if names[0] == "Koç" and "med" in _focus(query):
            # The same two figures, with the one asked about first.
            facts = [{**rule, "text": _KOC_MEDICINE} for rule in facts]
        return facts or None
    shared = [rule for rule in named("ELTE and Corvinus ask for IELTS") if rule["values"]]
    if names[0] not in _ONE_UNIVERSITY_ENGLISH or not shared or not re.search(r"ielts|toefl|ايلتس|ايلتز|توفل|english|انجليزي", question):
        return None
    return [{**shared[0], "text": _ONE_UNIVERSITY_ENGLISH[names[0]]}, {**shared[0], "text": _GENERAL_ENGLISH}]


# Words a question about the residence permit may consist of. The facts are put in
# another order only when every word is known and asks for one thing, so "the time
# allowed to apply", "the income needed" or a second question never qualifies.
_RESIDENCE_NOUNS = frozenset("اقامه الاقامه اقامته اقامتها residence residency".split())
_RESIDENCE_NEUTRAL = frozenset((
    "تصريح التصريح بطاقه كارت الطالب طالب للطالب الطلاب طلاب ابني ابنتي بنتي للدراسه الدراسيه في هو هي كم كام ما ايه قد "
    "what is the a of for in student student's students my son son's daughter daughter's permit card"
).split())
# For each thing: the words that ask for it, the words that may go with them, and
# the wording that shows a stored fact gives it.
_RESIDENCE_ASKS = {
    "duration": (
        frozenset("مده مدته مدتها صلاحيه صلاحيته صلاحيتها valid validity duration last".split()),
        frozenset("how long does".split()),
        re.compile(r"\blasts\b|\bcovers the length of study\b"),
    ),
    "fee": (
        frozenset("رسوم تكلفه سعر بكام بتتكلف fee fees cost price much".split()),
        frozenset("how much does".split()),
        re.compile(r"\bfees?\b[^.]*\{\d+\}", re.IGNORECASE),
    ),
    # "Renewable" does not say how or when to renew.
    "renewal": (
        frozenset("تجديد يجدد تجدد تتجدد بتتجدد يتجدد بيتجدد اجدد نجدد renew renewed".split()),
        frozenset("ازاي كيف متي امتي how when do i we".split()),
        re.compile(r"\brenew(?:ed)?\b", re.IGNORECASE),
    ),
}


# Lines the UI and the API add below the question; they are not the user's words.
_ADDED_LINE = re.compile(
    r"\s*(?:study (?:country|level)(?: context)?|(?:follow-up|comparison) topic|requested cost categories|preferred currency|student profile context.*|"
    r"(?:سياق )?الدوله المقصوده|المرحله الدراسيه|موضوع (?:المتابعه|المقارنه)|فيات التكاليف المطلوبه|العمله المفضله)\s*:"
)


def _residence_question(query: str) -> str | None:
    """The one thing asked about the permit, or None when anything is unclear.

    Every line the user wrote counts: a second line may finish the question or
    ask for something else.
    """
    question = " ".join(
        _question_text(line)[0] for line in (query or "").splitlines()
        if not _ADDED_LINE.match(normalize_query_text(line))
    )
    if len(re.findall(r"[?؟]", question)) > 1 or re.search(r"[،,؛;:]", question):
        return None
    words = set(re.findall(r"[\w']+", question))
    asked = [kind for kind, (cues, _, _) in _RESIDENCE_ASKS.items() if words & cues]
    if not words & _RESIDENCE_NOUNS or len(asked) != 1:
        return None
    cues, companions, _ = _RESIDENCE_ASKS[asked[0]]
    return asked[0] if words <= _RESIDENCE_NOUNS | _RESIDENCE_NEUTRAL | cues | companions else None


def _residence_facts_in_order(query: str, chosen: list[dict]) -> list[dict]:
    """The same facts, with those giving the one thing asked for in front."""
    asked = _residence_question(query)
    if asked is None:
        return chosen
    gives = _RESIDENCE_ASKS[asked][2]
    return sorted(chosen, key=lambda rule: not gives.search(rule["text"][0]))


# "Which is cheaper, X or Y?" and "is X expensive?" name no topic, so the model used
# to judge from raw text and mixed currencies and periods. The stored fees are shown
# instead, without a verdict or a conversion.
_PRICE = re.compile(
    r"\bcheap\w*|\bexpensive\b|\bhow much\b|\bcosts?\b|\bfees?\b|\bارخص\b|\bاغلي\b|\bاوفر\b|\bغالي(?:ه|ين)?\b|\bرخيص(?:ه|ين)?\b|\bبكام\b|\bمصاريف|\bرسوم"
)
_IS_EXPENSIVE = re.compile(r"\bcheap\b|\bexpensive\b|\bغالي(?:ه)?\b|\bرخيص(?:ه)?\b")
_NOT_ONLY_THIS_PRICE = re.compile(
    r"\bbest\b|\bbetter\b|\brank|\bielts\b|\btoefl\b|\benglish\b|\bscores?\b|\bgrades?\b|\bexams?\b|\btests?\b|\bquestions\b|\brounds?\b|\bintakes?\b|"
    r"\binstal|\bdorm|\bhousing|\baccommodation|\brent\b|\brooms?\b|\bliving\b|\bfood\b|\btransport|\bvisa|\bresidence|\binsurance|\bscholar|\bdiscount|"
    r"\bapply|\bapplication|\bdeadline|احسن|افضل|ترتيب|ايلتس|ايلتز|توفل|انجليزي|لغه|درجه|درجات|مجموع|معدل|امتحان|اختبار|سؤال|دفعه|دفعات|قسط|تقسيط|"
    r"سكن|ايجار|غرفه|شقه|معيش|اكل|مواصلات|تاشير|فيزا|اقام|تامين|منح|خصم|تخفيض|اعفاء|تقديم|موعد"
)


# Also left to the usual answer when the question was already read as one about tuition.
_NOT_TUITION = re.compile(r"\bdeposit|\breserv|\blanguage\b|عربون|حجز")
# A subject like any other. _focus misses "law tuition": there "law" may be legislation.
_LAW = re.compile(r"\blaw\b|حقوق")
_JOINS = re.compile(r"\b(?:or|and|with|vs|versus|than|against|ولا|ام|او|مع)\b")


def _may_name_a_third(question: str, first: tuple, second: tuple, tuition: bool) -> bool:
    """True when anything besides the two universities may be compared."""
    before, between, after = question[:first[0]], question[first[1]:second[0]], question[second[1]:]
    # the Arabic "and" is written onto the next word: "وجامعة لودز"
    if re.search(r"\bو(?:جامعه )?$", before) or re.search(r"\bو(?:ال)?جامعه \w", f"{between}|{after}"):
        return True
    opening = re.split(r"[,،]", before)
    return tuition and bool(
        len(_JOINS.findall(question)) > 1
        or _NAMED_PLACE.search(f"{before} {between} {after}")
        # "Lodz, X and Y"; but "in Poland, X or Y" only names the country.
        or len(opening) > 1 and not re.search(rf"(?:{_COUNTRY_WORDS.pattern})\W*$", opening[-2])
        or len(re.findall(r"\bو", between)) > 1 or re.search(r"\bو\w", after)
    )


def _named_fees(
    query: str, country: str, chunks: list[dict], language: str, tuition: bool = False
) -> dict | None:
    """The stored fees of two named universities, or of one asked "is it expensive?".

    "tuition": the question was already read as one about tuition only. None then
    leaves it to the usual answer, so anything unclear must return None.
    """
    lines = [
        normalize_query_text(line) for line in (query or "").splitlines()
        if line.strip() and not _ADDED_LINE.match(normalize_query_text(line))
    ]
    if len(lines) != 1 or not (tuition or _PRICE.search(lines[0])) or _NOT_ONLY_THIS_PRICE.search(lines[0]):
        return None
    question = lines[0]
    if tuition and _NOT_TUITION.search(question):
        return None
    found = sorted(
        (match.start(), match.end(), name)
        for name, cue in _ONE_UNIVERSITY.get(country, {}).items()
        if (match := re.search(cue, question))
    )
    if len(found) == 1:
        # "The most expensive" and "cheaper than ..." ask about others too.
        if not _IS_EXPENSIVE.search(question) or re.search(
            r"\bmost\b|\bmore\b|\bless\b|\bthan\b|\bcompar|\bor\b(?! (?:not|cheap|expensive)\b)|\bولا\b(?! (?:لا|رخيصه?|غاليه?)\b)|\bعن\b|\bمن\b", question
        ):
            return None
    elif len(found) != 2 or re.search(r"[,،]", question[found[0][1]:found[1][0]]) or len(
        re.findall(r"\bor\b|\bولا\b|\bام\b|\bاو\b", question)
    ) > 1:
        # A third university may be meant that the guide does not have.
        return None
    elif _may_name_a_third(question, *found, tuition):
        return None

    rules = _matched_rules(country, "tuition", chunks)
    law = bool(_LAW.search(question))
    if tuition or law:
        focus = _focus(query) | ({"law"} if law else set())
        if tuition and len(focus & _SUBJECTS) > 1:
            return None
        fitting = [rule for rule in rules if _allowed("tuition", rule["tags"], focus)]
        # Without a recognised topic the model would answer instead, so a university
        # with no law fee keeps its stored fees.
        if tuition or all(any(name in rule["text"][0] for rule in fitting) for *_, name in found):
            rules = fitting
    chosen, periods = [], []
    for _, _, name in found:
        own = [rule for rule in rules if name in rule["text"][0]]
        if not own:
            return None
        chosen += [rule for rule in own if not any(rule is other for other in chosen)]
        text = " ".join(rule["text"][0] for rule in own)
        periods.append({word for word in ("per semester", "per year", "for the first year") if word in text})
    english = language == "en"
    answer, used = [], []
    for rule in chosen:
        page = None
        if rule["chunk"] is not None:
            if "nopage" not in rule["tags"]:
                page = (rule["chunk"].get("metadata") or {}).get("page")
            if not any(rule["chunk"] is chunk for chunk in used):
                used.append(rule["chunk"])
        suffix = "" if page is None else f" (p. {page})" if english else f" (ص. {page})"
        answer.append(f"- {_render(rule, 0 if english else 1)}{suffix}")
    if not used:
        return None
    parts = ["These are the fees the guide gives:" if english else "هذه الرسوم التي يذكرها الدليل:", "\n".join(answer)]
    texts = " ".join(rule["text"][0] for rule in chosen)
    by_semester = ["per semester" in period for period in periods]
    not_tuition = [rule for rule in chosen if "Universidad Europea" in rule["text"][0]]
    if len(found) == 2 and not_tuition:
        test, reservation = not_tuition[0]["values"]
        parts.append(
            f"The guide gives no tuition figure for Universidad Europea: the {test} EUR and {reservation} EUR are admission-test and reservation fees, not tuition."
            if english else
            f"لا يذكر الدليل رسومًا دراسية للجامعة الأوروبية: {test} يورو لاختبار القبول و{reservation} يورو رسوم حجز، وليست رسومًا دراسية."
        )
    elif len(found) == 2 and (
        sum(sign in texts for sign in ("€", "US$", "PLN")) > 1
        or any(by_semester) and not all(period == {"per semester"} for period in periods)
    ):
        parts.append(
            "The currency or the period (semester or year) is not the same, so these figures cannot be compared directly."
            if english else "العملة أو المدة (فصل أو سنة) ليست واحدة، فلا يمكن مقارنة هذه الأرقام مباشرة."
        )
    elif len(found) == 2:
        parts.append(
            "The guide does not establish that these fees are for equivalent programmes or study levels, so this is not a like-for-like comparison."
            if english else "لا يوضح الدليل أن هذه الرسوم لبرامج أو مراحل دراسية متكافئة، لذلك لا تُعد هذه مقارنة بين حالتين متماثلتين."
        )
    # "direct": the model adds no opening sentence, and so no verdict.
    return {"answer": "\n\n".join(parts), "chunks": used, "direct": True}


def answer_from_guide(
    query: str,
    country: str,
    chunks: list[dict],
    language: str,
    topics: list[str] | None = None,
) -> dict | None:
    """Return an evidence-only answer, or None when the evidence is missing."""
    if country not in RULES:
        return None
    if _EXCHANGE_RATE.search(_question_text(query)[0]):
        return {"answer": _NOT_STATED["exchange"][language != "en"], "chunks": []}
    if topics is None:
        topics = detect_topics(query)
        if not topics:
            return _named_fees(query, country, chunks, language)
        if topics == ["tuition"] and (fees := _named_fees(query, country, chunks, language, True)):
            return fees
    if not topics:
        return None
    if topics == ["scholarship"] and not any(
        "scholarship" in rule[0].split() for rule in RULES[country]
    ):
        return {"answer": _NOT_STATED["scholarship"][language != "en"], "chunks": []}

    focus = _focus(query)
    overview = topics == list(_OVERVIEW_TOPICS)
    if country == "ألمانيا" and not overview and not set(topics) <= _GERMANY_TOPICS:
        subject_tuition = topics == ["tuition"] and focus & _SUBJECTS
        if not subject_tuition:
            return None
    index = 0 if language == "en" else 1
    sections, used, shown = [], [], set()
    direct = None
    for name in topics:
        topic = "visa" if name == "visa_fee" else name
        rules = _matched_rules(country, topic, chunks)
        if topic == "scholarship" and not any(
            "scholarship" in rule[0].split() for rule in RULES[country]
        ):
            return None
        if not rules:
            # Never present a partial answer as if it covered every topic.
            return None
        if overview:
            chosen = [rule for rule in rules if "!" in rule["tags"]]
        elif name == "visa_fee":
            chosen = [rule for rule in rules if "fee" in rule["tags"]]
        elif topic == "visa" and "time" in focus:
            chosen = [r for r in rules if r["tags"] & {"time", "fee"}] or rules
        elif topic == "visa" and "fee" in focus and len(topics) == 1:
            chosen = [r for r in rules if "fee" in r["tags"]] or rules
        else:
            chosen = [rule for rule in rules if _allowed(topic, rule["tags"], focus)]
            if len(topics) == 1:
                direct = _requested_facts(query, country, topic, chosen)
                chosen = direct or chosen
                if topic == "residence":
                    chosen = _residence_facts_in_order(query, chosen)

        lines = []
        subjects = focus & _SUBJECTS
        if topic == "tuition" and subjects and not chosen:
            names = "، ".join(_SUBJECT_NAMES[s][1] for s in sorted(subjects)) if index else ", ".join(
                _SUBJECT_NAMES[s][0] for s in sorted(subjects))
            lines.append(
                f"- لا يذكر الدليل رسومًا محددة لتخصص {names} في هذه الدولة. الأرقام العامة المذكورة:"
                if index else
                f"- The guide does not state a specific tuition figure for {names} in this country. The general figures it gives:"
            )
        if not chosen:
            chosen = rules
        for rule in chosen:
            text = _render(rule, index)
            if text in shown:
                continue
            shown.add(text)
            page = None
            if rule["chunk"] is not None:
                if "nopage" not in rule["tags"]:
                    page = (rule["chunk"].get("metadata") or {}).get("page")
                if not any(rule["chunk"] is chunk for chunk in used):
                    used.append(rule["chunk"])
            suffix = "" if page is None else f" (ص. {page})" if index else f" (p. {page})"
            lines.append(f"- {text}{suffix}")
        if lines:
            sections.append((TOPIC_LABELS[topic][index], lines))

    if not used:
        return None
    if len(sections) == 1:
        answer = "\n".join(sections[0][1])
    else:
        answer = "\n\n".join(f"{label}:\n" + "\n".join(lines) for label, lines in sections)
    # Such an answer already starts with the fact asked for.
    return {"answer": answer, "chunks": used, **({"direct": True} if direct else {})}


# --------------------------------------------------------------------------
# Opening sentence
# --------------------------------------------------------------------------
# The model may only *introduce* the facts above. Its text is checked here and
# dropped when in doubt; the facts themselves are never passed through it.

_EGYPTIAN = re.compile(
    r"\b(?:ينفع|عايز|عايزه|عاوز|عاوزه|محتاج|محتاجه|ايه|ازاي|بكام|كام|فين|امتي|ليه|مش|مفيش|دلوقتي|لسه|"
    r"اشتغل|هشتغل|شغل|فلوس|الورق|ورق|اوصل|بتاع\w*|بتاخد|بيتكلف|بتتكلف|هصرف|هيكلف|هتكلف|معايا|عندي|انهي|طب|طيب|"
    r"اقدم|ادخل|عشان|ممكن اعمل|لازم اعمل)\b|^فيه? (?:حد|امتحان|منح|تامين|رسوم|فرصه|سن)\b"
)
_YES_NO = re.compile(
    r"^(?:so |and |but )?(?:can|could|is|are|am|do|does|will|would|may|should|must|has|have)\b|"
    r"^(?:و|طب |طيب )?(?:هل|ينفع|ممكن|اقدر|لازم|محتاج|محتاجه|في|فيه)\b(?! (?:ايه|كام))|\b(?:ينفع|هل)\b"
)
_YES = re.compile(r"^(?:yes|نعم|ايوه|اه)\b")
_NO = re.compile(r"^(?:no|لا|لاء)\b")
_NEGATION = re.compile(
    r"\b(?:no|not|never|without|cannot|isn't|doesn't|don't|لا|لم|ليس|ليست|غير|بدون|دون|مش|مفيش|ولا|فلا|محدود|وغير|وبدون|ودون|وليس)\b|n't\b"
)
_NUMBER_WORDS = {
    "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "hundred": 100, "thousand": 1000,
    "سنتين": 2, "سنتان": 2, "شهرين": 2, "شهران": 2, "ثلاث": 3, "ثلاثه": 3, "تلات": 3, "اربع": 4, "اربعه": 4,
    "خمس": 5, "خمسه": 5, "ست": 6, "سته": 6, "سبع": 7, "سبعه": 7, "ثمانيه": 8, "ثماني": 8, "تمانيه": 8, "تسع": 9,
    "تسعه": 9, "عشر": 10, "عشره": 10, "اثني": 12, "اثنا": 12, "عشرين": 20, "عشرون": 20, "ثلاثين": 30, "ثلاثون": 30,
}
# A figure that belongs to one university or city must not be given as a
# country-wide rule.
_NAMED_PLACE = re.compile(
    r"warsaw|kozminski|jagiellonian|vistula|wsb|civitas|krak[oó]w|wroc[lł]aw|gda[nń]sk|bme|elte|corvinus|\bibs\b|semmelweis|debrecen|"
    r"szeged|p[eé]cs|budapest|sapienza|turin|torino|bologna|padua|milan|politecnico|bocconi|madrid|barcelona|catalonia|valencia|"
    r"carlos iii|europea|\bie\b|metu|medipol|\bbau\b|bilkent|sabanci|sabancı|\bkoc\b|\bkoç\b|istanbul|ilia|batumi|tbilisi|kutaisi|caucasus|"
    r"وارسو|كوزمينسكي|ياجيلونيان|كراكوف|فروتسواف|جدانسك|كورفينوس|سيملفايس|ديبريسن|سيجد|بيتش|بودابست|سابينزا|تورينو|بولونيا|بادوفا|"
    r"ميلانو|بوليتكنيكو|بوكوني|مدريد|برشلونه|كتالونيا|فالنسيا|كارلوس|ميديبول|بهتشه|بيلكنت|سابانجي|كوتش|اسطنبول|ايليا|باتومي|تبليسي|كوتايسي|القوقاز"
)
# Different spellings of one unit; a number must keep the unit it has in the facts.
_UNITS = tuple(
    re.compile(pattern) for pattern in (
        r"eur\b|euros?\b|يورو", r"usd\b|(?:us )?dollars?\b|دولار", r"pln\b|zloty|زلوتي", r"gel\b|lari\b|لاري",
        r"lira|ليره", r"egp\b|جنيه", r"%|percent|في الميه|بالميه", r"hours?\b|ساع", r"(?:working |full |half )?days?\b|يوم|ايام",
        r"weeks?\b|اسبوع|اسابيع", r"months?\b|شهر|شهور|اشهر", r"years?\b|سنه|سنوات|سنين|عام",
    )
)
_FILLER = set(
    "yes no not the and for you your are can with that this from but have has must need needs will would may also "
    "only into per any all there their they its it's than then when which what who how about more most other others some "
    "these those such both each does did done depending depends generally usually however although because while between "
    "son daughter child kid he she him her his while certificate degree use used using get have take takes give gives allowed able there's you're "
    "egyptian egyptians country student students study studying university "
    "universities public private apply applying application required requires require requirement requirements accepted "
    "accept accepts official approximately around least cost costs include includes including".split()
) | {normalize_query_text(word) for word in (
    "نعم لا أيوه لأ يمكن يمكنك ممكن ينفع تقدر تستطيع يجب لازم محتاج تحتاج يحتاج الى إلى على من في عن مع هذا هذه ذلك التي الذي اللي "
    "أن إن كان يكون هو هي أو ثم لكن بس كل أي هناك فيه عشان لأن حسب استخدام تستخدم تمنح تعطي معايا عندي اقدم اقدر يمكنني يمكننا أثناء وأنا وهو وهي وهما بدرس بيدرس بتدرس يدرس تدرس ابني بنتي ابن بنت ولدي ادخل يدخل تدخل اجيب اجيبه يجيب معين معينة عايز عاوز هناك الطالب الطلاب طالب للطالب للطلاب مصري مصرية المصرية المصريين "
    "الدراسة للدراسة دراسة جامعة الجامعة الجامعات جامعات حكومية الحكومية خاصة مطلوب المطلوب مقبولة مقبول تقبل بيقبل التقديم تقديم "
    "تقدم شرط شروط أيضا أيضًا كمان حوالي تقريبا نحو بين حتى لحد بشكل عام مش مفيش ده دي دول انت أنت لك ليك عندك معاك"
).split()}


_QUESTION_WORDS = set("can could does are the for any there has have will would may should must".split()) | {"هل", "ينفع", "ممكن"}


def is_egyptian(query: str) -> bool:
    return bool(_EGYPTIAN.search(_question_text(query)[0]))


def _plain(text: str) -> str:
    text = normalize_query_text(text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩٪", "0123456789%")))
    return re.sub(r"(?<=\d)[,٬](?=\d{3})", "", text).replace("’", "'")


def _facts_only(answer: str) -> str:
    """The displayed facts without bullets and page references."""
    text = re.sub(r"\s*\((?:p|ص)\. \d+\)", "", answer)
    return re.sub(r"[\u200e\u200f]", "", text)


# "Until when must I apply" or "how much must I show" is not a yes/no question,
# even when it also contains a word such as "must".
_ASKS_VALUE = re.compile(
    r"\bhow (?:much|many|long|far|soon)\b|\bwhen\b|\bwhat\b|\bwhich\b|\bwhere\b|\bprice\b|"
    r"\bقد ايه\b|\bامتي\b|\bمتي\b|\bكام\b|\bبكام\b|\bكم\b|\bايه\b|\bفين\b|\bاين\b"
)
_ASKS_PRICE = re.compile(r"\bhow much\b|\bprices?\b|\bcosts?\b|\bfees?\b|\bبكام\b|\bسعر|\bتكلفه\b|\bرسوم")
_ASKS_TIME = re.compile(r"\bhow (?:long|soon)\b|\bwhen\b|\bdeadline\b|\bامتي\b|\bمتي\b|\bقد ايه\b(?!.*(?:فلوس|مبلغ))|\bمده\b|\bموعد")
_TIME_VALUE = re.compile(
    r"\d+ ?(?:-|to )?.{0,12}(?:day|week|month|year|hour|يوم|ايام|اسبوع|اسابيع|شهر|اشهر|شهور|سنه|سنوات|ساعه)|"
    r"\b(?:one|two|three|a) (?:day|week|month|year)|(?:خلال|مده) شهر|شهرين|سنتين|"
    r"january|february|march|april|\bmay\b|june|july|august|september|october|november|december|"
    r"يناير|فبراير|مارس|ابريل|مايو|يونيو|يوليو|اغسطس|سبتمبر|اكتوبر|نوفمبر|ديسمبر"
)
# Words that turn a permission into a conditional one. Leaving one out changes
# the answer: "can apply after completing the first year" is not "can apply".
_CONDITION = re.compile(r"\b(after|only|unless|except)\b|\b(بعد|فقط|الا|بشرط)\b")
_YES_CONDITION = re.compile(r"\b(within|if)\b|\b(خلال|اذا|لو)\b")


def _asks_yes_no(query: str) -> bool:
    question = _question_text(query)[0]
    return bool(_YES_NO.search(question)) and not _ASKS_VALUE.search(question)


def _asks_several_things(query: str) -> bool:
    question = _question_text(query)[0]
    return len(re.findall(r"[?؟]", question)) > 1 or bool(re.search(
        r"\bor\b|\band (?:can|could|is|are|do|does|what|how|which|when)\b|\b(?:ولا|ام|او)\b|"
        r"(?<=\S )و(?:هل|ايه|ازاي|كام|بكام|لازم|ينفع|ما|كيف|كم)\b", question
    ))


# Lead-ins for questions that ask for a whole list. The model tends to name one
# item as if it were all of them, so these are fixed.
_LEAD_INS = {
    "admission": ("These are the university admission conditions the guide gives for {}:", "هذه شروط القبول الجامعي في {} كما وردت في الدليل:", "دي شروط القبول في جامعات {} زي ما الدليل ذكرها:"),
    "language": ("These are the language requirements the guide gives for {}:", "هذه متطلبات اللغة للدراسة في {} كما وردت في الدليل:", "دي متطلبات اللغة للدراسة في {} زي ما الدليل ذكرها:"),
    "documents": ("These are the documents the guide lists for studying in {}:", "هذه المستندات المطلوبة للدراسة في {} كما وردت في الدليل:", "ده الورق المطلوب للدراسة في {} زي ما الدليل ذكره:"),
    "tuition": ("These are the tuition fees the guide gives for {}:", "هذه الرسوم الدراسية في {} كما وردت في الدليل:", "دي مصاريف الدراسة في {} زي ما الدليل ذكرها:"),
    "living": ("These are the monthly living costs the guide gives for {}:", "هذه تكاليف المعيشة الشهرية في {} كما وردت في الدليل:", "دي مصاريف المعيشة في الشهر في {} زي ما الدليل ذكرها:"),
    "housing": ("This is what the guide says about student accommodation in {}:", "هذا ما يذكره الدليل عن سكن الطلاب في {}:", "ده اللي الدليل ذكره عن سكن الطلاب في {}:"),
    "visa": ("This is what the guide says about the student visa for {}:", "هذا ما يذكره الدليل عن تأشيرة الدراسة في {}:", "ده اللي الدليل ذكره عن فيزا الدراسة في {}:"),
    "funds": ("This is the proof of funds the guide describes for {}:", "هذا ما يذكره الدليل عن إثبات القدرة المالية للدراسة في {}:", "ده اللي الدليل ذكره عن الإثبات المالي للدراسة في {}:"),
    "insurance": ("This is what the guide says about health insurance in {}:", "هذا ما يذكره الدليل عن التأمين الصحي في {}:", "ده اللي الدليل ذكره عن التأمين الصحي في {}:"),
    "work": ("This is what the guide says about working in {}:", "هذا ما يذكره الدليل عن العمل في {}:", "ده اللي الدليل ذكره عن الشغل في {}:"),
    "residence": ("This is what the guide says about the residence permit in {}:", "هذا ما يذكره الدليل عن تصريح الإقامة في {}:", "ده اللي الدليل ذكره عن تصريح الإقامة في {}:"),
    "dates": ("These are the application dates the guide gives for {}:", "هذه مواعيد التقديم في {} كما وردت في الدليل:", "دي مواعيد التقديم في {} زي ما الدليل ذكرها:"),
    "scholarship": ("These are the fee reductions the guide mentions for {}:", "هذه تخفيضات الرسوم التي يذكرها الدليل في {}:", "دي تخفيضات المصاريف اللي الدليل ذكرها في {}:"),
    "several": ("This is what the guide says about your question on {}:", "هذا ما يذكره الدليل عن سؤالك حول {}:", "ده اللي الدليل ذكره عن سؤالك عن {}:"),
}


def lead_in(query: str, answer: str, country: str, language: str) -> str | None:
    """Introduce a list, or return None when one direct sentence is wanted."""
    several = _asks_several_things(query)
    facts = len(re.findall(r"(?m)^- ", answer))
    if not several and (_asks_yes_no(query) or facts <= 2):
        return None
    topics = detect_topics(query)
    key = topics[0] if len(topics) == 1 and not several and topics[0] in _LEAD_INS else "several"
    style = 0 if language == "en" else 2 if is_egyptian(query) else 1
    return _LEAD_INS[key][style].format(country)


def opening_prompt(query: str, answer: str, language: str) -> str:
    facts, question = _facts_only(answer), query.splitlines()[0].strip()
    if language == "en":
        lead = 'Start with "Yes," or "No,". ' if _asks_yes_no(query) else ""
        return f"""Facts:
{facts}

Student's question: {question}

Answer the student's question in one short English sentence. {lead}Reuse the words of the one fact that answers it, with the same numbers and units. Do not add anything that is not in the facts, do not list the other facts, and do not mention the facts or a study.

Answer:"""
    # Egyptian questions are drafted in standard Arabic too: the local model's
    # Egyptian is unreliable. to_egyptian() adapts the checked sentence.
    form = (
        "Examples of the form only:\n"
        "سؤال: هل يمكن التقديم بدون كشف حساب؟ الإجابة: لا، كشف الحساب مطلوب مع التقديم.\n"
        "سؤال: محتاج صورة شخصية؟ الإجابة: نعم، الصورة الشخصية مطلوبة.\n\n"
        if _asks_yes_no(query) else ""
    )
    lead = "Begin with «نعم،» or «لا،» and then state the fact. " if _asks_yes_no(query) else ""
    return f"""Facts:
{facts}

{form}Student's question: {question}

Answer the student's question in one complete, short sentence in Modern Standard Arabic (العربية الفصحى) only. {lead}Reuse the words of the one fact that answers it, with the same numbers and units. Do not add anything that is not in the facts, do not list the other facts, and do not mention the facts or a study.

الإجابة:"""


def polish_opening(opening: str) -> str:
    """Tidy the draft without changing what it says."""
    text = re.sub(r"\s+", " ", opening).strip().strip('"“”«»').strip()
    text = re.split(r"(?:الإجابة|Answer)\s*:\s*", text)[-1]
    if text and text[-1] not in ".!؟?":
        text += "."
    return text


def without_verdict(opening: str) -> str:
    """Drop a leading yes or no and keep the sentence that follows it."""
    text = re.sub(r"^(?:yes|no|نعم|لا)\s*[,،]\s*", "", opening, flags=re.IGNORECASE)
    return text[:1].upper() + text[1:]


# Whole phrases with one fixed Egyptian equivalent, longest first.
_TO_EGYPTIAN = (
    ("لا يوجد", "مفيش"), ("لا توجد", "مفيش"), ("لا يكفي", "مش كفاية"), ("لا تكفي", "مش كفاية"),
    ("لا يحتاج", "مش محتاج"), ("لا تسمح", "مش بتسمح"), ("لا يسمح", "مش بيسمح"),
    ("لا يمكنك", "مش هتقدر"), ("غير مقبولة", "مش مقبولة"), ("غير مقبول", "مش مقبول"), ("ليست", "مش"), ("ليس", "مش"),
    ("يمكن للطالب", "الطالب يقدر"), ("يمكن", "ممكن"), ("يمكنك", "تقدر"), ("يمكنه", "يقدر"), ("يلزم", "لازم"), ("يجب", "لازم"),
    ("التي", "اللي"), ("الذي", "اللي"), ("نحو", "حوالي"), ("تأشيرة", "فيزا"), ("أثناء الدراسة", "وانت بتدرس"),
)


def to_egyptian(opening: str) -> str:
    text = re.sub(r"^نعم(?=\s*[،,])", "أيوه", opening)
    text = re.sub(r"^لا(?=\s*[،,])", "لأ", text)
    for standard, egyptian in _TO_EGYPTIAN:
        text = re.sub(rf"(?<!\w){standard}(?!\w)", egyptian, text)
    return text


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W\d_]+(?:['-][^\W\d_]+)*", text)


def _stem(word: str) -> str:
    if re.match(r"[\u0600-\u06ff]", word):
        word = re.sub(r"^(?:(?:وال|بال)(?=\w{4})|(?:لل|ال|و|ب|ل)(?=\w{3}))", "", word)
        # A stem of one or two letters would match almost anything.
        word = re.sub(r"(?<=\w{3})(?:ات|ين|ون|ها|هم|يه|ه|ا)$", "", word)
        return word[:4]
    return word[:5]


def _numbers(text: str) -> set[float]:
    found = {float(number) for number in re.findall(r"\d+(?:\.\d+)?", text)}
    return found | {
        float(_NUMBER_WORDS[word]) for word in re.split(r"[\s-]+", " ".join(_words(text)))
        if word in _NUMBER_WORDS
    }


def _units_after(text: str) -> set[tuple[float, int]]:
    pairs = set()
    for match in re.finditer(r"\d+(?:\.\d+)?", text):
        near = text[match.end():match.end() + 26]
        # A range or list shares the unit that follows its last number.
        near = re.sub(r"^(?:\s*(?:-|–|to|and|or|الي|ل|و|او)\s*\d+(?:\.\d+)?)+", "", near)
        hits = [(hit.start(), index) for index, unit in enumerate(_UNITS) if (hit := unit.search(near))]
        if hits and min(hits)[0] <= 12:
            pairs.add((float(match.group()), min(hits)[1]))
    return pairs


def _ranges(text: str) -> set[tuple[float, float]]:
    return {
        (float(low), float(high)) for low, high in re.findall(
            r"(\d+(?:\.\d+)?)\s*(?:%|[^\W\d_]{2,6})?\s*(?:-|–|to|and|الي|لـ?|حتي)\s*(\d+(?:\.\d+)?)", text
        )
    }


def check_opening(query: str, answer: str, opening: str, language: str) -> str | None:
    """Return why an opening is unsafe to show, or None when it is acceptable."""
    text = opening.strip()
    if not text:
        return "empty"
    if len(text) > 420 or len(text.split()) > 65 or len(re.findall(r"[.!؟?](?:\s|$)", text)) > 3:
        return "too_long"
    if "\n" in text or re.match(r"[-*•#\d]", text) or re.search(r"[*#`|<>{}\[\]]|https?:", text):
        return "not_plain_prose"
    if text.endswith(("?", "؟")) or not re.search(r"[.!。]$", text):
        return "not_a_statement"

    facts, question = _plain(_facts_only(answer)), _plain(query.splitlines()[0])
    plain = _plain(text)
    known_words = set(_words(f"{facts} {question}".replace("-", " "))) | set(_words(facts))

    # Language: one script, plus names that the guide or the student used.
    for word in _words(plain):
        arabic = bool(re.search(r"[\u0600-\u06ff]", word))
        if arabic != (language == "ar") and word not in known_words:
            return "foreign_word"
        if not arabic and not word.replace("'", "").replace("-", "").isascii() and word not in known_words:
            return "foreign_word"
    if language == "en" and re.search(r"[\u0600-\u06ff]", text):
        return "wrong_language"
    if language == "ar" and len(re.findall(r"[\u0600-\u06ff]", text)) < 0.5 * len(re.findall(r"[^\W\d_]", text)):
        return "wrong_language"
    if language == "ar" and re.search(
        r"\b(?:مش|مفيش|ايوه|عشان|ازاي|ده|دي|اللي|بيكون|لازم تعمل)\b", plain
    ):
        return "wrong_dialect"

    # Numbers: present in the facts, with the same unit and the same range.
    if not _numbers(plain) <= _numbers(facts):
        return "unsupported_number"
    if not _units_after(plain) <= _units_after(facts):
        return "number_with_wrong_unit"
    if not _ranges(plain) <= _ranges(facts):
        return "unsupported_range"

    clauses = [
        clause for line in re.sub(r"\([^)]*\)", " ", facts).splitlines()
        for clause in re.split(r"[;؛]|(?<=[a-z\u0600-\u06ff])\.\s|، و(?=تطلب|لدي)", line)
    ]
    for number in _numbers(plain):
        owners = [clause for clause in clauses if number in _numbers(clause)]
        if owners and all(_NAMED_PLACE.search(clause) for clause in owners) and not any(
            set(_NAMED_PLACE.findall(clause)) & set(_NAMED_PLACE.findall(plain)) for clause in owners
        ):
            return "figure_without_its_university"

    # Claims: the wording must come from the facts.
    # A word that only the student used is not evidence: "yes, medicine is
    # taught in English" must not pass because the question said so.
    support = {_stem(word) for word in _words(facts.replace("-", " "))}
    content = [
        w for w in _words(_COUNTRY_WORDS.sub(" ", plain).replace("-", " "))
        if len(w) > 2 and w not in _FILLER and w not in _NUMBER_WORDS
    ]
    if re.search(r"(?:not|n't) (?:state|mention|say|specify)|(?:لا|لم|مش|ما) ?(?:يذكر|بيذكر|ذكر|يحدد|بيقول)", plain) and not re.search(
        r"not (?:state|describe)|no (?:official|announced)|لا يذكر|ولا يحدد|لا يحدد|لا يوجد مبلغ رسمي", facts
    ):
        return "false_claim_of_absence"
    if any(_stem(w) not in support for w in content):
        return "unsupported_claim"
    if language == "en":
        if any(code.casefold() not in facts for code in re.findall(r"\b[A-Za-z]+-?\d[\w-]*", text)):
            return "unsupported_name"
        names = re.findall(r"(?<![.!?]\s)(?<!^)\b[A-Z][\w'-]+", text)
        if any(not set(_words(_plain(name).replace("-", " "))) <= known_words and _plain(name) not in _FILLER for name in names):
            return "unsupported_name"

    # Yes and no are where a fluent sentence does most harm, so the answer must
    # agree with the closest fact.
    asked = re.sub(r"\b(?:ا|ي|ت|ن)?شتغل\b|\b(?:ال)?شغل\b", "العمل", _question_text(query)[0])
    asked = re.sub(r"\b(?:ال)?فيزا\b", "تاشيره", asked)
    says_yes, says_no = bool(_YES.search(plain)), bool(_NO.search(plain))
    yes_no = _asks_yes_no(query)
    if not yes_no and re.match(r"(?:yes|no|نعم|لا|ايوه)\s*[,،]", plain):
        return "yes_or_no_to_another_question"
    absent = re.search(r"not (?:state|mention|give)|no (?:official|fixed|unified)|لا يذكر|لا يحدد|مش مذكور|لا يوجد (?:تقدير|مبلغ|سعر)", plain)
    if not yes_no and not absent:
        if _ASKS_PRICE.search(asked) and not any(unit < 6 for _, unit in _units_after(plain)):
            return "does_not_answer"
        if _ASKS_TIME.search(asked) and not _TIME_VALUE.search(plain):
            return "does_not_answer"
    if len(_words(plain)) < 4:
        return "does_not_answer"
    if says_yes and _NEGATION.search(" ".join(_words(plain)[1:4])):
        return "contradicts_itself"
    # "Does a student need a permit?" - "Yes, the student does not need a permit."
    asked_words = {_stem(w) for w in _words(asked) if len(w) > 2 and w not in _QUESTION_WORDS}
    negated = re.findall(
        r"\b(?:no|not|never|cannot|n't|لا|لم|ليس|ليست|غير|مش|بدون|دون)\s+([^\W\d_]+)", re.sub(r"\bwork (?=permits?\b)", "", plain).replace("n't", " n't")
    )
    if says_yes and yes_no and any(_stem(word) in asked_words for word in negated):
        return "contradicts_itself"
    fact_sentences = [
        sentence for line in facts.replace("-", " ").splitlines()
        for sentence in re.split(r"(?<=[.؛;])\s+|[،,]\s+(?=ولا |ولكن |لكن |and there |but )", line)
        if len(_words(sentence)) > 2
    ]
    stems = {_stem(w) for w in content}

    def content_stems(sentence):
        return {_stem(w) for w in _words(sentence) if len(w) > 2 and w not in _FILLER}

    spread = [stem for sentence in fact_sentences for stem in content_stems(sentence)]

    def overlap(sentence):
        # A word found in one fact identifies it; "visa" in ten facts does not.
        other = content_stems(sentence)
        return sum(1 / max(1, spread.count(s)) for s in stems & other) / (len(other) + 4) ** 0.5

    # Prefer a fact about what was asked over one the draft merely adds.
    asked_stems = {_stem(w) for w in _words(asked) if len(w) > 2 and w not in _FILLER}
    relevant = [
        sentence for sentence in fact_sentences
        if overlap(sentence) and asked_stems & {_stem(w) for w in _words(sentence)}
    ]
    closest = max((relevant if yes_no else None) or fact_sentences, key=overlap, default="")
    if not closest or overlap(closest) == 0:
        return "does_not_answer"
    known = {_stem(w) for w in _words(closest)} | stems
    # "Is IELTS 5 enough?" is not answered by a sentence without any figure.
    if yes_no and not _numbers(asked) <= _numbers(facts) and not _numbers(plain):
        return "does_not_answer"
    if yes_no and asked_stems and (
        not relevant or len(asked_stems & known) < 0.5 * len(asked_stems)
    ):
        return "does_not_answer"
    # Judge by the part of the fact that the opening restates: a document list
    # may mention "copies are not accepted" beside an unrelated item.
    parts = re.split(r"[;؛,،]\s", closest)
    clause = max(parts, key=overlap)
    if says_yes and _NEGATION.search(clause) and not _NEGATION.search(plain):
        return "contradicts_facts"
    # An opening can join two parts, so a condition in either one counts.
    restated = " ; ".join(part for part in parts if overlap(part) >= 0.5 * overlap(clause))
    conditions = _CONDITION.findall(restated) + (
        _YES_CONDITION.findall(restated) if says_yes else []
    )
    conditions = {word for match in conditions for word in match if word}
    if any(word not in _words(plain) and word not in _words(asked) for word in conditions):
        return "drops_a_condition"
    # The first fact carries the general rule ("Not with student residence
    # alone..."); an exception further down does not turn that into a yes.
    # "Without an extra procedure" is not a denial.
    if says_yes and re.search(
        r"\b(?:no|not|never|cannot|لا|ليس|ليست|غير|مش|مفيش)\b", " ".join(_words(facts)[:6])
    ):
        return "contradicts_facts"
    if not (says_yes or says_no):
        # A plain statement must restate one fact, not join pieces of several.
        fact_stems = {_stem(w) for w in _words(closest)}
        numbers_match = _numbers(plain) <= _numbers(closest)
        added = stems - asked_stems
        if len(added & fact_stems) < 0.8 * len(added) or not numbers_match:
            return "mixes_facts"
        if bool(_NEGATION.search(plain)) != bool(_NEGATION.search(closest)):
            return "contradicts_facts"
    if says_no and not _NEGATION.search(closest):
        return "contradicts_facts"
    if not says_no and _NEGATION.search(plain) and not _NEGATION.search(facts):
        return "contradicts_facts"
    return None

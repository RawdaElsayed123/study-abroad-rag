"""Verified facts from the guide's general pages (Change C, Layer 1).

These questions are not about one country's costs or rules, so the country
rules never covered them and the model used to answer freely. As with the
country rules, a fact is shown only when its source wording is found in the
retrieved guide text; its page comes from that text. If any fact of a topic is
missing, there is no answer from here.

Questions naming Germany keep their own path, with three exact exceptions: whether
Egyptians need an APS certificate, the price of student health insurance, and how
or when to renew the residence permit.
"""

import re

from src.generation.guide_facts import (
    _ADDED_LINE, _NAMED_PLACE, _compact, _compile, _format_number, _question_text, _residence_question,
    detect_topics,
)
from src.query_normalization import normalize_query_text


GERMANY = "ألمانيا"
_EUROPE = {"إيطاليا", "إسبانيا", "المجر", "بولندا"}

# Search texts repeat distinctive words of the passage and avoid common ones
# ("fees", "admission"), which the retriever expands to other pages.
# topic -> (search text or texts, {fact: (source wording, English, Arabic)})
FACTS = {
    "degree": (("المجلس الأعلى أونلاين أو عن بعد مش بتتعادل نهائيا حضور كامل إقامة فعلية الامتياز", "المعادلة للمصريين آخر دليل منشور جنيه الرقم الحالي إلكتروني"), {
        "university": (
            "الجامعة لازم تكون معترف بيها من وزارة التعليم العالي في بلدها، ومدرجة ضمن الجامعات اللي المجلس بيعادل شهاداتها. المجلس نفسه بيحذر الطلاب إنهم يتأكدوا من ده قبل التسجيل مش بعد التخرج",
            "The university must be recognised by the ministry of higher education in its own country and be among the universities whose degrees the Council equates. The Council warns students to check this before enrolling, not after graduating.",
            "يجب أن تكون الجامعة معترفًا بها من وزارة التعليم العالي في بلدها، ومدرجة ضمن الجامعات التي يعادل المجلس شهاداتها. وينبه المجلس الطلاب إلى التأكد من ذلك قبل التسجيل وليس بعد التخرج."),
        "attendance": (
            "الدراسة لازم تكون منتظمة وبحضور كامل وإقامة فعلية في البلد طول فترة الدراسة. الدراسة أونلاين أو عن بعد مش بتتعادل نهائيا",
            "Study must be regular, with full attendance and actual residence in the country for the whole study period. Online or distance study is never equated.",
            "يجب أن تكون الدراسة منتظمة وبحضور كامل وإقامة فعلية في البلد طوال فترة الدراسة. والدراسة أونلاين أو عن بُعد لا تُعادل نهائيًا."),
        "papers": (
            "وقت المعادلة بيتطلب: الشهادة وبيان الدرجات موثقين، خطاب من الجامعة بيثبت الانتظام طول المدة، وجواز السفر بكل تأشيرات الإقامة وأختام الدخول والخروج. يعني لازم تحتفظ بجواز السفر القديم حتى لو اتجدد",
            "Papers required: the authenticated degree and transcript, a university letter proving regular attendance for the whole period, and the passport with all residence visas and entry and exit stamps. Keep the old passport even after renewing it.",
            "الأوراق المطلوبة وقت المعادلة: الشهادة وبيان الدرجات موثقين، وخطاب من الجامعة يثبت الانتظام طوال المدة، وجواز السفر بكل تأشيرات الإقامة وأختام الدخول والخروج. ويلزم الاحتفاظ بجواز السفر القديم حتى لو جُدد."),
        "medical": (
            "للطب والأسنان والعلاج الطبيعي والتمريض: لازم شهادة الامتياز (سنة التدريب الإجباري) موثقة، وإلا بيصدر قرار المعادلة مشروطا بإتمامها",
            "For medicine, dentistry, physiotherapy and nursing: an authenticated internship certificate (the compulsory training year) is required; otherwise the equivalency decision is conditional on completing it.",
            "للطب والأسنان والعلاج الطبيعي والتمريض: تلزم شهادة الامتياز (سنة التدريب الإجباري) موثقة، وإلا يصدر قرار المعادلة مشروطًا بإتمامها."),
        "fee": (
            "رسوم المعادلة للمصريين وفقا لآخر دليل منشور # جنيه للبكالوريوس و # جنيه للماجستير (اتأكد من الرقم الحالي وقت التقديم)، والتقديم إلكتروني",
            "Equivalency fee for Egyptians, according to the latest published guide: {0} EGP for a bachelor's and {1} EGP for a master's. Check the current figure when applying. The application is electronic.",
            "رسوم المعادلة للمصريين وفقًا لآخر دليل منشور: {0} جنيه للبكالوريوس و{1} جنيه للماجستير، مع التأكد من الرقم الحالي وقت التقديم. والتقديم إلكتروني."),
    }),
    "military": ("تأجيل التجنيد قبل السفر منطقة التجنيد الإشراف العلمي سن 29 الخط الساخن لإدارة التجنيد 15499", {
        "rule": (
            "الدراسة بالخارج سبب معتمد لتأجيل التجنيد، والتأجيل بيستمر لحد سن # سنة طالما الطالب مستمر في الدراسة. الإجراء بيبدأ من مصر قبل السفر، وبيتجدد سنويا بشهادة قيد من الجامعة",
            "Studying abroad is an accepted reason to postpone military service. The postponement lasts until age {0} as long as the student continues studying. The procedure starts in Egypt before travel and is renewed every year with a university enrolment certificate.",
            "الدراسة بالخارج سبب معتمد لتأجيل التجنيد، ويستمر التأجيل حتى سن {0} سنة ما دام الطالب مستمرًا في الدراسة. ويبدأ الإجراء من مصر قبل السفر، ويُجدد سنويًا بشهادة قيد من الجامعة."),
        "before": (
            "بعد استلام القبول الجامعي، بيتقدم طلب تأجيل في منطقة التجنيد التابع لها الطالب، بخطاب القبول موثق ومترجم. موقف التجنيد لازم يكون محدد (مؤجل) قبل السفر",
            "Before travel, after receiving the university admission: submit a postponement request at the student's own recruitment district with the authenticated and translated admission letter. The military status must be settled (postponed) before travelling.",
            "قبل السفر وبعد استلام القبول الجامعي: يُقدم طلب تأجيل في منطقة التجنيد التابع لها الطالب، بخطاب القبول موثقًا ومترجمًا. ويجب أن يكون موقف التجنيد محددًا (مؤجل) قبل السفر."),
        "register": (
            "الطالب بيسجل في الإدارة العامة للبعثات (قطاع الشئون الثقافية والبعثات) بوزارة التعليم العالي كطالب تحت الإشراف العلمي. ده اللي بيثبت للتجنيد إن الطالب دارس فعلا بره، وبيسهل التجديد السنوي",
            "Register at the General Administration of Missions (Cultural Affairs and Missions Sector) in the Ministry of Higher Education as a student under scientific supervision. This proves to the recruitment authority that the student is really studying abroad and makes the yearly renewal easier.",
            "يسجل الطالب في الإدارة العامة للبعثات (قطاع الشئون الثقافية والبعثات) بوزارة التعليم العالي كطالب تحت الإشراف العلمي. وهذا يثبت للتجنيد أن الطالب يدرس فعلًا بالخارج، ويسهل التجديد السنوي."),
        "renew": (
            "التأجيل بيتجدد بشهادة قيد حديثة من الجامعة، ومدد التجديد وتفاصيله بتتحدد من منطقة التجنيد. لو الطالب انقطع عن الدراسة التأجيل بيسقط",
            "Renewal needs a recent enrolment certificate; the recruitment district sets the renewal periods and details. If the student stops studying, the postponement lapses.",
            "يُجدد التأجيل بشهادة قيد حديثة من الجامعة، وتحدد منطقة التجنيد مدد التجديد وتفاصيله. وإذا انقطع الطالب عن الدراسة يسقط التأجيل."),
        "graduate": (
            "لازم تتعادل من المجلس الأعلى للجامعات عشان الجيش يتعامل مع الطالب بمؤهله الجديد ~ من غير معادلة بيتعامل بآخر مؤهل معتمد وهو الثانوية",
            "After graduation, the degree must be equated by the Supreme Council of Universities for the army to treat the student by the new qualification. Without that, the last accredited qualification counts, which is secondary school.",
            "بعد التخرج يجب معادلة الشهادة من المجلس الأعلى للجامعات ليعامل الجيش الطالب بمؤهله الجديد. وبدون المعادلة يُعامل بآخر مؤهل معتمد وهو الثانوية."),
        "hotline": (
            "تفاصيل مدد التجديد والغرامات بتتغير بقرارات إدارية، فنفضل إن ولي الأمر يتصل بالخط الساخن لإدارة التجنيد 15499 قبل السفر",
            "Renewal periods and fines change by administrative decisions, so the guide advises the parent to call the recruitment hotline, 15499, before travel.",
            "تتغير تفاصيل مدد التجديد والغرامات بقرارات إدارية، لذلك ينصح الدليل ولي الأمر بالاتصال بالخط الساخن لإدارة التجنيد 15499 قبل السفر."),
    }),
    "several": ("دولتين كحد أقصى بدائل حقيقية يشتت الطالب الحاجة الوحيدة اللي بتتكرر تحسم قرارك", {
        "advice": (
            "التقديم في # لـ # جامعات في دولتين كحد أقصى بيدي بدائل حقيقية من غير ما يشتت الطالب",
            "The guide recommends applying to {0} to {1} universities in at most two countries: this gives real alternatives without distracting the student.",
            "ينصح الدليل بالتقديم في {0} إلى {1} جامعات في دولتين كحد أقصى، فهذا يعطي بدائل حقيقية دون تشتيت الطالب."),
        "repeated": (
            "الحاجة الوحيدة اللي بتتكرر هي رسوم التقديم (وأحيانا التوثيق بلغة مختلفة)",
            "The only thing repeated is the application fees (and sometimes authentication in a different language).",
            "الشيء الوحيد الذي يتكرر هو رسوم التقديم (وأحيانًا التوثيق بلغة مختلفة)."),
        "visa": (
            "التأشيرة بتتقدم لدولة واحدة بس بعد ما تقرر، والدول اللي بتطلب دفع سنة كاملة قبل خطاب القبول لازم تحسم قرارك قبل ما تدفع فيها",
            "The visa application is made for one country only, after you decide. For countries that require a full year's payment before the admission letter, decide before you pay.",
            "تُقدم التأشيرة لدولة واحدة فقط بعد اتخاذ القرار. والدول التي تطلب دفع سنة كاملة قبل خطاب القبول يجب حسم القرار قبل الدفع فيها."),
    }),
    "apostille": ("مصر مش عضو في اتفاقية الأبوستيل Apostille ختم واحد يكفي الورقة المصرية بسلسلة كاملة", {
        "rule": (
            "مصر مش عضو في اتفاقية الأبوستيل (Apostille)، وهي الاتفاقية اللي بتخلي ختم واحد يكفي للاعتراف بالورقة في كل الدول. الدول السبعة كلها أعضاء، لكن ده ما بيفيدش الورقة المصرية. النتيجة إن الورقة المصرية لازم تمر بسلسلة توثيق كاملة",
            # The five-step table is on this page but not in the search index.
            "Egypt is not a member of the Apostille Convention, under which one stamp is enough. All seven destination countries are members, but that does not help an Egyptian document, which must go through a full authentication chain (its steps are in the table on the same page).",
            "مصر ليست عضوًا في اتفاقية الأبوستيل (Apostille) التي تجعل ختمًا واحدًا كافيًا. والدول السبع كلها أعضاء، لكن ذلك لا يفيد الورقة المصرية، التي يجب أن تمر بسلسلة توثيق كاملة (خطواتها في جدول الصفحة نفسها)."),
        "timing": (
            "في دول بتطلب التوثيق الكامل قبل التقديم على التأشيرة (ألمانيا، إسبانيا، إيطاليا، تركيا)، ودول بتبدأ الاعتراف بالشهادة بترجمة موثقة بس (بولندا وجورجيا) وبعدين بتطلب التوثيق الكامل وقت التسجيل أو التأشيرة",
            "Timing: Germany, Spain, Italy and Turkey require full authentication before the visa application. Poland and Georgia start recognising the certificate with only an authenticated translation, then require full authentication at enrolment or for the visa.",
            "التوقيت: تطلب ألمانيا وإسبانيا وإيطاليا وتركيا التوثيق الكامل قبل التقديم على التأشيرة. وتبدأ بولندا وجورجيا الاعتراف بالشهادة بترجمة موثقة فقط، ثم تطلبان التوثيق الكامل وقت التسجيل أو التأشيرة."),
    }),
    "lost": ("لو ضاعت أوراقه أو جوازه محضر فقد في الشرطة المحلية السفارة أو القنصلية جواز بدل فاقد", {
        "police": (
            "محضر فقد في الشرطة المحلية فورا (مطلوب لأي إجراء بعدها)",
            "Local police: file a loss report immediately (required for every step after it).",
            "الشرطة المحلية: تحرير محضر فقد فورًا (مطلوب لأي إجراء بعده)."),
        "embassy": (
            "السفارة أو القنصلية المصرية لاستخراج جواز بدل فاقد أو وثيقة سفر مؤقتة",
            "Egyptian embassy or consulate: get a replacement passport or a temporary travel document.",
            "السفارة أو القنصلية المصرية: استخراج جواز بدل فاقد أو وثيقة سفر مؤقتة."),
        "permit": (
            "مكتب الهجرة لاستخراج بدل فاقد لتصريح الإقامة، لأن تصريح الإقامة مربوط بالجواز",
            "Immigration office: get a replacement residence permit, because the permit is linked to the passport.",
            "مكتب الهجرة: استخراج بدل فاقد لتصريح الإقامة، لأن التصريح مرتبط بالجواز."),
        "university": (
            "الجامعة لاستخراج شهادة قيد جديدة",
            "University: get a new enrolment certificate.",
            "الجامعة: استخراج شهادة قيد جديدة."),
        "office": (
            "وفي الدول اللي فيها مكتب ثقافي مصري (ألمانيا، إيطاليا، إسبانيا، تركيا) المكتب بيساعد في التواصل مع الجامعة",
            "In countries with an Egyptian cultural office (Germany, Italy, Spain, Turkey), the office helps with contacting the university.",
            "في الدول التي بها مكتب ثقافي مصري (ألمانيا وإيطاليا وإسبانيا وتركيا) يساعد المكتب في التواصل مع الجامعة."),
    }),
    "scam": ("إزاي أفرق بين الشركة المحترمة والنصاب علامات الخطر قبول مضمون تأشيرة مضمونة مفيش عقد مكتوب", {
        "admission": (
            "قبول مضمون\" في جامعة أو تخصص معين قبل ما يشوف الأوراق",
            "\"Guaranteed admission\" to a particular university or major before seeing the papers.",
            "\"قبول مضمون\" في جامعة أو تخصص معين قبل الاطلاع على الأوراق."),
        "visa": (
            "تأشيرة مضمونة\" أو \"عندنا حد في السفارة",
            "\"Guaranteed visa\" or \"we have someone at the embassy\".",
            "\"تأشيرة مضمونة\" أو \"عندنا حد في السفارة\"."),
        "scholarship": (
            "منح دراسية كاملة مضمونة بمقابل مادي",
            "Guaranteed full scholarships in return for money.",
            "منح دراسية كاملة مضمونة بمقابل مادي."),
        "cash": (
            "طلب مبالغ كبيرة كاش أو على حساب شخصي، أو دفع مصاريف الجامعة للشركة مش للجامعة",
            "Asking for large sums in cash or to a personal account, or for university fees to be paid to the company instead of the university.",
            "طلب مبالغ كبيرة نقدًا أو على حساب شخصي، أو دفع مصاريف الجامعة للشركة وليس للجامعة."),
        "contract": (
            "مفيش عقد مكتوب بيحدد الخدمة وسياسة الاسترداد",
            "No written contract that sets out the service and the refund policy.",
            "عدم وجود عقد مكتوب يحدد الخدمة وسياسة الاسترداد."),
        "name": (
            "بيرفض يديك اسم الجامعة الرسمي عشان تتأكد منها بنفسك",
            "Refusing to give you the university's official name so you can check it yourself.",
            "رفض إعطائك اسم الجامعة الرسمي لتتأكد منها بنفسك."),
        "package": (
            "بيتكلم عن سعر \"الباقة\" قبل ما يقيم ملف الطالب",
            "Talking about the price of a \"package\" before assessing the student's file.",
            "الحديث عن سعر \"الباقة\" قبل تقييم ملف الطالب."),
    }),
    "parents": ("الإقامة مع الطالب إقامة الطالب ما بتديش لولي الأمر حق إقامة لم الشمل الوالدين تأشيرة زيارة", {
        "rule": (
            "إقامة الطالب في الدول السبعة ما بتديش لولي الأمر حق إقامة",
            "In all seven countries, a student's residence does not give the parent a right of residence.",
            "إقامة الطالب في الدول السبع لا تعطي ولي الأمر حق الإقامة."),
        "turkey": (
            "تركيا بتنص صراحة إن إقامة الطالب بتسمح بلم شمل الزوج والأولاد فقط وليس الوالدين",
            "Turkey states explicitly that a student's residence allows family reunification for the spouse and children only, not the parents.",
            "تنص تركيا صراحة على أن إقامة الطالب تسمح بلم شمل الزوج والأولاد فقط وليس الوالدين."),
        "spain": (
            "إسبانيا بتذكر الزوج والأبناء في لم الشمل ومش بتذكر الوالدين",
            "Spain mentions the spouse and children for family reunification and does not mention parents.",
            "تذكر إسبانيا الزوج والأبناء في لم الشمل ولا تذكر الوالدين."),
        "others": (
            "باقي الدول ما لقيناش مسار رسمي معلن لإقامة الأب أو الأم مع الطالب البالغ",
            "For the other countries, the guide found no published official route for a father or mother to reside with an adult student.",
            "في باقي الدول لم يجد الدليل مسارًا رسميًا معلنًا لإقامة الأب أو الأم مع الطالب البالغ."),
        "visit": (
            "السفر معاه أول أسبوعين بتأشيرة زيارة ممكن ~ الإقامة الطويلة لا",
            "Travelling with the student for the first two weeks on a visit visa is possible, but long residence is not.",
            "السفر مع الطالب أول أسبوعين بتأشيرة زيارة ممكن، لكن الإقامة الطويلة غير ممكنة."),
    }),
    "halal": ("الأكل الحلال والمساجد والجالية العربية والمصرية موجودة مراكز إسلامية ومحلات حلال", {
        "all": (
            "الأكل الحلال والمساجد والجالية العربية والمصرية موجودة؟ موجودة في كل الدول السبعة، بدرجات مختلفة",
            "Halal food, mosques and Arab and Egyptian communities exist in all seven countries, to different degrees.",
            "الأكل الحلال والمساجد والجالية العربية والمصرية موجودة في الدول السبع كلها بدرجات مختلفة."),
        "turkey": (
            "تركيا طبعا الأسهل",
            "Turkey is the easiest.",
            "تركيا هي الأسهل."),
        "west": (
            "ألمانيا وإسبانيا وإيطاليا فيها جاليات عربية ومصرية كبيرة ومساجد ومحلات حلال في كل المدن الجامعية",
            "Germany, Spain and Italy have large Arab and Egyptian communities, with mosques and halal shops in all university cities.",
            "في ألمانيا وإسبانيا وإيطاليا جاليات عربية ومصرية كبيرة ومساجد ومحلات حلال في كل المدن الجامعية."),
        "east": (
            "بولندا والمجر الجالية أصغر، لكن المدن الجامعية (وارسو، كراكوف، بودابست، ديبريسن، بيتش) فيها مراكز إسلامية ومحلات حلال، وجامعات الطب فيها تحديدا طلاب عرب كتير",
            "Poland and Hungary have a smaller community, but the university cities (Warsaw, Kraków, Budapest, Debrecen, Pécs) have Islamic centres and halal shops, and their medical universities in particular have many Arab students.",
            "في بولندا والمجر الجالية أصغر، لكن المدن الجامعية (وارسو وكراكوف وبودابست وديبريسن وبيتش) فيها مراكز إسلامية ومحلات حلال، وفي جامعات الطب تحديدًا طلاب عرب كثيرون."),
        "georgia": (
            "جورجيا فيها جالية عربية وطلاب عرب كبار العدد في الطب، وتبليسي وباتومي فيهم مساجد",
            "Georgia has an Arab community and a large number of Arab medical students, and there are mosques in Tbilisi and Batumi.",
            "في جورجيا جالية عربية وعدد كبير من الطلاب العرب في الطب، وفي تبليسي وباتومي مساجد."),
    }),
    "absence": ("الانقطاع أكتر من 90 يوم أو الغياب أكتر من 183 يوم بيلغي التصريح جورجيا", {
        "rule": (
            "الانقطاع أكتر من # يوم أو الغياب بره جورجيا أكتر من # يوم بيلغي التصريح",
            "Interrupting study for more than {0} days, or being outside Georgia for more than {1} days, cancels the residence permit.",
            "الانقطاع أكثر من {0} يومًا أو الغياب خارج جورجيا أكثر من {1} يومًا يلغي تصريح الإقامة."),
    }),
    "contact": ("الطالب البالغ هو صاحب الملف الوحيد تفويض كتابي من الطالب حماية البيانات البوابة الإلكترونية", {
        "rule": (
            "الجامعات في الدول السبعة بتعتبر الطالب البالغ هو صاحب الملف الوحيد، ومش بتتواصل مع ولي الأمر ولا بتديه نتائج من غير تفويض كتابي من الطالب",
            "Universities in all seven countries treat the adult student as the only owner of the file. They do not contact the parent or give the parent results without the student's written authorisation.",
            "الجامعات في الدول السبع تعتبر الطالب البالغ صاحب الملف الوحيد، ولا تتواصل مع ولي الأمر ولا تعطيه النتائج دون تفويض كتابي من الطالب."),
        "follow": (
            "المتابعة الفعلية بتبقى عن طريق الطالب نفسه: البوابة الإلكترونية للجامعة فيها الجدول والنتائج والغياب، واتفق معاه من البداية إنك تشوفها معاه كل فصل",
            "In practice, parents follow up through the student: the university's online portal shows the schedule, results and absences. Agree from the start to look at it together every semester.",
            "المتابعة الفعلية تكون عن طريق الطالب نفسه: البوابة الإلكترونية للجامعة فيها الجدول والنتائج والغياب. اتفق معه من البداية على الاطلاع عليها معًا كل فصل."),
        "adviser": (
            "المستشار الأكاديمي اللي قدم له بيقدر يتابع حالة الإقامة والتسجيل لو الطالب فوضه",
            "The academic adviser who handled the application can follow the residence and enrolment status if the student authorises it.",
            "يستطيع المستشار الأكاديمي الذي قدّم للطالب متابعة حالة الإقامة والتسجيل إذا فوّضه الطالب."),
    }),
    "refund": ((
        "بعض الجامعات بترد المصاريف لازم يكون مكتوب في عقد القبول خطاب الرفض بيذكر السبب حق التظلم",
        "وبعضها بيرد الفلوس وبعضها لا اسأل عن سياسة الاسترداد كتابة قبل الدفع القبول يتسحب",
        "الخاص بيطلب دفع سنة أو فصل كامل وبيرده زلوتي Civitas Vistula WSB Merito",
        "كاش غير مستردة السفارة بالزمالك e-Konsulat",
    ), {
        "contract": (
            "بعض الجامعات في بولندا وجورجيا بترد المصاريف لو التأشيرة اترفضت، لكن ده لازم يكون مكتوب في عقد القبول",
            "Some universities in Poland and Georgia refund the fees if the visa is refused, but this must be written in the admission contract.",
            "بعض الجامعات في بولندا وجورجيا ترد المصاريف إذا رُفضت التأشيرة، لكن يجب أن يكون ذلك مكتوبًا في عقد القبول."),
        "ask": (
            "وفي جامعات (خاصة في المجر وبولندا) بتطلب دفع سنة أو فصل كامل قبل إصدار خطاب القبول النهائي، وبعضها بيرد الفلوس لو التأشيرة اترفضت وبعضها لا. اسأل عن سياسة الاسترداد دي كتابة قبل الدفع",
            "Some universities, especially in Hungary and Poland, ask for a full year or semester before issuing the final admission letter. If the visa is refused, some of them refund the money and some do not. Ask about this refund policy in writing before paying.",
            "بعض الجامعات، خاصة في المجر وبولندا، تطلب دفع سنة أو فصل كامل قبل إصدار خطاب القبول النهائي. وإذا رُفضت التأشيرة، بعضها يرد المبلغ وبعضها لا يرده. اسأل عن سياسة الاسترداد هذه كتابةً قبل الدفع."),
        "private": (
            "الخاص بيطلب دفع سنة أو فصل كامل قبل خطاب القبول وبيرده لو التأشيرة اترفضت",
            "The guide's Poland section says private universities ask for a full year or semester before the admission letter and refund it if the visa is refused.",
            "يذكر قسم بولندا في الدليل أن الجامعات الخاصة تطلب دفع سنة أو فصل كامل قبل خطاب القبول وترده إذا رُفضت التأشيرة."),
        "visa_fee": (
            "الرسوم # دولار كاش غير مستردة",
            "The Polish visa fee itself ({0} USD, in cash) is non-refundable.",
            "رسوم التأشيرة البولندية نفسها ({0} دولارًا نقدًا) غير مستردة."),
    }),
    "aps": ("مش مطلوب شهادة APS للمصريين دي للصين والهند وفيتنام", {
        "rule": (
            "مش مطلوب شهادة APS للمصريين (دي للصين والهند وفيتنام",
            "The guide says this certificate is for China, India and Vietnam, not for Egyptians.",
            "يذكر الدليل أن هذه الشهادة للصين والهند وفيتنام، وليست للمصريين."),
    }),
    "germany_insurance": ("التأمين الحكومي للطالب 141 يورو شهريا لحد سن 23 و 146 بعدها وبيستمر لحد سن 30 بيبقى أغلى بكتير", {
        "price": (
            "ألمانيا: التأمين الحكومي للطالب حوالي # يورو شهريا لحد سن # و # بعدها، وبيستمر لحد سن # . بعد الـ # بيبقى أغلى بكتير",
            "Public student insurance is about {0} EUR per month up to age {1}, and {2} EUR per month after that. It continues until age {3}; after {4} it becomes much more expensive.",
            "التأمين الحكومي للطالب نحو {0} يورو شهريًا حتى سن {1}، و{2} يورو شهريًا بعدها. ويستمر حتى سن {3}، وبعد سن {4} يصبح أغلى بكثير."),
    }),
    "germany_renewal": ((
        "التجديد في كل الدول شهادة قيد حديثة إثبات مالي للسنة الجاية وتأمين صحي ساري التأخر في التجديد",
        "لو اتأخر في التخرج الإقامة بتتمد طالما الطالب مقيد ومتقدم فعليا بتجدد بشهادة القيد",
    ), {
        "conditions": (
            "التجديد في كل الدول بيعتمد على تلات حاجات: شهادة قيد حديثة، إثبات مالي للسنة الجاية، وتأمين صحي ساري",
            "Conditions, the same in all countries and not specific to Germany: a recent enrolment certificate, proof of funds for the coming year, and valid health insurance.",
            "الشروط عامة لكل الدول وليست خاصة بألمانيا: شهادة قيد حديثة، وإثبات مالي للسنة القادمة، وتأمين صحي ساري."),
        "when": (
            "التأخر في التجديد: قدم قبل الانتهاء بـ # لـ # يوم على الأقل",
            "When to apply, also a general rule: at least {0} to {1} days before the permit expires.",
            "موعد التقديم، وهو قاعدة عامة أيضًا: قبل انتهاء الإقامة بـ{0} إلى {1} يومًا على الأقل."),
        "delay": (
            "بولندا والمجر وألمانيا بتجدد بشهادة القيد وتقدم الطالب",
            "Only if graduation is delayed: Germany, like Poland and Hungary, renews on the basis of the enrolment certificate and the student's progress.",
            "في حالة التأخر في التخرج فقط: تجدد ألمانيا، مثل بولندا والمجر، بناءً على شهادة القيد وتقدم الطالب."),
    }),
    # The table rows of page 7 are not in the search index, only its title and the
    # note below it. The Italy figure is in the opening sentence (see _LEADS) and
    # is checked against the PDF itself by tests/test_first_year_cost.py.
    "first_year": ("تقدير تقريبي للسنة الأولى الكاملة الطب والأسنان بيضيفوا على الرقم رحلتين تذاكر الطيران", {
        "covers": (
            "تقدير تقريبي للسنة الأولى الكاملة (جامعة + معيشة + رسوم)",
            "This is one total for university, living costs and fees. The guide gives no breakdown of it for Italy and does not say whether flights are included.",
            "هذا رقم إجمالي واحد يشمل الجامعة والمعيشة والرسوم. ولا يذكر الدليل تفصيله لإيطاليا ولا ما إذا كان يشمل تذاكر الطيران."),
        "scope": (
            "الأرقام دي لتخصصات البيزنس والهندسة وعلوم الحاسب. الطب والأسنان بيضيفوا من # لـ # دولار على الرقم حسب الدولة والجامعة. الجامعات الخاصة في أوروبا بتضيف من # لـ # يورو",
            "It is for business, engineering and computer science. Medicine and dentistry add {0}–{1} USD, depending on the country and university. Private universities in Europe add {2}–{3} EUR.",
            "وهو لتخصصات البيزنس والهندسة وعلوم الحاسب. ويضيف الطب وطب الأسنان من {0} إلى {1} دولار حسب الدولة والجامعة، وتضيف الجامعات الخاصة في أوروبا من {2} إلى {3} يورو."),
        "year": (
            "الأرقام للعام 2026/2027 وبتتغير سنويا",
            "The figures are for 2026/2027 and change every year.",
            "الأرقام للعام 2026/2027 وتتغير سنويًا."),
    }),
    "travel": (("تصريح سفر مسبق مصلحة الجوازات والهجرة والجنسية مستقل عن التجنيد قائمة تصاريح السفر", "أهم تنبيهين سنة اللغة تصريح السفر من الجوازات المصرية لازم يتعمل قبل السفر", "القاصر ما يسافرش من غير ولي أمر تصريح سفر إدارة الاتصال بمصلحة الجوازات"), {
        "turkey": (
            "بتشترط تصريح سفر مسبق للمسافرين لتركيا من سن # لـ # سنة، ولجورجيا من سن # لـ # سنة، وده للذكور والإناث بعد فحص الطلب",
            "Turkey: travellers aged {0} to {1}, male and female, need a prior travel permit, issued after the request is examined.",
            "تركيا: يلزم تصريح سفر مسبق للمسافرين من سن {0} إلى {1} سنة، ذكورًا وإناثًا، بعد فحص الطلب."),
        "georgia": (
            "بتشترط تصريح سفر مسبق للمسافرين لتركيا من سن # لـ # سنة، ولجورجيا من سن # لـ # سنة، وده للذكور والإناث بعد فحص الطلب",
            "Georgia: travellers aged {2} to {3}, male and female, need a prior travel permit, issued after the request is examined.",
            "جورجيا: يلزم تصريح سفر مسبق للمسافرين من سن {2} إلى {3} سنة، ذكورًا وإناثًا، بعد فحص الطلب."),
        "before": (
            "تصريح السفر من الجوازات المصرية لازم يتعمل قبل السفر",
            "For Turkey, the guide stresses that this permit must be obtained before travelling.",
            "بالنسبة لتركيا، يؤكد الدليل أن هذا التصريح يجب استخراجه قبل السفر."),
        "authority": (
            "التصريح ده مستقل عن التجنيد وبيتطلب من مصلحة الجوازات والهجرة والجنسية",
            "It is separate from military service and is requested from the Egyptian Passports, Immigration and Nationality Administration.",
            "التصريح مستقل عن التجنيد، ويُطلب من مصلحة الجوازات والهجرة والجنسية المصرية."),
        "europe": (
            "الدول الأوروبية الخمس (ألمانيا، إيطاليا، إسبانيا، المجر، بولندا) مش على قائمة تصاريح السفر دي",
            "The five European countries (Germany, Italy, Spain, Hungary, Poland) are not on this travel-permit list.",
            "الدول الأوروبية الخمس (ألمانيا وإيطاليا وإسبانيا والمجر وبولندا) ليست على قائمة تصاريح السفر هذه."),
        "minor": (
            "القاصر ما يسافرش من غير ولي أمر أو بتصريح سفر من إدارة الاتصال بمصلحة الجوازات",
            "Separately, a minor (under 18) cannot leave Egypt without a guardian or a travel permit from the liaison department of the Passports Administration.",
            "وبشكل منفصل، لا يسافر القاصر (أقل من 18) من مصر دون ولي أمر أو بتصريح سفر من إدارة الاتصال بمصلحة الجوازات."),
    }),
}

# The first sentence of each answer: (English, Arabic).
_LEADS = {
    "contact": ("The university does not deal with the parents of an adult student without the student's written authorisation.",
                "الجامعة لا تتعامل مع ولي أمر الطالب البالغ دون تفويض كتابي من الطالب."),
    "aps": ("Egyptians do not need an APS certificate for Germany.", "شهادة APS غير مطلوبة من المصريين للدراسة في ألمانيا."),
    "germany_insurance": ("The price of public student health insurance in Germany depends on the student's age.",
                          "يتوقف سعر التأمين الصحي الحكومي للطالب في ألمانيا على عمره."),
    "germany_renewal": ("Renewing a student residence permit in Germany follows the general rules the guide gives for all countries.",
                        "يتبع تجديد إقامة الطالب في ألمانيا القواعد العامة التي يذكرها الدليل لكل الدول."),
    "first_year_base": ("The guide gives a base estimate for the whole first year in Italy, 11,000–15,000 EUR at a public university (table on page 7), and says medicine, dentistry and private universities cost more.",
                        "يذكر الدليل تقديرًا أساسيًا للسنة الأولى الكاملة في إيطاليا، من 11,000 إلى 15,000 يورو في جامعة حكومية (جدول الصفحة 7)، ويذكر أن الطب وطب الأسنان والجامعات الخاصة أعلى."),
    "first_year": ("The guide's rough estimate for the whole first year at a public university in Italy is 11,000–15,000 EUR (table on page 7).",
                   "التقدير التقريبي في الدليل للسنة الأولى الكاملة في جامعة حكومية في إيطاليا من 11,000 إلى 15,000 يورو (جدول الصفحة 7)."),
    "refund": ("It depends on the university: some refund the money and some do not.",
               "يتوقف ذلك على الجامعة: بعضها يرد المبلغ وبعضها لا يرده."),
    "refund_general": ("The guide gives no refund rule for this country, only this general advice.",
                       "لا يذكر الدليل قاعدة استرداد لهذه الدولة، بل هذه النصيحة العامة فقط."),
    "degree": ("A degree earned abroad is equated in Egypt by the Supreme Council of Universities if the guide's conditions are met.",
               "تُعادل الشهادة الأجنبية في مصر من المجلس الأعلى للجامعات إذا تحققت الشروط التي يذكرها الدليل."),
    "degree_online": ("Degrees studied online or by distance learning are not equated in Egypt.",
                      "الشهادات التي تُدرس أونلاين أو عن بُعد لا تُعادل في مصر."),
    "degree_fee": ("The guide says this about the equivalency fee and application.", "يذكر الدليل ما يلي عن رسوم المعادلة والتقديم لها."),
    "military": ("Postpone military service from Egypt before the student travels.",
                 "يجب تأجيل التجنيد من مصر قبل سفر الطالب."),
    "military_age": ("Postponement has an age limit and conditions.",
                     "لتأجيل التجنيد حد للسن وشروط."),
    "several_number": ("The guide gives a recommended number, not a fixed limit.",
                       "يذكر الدليل عددًا موصى به، وليس حدًا إلزاميًا."),
    "parents_visit": ("A short stay on a visit visa is possible, but long residence is not.",
                      "الإقامة القصيرة بتأشيرة زيارة ممكنة، لكن الإقامة الطويلة غير ممكنة."),
    "several": ("Applying to more than one country or university at the same time is possible.",
                "التقديم في أكثر من دولة أو جامعة في الوقت نفسه ممكن."),
    "apostille": ("An Apostille stamp alone is not enough for an Egyptian document.",
                  "ختم الأبوستيل وحده لا يكفي للورقة المصرية."),
    "lost": ("The guide gives these steps, starting with the local police.",
             "يذكر الدليل هذه الخطوات، وأولها الشرطة المحلية."),
    "scam": ("The guide lists these warning signs of a dishonest agency:",
             "يذكر الدليل علامات الخطر التالية للشركة غير الموثوقة:"),
    "parents": ("A parent cannot live there long-term on the basis of the student's residence.",
                "لا يمكن لولي الأمر الإقامة الطويلة اعتمادًا على إقامة الطالب."),
    "halal": ("The guide says halal food and mosques are available, to different degrees.",
              "يذكر الدليل أن الأكل الحلال والمساجد متوفرة بدرجات مختلفة."),
    "absence": ("Long absence cancels the Georgian residence permit.",
                "الغياب الطويل يلغي تصريح الإقامة في جورجيا."),
    "travel": ("The guide states who needs an Egyptian travel permit.",
               "يحدد الدليل من يحتاج إلى تصريح سفر من مصر."),
}

_CHILD = r"(?:son|daughter|child|children|kids?|him|her)"
_AR_CHILD = r"(?:ابني|بنتي|ابنتي|ابنه|ولدي|ولادي|اولادي|الطالب|معاه|معاها)"
_ONLINE = re.compile(
    r"\bdistance\b|عن بعد|\bonline (?:degree|study|stud|course|learning|programme|program|bachelor|master|certificate)|"
    r"\b(?:degree|study|studied|studying|certificate|course|learning|programme|program)\b.{0,25}\b(?:online|remotely)\b|"
    r"\b(?:شهاده|شهادات|دراسه|يدرس|تدرس|درس|ادرس|بيدرس|كورس|بكالوريوس|ماجستير)\b.{0,25}\bاونلاين\b"
)
_EQUATED = re.compile(r"\brecogni[sz]|\bequat|\bequivalen|\baccredit|\bvalid\b|معترف|\bالاعتراف\b|معادل|\bتعادل\b|\bيعادل|تتعادل|بتتعادل|اعادل")
_IN_EGYPT = re.compile(r"\begypt\b|\bback home\b|supreme council|\bمصر\b|المجلس الاعلي|\bالمعادله\b|\bمعادله\b")
_NOT_A_FOREIGN_DEGREE = re.compile(
    r"secondary|high school|thanaweya|egyptian (?:degree|certificate|bachelor)|الثانويه|ثانويه|الشهاده المصريه|شهاده مصريه|"
    r"partial|transfer|credits|جزئي|تحويل|يحول|سنين دراس|denklik"
)
_NEGATED = re.compile(r"\b(?:no|not|never|without|no longer)\b|n't\b|\b(?:مش|ليس|ليست|لا|لم|بدون|من غير|مفيش)\b")
_YES_NO = re.compile(
    r"^(?:so |and |but |hi |hello )*(?:can|could|is|are|am|do|does|did|will|would|may|should|must|has|have)\b|\bright\?*$|"
    r"^الجامعه (?:ممكن )?ب?ت\w+|"
    r"[،,] *(?:can|is|are|do|does|will|would|should|must)\b|\b(?:can|is|does|will|would) (?:his|her|my|the|he|she|it|we|they|i)\b|"
    r"\b(?:هل|ينفع|ممكن|يمكن|اقدر|يقدر|لازم|محتاج|محتاجه|صح|يكفي|كفايه)\b|^(?:و|طب |طيب )?(?:في|فيه)\b|(?:تتلغي|هتتلغي|معترف بيها|معترف بها)"
)
_WH = re.compile(
    r"\b(?:what|which|how|where|when|who|why|ايه|ازاي|فين|امتي|كام|كم|كيف|ما|ماذا|اين|متي|انهي|ليه|لماذا|مين)\b"
)


# Refunds are covered only for money paid to a university when the visa is
# refused. The guide says nothing about withdrawing, agencies or other fees.
_MONEY = r"(?:(?:ال)?(?:فلوس|مصاريف|رسوم|مبلغ)\w*|اللي دفعناه|اللي دفعته|money|fees?|tuition|payments?|deposit|what (?:we|i) paid)"
_GIVES_BACK = r"(?:[بهت]?[تي]?رجع\w*|[بهـ]?[تي]رد\w*|نسترد\w*|[تي]سترد\w*|return\w*|back|reimburs\w*)"
_REFUND = re.compile(
    rf"\brefund|استرداد|\bمسترد|\b{_MONEY}\b.{{0,30}}\b{_GIVES_BACK}\b|\b{_GIVES_BACK}\b.{{0,30}}\b{_MONEY}\b"
)
_VISA_REFUSED = re.compile(
    r"(?:visa|تاشيره|التاشيره|فيزا|الفيزا).{0,30}(?:refus|reject|denied|declin|not (?:granted|approved)|اترفض|ترفض|رفض|مرفوض|ما ?(?:طلعت|جت|اتقبلت))|"
    r"(?:refus|reject|den(?:y|ied)|declin|doesn't get|does not get|don't get|didn't get|رفض\w*|اترفض\w*|ما ?(?:خد|اخد)\w*).{0,30}(?:visa|تاشيره|فيزا)"
)
_OTHER_REFUND = re.compile(
    r"\b(?:visa|embassy|application|insurance|agency|consultant|company|blocked account)\b.{0,12}\b(?:fees?|money|refund)|"
    r"(?:رسوم|مصاريف|فلوس) (?:ال)?(?:تاشيره|فيزا|سفاره|تقديم|تامين|شركه|مكتب|سكن)|\b(?:ال)?(?:شركه|مكتب|سفاره|حساب المغلق)\b"
)


_FIRST_YEAR = re.compile(r"\bfirst[- ]year\b|\byear one\b|السنه الاولي|اول سنه|لاول سنه|سنه اولي")
_COST = re.compile(r"\bcosts?\b|how much|\bbudget\b|\bexpenses\b|\bspend\b|تكلف|بكام|\bكام\b|\bكم\b|ميزاني|مصاريف|هصرف")
_WHOLE = re.compile(r"\b(?:whole|full|entire|total|overall|altogether|everything|all[- ]in)\b|كامله|كلها|اجمالي|شامل|كل (?:حاجه|المصاريف|التكاليف)")
_TUITION_ONLY = re.compile(r"\btuition\b|رسوم (?:ال)?(?:دراس|جامع)|الرسوم الدراسيه|مصاريف (?:ال)?جامعه")
_OTHER_COST = re.compile(
    r"\brent\b|\bhousing\b|\baccommodation\b|\bdorm|\broom\b|\binsurance\b|\bvisa\b|\bfood\b|\bliving\b|\bflights?\b|\bbooks?\b|\bdeposit\b|"
    r"سكن|ايجار|غرفه|تامين|تاشيره|فيزا|اكل|معيشه|طيران|كتب"
)


def _asks_whole_first_year(query: str, question: str) -> bool:
    """The full first-year cost, not tuition, rent or one named university."""
    if not _FIRST_YEAR.search(question) or not _COST.search(question):
        return False
    if _NAMED_PLACE.search(question) or re.search(r"cost categories|التكاليف المطلوبه", normalize_query_text(query)):
        return False
    other = bool(_OTHER_COST.search(question))
    if _TUITION_ONLY.search(question) and not other:
        return False
    return bool(_WHOLE.search(question)) or not other


_PARENT = r"(?:parents?|father|mother|guardian|family|me|us|ولي (?:ال)?امر\w*|الاهل|اهله|اهلها|الوالدين|والديه|والده|والدته|الاب|الام)"
_UNIVERSITY_TO_PARENT = re.compile(
    rf"\b(?:universit\w*|college)\b.{{0,30}}\b(?:contact|inform|notify|tell|send|call|email|update|communicate with|talk to|share\w*|give)\b.{{0,40}}\b{_PARENT}\b|"
    rf"\b(?:ال)?جامع\w+\b.{{0,25}}(?:تواصل|تبعت|بتبعت|ترسل|تبلغ|بتبلغ|تكلم|بتكلم|تدي|بتدي|تعطي|تخطر).{{0,35}}\b(?:مع |ل|لل)?{_PARENT}|"
    rf"\b(?:ب)?(?:تتواصل|تبعت|ترسل|تبلغ|تكلم|تخطر|تعطي|تدي) (?:ال)?جامع\w+\b.{{0,30}}\b(?:مع |ل|لل)?{_PARENT}|"
    r"\b(?:ال)?جامع\w+\b.{0,25}(?:تبعت|بتبعت|ترسل|تبلغ|بتبلغ|بتبعتلي|تكلمني|بتكلمني).{0,35}(?:للاهل|لولي الامر|ليا|لي\b)|"
    r"\b(?:follow|monitor|track|check)\b.{0,30}\b(?:son|daughter|child|his|her)\b.{0,40}\b(?:academic\w*|progress|grades|results|attendance|universit\w*)\b|"
    r"\b(?:اتابع|نتابع|متابعه|اتابعه|اتابعها)\b.{0,30}(?:ابني|بنتي|الطالب|اكاديمي|دراسي|دراسته|نتايج|درجات|غياب).{0,40}|"
    r"\b(?:can|could|will|do) (?:i|we|parents?)\b.{0,20}\b(?:see|get|receive|access)\b.{0,25}\b(?:grades|results|attendance)\b"
)
_OTHER_FOLLOW_UP = re.compile(
    r"residen|visa|live|appl(?:y|ic)|admission|transfer|translat|school|اقامه|تاشيره|فيزا|عيش|قبول|طلب|تقديم|تحويل|ترجم|ثانوي"
)


def _question(query: str) -> str:
    lines = (query or "").splitlines()
    return normalize_query_text(lines[0]).strip() if lines else ""


def _days_away(question: str) -> float | None:
    match = re.search(r"(\d+)\s*(days?|يوم|ايام|weeks?|اسبوع|اسابيع|months?|شهر|شهور|اشهر|years?|سنه|سنين)", question)
    if not match:
        if re.search(r"\b(?:a|one|full) year\b|\bسنه\b", question):
            return 365
        return None
    unit = match.group(2)
    size = (1 if unit.startswith(("day", "يوم", "ايام")) else 7 if unit.startswith(("week", "اسب", "اساب"))
            else 30 if unit.startswith(("month", "شه", "اشهر")) else 365)
    return int(match.group(1)) * size


def _age(question: str) -> int | None:
    match = re.search(
        r"(\d+)[ -]*(?:years? old|year-old|yo\b|سنه|سنين|عام)|\b(?:aged?|سن|عمره|عمرها|عمري|عندها|عنده) *(?:is )?(\d+)|"
        r"\b(?:he|she|i|son|daughter) (?:is|am) (\d+)\b", question)
    return int(next(group for group in match.groups() if group)) if match else None


# Whole questions about renewing the permit in Germany, after the country's name is
# removed, and the fact each asks for. The entire question must match, so another
# word (first permit, fee, place, "3 years") or a second question never qualifies.
_PERMIT = r"(?:الاقامه|اقامه(?: (?:الطالب|ابني|بنتي))?)"
_GERMANY_RENEWAL = {
    "conditions": re.compile(
        rf"(?:(?:ما|ما هي|ايه) شروط تجديد|ايه الورق المطلوب لتجديد) {_PERMIT}(?: في)? ?[?؟]?"),
    "when": re.compile(rf"قبل كام يوم (?:اجدد|نجدد) {_PERMIT}(?: في)? ?[?؟]?"),
    "delay": re.compile(
        r"لو (?:ابني اتاخر|بنتي اتاخرت) في التخرج(?: في)? ?[،,]? ?الاقامه بتتجدد ازاي(?: في)? ?[?؟]?"),
}


def _germany_renewal_fact(query: str) -> str | None:
    """The renewal fact a supported whole question asks for, or None."""
    first, *others = (query or "").splitlines() or [""]
    if any(line.strip() and not _ADDED_LINE.match(normalize_query_text(line)) for line in others):
        return None
    question = _question_text(first)[0]
    return next((fact for fact, pattern in _GERMANY_RENEWAL.items() if pattern.fullmatch(question)), None)


def _exact_germany_topic(query: str, question: str) -> str | None:
    """The only three Germany questions answered here; anything broader is not."""
    topics = set(detect_topics(query))
    if re.search(r"\baps\b", question) and topics <= {"admission", "masters", "visa"}:
        return "aps"
    if topics == {"insurance"} and re.search(
        r"how much|\bcosts?\b|\bprices?\b|بكام|\bكام\b|\bكم\b|تكلف|سعر", question
    ) and not re.search(
        r"travel|schengen|cover|visa|private|سفر|شنجن|شنغن|تغطي|تاشيره|فيزا|خاص", question
    ):
        return "germany_insurance"
    if topics == {"residence"} and _residence_question(query) == "renewal":
        return "germany_renewal"
    if "residence" in topics and _germany_renewal_fact(query):
        return "germany_renewal"
    return None


def find_topic(query: str, countries: list[str]) -> str | None:
    """The general topic of the question, or None when it is about something else."""
    question = _question(query)
    if not question:
        return None
    if countries == [GERMANY]:
        return _exact_germany_topic(query, question)
    if GERMANY in countries:
        return None
    only = countries[0] if len(countries) == 1 else None

    if re.search(r"apostil|ابوستيل|ابوستيلي", question):
        return "apostille"
    if _EQUATED.search(question) and _IN_EGYPT.search(question) and not _NOT_A_FOREIGN_DEGREE.search(question):
        return "degree"
    if re.search(r"تجنيد|\bالجيش\b|\bmilitary\b|\bconscription\b|\barmy\b", question) and not re.search(
        r"\bdaughter\b|بنتي|ابنتي|scholarship|منحه", question
    ):
        return "military"
    if re.search(r"تصريح (?:ال)?سفر|تصاريح (?:ال)?سفر|\btravel permit|\bexit permit", question):
        return "travel"
    if re.search(r"\b(?:lost|loses?|losing|missing|ضاع|ضاعت|يضيع|تضيع|فقد|فقدت|فقدان)\b", question) and re.search(
        r"\bpassport|\b(?:his|her|my|the|all) (?:papers|documents)|باسبور|جواز|اوراقه|اوراقي|ورقه", question
    ):
        return "lost"
    if re.search(r"\bscam|\bfraud|\bcon artist|نصاب|\bنصب\b|بينصب|احتيال", question) and re.search(
        r"\bagen|\bcompan|\bconsult|\boffice|\badvis|شركه|شركات|مكتب|مستشار|وكيل|وسيط", question
    ):
        return "scam"
    if _UNIVERSITY_TO_PARENT.search(question) and not _OTHER_FOLLOW_UP.search(question):
        return "contact"
    if only == "إيطاليا" and _asks_whole_first_year(query, question):
        return "first_year"
    if _REFUND.search(question) and _VISA_REFUSED.search(question) and not _OTHER_REFUND.search(question):
        return "refund"
    if re.search(r"\bhalal\b|\bmosques?\b|\bislamic cent|حلال|\bمسجد\b|\b(?:ال)?مساجد\b|\b(?:ال)?جوامع\b|\bجامع\b", question):
        return "halal"
    if _lives_with_student(question):
        return "parents"
    if only == "جورجيا" and re.search(
        r"تتلغي|يتلغي|يلغي|تلغي|بيلغي|يسقط|تسقط|\bcancel|\bvoid|\brevok|\blose\b.*permit|\baffect", question
    ) and re.search(
        r"\babsen|\baway\b|\boutside\b|\bleaves?\b|\bin egypt\b|\bto egypt\b|\bback home\b|غياب|غاب|يغيب|سافر|يسافر|نزل|ينزل|رجع|يرجع|بره|خارج", question
    ) and re.search(r"permit|residen|اقام|تصريح", question):
        return "absence"
    if not countries and re.search(
        r"\b(?:apply|applying|applications?)\b|\bاقدم|يقدم|تقدم|نقدم|التقديم", question
    ) and re.search(
        r"(?:more than one|several|multiple|many|different|two|three|four|five|six|seven|\d+) (?:countr|universit)|"
        r"(?:اكثر من|اكتر من|كذا|كام|كم) (?:دوله|جامعه|بلد)|(?:\d+|تلات|ثلاث|اربع|خمس|ست|سبع) (?:دول|جامعات|بلاد)|\bدولتين\b|\bجامعتين\b", question
    ):
        return "several"
    return None


def _lives_with_student(question: str) -> bool:
    if re.search(r"\bhusband\b|\bwife\b|\bspouse\b|زوج|مراتي|جوزي|landlord|\bfamily\b.*\bhost", question):
        return False
    return bool(re.search(
        r"\b(?:live|living|stay|staying|reside|residence|settle|move)\b.{0,40}\bwith (?:my|our|the) " + _CHILD +
        r"|\b(?:can|could|may|do|does|will|allow\w*|let|bring)\b.{0,60}\b(?:parents?|mother|father|mum|mom|dad)\b.{0,60}\b(?:live|stay|reside|residen\w+|join|settle)\b"
        r"|\b(?:residen\w+|permit)\b.{0,60}\b(?:for|to|bring|cover\w*|include\w*)\b.{0,25}\b(?:parents?|mother|father)\b"
        r"|\b(?:اعيش|نعيش|اقيم|نقيم|اقعد|نقعد|اسكن|استقر)\b.{0,40}\b(?:مع )?" + _AR_CHILD +
        # "اقامه الطالب" is the student's own permit; only "with" makes it a parent's.
        r"|\bاقامه\b.{0,40}\bمع " + _AR_CHILD +
        # "امه" must begin the word: "ياخد اقامه" asks about a permit, not a mother.
        # "والد" only as a whole word with its usual endings, not inside "والدراسه".
        r"|(?:استقدام|لم شمل|يجيب|تجيب|ياخد|تاخد).{0,25}(?:(?<!\w)(?:و|ل|ب)?(?:ال|ل)?والد"
        r"(?:ه|ها|هم|ي|نا|ك|ته|تها|تهم|تي|تنا|تك|ين|ان|يه|يها|يهم|يك|ينا|ات)?(?!\w)|اهله|اهلها|ابوه|(?<!\w)(?:و|ل|ب)?(?:ال)?امه|مامته|باباه)"
        r"|(?:ولي الامر|الوالدين|والديه|والده|والدته|الاب|الام|اهله)\b.{0,40}(?:اقامه|يقيم|تقيم|يعيش|تعيش)"
        r"|(?:اقامه)\b.{0,40}(?:لولي الامر|للوالدين|والديه|لوالديه)", question))


def _choose(topic: str, question: str, countries: list[str]) -> tuple[str, list[str], bool | None]:
    """(lead, facts to show, yes/no) for a question; None when neither is safe."""
    everything = list(FACTS[topic][1])
    if topic == "degree":
        if re.search(r"\bfees?\b|\bcosts?\b|how much|\bapplication\b|رسوم|بكام|تكلف|\bكام\b|التقديم", question):
            return "degree_fee", ["fee"], None
        if _ONLINE.search(question):
            return "degree_online", ["attendance"], False
        # A verdict on one particular university would be a guess.
        specific = re.search(r"\buniversity of \w|\b(?!the |a |my |his |her |this |that |our )\w+ university\b|جامعه \w|الجامعه دي", question)
        return "degree", ["university", "attendance", "papers", "medical"], None if specific else True
    if topic == "military":
        if re.search(r"\d|\buntil\b|\bage\b|لحد|لغايه|حتي|\bسن\b", question):
            return "military_age", ["rule", "before", "register", "renew", "hotline"], None
        if re.search(r"graduat|تخرج", question):
            return topic, ["rule", "graduate", "hotline"], None
        return topic, ["rule", "before", "register", "renew", "hotline"], None
    if topic == "several":
        possible = re.search(r"more than one|two countr|2 countr|اكثر من|اكتر من|دولتين|جامعتين|same time|نفس الوقت", question)
        return (topic, everything, True) if possible else ("several_number", everything, None)
    if topic == "apostille":
        enough = re.search(r"enough|suffic|\bjust\b|\bonly\b|alone|يكفي|كفايه|الاكتفاء|تكفي|لوحده|بس\b", question)
        return topic, everything, False if enough else None
    if topic == "parents":
        shown = ["rule"]
        named = set(countries)
        if not named or "تركيا" in named:
            shown.append("turkey")
        if not named or "إسبانيا" in named:
            shown.append("spain")
        if not named or named - {"تركيا", "إسبانيا"}:
            shown.append("others")
        brief = re.search(r"\bvisit|\bweeks?\b|\bfirst\b|\bdays?\b|زيار|ازور|اسبوع|اول فتره|ايام", question)
        return ("parents_visit", shown + ["visit"], None) if brief else (topic, shown + ["visit"], False)
    if topic == "germany_renewal":
        # The same facts, with the one asked for in front.
        asked = _germany_renewal_fact(question)
        words = set(re.findall(r"\w+", question))
        if asked is None and words & {"متي", "امتي", "when"} and not words & {"كيف", "ازاي", "how"}:
            asked = "when"
        return topic, sorted(everything, key=lambda fact: fact != asked), None
    if topic == "aps":
        needed = re.search(r"\bneed|requir|\bmust\b|have to|necessary|mandatory|محتاج|لازم|مطلوب|يلزم|ضروري|اجباري", question)
        return topic, everything, False if needed else None
    if topic == "first_year":
        dearer = re.search(r"medic|dent|private|\b(?:ال|لل|بال)?طب\b|اسنان|خاصه", question)
        return "first_year_base" if dearer else topic, everything, None
    if topic == "contact":
        how = re.search(r"\bhow\b|ازاي|كيف", question)
        return topic, everything, None if how else False
    if topic == "refund":
        named = set(countries)
        shown = ["contract"] if not named or named & {"بولندا", "جورجيا"} else []
        shown.append("ask")
        if "بولندا" in named:
            shown.append("private")
            if not re.search(r"universit|college|tuition|جامع|كليه|مصاريف", question):
                # "Do we get the money back?" may also mean the visa fee.
                shown.append("visa_fee")
        covered = not named or named & {"بولندا", "جورجيا", "المجر"}
        return "refund" if covered else "refund_general", shown, None
    if topic == "halal":
        rows = {"تركيا": "turkey", "إسبانيا": "west", "إيطاليا": "west", "المجر": "east", "بولندا": "east", "جورجيا": "georgia"}
        named = [rows[country] for country in countries if country in rows]
        shown = ["all"] + list(dict.fromkeys(named or ["turkey", "west", "east", "georgia"]))
        # The guide does not list every city, so no verdict on a single one.
        return topic, shown, None if _NAMED_PLACE.search(question) else True
    if topic == "absence":
        days = _days_away(question)
        # Up to 183 days the 90-day study rule may still apply, so no "no".
        return topic, everything, True if days and days > 183 else None
    if topic == "travel":
        age = _age(question)
        named = set(countries)
        shown = [key for key, country in (("turkey", "تركيا"), ("georgia", "جورجيا")) if not named or country in named]
        if "turkey" in shown:
            shown.append("before")
        if shown:
            shown.append("authority")
        if not named or named & _EUROPE:
            shown.append("europe")
        if age is None or age < 18:
            shown.append("minor")
        verdict = None
        ranges = {"تركيا": (0, 1), "جورجيا": (2, 3)}
        if len(countries) == 1 and countries[0] in ranges and age is not None:
            verdict = (age, *ranges[countries[0]])
        elif named and named <= _EUROPE and age is not None and age >= 18:
            verdict = False
        return topic, shown, verdict
    return topic, everything, None


def answer_general(query: str, countries: list[str], language: str, search) -> dict | None:
    """Answer a general question from verified facts, or return None.

    ``search`` takes Arabic search text and returns guide chunks.
    """
    topic = find_topic(query, countries)
    if topic is None:
        return None
    question = _question(query)
    lead, wanted, verdict = _choose(topic, question, countries)

    searches = FACTS[topic][0]
    chunks = [
        chunk
        for text in ((searches,) if isinstance(searches, str) else searches)
        for chunk in search(text) or []
    ]
    texts = [(chunk, _compact(chunk.get("text", ""))) for chunk in chunks]
    english = language == "en"
    lines, used = [], []
    for key in wanted:
        pattern, text_en, text_ar = FACTS[topic][1][key]
        for chunk, text in texts:
            hit = _compile(pattern).search(text)
            if hit:
                break
        else:
            # Never show part of a rule without its conditions.
            return None
        values = [_format_number(value) for value in hit.groups()]
        if isinstance(verdict, tuple) and key in {"turkey", "georgia"}:
            age, low, high = verdict
            # Outside the stated ages the guide gives no answer.
            verdict = True if int(values[low]) <= age <= int(values[high]) else None
        page = (chunk.get("metadata") or {}).get("page")
        suffix = "" if page is None else f" (p. {page})" if english else f" (ص. {page})"
        lines.append(f"- {(text_en if english else text_ar).format(*values)}{suffix}")
        if not any(chunk is other for other in used):
            used.append(chunk)

    # "Is it not enough?" and "what...?" cannot be answered by a bare yes or no.
    if verdict is not None and (
        _NEGATED.search(question) or not _YES_NO.search(question)
        or _WH.search(question)
    ):
        verdict = None
    opening = _LEADS[lead][not english]
    if lead == "travel" and verdict is not None:
        opening = (("A travel permit is needed.", "يلزم تصريح سفر.") if verdict
                   else ("This country is not on the travel-permit list.", "هذه الدولة ليست على قائمة تصاريح السفر."))[not english]
    if lead == "absence" and verdict:
        opening = ("An absence that long cancels the Georgian residence permit.",
                   "غياب بهذه المدة يلغي تصريح الإقامة في جورجيا.")[not english]
    if verdict is not None:
        word = ("Yes. " if verdict else "No. ") if english else ("نعم، " if verdict else "لا، ")
        opening = word + opening
    return {"answer": f"{opening}\n\n" + "\n".join(lines), "chunks": used}

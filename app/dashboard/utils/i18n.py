"""
Language support (عربي / English).

How it works
------------
* Every text on screen is written in English inside the code and wrapped
  in `t("...")`.
* When the language is Arabic, `t()` looks the text up in the `AR`
  dictionary below. Anything missing simply stays in English.
* Text with changing parts uses placeholders:
      t("{n} items", n=5)   ->  "5 items"  /  "5 عناصر"

To translate a new text: add one line to `AR`  ->  "English": "العربية".
The data saved in JSON always stays in English (e.g. status "Pending"),
only what is *shown* is translated.
"""

from __future__ import annotations

import streamlit as st

from data import data_loader

LANGS = {"ar": "عربي", "en": "English"}
DEFAULT_LANG = "ar"


def lang() -> str:
    if "lang" not in st.session_state:
        saved = data_loader.get_setting("language", DEFAULT_LANG)
        st.session_state.lang = saved if saved in LANGS else DEFAULT_LANG
    return st.session_state.lang


def is_rtl() -> bool:
    return lang() == "ar"


def set_lang(code: str) -> None:
    st.session_state.lang = code
    data_loader.set_setting("language", code)


def t(text, **values) -> str:
    """Translate `text` to the current language (and fill in {placeholders})."""
    text = "" if text is None else str(text)
    out = AR.get(text, text) if lang() == "ar" else text
    return out.format(**values) if values else out


def language_toggle() -> None:
    """The عربي / English switch (shown in the top bar of every page)."""
    current = lang()
    choice = st.segmented_control(
        "Language", list(LANGS), format_func=LANGS.get, default=current, required=True,
        key=f"lang_toggle_{current}", label_visibility="collapsed",
    )
    if choice and choice != current:
        set_lang(choice)
        st.rerun()


# ---------------------------------------------------------------------------
# Arabic dictionary
# ---------------------------------------------------------------------------
AR: dict[str, str] = {
    # ----- navigation & top bar
    "Overview": "نظرة عامة",
    "Workspace": "مساحة العمل",
    "Insights": "التحليلات",
    "Project setup": "إعداد المشروع",
    "Data input": "إدخال البيانات",
    "Dashboard": "لوحة التحكم",
    "Content approval": "موافقة المحتوى",
    "Active project": "المشروع الحالي",
    "Switched to {name}": "تم الانتقال إلى {name}",
    "{n} waiting for approval": "{n} بانتظار الموافقة",
    "Demo data": "بيانات تجريبية",
    "Team data": "بيانات الفريق",
    "Imported": "بيانات مستوردة",
    "Saved locally": "محفوظ محلياً",
    "Language": "اللغة",

    # ----- shared words
    "Save": "حفظ",
    "Cancel": "إلغاء",
    "Open": "فتح",
    "Add": "إضافة",
    "Search": "بحث",
    "Name": "الاسم",
    "Category": "الفئة",
    "Categories": "الفئات",
    "Price": "السعر",
    "Price ({currency})": "السعر ({currency})",
    "Availability": "التوفر",
    "Channel": "القناة",
    "Channels": "القنوات",
    "All channels": "كل القنوات",
    "Date": "التاريخ",
    "Type": "النوع",
    "Agent": "الوكيل",
    "Status": "الحالة",
    "Text": "النص",
    "Note": "ملاحظة",
    "Notes": "الملاحظات",
    "City": "المدينة",
    "Country": "الدولة",
    "Currency": "العملة",
    "Business type": "نوع النشاط",
    "never": "أبداً",
    "just now": "الآن",
    "{n} min ago": "قبل {n} دقيقة",
    "{n} h ago": "قبل {n} ساعة",
    "{n} d ago": "قبل {n} يوم",

    # ----- overview
    "Welcome back": "أهلاً بعودتك",
    "Your marketing workspace: set up the project, add data, follow results and approve what the agents suggest.":
        "مساحة التسويق الخاصة بك: جهّز المشروع، أدخل البيانات، تابع النتائج، ووافق على ما يقترحه الوكلاء.",
    "Views · 7 days": "المشاهدات · 7 أيام",
    "Engagement rate": "نسبة التفاعل",
    "Waiting for approval": "بانتظار الموافقة",
    "of {n} suggestions": "من أصل {n} اقتراحات",
    "in {n} categories": "في {n} فئات",
    "vs previous 7 days": "مقارنة بالأيام السبعة السابقة",
    "Getting started": "خطوات البداية",
    "{done} of {total} steps done": "تم إنجاز {done} من {total} خطوات",
    "Fill in the project profile": "أكمل بيانات المشروع",
    "Connect at least one channel handle": "أضف حساباً واحداً على الأقل لقناة",
    "Add your {items}": "أضف {items}",
    "Enter performance numbers": "أدخل أرقام الأداء",
    "Review the agents' suggestions": "راجع اقتراحات الوكلاء",
    "Waiting for your review": "بانتظار مراجعتك",
    "All caught up — nothing waiting for approval.": "لا يوجد شيء بانتظار الموافقة.",
    "Go to content approval": "الذهاب إلى موافقة المحتوى",
    "Project profile": "ملف المشروع",
    "Main channel": "القناة الرئيسية",
    "Edit project setup": "تعديل إعداد المشروع",

    # ----- project setup
    "Describe the business once — every page, label and agent adapts to it.":
        "عرّف نشاطك مرة واحدة، وكل الصفحات والوكلاء يتكيفون معه.",
    "Step 1": "الخطوة 1",
    "Step 2": "الخطوة 2",
    "Profile": "الملف التعريفي",
    "Catalog": "الكتالوج",
    "Projects": "المشاريع",
    "Business details": "بيانات النشاط",
    "Project / business name *": "اسم المشروع / النشاط *",
    "Short description": "وصف قصير",
    "What do you sell, and who are your customers?": "ماذا تبيع، ومن هم عملاؤك؟",
    "e.g. Amman": "مثال: عمّان",
    "When the business type changes, also apply its default categories and labels":
        "عند تغيير نوع النشاط، طبّق الفئات والتسميات الافتراضية الخاصة به",
    "Save profile": "حفظ الملف",
    "Please enter a project name.": "الرجاء إدخال اسم المشروع.",
    "Profile saved": "تم حفظ الملف",
    "Working hours": "أوقات العمل",
    "Working days": "أيام العمل",
    "Opens at": "يفتح الساعة",
    "Closes at": "يغلق الساعة",
    "Save working hours": "حفظ أوقات العمل",
    "Choose at least one working day.": "اختر يوم عمل واحداً على الأقل.",
    "Closing time must be after opening time.": "وقت الإغلاق يجب أن يكون بعد وقت الفتح.",
    "Working hours saved": "تم حفظ أوقات العمل",
    "Marketing channels": "قنوات التسويق",
    "One row per platform. Tick “Main” for the most important one.": "صف لكل منصة. ضع علامة على «رئيسية» للقناة الأهم.",
    "Account / link / number": "الحساب / الرابط / الرقم",
    "e.g. @mystore, a page link, or a WhatsApp number": "مثال: ‎@mystore أو رابط صفحة أو رقم واتساب",
    "Main": "رئيسية",
    "Save channels": "حفظ القنوات",
    "Add at least one channel.": "أضف قناة واحدة على الأقل.",
    "Channels saved": "تم حفظ القنوات",
    "How do you call your items?": "ماذا تسمي منتجاتك؟",
    "These words are used on the Data input and Dashboard pages.": "تُستخدم هذه الكلمات في صفحتي إدخال البيانات ولوحة التحكم.",
    "One item is called": "اسم العنصر الواحد",
    "Many items are called": "اسم العناصر (جمع)",
    "Extra detail column": "عمود التفاصيل الإضافي",
    "e.g. Product, Dish, Service": "مثال: منتج، طبق، خدمة",
    "e.g. Products, Menu items": "مثال: منتجات، أصناف",
    "e.g. Material, Size, Duration": "مثال: الخامة، الحجم، المدة",
    "Categories (one per line)": "الفئات (فئة في كل سطر)",
    "Suggested values for “{attr}” (one per line, optional)": "قيم مقترحة لـ «{attr}» (قيمة في كل سطر، اختياري)",
    "Save catalog settings": "حفظ إعدادات الكتالوج",
    "Item names and at least one category are required.": "أسماء العناصر وفئة واحدة على الأقل مطلوبة.",
    "Catalog settings saved": "تم حفظ إعدادات الكتالوج",
    "Your projects": "مشاريعك",
    "Each project is saved as its own JSON file in data/projects/.": "كل مشروع محفوظ في ملف JSON خاص به داخل data/projects/.",
    "Active": "الحالي",
    "updated {ago}": "آخر تحديث {ago}",
    "Create a new project": "إنشاء مشروع جديد",
    "Start from a business template — you can change everything later.": "ابدأ من قالب نشاط جاهز، ويمكنك تعديل كل شيء لاحقاً.",
    "Name *": "الاسم *",
    "e.g. Petra Fashion House": "مثال: بيت البتراء للأزياء",
    "Create project": "إنشاء المشروع",
    "Please enter a name.": "الرجاء إدخال اسم.",
    "Project “{name}” created": "تم إنشاء المشروع «{name}»",
    "Import, export & team files": "الاستيراد والتصدير وملفات الفريق",
    "Export this project (JSON)": "تصدير المشروع (JSON)",
    "Sync team files": "مزامنة ملفات الفريق",
    "Reads new files from data/team/{pid}/": "يقرأ الملفات الجديدة من data/team/{pid}/",
    "Updated from team files: {changes}": "تم التحديث من ملفات الفريق: {changes}",
    "No team files found in data/team/{pid}/": "لا توجد ملفات للفريق في data/team/{pid}/",
    "Import a project JSON file": "استيراد ملف مشروع JSON",
    "Import": "استيراد",
    "Project imported": "تم استيراد المشروع",
    "Could not import: {err}": "تعذّر الاستيراد: {err}",
    "More actions": "إجراءات أخرى",
    "Yes, delete “{name}” and its JSON file": "نعم، احذف «{name}» وملف JSON الخاص به",
    "Delete this project": "حذف هذا المشروع",
    "Project deleted": "تم حذف المشروع",
    "You can't delete the only project.": "لا يمكن حذف المشروع الوحيد.",
    "Restore the demo projects": "استعادة المشاريع التجريبية",
    "Re-creates the furniture and café demo projects with fresh mock data.": "يعيد إنشاء مشروعي الأثاث والمقهى ببيانات تجريبية جديدة.",
    "Demo projects restored": "تمت استعادة المشاريع التجريبية",

    # ----- data input
    "Keep your {items} and results up to date — everything is saved automatically.":
        "حدّث {items} والنتائج باستمرار، وكل شيء يُحفظ تلقائياً.",
    "Performance": "الأداء",
    "Import / export": "استيراد / تصدير",
    "{n} total · {c} categories · average price {avg} · {out} out of stock":
        "المجموع {n} · {c} فئات · متوسط السعر {avg} · {out} غير متوفر",
    "Search by name…": "ابحث بالاسم…",
    "All categories": "كل الفئات",
    "Add {item}": "إضافة {item}",
    "{item} name *": "اسم {item} *",
    "Name is required.": "الاسم مطلوب.",
    "{item} “{name}” added": "تمت إضافة {item} «{name}»",
    "Click a cell to edit, select a row to delete it, add rows at the bottom, then press Save changes.":
        "اضغط على أي خانة لتعديلها، حدّد صفاً لحذفه، أضف صفوفاً في الأسفل، ثم اضغط حفظ التغييرات.",
    "Save changes": "حفظ التغييرات",
    "{items} saved": "تم حفظ {items}",
    "Add daily numbers": "إضافة أرقام يومية",
    "If the date and channel already exist, they are replaced.": "إذا كان التاريخ والقناة موجودين مسبقاً، يتم استبدالهما.",
    "Reels views": "مشاهدات الريلز",
    "Posts views": "مشاهدات المنشورات",
    "Stories views": "مشاهدات الستوري",
    "Interactions (likes, comments, shares, saves)": "التفاعلات (إعجابات، تعليقات، مشاركات، حفظ)",
    "New followers": "متابعون جدد",
    "Unfollows": "إلغاء متابعة",
    "Total followers (optional)": "إجمالي المتابعين (اختياري)",
    "Leave 0 to calculate it from the previous day.": "اتركه 0 ليُحسب تلقائياً من اليوم السابق.",
    "Save numbers": "حفظ الأرقام",
    "Numbers for {day} · {channel} saved": "تم حفظ أرقام {day} · {channel}",
    "Saved numbers": "الأرقام المحفوظة",
    "{n} rows · newest first": "{n} صف · الأحدث أولاً",
    "Views": "المشاهدات",
    "Interactions": "التفاعلات",
    "Reels": "ريلز",
    "Posts": "منشورات",
    "Stories": "ستوري",
    "New": "جدد",
    "Followers": "المتابعون",
    "Save table changes": "حفظ تغييرات الجدول",
    "Performance table saved": "تم حفظ جدول الأداء",
    "Add a note": "إضافة ملاحظة",
    "Anything the agents should know: questions, ideas, complaints, competitors…":
        "أي شيء يجب أن يعرفه الوكلاء: أسئلة، أفكار، شكاوى، منافسون…",
    "e.g. Customers keep asking about delivery to Zarqa.": "مثال: العملاء يسألون كثيراً عن التوصيل إلى الزرقاء.",
    "Save note": "حفظ الملاحظة",
    "Please write something first.": "الرجاء كتابة شيء أولاً.",
    "Note saved": "تم حفظ الملاحظة",
    "{n} saved": "{n} محفوظة",
    "No notes yet.": "لا توجد ملاحظات بعد.",
    "Delete note": "حذف الملاحظة",
    "Note deleted": "تم حذف الملاحظة",
    "Import a CSV file": "استيراد ملف CSV",
    "For files from your team or exported from Instagram/Excel (save as CSV).": "لملفات الفريق أو الملفات المصدّرة من إنستغرام/إكسل (احفظها بصيغة CSV).",
    "What is in the file?": "ماذا يحتوي الملف؟",
    "Preview — {n} rows recognised": "معاينة: تم التعرف على {n} صف",
    "How to import": "طريقة الاستيراد",
    "Add to existing data": "إضافة إلى البيانات الحالية",
    "Replace existing data": "استبدال البيانات الحالية",
    "Import rows": "استيراد الصفوف",
    "Imported {kind} from CSV": "تم استيراد {kind} من CSV",
    "Could not read this file: {err}": "تعذّرت قراءة الملف: {err}",
    "Export & templates": "التصدير والقوالب",
    "Download data, or give your team an empty template with the right columns.": "نزّل البيانات، أو أعطِ فريقك قالباً فارغاً بالأعمدة الصحيحة.",
    "Full project (JSON)": "المشروع كاملاً (JSON)",
    "{items} (CSV)": "{items} (CSV)",
    "Performance (CSV)": "الأداء (CSV)",
    "Empty items template": "قالب عناصر فارغ",
    "Empty performance template": "قالب أداء فارغ",
    "Saved at: {path}": "مكان الحفظ: {path}",

    # ----- dashboard
    "How {name} is performing across its channels.": "أداء {name} على قنواته.",
    "Period": "الفترة",
    "{n} days": "{n} يوم",
    "vs previous {n} days": "مقارنة بالـ {n} يوم السابقة",
    "No performance numbers yet. Add them on the Data input page (or import a CSV).":
        "لا توجد أرقام أداء بعد. أضفها من صفحة إدخال البيانات (أو استورد ملف CSV).",
    "Total views": "إجمالي المشاهدات",
    "Net new followers": "صافي المتابعين الجدد",
    "Followers now": "المتابعون حالياً",
    "Views by content type": "المشاهدات حسب نوع المحتوى",
    "per day": "يومياً",
    "per week": "أسبوعياً",
    "Reels, posts and stories {grain}": "ريلز ومنشورات وستوري {grain}",
    "Likes, comments, shares and saves {grain}": "إعجابات وتعليقات ومشاركات وحفظ {grain}",
    "Follower movement": "حركة المتابعين",
    "New followers vs. unfollows {grain}": "المتابعون الجدد مقابل إلغاء المتابعة {grain}",
    "Total followers": "إجمالي المتابعين",
    "Audience size over the period": "حجم الجمهور خلال الفترة",
    "View the numbers as a table": "عرض الأرقام كجدول",
    "Engagement %": "التفاعل %",
    "AI agents": "وكلاء الذكاء الاصطناعي",
    "Live status of the MarketPilot agents": "الحالة الحالية لوكلاء MarketPilot",
    "{n} tasks done": "{n} مهمة منجزة",
    "Content pipeline": "مسار المحتوى",
    "Suggestions from the agents by status": "اقتراحات الوكلاء حسب الحالة",
    "Acceptance rate: {p}% of reviewed items": "نسبة القبول: {p}% من العناصر المراجَعة",
    "Nothing reviewed yet": "لم تتم مراجعة أي شيء بعد",
    "Review suggestions": "مراجعة الاقتراحات",

    # ----- content approval
    "Review what the agents suggest before anything is published or sent.": "راجع ما يقترحه الوكلاء قبل نشر أو إرسال أي شيء.",
    "Review": "المراجعة",
    "All": "الكل",
    "Search text…": "ابحث في النص…",
    "Filters": "الفلاتر",
    "Any type": "كل الأنواع",
    "Any agent": "كل الوكلاء",
    "View": "طريقة العرض",
    "Cards": "بطاقات",
    "Table": "جدول",
    "Showing {n} of {total}": "عرض {n} من {total}",
    "Approve all {n} shown": "الموافقة على الـ {n} المعروضة",
    "{n} items approved": "تمت الموافقة على {n} عناصر",
    "Nothing matches these filters.": "لا يوجد ما يطابق هذه الفلاتر.",
    "Edit the text": "عدّل النص",
    "Save & approve": "حفظ وموافقة",
    "Approve": "موافقة",
    "Edit": "تعديل",
    "Reject": "رفض",
    "Undo": "تراجع",
    "Approved ✓": "تمت الموافقة ✓",
    "Edited & approved ✓": "تم التعديل والموافقة ✓",
    "Rejected": "مرفوض",
    "Moved back to pending": "أُعيد إلى قيد الانتظار",
    "Change the Status or Text directly in the table, then press Apply changes.": "غيّر الحالة أو النص مباشرة في الجدول، ثم اضغط تطبيق التغييرات.",
    "Apply changes": "تطبيق التغييرات",
    "{n} item(s) updated": "تم تحديث {n} عنصر",
    "Add a suggestion manually": "إضافة اقتراح يدوياً",
    "Add suggestion": "إضافة الاقتراح",
    "Suggestion added": "تمت إضافة الاقتراح",
    "Please write the text.": "الرجاء كتابة النص.",

    # ----- simplified layout
    "Tell us about your store. You can change it any time.": "عرّفنا على متجرك، ويمكنك تعديل ذلك في أي وقت.",
    "More details (optional)": "تفاصيل إضافية (اختياري)",
    "Channel accounts (optional)": "حسابات القنوات (اختياري)",
    "Add the account, link or number for each channel. Tick “Main” for the most important one.":
        "أضف الحساب أو الرابط أو الرقم لكل قناة، وضع علامة «رئيسية» على القناة الأهم.",
    "Catalog words & categories": "تسميات الكتالوج والفئات",
    "Manage projects": "إدارة المشاريع",
    "Saved": "تم الحفظ",
    "Add your {items}, daily numbers and notes. Everything is saved automatically.":
        "أضف {items} والأرقام اليومية والملاحظات. كل شيء يُحفظ تلقائياً.",
    "Daily numbers": "الأرقام اليومية",
    "No {items} yet. Press “Add” to create the first one.": "لا توجد {items} بعد. اضغط «إضافة» لإنشاء أول واحد.",
    "Tip: click any cell to change it, then press Save.": "نصيحة: اضغط على أي خانة لتعديلها، ثم اضغط حفظ.",
    "Saved numbers ({n} rows)": "الأرقام المحفوظة ({n} صف)",
    "Import / export files": "استيراد وتصدير الملفات",
    "Download": "تنزيل",
    "More charts and numbers": "رسوم وأرقام إضافية",
    "Search & filters": "البحث والفلاتر",
    "Edit in a table": "التعديل في جدول",

    # ----- login / sign-up / account
    "Log in": "تسجيل الدخول",
    "Sign up": "إنشاء حساب",
    "Account": "الحساب",
    "Log out": "تسجيل الخروج",
    "Email": "البريد الإلكتروني",
    "Password": "كلمة المرور",
    "Confirm password": "تأكيد كلمة المرور",
    "Full name": "الاسم الكامل",
    "At least 8 characters.": "8 أحرف على الأقل.",
    "Log in to manage your marketing in one place.": "سجّل دخولك لإدارة تسويقك من مكان واحد.",
    "Create your account": "أنشئ حسابك",
    "It takes less than a minute. No credit card needed.": "يستغرق أقل من دقيقة، ولا تحتاج بطاقة ائتمان.",
    "Create account": "إنشاء الحساب",
    "Welcome, {name}!": "أهلاً بك يا {name}!",
    "Account created. Welcome, {name}!": "تم إنشاء حسابك. أهلاً بك يا {name}!",
    "Welcome back, {name}": "أهلاً بعودتك يا {name}",
    "Wrong email or password. Please try again.": "البريد الإلكتروني أو كلمة المرور غير صحيحة. حاول مرة أخرى.",
    "The two passwords do not match.": "كلمتا المرور غير متطابقتين.",
    "Please enter your name.": "الرجاء إدخال اسمك.",
    "Please enter a valid email address.": "الرجاء إدخال بريد إلكتروني صحيح.",
    "The password must be at least 8 characters.": "يجب أن تتكون كلمة المرور من 8 أحرف على الأقل.",
    "An account with this email already exists. Log in instead.": "يوجد حساب بهذا البريد مسبقاً. سجّل الدخول بدلاً من ذلك.",
    "Demo account for testing": "حساب تجريبي للاختبار",
    "Your AI marketing team": "فريق التسويق الذكي الخاص بك",
    "Grow your business with less effort": "نمِّ نشاطك التجاري بجهد أقل",
    "Plan content, follow your results and approve what the agents suggest — all in one place.":
        "خطّط للمحتوى، تابع نتائجك، ووافق على اقتراحات الوكلاء، كل ذلك من مكان واحد.",
    "Clear dashboards": "لوحات واضحة",
    "Smart AI suggestions": "اقتراحات ذكية",
    "Arabic & English": "عربي وإنجليزي",
    "Suggestions": "اقتراحات",

    # ----- usability helpers
    "You have unsaved changes — press Save to keep them.": "لديك تغييرات غير محفوظة، اضغط حفظ للاحتفاظ بها.",
    "Review {n} suggestions": "مراجعة {n} اقتراحات",
    "How many times your content was seen in the last 7 days.": "عدد مرات مشاهدة محتواك خلال آخر 7 أيام.",
    "Interactions divided by views. Higher means people react more to your content.":
        "التفاعلات مقسومة على المشاهدات. كلما زادت، تفاعل الناس أكثر مع محتواك.",
    "Reels + posts + stories views in the chosen period.": "مشاهدات الريلز والمنشورات والستوري في الفترة المختارة.",
    "Likes, comments, shares and saves.": "الإعجابات والتعليقات والمشاركات والحفظ.",
    "Add performance numbers": "إضافة أرقام الأداء",
    "See the dashboard": "عرض لوحة التحكم",

    # ----- statuses (content + agents)
    "Pending": "قيد الانتظار",
    "Approved": "موافق عليه",
    "Edited": "معدّل",
    "Edited & approved": "معدّل وموافق عليه",
    "Running": "يعمل",
    "Idle": "متوقف مؤقتاً",
    "Error": "خطأ",
    "Offline": "غير متصل",

    # ----- fixed option lists (data values are saved in English)
    "In stock": "متوفر",
    "Low stock": "كمية قليلة",
    "Out of stock": "غير متوفر",
    "Made to order": "حسب الطلب",
    "Seasonal": "موسمي",
    "Post": "منشور",
    "Reel": "ريل",
    "Story": "ستوري",
    "Reply": "رد",
    "Review reply": "رد على تقييم",
    "Ad copy": "نص إعلان",
    "Other": "أخرى",
    "Customer feedback": "رأي عميل",
    "Idea": "فكرة",
    "Issue": "مشكلة",
    "Competitor": "منافس",
    "Saturday": "السبت",
    "Sunday": "الأحد",
    "Monday": "الإثنين",
    "Tuesday": "الثلاثاء",
    "Wednesday": "الأربعاء",
    "Thursday": "الخميس",
    "Friday": "الجمعة",
    "Website": "الموقع الإلكتروني",
    "Google Business": "Google Business",
    "Jordan": "الأردن",
    "Amman": "عمّان",

    # ----- agents
    "Main Agent": "الوكيل الرئيسي",
    "Marketing Agent": "وكيل التسويق",
    "Customer Service Agent": "وكيل خدمة العملاء",
    "SEO / Reputation Agent": "وكيل السمعة ومحركات البحث",
    "Coordinates the other agents": "ينسّق عمل الوكلاء الآخرين",
    "Creates posts, reels and stories": "ينشئ المنشورات والريلز والستوري",
    "Drafts replies to messages": "يكتب مسودات الردود على الرسائل",
    "Handles reviews and search visibility": "يتابع التقييمات والظهور في البحث",
    "Built this week's content plan": "أعدّ خطة محتوى هذا الأسبوع",
    "Generated 3 post ideas for youth rooms": "اقترح 3 أفكار منشورات لغرف الشباب",
    "Drafted 2 replies to Instagram DMs": "كتب ردّين على رسائل إنستغرام",
    "Google reviews fetch failed (mock)": "فشل جلب تقييمات Google (تجريبي)",
    "Planned Ramadan content": "خطّط لمحتوى رمضان",

    # ----- business templates
    "Furniture store": "متجر أثاث",
    "Restaurant / Café": "مطعم / مقهى",
    "Fashion & clothing": "أزياء وملابس",
    "Beauty & salon": "تجميل وصالون",
    "Electronics": "إلكترونيات",
    "Services / Other": "خدمات / أخرى",
    "Product": "منتج",
    "Products": "المنتجات",
    "Menu item": "صنف",
    "Menu items": "أصناف القائمة",
    "Service": "خدمة",
    "Services": "الخدمات",
    "Item": "عنصر",
    "Items": "العناصر",
    "Material": "الخامة",
    "Size": "الحجم",
    "Size range": "المقاسات",
    "Duration": "المدة",
    "Brand": "العلامة التجارية",
    "Details": "التفاصيل",
    "Bedrooms": "غرف النوم",
    "Youth rooms": "غرف الشباب",
    "Kids rooms": "غرف الأطفال",
    "Living rooms": "غرف المعيشة",
    "Dining rooms": "غرف السفرة",
    "Office": "المكاتب",
    "Breakfast": "الفطور",
    "Main dishes": "الأطباق الرئيسية",
    "Sandwiches": "السندويشات",
    "Desserts": "الحلويات",
    "Hot drinks": "المشروبات الساخنة",
    "Cold drinks": "المشروبات الباردة",
    "Women": "نساء",
    "Men": "رجال",
    "Kids": "أطفال",
    "Shoes": "أحذية",
    "Accessories": "إكسسوارات",
    "Hair": "الشعر",
    "Nails": "الأظافر",
    "Skin care": "العناية بالبشرة",
    "Makeup": "المكياج",
    "Packages": "الباقات",
    "Phones": "الهواتف",
    "Laptops": "الحواسيب المحمولة",
    "Home appliances": "الأجهزة المنزلية",
    "Gaming": "الألعاب",
    "Category A": "الفئة أ",
    "Category B": "الفئة ب",
}

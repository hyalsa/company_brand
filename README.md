# company_brand — هوية "ناظم" لأنظمة Frappe

تطبيق Frappe مخصص يغيّر هوية النظام ومظهره فقط: يظهر **ERPNext** باسم **ناظم** (Nazim بالإنجليزية)، مع شعار وألوان جديدة. وفي المقابل:

- لا يعدّل أي ملف في Frappe أو ERPNext أو HRMS أو CRM.
- لا يغيّر أي وظيفة أو صلاحية أو قالب طباعة.
- لا يخفي أي عنصر بالـ CSS.

مكتوب لـ **Frappe / ERPNext v16**.

## التثبيت

```bash
cd ~/frappe-bench
bench get-app https://github.com/hyalsa/company_brand.git
bench --site <اسم-الموقع> install-app company_brand
bench --site <اسم-الموقع> clear-cache
```

تظهر الهوية فور التثبيت دون أي إعداد يدوي. وأي موقع جديد تنشئه لاحقًا يكفيه `install-app`.

- **Docker / frappe_docker:** أضف المستودع إلى `apps.json` ثم أعد بناء الصورة.
- **Frappe Cloud:** أضف التطبيق من المستودع، ثم ثبّته على الموقع.

## ما الذي يتغيّر

| المكان | التغيير | الطريقة |
|---|---|---|
| شاشة التطبيقات، شريط التطبيقات (Dock)، مبدّل التطبيقات | الاسم "ناظم" والشعار | `boot_session` + `override_whitelisted_methods` |
| كل النصوص التي تحتوي "ERPNext" | تظهر "ناظم" بالعربية و"Nazim" بالإنجليزية | سجلات Translation تُنشأ تلقائيًا (مثل "Nazim Settings") |
| صفحة الدخول والواجهة | الشعار | Navbar Settings > App Logo |
| عنوان المتصفح وشاشة التحميل | الاسم والأيقونة | Website/System Settings > App Name + `website_context` |
| فوتر الإيميلات "Sent via ERPNext" | يُزال | System Settings > Disable Standard Email Footer |
| الألوان | الأبيض أساس، والكحلي `#0d3c5c` لون مميز | ملف CSS واحد يغيّر متغيرات التصميم فقط |

**لا يتغيّر:**
- الخطوط.
- قوالب الطباعة والفواتير.
- ألوان الحالات (مسودة، مدفوع، متأخر...) وأزرار الحذف.
- أسماء الوحدات في الكود.

## الإعدادات

من **إعدادات الهوية (Brand Settings)**:
- الاسم بالعربية والإنجليزية.
- الاسم المراد استبداله (الافتراضي ERPNext).
- الشعار المربع وأيقونة المتصفح. اتركهما فارغين لاستخدام الشعار المؤقت.
- إلغاء التفعيل: يعيد كل الإعدادات الأصلية.

## التحديثات

بعد كل `bench update` أو `bench migrate` يعيد التطبيق تلقائيًا مزامنة النصوص (`after_migrate`)، فأي نص جديد فيه "ERPNext" يظهر باسم "ناظم".

## الإزالة

```bash
bench --site <اسم-الموقع> uninstall-app company_brand
```

تُستعاد القيم الأصلية التي غيّرها التطبيق، وتُحذف الترجمات التي أنشأها. أي قيمة غيّرتها أنت يدويًا بعد التثبيت تبقى كما هي.

## الملفات

```
company_brand/
├── hooks.py                     # نقاط الربط مع Frappe
├── branding.py                  # الاسم والشعار وقت التشغيل
├── install.py                   # تطبيق/إزالة الهوية مع حفظ القيم الأصلية
├── public/css/nazim_theme.css   # الألوان (متغيرات CSS فقط)
├── public/images/               # الشعار المؤقت (nazim-mark.svg ...)
├── translations/ar.csv          # ترجمة واجهة إعدادات الهوية
└── company_brand/doctype/brand_settings/
```

**لاستبدال الشعار المؤقت** هناك طريقتان: ارفعه من إعدادات الهوية، أو استبدل الملفات في `public/images/` بنفس الأسماء.

## License

MIT

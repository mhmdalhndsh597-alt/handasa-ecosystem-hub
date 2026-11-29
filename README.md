# Handasa Ecosystem Hub

منصة خاصة لاكتشاف مشاريع GitHub وGitLab وHugging Face العامة، إعداد ترشيحات للشراكات، وإنشاء مقترحات منح **تحتاج مراجعة وموافقة مسبقة**.

## المكونات

- `trending_scanner.py`: ماسح يومي موحّد للبحث في GitHub وGitLab وHugging Face عن مشاريع AI وAgents وأدوات المطورين. يوحّد النتائج في صيغة واحدة ويحتفظ بأخطاء المصدر الجزئية بدل إسقاط التقرير كله.
- `grants_manager.py`: يحسب مقترح منحة ويضعه `pending_review`؛ لا يدفع ولا يحول ولا يصل إلى محفظة.
- `ecosystem_sdk.py`: قالب GET للبيانات والإحصائيات، بلا صلاحية نقل أصول.
- `alerts.py`: قوالب Discord للإشعار فقط.
- `.github/workflows/ecosystem-daily.yml`: فحص يومي ورفع النتائج كـ Artifacts.

## أسرار ومتغيرات

### Secret اختياري

- `GITHUB_READ_TOKEN` — Token قراءة فقط لرفع حدود GitHub API، وليس مطلوبًا للبحث العام.
- `GITLAB_READ_TOKEN` — Token قراءة اختياري لرفع حدود GitLab API؛ لا تُستخدم أي صلاحيات كتابة.
- `HF_READ_TOKEN` — Token قراءة اختياري لـHugging Face؛ البحث العام يعمل بدونه.
- `DISCORD_WEBHOOK` — للإشعارات بعد مراجعة بشرية؛ لا يوجد نشر تلقائي مفعّل في Workflow.

### Variable

- `PLATFORMS` — قائمة مفصولة بفواصل من `github,gitlab,huggingface`. الافتراضي هو تشغيل المصادر الثلاثة.
- `RESULTS_PER_QUERY` — عدد النتائج لكل تصنيف ولكل مصدر؛ الافتراضي `10`.
- `GRANT_AMOUNT_USD` — قيمة مقترحة للتقييم فقط، لا تعني موافقة أو دفعًا. إذا لم تُضبط، ينشئ النظام تقرير `awaiting_configuration` بلا مبلغ أو مقترح تمويلي بدل فشل الفحص.

تقرير الاكتشاف يحتوي على `source` لكل مشروع، و`stars` و`forks` لمستودعات GitHub/GitLab، و`downloads` و`likes` لنماذج Hugging Face، مع إبقاء `stars` قيمة ترتيب موحّدة مساوية لـ`likes` في مصدر Hugging Face. كما يحتوي على `source_errors` لتوضيح أي مصدر تعذر الوصول إليه مع استمرار المصادر الأخرى.

## ضوابط المنح

كل منحة تمر بالحالات التالية:

```text
candidate → due_diligence → pending_review → multisig_approved → paid_externally
```

المستودع ينفذ فقط مرحلتي الاكتشاف وإعداد المقترح. لا توجد مفاتيح خاصة أو signer أو تحويل أموال.

## قالب التكامل

`ecosystem_sdk.py` ينتج أوصاف طلبات قراءة فقط لإحصائيات المشروع. لا يرسل الطلبات ولا يمنح المشروع وصولًا إلى الأصول أو الأسرار.

## التشغيل

```bash
python -m unittest -v
PLATFORMS=github,gitlab,huggingface python trending_scanner.py
python grants_manager.py
```

نتائج Workflow تحفظ كـ Artifacts لمدة 14 يومًا. يجب إجراء العناية الواجبة يدويًا قبل أي شراكة أو منحة، بما في ذلك مراجعة الترخيص، الأمان، النشاط، تضارب المصالح، والهوية.

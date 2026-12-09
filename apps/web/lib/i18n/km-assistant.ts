// Khmer for what the AI helper says on its own (M5): its errors, why a proposed change was dropped, and the demo
// helper's replies (apps/api/src/tuneflow_api/workflows/assistant.py). Merged into KM in ./km.ts; the {name}
// templates are matched against filled-in sentences by lib/i18n.tsx. The connected AI's own replies are free text.
export const KM_ASSISTANT: Record<string, string> = {
  "The AI helper needs an AI provider. Ask your admin to connect one in Settings.":
    "ជំនួយការ AI ត្រូវការអ្នកផ្ដល់ AI។ សូមឱ្យអ្នកគ្រប់គ្រងភ្ជាប់មួយនៅក្នុងការកំណត់។",
  "The AI helper couldn't answer that. Try saying it another way.":
    "ជំនួយការ AI មិនអាចឆ្លើយសំណួរនោះបានទេ។ សូមសាកល្បងនិយាយវាតាមរបៀបផ្សេង។",
  "The AI helper's answer didn't make sense. Try again.": "ចម្លើយរបស់ជំនួយការ AI មិនសមហេតុផលទេ។ សូមព្យាយាមម្ដងទៀត។",
  "Ask your admin to enter this AI model's price in Settings before using the AI helper.":
    "សូមឱ្យអ្នកគ្រប់គ្រងបញ្ចូលតម្លៃរបស់ម៉ូដែល AI នេះនៅក្នុងការកំណត់ មុនពេលប្រើជំនួយការ AI។",
  "Your monthly budget is used up, so the AI helper can't answer. Ask your admin to raise it.":
    "ថវិកាប្រចាំខែរបស់អ្នកបានប្រើអស់ហើយ ដូច្នេះជំនួយការ AI មិនអាចឆ្លើយបានទេ។ សូមឱ្យអ្នកគ្រប់គ្រងបង្កើនវា។",
  "Something went wrong with the AI helper. Try again.": "មានបញ្ហាអ្វីមួយជាមួយជំនួយការ AI។ សូមព្យាយាមម្ដងទៀត។",

  // Why a proposed change was not made
  "One was for a step that isn't on your canvas.": "មួយគឺសម្រាប់ជំហានដែលមិនមាននៅលើផ្ទាំងរបស់អ្នក។",
  "One was for a setting that step doesn't have.": "មួយគឺសម្រាប់ការកំណត់ដែលជំហាននោះមិនមាន។",
  "One had a value that isn't allowed.": "មួយមានតម្លៃដែលមិនត្រូវបានអនុញ្ញាត។",
  "One added a step your project can have only once.": "មួយបានបន្ថែមជំហានដែលគម្រោងរបស់អ្នកអាចមានតែម្ដងប៉ុណ្ណោះ។",
  "One used a training file that isn't yours.": "មួយបានប្រើឯកសារបង្វឹកដែលមិនមែនជារបស់អ្នក។",
  "One had a project name that is too long or empty.": "មួយមានឈ្មោះគម្រោងដែលវែងពេក ឬទទេ។",
  "One would have broken the project.": "មួយនឹងធ្វើឱ្យគម្រោងខូច។",
  "One didn't change anything.": "មួយមិនបានផ្លាស់ប្ដូរអ្វីទេ។",
  "One would let a training spend more than your team's limit of ${cap}.":
    "មួយនឹងអនុញ្ញាតឱ្យការបង្វឹកចំណាយលើសដែនកំណត់របស់ក្រុមអ្នក ${cap}។",
  "I couldn't make {n} of the changes.": "ខ្ញុំមិនអាចធ្វើការផ្លាស់ប្ដូរ {n} បានទេ។",

  // The demo helper
  "I made it cheaper: a quicker training on the lowest-priced computer.":
    "ខ្ញុំបានធ្វើឱ្យវាថោកជាងមុន៖ ការបង្វឹកលឿនជាងមុន នៅលើកុំព្យូទ័រតម្លៃទាបបំផុត។",
  "I made it faster: a quicker training on the fastest computer available.":
    "ខ្ញុំបានធ្វើឱ្យវាលឿនជាងមុន៖ ការបង្វឹកលឿនជាងមុន នៅលើកុំព្យូទ័រលឿនបំផុតដែលមាន។",
  "For better answers, your AI will learn more carefully and its answers will be checked before and after.":
    "ដើម្បីបានចម្លើយល្អជាងមុន AI របស់អ្នកនឹងរៀនដោយយកចិត្តទុកដាក់ជាងមុន ហើយចម្លើយរបស់វានឹងត្រូវបានពិនិត្យមុន និងក្រោយ។",
  "I'll save your trained AI to Hugging Face.": "ខ្ញុំនឹងរក្សាទុក AI ដែលបានបង្វឹករបស់អ្នកទៅ Hugging Face។",
  "I added a step that saves your trained AI to Hugging Face. Type where to save it, as owner/name.":
    "ខ្ញុំបានបន្ថែមជំហានដែលរក្សាទុក AI ដែលបានបង្វឹករបស់អ្នកទៅ Hugging Face។ សូមវាយកន្លែងរក្សាទុកវា ជា owner/name។",
  "I added a file you can open on your own computer, in a size that fits most laptops.":
    "ខ្ញុំបានបន្ថែមឯកសារដែលអ្នកអាចបើកនៅលើកុំព្យូទ័ររបស់អ្នកផ្ទាល់ ក្នុងទំហំដែលសមនឹងកុំព្យូទ័រយួរដៃភាគច្រើន។",
  "I renamed your project.": "ខ្ញុំបានប្ដូរឈ្មោះគម្រោងរបស់អ្នក។",
  "I'm the demo helper, so I only understand a few requests. Try “make it cheaper”, “make it faster”, “better answers”, “save to Hugging Face as owner/name” or “make it run on my laptop”.":
    "ខ្ញុំជាជំនួយការសាកល្បង ដូច្នេះខ្ញុំយល់តែសំណើមួយចំនួនប៉ុណ្ណោះ។ សូមសាកល្បង “make it cheaper”, “make it faster”, “better answers”, “save to Hugging Face as owner/name” ឬ “make it run on my laptop”។",
  "Training will now stop before it spends more than ${usd}.": "ឥឡូវនេះ ការបង្វឹកនឹងឈប់ មុនពេលវាចំណាយលើស ${usd}។",
  "I started from “{goal}” and set it up for you. Check each step, then press Start.":
    "ខ្ញុំបានចាប់ផ្ដើមពី “{goal}” ហើយរៀបចំវាសម្រាប់អ្នក។ សូមពិនិត្យជំហាននីមួយៗ រួចចុច ចាប់ផ្ដើម។",
};

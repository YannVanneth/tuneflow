// Khmer for Autopilot sentences and node registry text sent by the server (M5). Merged into KM in ./km.ts.
// The Autopilot sentences are templates (apps/api/src/tuneflow_api/autopilot/rules.py SENTENCES): a filled-in
// sentence from the server is matched against them by lib/i18n.tsx. The API test
// test_every_autopilot_sentence_has_khmer fails when one is missing here.
export const KM_AUTOPILOT: Record<string, string> = {
  // Which model ("brain")
  "Using the Small & cheap model because your budget is under $3.":
    "ប្រើម៉ូដែល តូច និងថោក ព្រោះថវិការបស់អ្នកតិចជាង $៣។",
  "Using the Small & cheap model because a small model learns well from fewer than 2,000 examples.":
    "ប្រើម៉ូដែល តូច និងថោក ព្រោះម៉ូដែលតូចរៀនបានល្អពីឧទាហរណ៍តិចជាង ២,០០០។",
  "Using the Balanced model because much of your text is in a language like Khmer, and this model knows many languages.":
    "ប្រើម៉ូដែល មានតុល្យភាព ព្រោះអត្ថបទរបស់អ្នកភាគច្រើនជាភាសាដូចជាភាសាខ្មែរ ហើយម៉ូដែលនេះចេះភាសាច្រើន។",
  "Using the Smart model because you chose Thorough and have 5,000 or more examples.":
    "ប្រើម៉ូដែល ឆ្លាត ព្រោះអ្នកបានជ្រើសរើស ហ្មត់ចត់ ហើយមានឧទាហរណ៍ចាប់ពី ៥,០០០ ឡើងទៅ។",
  "Using the Balanced model, a good mix of quality and cost for your examples.":
    "ប្រើម៉ូដែល មានតុល្យភាព ដែលមានគុណភាព និងតម្លៃសមល្មមសម្រាប់ឧទាហរណ៍របស់អ្នក។",
  "Using the Balanced model, the biggest one that fits your budget.":
    "ប្រើម៉ូដែល មានតុល្យភាព ដែលជាម៉ូដែលធំបំផុតដែលសមនឹងថវិការបស់អ្នក។",
  "Using the Small & cheap model, the biggest one that fits your budget.":
    "ប្រើម៉ូដែល តូច និងថោក ដែលជាម៉ូដែលធំបំផុតដែលសមនឹងថវិការបស់អ្នក។",

  // How it learns
  "Using the memory-saving way of learning, which keeps the cost low.":
    "ប្រើវិធីរៀនដែលសន្សំអង្គចងចាំ ដែលធ្វើឱ្យតម្លៃនៅទាប។",
  "Using the full-quality way of learning, because the model is small and you chose Thorough.":
    "ប្រើវិធីរៀនគុណភាពពេញលេញ ព្រោះម៉ូដែលតូច ហើយអ្នកបានជ្រើសរើស ហ្មត់ចត់។",
  "Using the memory-saving way of learning, because the full-quality way would go over your budget.":
    "ប្រើវិធីរៀនដែលសន្សំអង្គចងចាំ ព្រោះវិធីរៀនគុណភាពពេញលេញនឹងលើសថវិការបស់អ្នក។",
  "Learning at the usual pace for this way of learning.": "រៀនក្នុងល្បឿនធម្មតាសម្រាប់វិធីរៀននេះ។",

  // How many times it reads the examples
  "Going over your examples once, because you chose Quick.":
    "អានឧទាហរណ៍របស់អ្នកម្តង ព្រោះអ្នកបានជ្រើសរើស រហ័ស។",
  "Going over your examples 3 times, because you have fewer than 2,000 of them.":
    "អានឧទាហរណ៍របស់អ្នក ៣ ដង ព្រោះអ្នកមានឧទាហរណ៍តិចជាង ២,០០០។",
  "Going over your examples once, because 2,000 or more are enough to learn from.":
    "អានឧទាហរណ៍របស់អ្នកម្តង ព្រោះឧទាហរណ៍ចាប់ពី ២,០០០ ឡើងទៅគឺគ្រប់គ្រាន់សម្រាប់រៀន។",
  "Going over your examples 3 times, because you chose Thorough.":
    "អានឧទាហរណ៍របស់អ្នក ៣ ដង ព្រោះអ្នកបានជ្រើសរើស ហ្មត់ចត់។",
  "Going over your examples {n} times, the most that fits your budget.":
    "អានឧទាហរណ៍របស់អ្នក {n} ដង ដែលច្រើនបំផុតដែលសមនឹងថវិការបស់អ្នក។",
  "Going over your examples once, the most that fits your budget.":
    "អានឧទាហរណ៍របស់អ្នកម្តង ដែលច្រើនបំផុតដែលសមនឹងថវិការបស់អ្នក។",

  // How long an example may be
  "Making room for examples up to {n} text pieces long, enough for almost all of yours.":
    "ទុកកន្លែងសម្រាប់ឧទាហរណ៍ដែលវែងរហូតដល់ {n} ផ្នែកអត្ថបទ ដែលគ្រប់គ្រាន់សម្រាប់ឧទាហរណ៍ស្ទើរតែទាំងអស់របស់អ្នក។",
  "Making room for examples up to 8,192 text pieces long, the most we allow, so longer examples are cut short.":
    "ទុកកន្លែងសម្រាប់ឧទាហរណ៍ដែលវែងរហូតដល់ ៨,១៩២ ផ្នែកអត្ថបទ ដែលជាកម្រិតខ្ពស់បំផុត ដូច្នេះឧទាហរណ៍ដែលវែងជាងនេះនឹងត្រូវកាត់ឱ្យខ្លី។",
  "Making room for examples up to 2,048 text pieces long, a safe size when we can't measure yours.":
    "ទុកកន្លែងសម្រាប់ឧទាហរណ៍ដែលវែងរហូតដល់ ២,០៤៨ ផ្នែកអត្ថបទ ដែលជាទំហំសុវត្ថិភាព នៅពេលយើងមិនអាចវាស់ឧទាហរណ៍របស់អ្នកបាន។",
  "Making room for examples up to {n} text pieces long, the most that fits your budget.":
    "ទុកកន្លែងសម្រាប់ឧទាហរណ៍ដែលវែងរហូតដល់ {n} ផ្នែកអត្ថបទ ដែលច្រើនបំផុតដែលសមនឹងថវិការបស់អ្នក។",

  // How much it can change
  "Giving the AI a little room to learn new things, because you chose Quick.":
    "ផ្តល់ឱ្យ AI នូវកន្លែងតិចតួចដើម្បីរៀនរឿងថ្មីៗ ព្រោះអ្នកបានជ្រើសរើស រហ័ស។",
  "Giving the AI a medium amount of room to learn new things, because you chose Standard.":
    "ផ្តល់ឱ្យ AI នូវកន្លែងមធ្យមដើម្បីរៀនរឿងថ្មីៗ ព្រោះអ្នកបានជ្រើសរើស ស្តង់ដារ។",
  "Giving the AI plenty of room to learn new things, because you chose Thorough.":
    "ផ្តល់ឱ្យ AI នូវកន្លែងច្រើនដើម្បីរៀនរឿងថ្មីៗ ព្រោះអ្នកបានជ្រើសរើស ហ្មត់ចត់។",

  // Teach style
  "You chose to prefer better answers, but your file has no pairs of better and worse answers, so your AI will learn the answers as they are.":
    "អ្នកបានជ្រើសរើសឱ្យចូលចិត្តចម្លើយល្អជាង ប៉ុន្តែឯកសាររបស់អ្នកមិនមានគូចម្លើយល្អជាង និងអាក្រក់ជាងទេ ដូច្នេះ AI របស់អ្នកនឹងរៀនចម្លើយតាមដែលវាមាន។",

  // What was reduced to fit the budget
  "Switched from the Smart model to the Balanced model so the training fits your budget.":
    "បានប្តូរពីម៉ូដែល ឆ្លាត ទៅម៉ូដែល មានតុល្យភាព ដើម្បីឱ្យការបង្វឹកសមនឹងថវិការបស់អ្នក។",
  "Switched from the Balanced model to the Small & cheap model so the training fits your budget.":
    "បានប្តូរពីម៉ូដែល មានតុល្យភាព ទៅម៉ូដែល តូច និងថោក ដើម្បីឱ្យការបង្វឹកសមនឹងថវិការបស់អ្នក។",
  "Made room for examples up to {to} text pieces long instead of {from} so the training fits your budget.":
    "បានទុកកន្លែងសម្រាប់ឧទាហរណ៍ដែលវែងរហូតដល់ {to} ផ្នែកអត្ថបទ ជំនួសឱ្យ {from} ដើម្បីឱ្យការបង្វឹកសមនឹងថវិការបស់អ្នក។",
  "Going over your examples {to} times instead of {from} so the training fits your budget.":
    "អានឧទាហរណ៍របស់អ្នក {to} ដង ជំនួសឱ្យ {from} ដង ដើម្បីឱ្យការបង្វឹកសមនឹងថវិការបស់អ្នក។",
  "Going over your examples once instead of {from} times so the training fits your budget.":
    "អានឧទាហរណ៍របស់អ្នកម្តង ជំនួសឱ្យ {from} ដង ដើម្បីឱ្យការបង្វឹកសមនឹងថវិការបស់អ្នក។",

  // Which GPU, by the speed the person chose
  "It has the lowest expected total cost of the {n} suitable machines available right now.":
    "វាមានតម្លៃសរុបដែលរំពឹងទុកទាបបំផុត ក្នុងចំណោមម៉ាស៊ីនសមរម្យ {n} ដែលមាននៅពេលនេះ។",
  "It should finish soonest of the {n} suitable machines available right now.":
    "វាគួរតែបញ្ចប់លឿនបំផុត ក្នុងចំណោមម៉ាស៊ីនសមរម្យ {n} ដែលមាននៅពេលនេះ។",
  "It has the best mix of price and speed of the {n} suitable machines available right now.":
    "វាមានតម្លៃ និងល្បឿនសមល្មមបំផុត ក្នុងចំណោមម៉ាស៊ីនសមរម្យ {n} ដែលមាននៅពេលនេះ។",
  "It is the only suitable machine available right now.": "វាជាម៉ាស៊ីនសមរម្យតែមួយគត់ដែលមាននៅពេលនេះ។",
};

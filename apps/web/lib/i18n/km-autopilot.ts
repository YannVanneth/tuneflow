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
  "Using a cheaper interruptible computer saves about ${usd} compared to a regular one.":
    "ការប្រើកុំព្យូទ័រថោកដែលអាចត្រូវបានយកមកវិញជួយសន្សំប្រហែល ${usd} បើធៀបនឹងកុំព្យូទ័រធម្មតា។",

  // --- Projects: what a check or Start can report (workflows/check.py, compile.py, validate.py,
  // routers/workflows.py, and the run rules they pass on). Listed in tests/fixtures/server-strings.json.
  "Connect Vast.ai in Settings to see prices.": "សូមភ្ជាប់ Vast.ai នៅក្នុងការកំណត់ ដើម្បីមើលតម្លៃ។",
  "Ask your admin to add a Hugging Face token in Settings.":
    "សូមស្នើអ្នកគ្រប់គ្រងរបស់អ្នកឱ្យបន្ថែម token Hugging Face នៅក្នុងការកំណត់។",
  "We couldn't find that training file. Pick it again.": "យើងរកមិនឃើញឯកសារបង្វឹកនោះទេ។ សូមជ្រើសរើសវាម្ដងទៀត។",
  "“Prefer better answers” needs a training file with pairs of a better and a worse answer. Pick such a file, or learn facts & answers instead.":
    "“ចូលចិត្តចម្លើយល្អជាង” ត្រូវការឯកសារបង្វឹកដែលមានគូចម្លើយល្អជាង និងអាក្រក់ជាង។ សូមជ្រើសរើសឯកសារបែបនោះ ឬរៀនការពិត និងចម្លើយជំនួសវិញ។",
  "Your monthly budget is used up. Ask your admin to raise it.":
    "ថវិកាប្រចាំខែរបស់អ្នកត្រូវបានប្រើអស់ហើយ។ សូមស្នើអ្នកគ្រប់គ្រងរបស់អ្នកឱ្យបង្កើនវា។",
  "Pick a training file.": "សូមជ្រើសរើសឯកសារបង្វឹកមួយ។",
  "Type where to save it, as owner/name, for example my-team/support-bot.":
    "សូមវាយកន្លែងរក្សាទុកវា ជា owner/name ឧទាហរណ៍ my-team/support-bot។",
  "That brain isn't available. Pick one of the offered brains.": "ខួរក្បាលនោះមិនមានទេ។ សូមជ្រើសរើសខួរក្បាលមួយក្នុងចំណោមខួរក្បាលដែលមាន។",
  "One of the advanced settings isn't allowed. Change it, or set it back to Auto.":
    "ការកំណត់កម្រិតខ្ពស់មួយមិនត្រូវបានអនុញ្ញាតទេ។ សូមប្ដូរវា ឬកំណត់វាឱ្យទៅជាស្វ័យប្រវត្តិវិញ។",
  "This project couldn't be saved because part of it is damaged. Reload the page and try again.":
    "មិនអាចរក្សាទុកគម្រោងនេះបានទេ ព្រោះផ្នែកមួយរបស់វាខូច។ សូមផ្ទុកទំព័រឡើងវិញ ហើយព្យាយាមម្ដងទៀត។",
  "One of the steps has a setting we don't know. Reload the page and try again.":
    "ជំហានមួយមានការកំណត់ដែលយើងមិនស្គាល់។ សូមផ្ទុកទំព័រឡើងវិញ ហើយព្យាយាមម្ដងទៀត។",
  "One of the steps has a value of the wrong kind. Reload the page and try again.":
    "ជំហានមួយមានតម្លៃខុសប្រភេទ។ សូមផ្ទុកទំព័រឡើងវិញ ហើយព្យាយាមម្ដងទៀត។",
  "A line on the canvas doesn't join two steps. Reload the page and try again.":
    "ខ្សែមួយនៅលើផ្ទាំងមិនបានភ្ជាប់ជំហានពីរទេ។ សូមផ្ទុកទំព័រឡើងវិញ ហើយព្យាយាមម្ដងទៀត។",
  "We couldn't find that project.": "យើងរកមិនឃើញគម្រោងនោះទេ។",
  "We couldn't check the price right now. Try again in a minute.": "យើងមិនអាចពិនិត្យតម្លៃបានទេនៅពេលនេះ។ សូមព្យាយាមម្ដងទៀតក្នុងរយៈពេលមួយនាទី។",
  "Choose where to save your trained AI before starting.": "សូមជ្រើសរើសកន្លែងរក្សាទុក AI ដែលបានបង្វឹករបស់អ្នក មុនពេលចាប់ផ្ដើម។",
  "Saving to Hugging Face is not set up yet. Ask your admin to connect it in Settings.":
    "ការរក្សាទុកទៅ Hugging Face មិនទាន់បានរៀបចំនៅឡើយទេ។ សូមស្នើអ្នកគ្រប់គ្រងរបស់អ្នកឱ្យភ្ជាប់វានៅក្នុងការកំណត់។",
  "We couldn't find that training file. Upload it again and try once more.":
    "យើងរកមិនឃើញឯកសារបង្វឹកនោះទេ។ សូមផ្ទុកវាឡើងម្ដងទៀត ហើយព្យាយាមម្ដងទៀត។",
  "That model isn't available. Pick one of the offered models.": "ម៉ូដែលនោះមិនមានទេ។ សូមជ្រើសរើសម៉ូដែលមួយក្នុងចំណោមម៉ូដែលដែលមាន។",
  "Write the Hugging Face name as owner/name, for example my-team/support-bot.":
    "សូមសរសេរឈ្មោះ Hugging Face ជា owner/name ឧទាហរណ៍ my-team/support-bot។",
  "That Hugging Face repository already exists and was not made here. Pick a new name.":
    "ឃ្លាំង Hugging Face នោះមានរួចហើយ ហើយមិនត្រូវបានបង្កើតនៅទីនេះទេ។ សូមជ្រើសរើសឈ្មោះថ្មី។",
  "Someone else here already saves to that Hugging Face repository. Pick a new name.":
    "មាននរណាម្នាក់ផ្សេងទៀតនៅទីនេះកំពុងរក្សាទុកទៅឃ្លាំង Hugging Face នោះរួចហើយ។ សូមជ្រើសរើសឈ្មោះថ្មី។",
  "Hugging Face did not accept the saved token. Ask your admin to check the Hugging Face connection in Settings.":
    "Hugging Face មិនបានទទួលយក token ដែលបានរក្សាទុកទេ។ សូមស្នើអ្នកគ្រប់គ្រងរបស់អ្នកឱ្យពិនិត្យការភ្ជាប់ Hugging Face នៅក្នុងការកំណត់។",
  "Hugging Face could not be reached to check that name. Try again in a minute.":
    "មិនអាចទាក់ទង Hugging Face ដើម្បីពិនិត្យឈ្មោះនោះបានទេ។ សូមព្យាយាមម្ដងទៀតក្នុងរយៈពេលមួយនាទី។",
  "We couldn't find that training file. Upload it again, then try once more.":
    "យើងរកមិនឃើញឯកសារបង្វឹកនោះទេ។ សូមផ្ទុកវាឡើងម្ដងទៀត រួចព្យាយាមម្ដងទៀត។",
  "That model is not available. Pick one from the list.": "ម៉ូដែលនោះមិនមានទេ។ សូមជ្រើសរើសមួយពីបញ្ជី។",
  "Vast.ai could not be reached to check prices. Try again in a minute.":
    "មិនអាចទាក់ទង Vast.ai ដើម្បីពិនិត្យតម្លៃបានទេ។ សូមព្យាយាមម្ដងទៀតក្នុងរយៈពេលមួយនាទី។",
  "Training needs a Vast.ai account. Ask your admin to connect it in Settings.":
    "ការបង្វឹកត្រូវការគណនី Vast.ai។ សូមស្នើអ្នកគ្រប់គ្រងរបស់អ្នកឱ្យភ្ជាប់វានៅក្នុងការកំណត់។",
  "No machine within your spending limit is available at the moment. Try again in a few minutes, or raise the spending limit.":
    "មិនមានម៉ាស៊ីនណាដែលស្ថិតក្នុងដែនកំណត់ចំណាយរបស់អ្នកនៅពេលនេះទេ។ សូមព្យាយាមម្ដងទៀតក្នុងរយៈពេលពីរបីនាទី ឬបង្កើនដែនកំណត់ចំណាយ។",
  "Vast.ai rejected the saved key. Ask your admin to paste a new key in Settings.":
    "Vast.ai បានបដិសេធសោដែលបានរក្សាទុក។ សូមស្នើអ្នកគ្រប់គ្រងរបស់អ្នកឱ្យបិទភ្ជាប់សោថ្មីនៅក្នុងការកំណត់។",
  "The Vast.ai account does not have enough credit for this training. Ask your admin to add credit.":
    "គណនី Vast.ai មិនមានឥណទានគ្រប់គ្រាន់សម្រាប់ការបង្វឹកនេះទេ។ សូមស្នើអ្នកគ្រប់គ្រងរបស់អ្នកឱ្យបន្ថែមឥណទាន។",

  // Fixes the check offers
  "Learn facts & answers instead": "រៀនការពិត និងចម្លើយជំនួសវិញ",
  "Use “Quick”": "ប្រើ “រហ័ស”",
  "Use the “Small & cheap” brain": "ប្រើខួរក្បាល “តូច និងថោក”",
  "Use ${usd}": "ប្រើ ${usd}",
  "Allow up to ${usd}": "អនុញ្ញាតរហូតដល់ ${usd}",

  // With amounts
  "The price went up to ${usd}. Check it and press Start again.":
    "តម្លៃបានឡើងដល់ ${usd}។ សូមពិនិត្យវា ហើយចុច ចាប់ផ្ដើម ម្ដងទៀត។",
  "One training may spend at most ${cap}. Lower it to ${cap} or less.":
    "ការបង្វឹកមួយអាចចំណាយបានយ៉ាងច្រើន ${cap}។ សូមបន្ថយវាមក ${cap} ឬតិចជាងនេះ។",
  "The spending limit can be at most ${cap} for one training. Lower it and try again.":
    "ដែនកំណត់ចំណាយអាចមានយ៉ាងច្រើន ${cap} សម្រាប់ការបង្វឹកមួយ។ សូមបន្ថយវា ហើយព្យាយាមម្ដងទៀត។",
  "This training could spend up to ${spend}, but only ${free} of your monthly budget is free. Lower the spending limit or ask your admin to raise your budget.":
    "ការបង្វឹកនេះអាចចំណាយរហូតដល់ ${spend} ប៉ុន្តែថវិកាប្រចាំខែរបស់អ្នកនៅសល់តែ ${free} ប៉ុណ្ណោះ។ សូមបន្ថយដែនកំណត់ចំណាយ ឬស្នើអ្នកគ្រប់គ្រងរបស់អ្នកឱ្យបង្កើនថវិការបស់អ្នក។",
  "This training could cost up to ${high}, but it may spend at most ${cap}. Pick a smaller brain to make it cheaper.":
    "ការបង្វឹកនេះអាចចំណាយរហូតដល់ ${high} ប៉ុន្តែវាអាចចំណាយបានយ៉ាងច្រើន ${cap}។ សូមជ្រើសរើសខួរក្បាលតូចជាង ដើម្បីឱ្យវាថោកជាង។",
  "This training could cost up to ${high}, but it may spend at most ${cap}. A quicker training costs less.":
    "ការបង្វឹកនេះអាចចំណាយរហូតដល់ ${high} ប៉ុន្តែវាអាចចំណាយបានយ៉ាងច្រើន ${cap}។ ការបង្វឹករហ័សជាងចំណាយតិចជាង។",
  "This training could cost up to ${high}, but it may spend at most ${cap}. Let it spend a little more.":
    "ការបង្វឹកនេះអាចចំណាយរហូតដល់ ${high} ប៉ុន្តែវាអាចចំណាយបានយ៉ាងច្រើន ${cap}។ សូមអនុញ្ញាតឱ្យវាចំណាយបន្ថែមបន្តិច។",
  "This training could cost up to ${high}, but it may spend at most ${cap}. Ask your admin to raise the limit.":
    "ការបង្វឹកនេះអាចចំណាយរហូតដល់ ${high} ប៉ុន្តែវាអាចចំណាយបានយ៉ាងច្រើន ${cap}។ សូមស្នើអ្នកគ្រប់គ្រងរបស់អ្នកឱ្យបង្កើនដែនកំណត់។",

  // Step summaries
  "{n} examples": "ឧទាហរណ៍ {n}",
  "{gpu}, up to ${usd}": "{gpu} រហូតដល់ ${usd}",
  "Auto: Small & cheap": "ស្វ័យប្រវត្តិ៖ តូច និងថោក",
  "Auto: Balanced": "ស្វ័យប្រវត្តិ៖ មានតុល្យភាព",
  "Auto: Smart": "ស្វ័យប្រវត្តិ៖ ឆ្លាត",

  // Missing, extra and loose steps
  "Add the “Your training data” step.": "សូមបន្ថែមជំហាន “ទិន្នន័យបង្វឹករបស់អ្នក”។",
  "There can be only one “Your training data” step. Remove the extra one.":
    "អាចមានជំហាន “ទិន្នន័យបង្វឹករបស់អ្នក” តែមួយប៉ុណ្ណោះ។ សូមលុបជំហានដែលលើស។",
  "Connect “Your training data” to the other steps with a line.": "សូមភ្ជាប់ “ទិន្នន័យបង្វឹករបស់អ្នក” ទៅជំហានផ្សេងទៀតដោយខ្សែមួយ។",
  "Add “Your training data”": "បន្ថែម “ទិន្នន័យបង្វឹករបស់អ្នក”",
  "Add the “Choose a brain” step.": "សូមបន្ថែមជំហាន “ជ្រើសរើសខួរក្បាល”។",
  "There can be only one “Choose a brain” step. Remove the extra one.":
    "អាចមានជំហាន “ជ្រើសរើសខួរក្បាល” តែមួយប៉ុណ្ណោះ។ សូមលុបជំហានដែលលើស។",
  "Connect “Choose a brain” to the other steps with a line.": "សូមភ្ជាប់ “ជ្រើសរើសខួរក្បាល” ទៅជំហានផ្សេងទៀតដោយខ្សែមួយ។",
  "Add “Choose a brain”": "បន្ថែម “ជ្រើសរើសខួរក្បាល”",
  "Add the “Teach” step.": "សូមបន្ថែមជំហាន “បង្រៀន”។",
  "There can be only one “Teach” step. Remove the extra one.": "អាចមានជំហាន “បង្រៀន” តែមួយប៉ុណ្ណោះ។ សូមលុបជំហានដែលលើស។",
  "Connect “Teach” to the other steps with a line.": "សូមភ្ជាប់ “បង្រៀន” ទៅជំហានផ្សេងទៀតដោយខ្សែមួយ។",
  "Add “Teach”": "បន្ថែម “បង្រៀន”",
  "Add the “Budget & computer” step.": "សូមបន្ថែមជំហាន “ថវិកា និងកុំព្យូទ័រ”។",
  "There can be only one “Budget & computer” step. Remove the extra one.":
    "អាចមានជំហាន “ថវិកា និងកុំព្យូទ័រ” តែមួយប៉ុណ្ណោះ។ សូមលុបជំហានដែលលើស។",
  "Connect “Budget & computer” to the other steps with a line.": "សូមភ្ជាប់ “ថវិកា និងកុំព្យូទ័រ” ទៅជំហានផ្សេងទៀតដោយខ្សែមួយ។",
  "Add “Budget & computer”": "បន្ថែម “ថវិកា និងកុំព្យូទ័រ”",
  "Add the “Check quality” step.": "សូមបន្ថែមជំហាន “ពិនិត្យគុណភាព”។",
  "There can be only one “Check quality” step. Remove the extra one.":
    "អាចមានជំហាន “ពិនិត្យគុណភាព” តែមួយប៉ុណ្ណោះ។ សូមលុបជំហានដែលលើស។",
  "Connect “Check quality” to the other steps with a line.": "សូមភ្ជាប់ “ពិនិត្យគុណភាព” ទៅជំហានផ្សេងទៀតដោយខ្សែមួយ។",
  "Add “Check quality”": "បន្ថែម “ពិនិត្យគុណភាព”",
  "Add the “Save to Hugging Face” step.": "សូមបន្ថែមជំហាន “រក្សាទុកទៅ Hugging Face”។",
  "There can be only one “Save to Hugging Face” step. Remove the extra one.":
    "អាចមានជំហាន “រក្សាទុកទៅ Hugging Face” តែមួយប៉ុណ្ណោះ។ សូមលុបជំហានដែលលើស។",
  "Connect “Save to Hugging Face” to the other steps with a line.": "សូមភ្ជាប់ “រក្សាទុកទៅ Hugging Face” ទៅជំហានផ្សេងទៀតដោយខ្សែមួយ។",
  "Add “Save to Hugging Face”": "បន្ថែម “រក្សាទុកទៅ Hugging Face”",
  "Add the “Make it run on my computer” step.": "សូមបន្ថែមជំហាន “ឱ្យវាដំណើរការលើកុំព្យូទ័ររបស់ខ្ញុំ”។",
  "There can be only one “Make it run on my computer” step. Remove the extra one.":
    "អាចមានជំហាន “ឱ្យវាដំណើរការលើកុំព្យូទ័ររបស់ខ្ញុំ” តែមួយប៉ុណ្ណោះ។ សូមលុបជំហានដែលលើស។",
  "Connect “Make it run on my computer” to the other steps with a line.":
    "សូមភ្ជាប់ “ឱ្យវាដំណើរការលើកុំព្យូទ័ររបស់ខ្ញុំ” ទៅជំហានផ្សេងទៀតដោយខ្សែមួយ។",
  "Add “Make it run on my computer”": "បន្ថែម “ឱ្យវាដំណើរការលើកុំព្យូទ័ររបស់ខ្ញុំ”",

  // Values that are not allowed
  "Pick one of the offered choices for “What to learn”.": "សូមជ្រើសរើសជម្រើសមួយដែលមានសម្រាប់ “អ្វីដែលត្រូវរៀន”។",
  "Pick one of the offered choices for “How carefully”.": "សូមជ្រើសរើសជម្រើសមួយដែលមានសម្រាប់ “ហ្មត់ចត់ប៉ុណ្ណា”។",
  "Pick one of the offered choices for “Training method”.": "សូមជ្រើសរើសជម្រើសមួយដែលមានសម្រាប់ “វិធីបង្វឹក”។",
  "Pick one of the offered choices for “Prefer”.": "សូមជ្រើសរើសជម្រើសមួយដែលមានសម្រាប់ “ចូលចិត្ត”។",
  "Pick one of the offered choices for “Size”.": "សូមជ្រើសរើសជម្រើសមួយដែលមានសម្រាប់ “ទំហំ”។",
  "“Epochs” must be between 0.5 and 10.": "“Epochs” ត្រូវតែនៅចន្លោះ ០.៥ និង ១០។",
  "“Learning rate” must be between 1e-06 and 0.001.": "“Learning rate” ត្រូវតែនៅចន្លោះ 1e-06 និង ០.០០១។",
  "“LoRA rank” must be between 4 and 128.": "“LoRA rank” ត្រូវតែនៅចន្លោះ ៤ និង ១២៨។",
  "“LoRA rank” must be a whole number.": "“LoRA rank” ត្រូវតែជាចំនួនគត់។",
  "“Max sequence length” must be between 512 and 8192.": "“Max sequence length” ត្រូវតែនៅចន្លោះ ៥១២ និង ៨១៩២។",
  "“Most this training may spend” must be at least $0.50.": "“ចំនួនច្រើនបំផុតដែលការបង្វឹកនេះអាចចំណាយ” ត្រូវតែយ៉ាងតិច $០.៥០។",

  // --- The canvas steps (workflows/registry.py), goals and brains, from GET /api/node-types, /api/templates
  // and /api/models.
  "Your training data": "ទិន្នន័យបង្វឹករបស់អ្នក",
  "The examples your AI learns from. Make them from your documents, or use a file you already have.":
    "ឧទាហរណ៍ដែល AI របស់អ្នករៀនពី។ បង្កើតវាពីឯកសាររបស់អ្នក ឬប្រើឯកសារដែលអ្នកមានរួចហើយ។",
  "Pick a training file, or make one from your documents.": "សូមជ្រើសរើសឯកសារបង្វឹកមួយ ឬបង្កើតមួយពីឯកសាររបស់អ្នក។",
  "The AI model you start from. Auto picks one that fits your data and budget.":
    "ម៉ូដែល AI ដែលអ្នកចាប់ផ្ដើមពី។ ស្វ័យប្រវត្តិជ្រើសរើសមួយដែលសមនឹងទិន្នន័យ និងថវិការបស់អ្នក។",
  Teach: "បង្រៀន",
  "Your AI practises on the examples until it answers the way they do.":
    "AI របស់អ្នកហាត់ជាមួយឧទាហរណ៍ រហូតដល់វាឆ្លើយដូចឧទាហរណ៍ទាំងនោះ។",
  "What to learn": "អ្វីដែលត្រូវរៀន",
  "Learn facts & answers": "រៀនការពិត និងចម្លើយ",
  "Learn to answer like your examples.": "រៀនឆ្លើយដូចឧទាហរណ៍របស់អ្នក។",
  "Prefer better answers": "ចូលចិត្តចម្លើយល្អជាង",
  "Learn from pairs of a better and a worse answer.": "រៀនពីគូចម្លើយល្អជាង និងអាក្រក់ជាង។",
  "How carefully": "ហ្មត់ចត់ប៉ុណ្ណា",
  "Fastest and cheapest. Good for a first try.": "លឿនបំផុត និងថោកបំផុត។ ល្អសម្រាប់ការសាកល្បងលើកដំបូង។",
  "A good balance for most projects.": "តុល្យភាពល្អសម្រាប់គម្រោងភាគច្រើន។",
  "Learns more carefully. Takes longer and costs more.": "រៀនដោយប្រុងប្រយ័ត្នជាង។ ចំណាយពេលយូរជាង និងថ្លៃជាង។",
  "Training method": "វិធីបង្វឹក",
  "QLoRA uses less GPU memory; LoRA is a little more accurate on bigger GPUs.":
    "QLoRA ប្រើអង្គចងចាំ GPU តិចជាង។ LoRA ត្រឹមត្រូវជាងបន្តិចលើ GPU ធំៗ។",
  "QLoRA (4-bit)": "QLoRA (៤-bit)",
  "LoRA (16-bit)": "LoRA (១៦-bit)",
  Epochs: "Epochs (ចំនួនជុំ)",
  "How many times the AI goes through all the examples.": "ចំនួនដងដែល AI អានឧទាហរណ៍ទាំងអស់។",
  "Learning rate": "Learning rate (ល្បឿនរៀន)",
  "LoRA rank": "LoRA rank",
  "Max sequence length": "Max sequence length (ប្រវែងអតិបរមា)",
  tokens: "tokens",
  "Budget & computer": "ថវិកា និងកុំព្យូទ័រ",
  "How much this training may spend. We rent a strong computer for it and give it back when done.":
    "ចំនួនទឹកប្រាក់ដែលការបង្វឹកនេះអាចចំណាយ។ យើងជួលកុំព្យូទ័រខ្លាំងមួយសម្រាប់វា ហើយប្រគល់វាវិញនៅពេលរួចរាល់។",
  "Most this training may spend": "ចំនួនច្រើនបំផុតដែលការបង្វឹកនេះអាចចំណាយ",
  "Training stops before it spends more than this. Auto uses your team's limit.":
    "ការបង្វឹកឈប់មុនពេលវាចំណាយលើសពីនេះ។ ស្វ័យប្រវត្តិប្រើដែនកំណត់របស់ក្រុមអ្នក។",
  $: "$",
  Prefer: "ចូលចិត្ត",
  Cheapest: "ថោកបំផុត",
  "The lowest total price.": "តម្លៃសរុបទាបបំផុត។",
  Balanced: "មានតុល្យភាព",
  "A little more money to finish sooner.": "ចំណាយលុយបន្ថែមបន្តិច ដើម្បីបញ្ចប់លឿនជាង។",
  Fastest: "លឿនបំផុត",
  "Finish as soon as possible.": "បញ្ចប់ឱ្យបានលឿនតាមដែលអាចធ្វើទៅបាន។",
  "Allow cheaper computers that can be taken back": "អនុញ្ញាតកុំព្យូទ័រថោកជាង ដែលអាចត្រូវគេយកមកវិញ",
  "Costs less. If the computer is taken back, training saves its progress and continues on another one.": "ចំណាយតិចជាង។ បើកុំព្យូទ័រត្រូវគេយកមកវិញ ការបង្ហាត់រក្សាទុកវឌ្ឍនភាព ហើយបន្តលើកុំព្យូទ័រផ្សេងទៀត។",
  "Check quality": "ពិនិត្យគុណភាព",
  "Asks your test questions before and after training so you can compare the answers.":
    "សួរសំណួរសាកល្បងរបស់អ្នក មុន និងក្រោយការបង្វឹក ដើម្បីឱ្យអ្នកអាចប្រៀបធៀបចម្លើយ។",
  "Compare before and after": "ប្រៀបធៀបមុន និងក្រោយ",
  "Save to Hugging Face": "រក្សាទុកទៅ Hugging Face",
  "Keeps your trained AI in a private Hugging Face repository.": "រក្សាទុក AI ដែលបានបង្វឹករបស់អ្នកនៅក្នុងឃ្លាំង Hugging Face ឯកជន។",
  Repository: "ឃ្លាំង",
  "Where to save it, as owner/name.": "កន្លែងរក្សាទុកវា ជា owner/name។",
  "your-name/my-support-ai": "your-name/my-support-ai",
  "Make it run on my computer": "ឱ្យវាដំណើរការលើកុំព្យូទ័ររបស់ខ្ញុំ",
  "Makes a file you can open in Ollama or LM Studio.": "បង្កើតឯកសារដែលអ្នកអាចបើកនៅក្នុង Ollama ឬ LM Studio។",
  Size: "ទំហំ",
  Small: "តូច",
  "Fits most laptops.": "សមនឹងកុំព្យូទ័រយួរដៃភាគច្រើន។",
  Medium: "មធ្យម",
  "A bit better, a bit bigger.": "ល្អជាងបន្តិច ធំជាងបន្តិច។",
  Large: "ធំ",
  "Best quality, needs more memory.": "គុណភាពល្អបំផុត ត្រូវការអង្គចងចាំច្រើនជាង។",
  "Your AI learns the facts in your files and answers questions about them.":
    "AI របស់អ្នករៀនការពិតនៅក្នុងឯកសាររបស់អ្នក ហើយឆ្លើយសំណួរអំពីវា។",
  "Your AI writes and replies the way your company does.": "AI របស់អ្នកសរសេរ និងឆ្លើយតបតាមរបៀបដែលក្រុមហ៊ុនរបស់អ្នកធ្វើ។",
  "Your AI helps customers the way your best support person would.":
    "AI របស់អ្នកជួយអតិថិជន ដូចបុគ្គលិកជំនួយល្អបំផុតរបស់អ្នក។",
  "Your AI puts text into categories or picks out details.": "AI របស់អ្នកដាក់អត្ថបទជាប្រភេទ ឬទាញយកព័ត៌មានលម្អិត។",
  "Something else": "អ្វីផ្សេងទៀត",
  "Start with the basic steps and set them up yourself.": "ចាប់ផ្ដើមជាមួយជំហានមូលដ្ឋាន ហើយរៀបចំវាដោយខ្លួនឯង។",
  "Small & cheap": "តូច និងថោក",
  "Fast and low-cost. Good for focused tasks and small data.": "លឿន និងតម្លៃទាប។ ល្អសម្រាប់ការងារជាក់លាក់ និងទិន្នន័យតិច។",
  "A good mix of quality and cost for most projects. Handles many languages.":
    "គុណភាព និងតម្លៃសមល្មមសម្រាប់គម្រោងភាគច្រើន។ ចេះភាសាច្រើន។",
  Smart: "ឆ្លាត",
  "The best answers. Costs more and takes longer.": "ចម្លើយល្អបំផុត។ ថ្លៃជាង និងចំណាយពេលយូរជាង។",
};

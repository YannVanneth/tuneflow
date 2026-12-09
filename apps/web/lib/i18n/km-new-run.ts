// Khmer for starting a new training (M3). Merged into KM in ./km.ts; keyed by the English text.
export const KM_NEW_RUN: Record<string, string> = {
  // Home hero card
  "New training": "ការបង្វឹកថ្មី",
  "Teach your AI something new": "បង្រៀន AI របស់អ្នកនូវអ្វីថ្មី",
  "Upload your examples and pick how smart it should be. You see the price in dollars before anything is spent.":
    "ផ្ទុកឧទាហរណ៍របស់អ្នកឡើង ហើយជ្រើសរើសថាវាគួរឆ្លាតប៉ុណ្ណា។ អ្នកនឹងឃើញតម្លៃជាដុល្លារ មុនពេលចំណាយអ្វីទាំងអស់។",
  "Add your examples": "បន្ថែមឧទាហរណ៍របស់អ្នក",
  "See the price, then start": "មើលតម្លៃ រួចចាប់ផ្តើម",
  "Start a training": "ចាប់ផ្តើមការបង្វឹក",

  // Page
  "Start a new training": "ចាប់ផ្តើមការបង្វឹកថ្មី",
  "Five short steps. You see the price in dollars before anything is spent.":
    "បួនជំហានខ្លីៗ។ អ្នកនឹងឃើញតម្លៃជាដុល្លារ មុនពេលចំណាយអ្វីទាំងអស់។",
  "All trainings": "ការបង្វឹកទាំងអស់",

  // Step 1: the file
  "The examples your AI learns from: questions and the answers you want.":
    "ឧទាហរណ៍ដែល AI របស់អ្នករៀន៖ សំណួរ និងចម្លើយដែលអ្នកចង់បាន។",
  "Drag your training file here": "អូសឯកសារបង្វឹករបស់អ្នកមកទីនេះ",
  "A .jsonl file with your example conversations, up to 200 MB.": "ឯកសារ .jsonl ដែលមានការសន្ទនាគំរូរបស់អ្នក រហូតដល់ ២០០ MB។",
  "Choose a file": "ជ្រើសរើសឯកសារ",
  "Choose another file": "ជ្រើសរើសឯកសារផ្សេង",
  "Uploading and checking your file…": "កំពុងផ្ទុកឡើង និងពិនិត្យឯកសាររបស់អ្នក…",
  "{n} conversations, ready": "ការសន្ទនា {n} រួចរាល់",
  "{n} examples, ready": "ឧទាហរណ៍ {n} រួចរាល់",
  "Please choose a .jsonl training file. Each line holds one example conversation.":
    "សូមជ្រើសរើសឯកសារបង្វឹក .jsonl។ បន្ទាត់នីមួយៗមានការសន្ទនាគំរូមួយ។",
  "This file is bigger than 200 MB. Please use a smaller file.": "ឯកសារនេះធំជាង ២០០ MB។ សូមប្រើឯកសារតូចជាងនេះ។",

  // Step 2: the brain
  "Choose a brain": "ជ្រើសរើសខួរក្បាល",
  "Bigger brains give better answers but cost more.": "ខួរក្បាលធំជាង ផ្តល់ចម្លើយល្អជាង ប៉ុន្តែថ្លៃជាង។",
  "about {usd}": "ប្រហែល {usd}",
  "Not available right now": "មិនមាននៅពេលនេះទេ",

  // Step 3: effort
  "How hard should it learn?": "តើគួររៀនខ្លាំងប៉ុណ្ណា?",
  "More effort usually means better answers, a longer wait and a higher price.":
    "ការខិតខំច្រើនជាង ជាធម្មតាមានន័យថា ចម្លើយល្អជាង រង់ចាំយូរជាង និងតម្លៃខ្ពស់ជាង។",
  Quick: "រហ័ស",
  Standard: "ស្តង់ដារ",
  Thorough: "ហ្មត់ចត់",
  "A short first try. The cheapest and fastest.": "ការសាកល្បងខ្លីដំបូង។ ថោកបំផុត និងលឿនបំផុត។",
  "Right for most files. A good balance of cost and quality.": "សមស្របសម្រាប់ឯកសារភាគច្រើន។ តុល្យភាពល្អរវាងតម្លៃ និងគុណភាព។",
  "Learns most carefully. Costs more and takes longer.": "រៀនយ៉ាងយកចិត្តទុកដាក់បំផុត។ ថ្លៃជាង និងចំណាយពេលយូរជាង។",
  Recommended: "ណែនាំ",

  // Step 4: budget and saving
  "You are never charged more than your limit.": "អ្នកមិនដែលត្រូវបានគិតថ្លៃលើសពីដែនកំណត់របស់អ្នកទេ។",
  "It stops by itself before going over this.": "វានឹងឈប់ដោយខ្លួនឯង មុនពេលលើសចំនួននេះ។",
  "It stops by itself before going over this. Your team allows up to {usd}.":
    "វានឹងឈប់ដោយខ្លួនឯង មុនពេលលើសចំនួននេះ។ ក្រុមរបស់អ្នកអនុញ្ញាតរហូតដល់ {usd}។",
  "Enter an amount in dollars, for example 5.": "សូមបញ្ចូលចំនួនជាដុល្លារ ឧទាហរណ៍ ៥។",
  "The rented computer is wiped when the training ends, so your AI is saved to Hugging Face.":
    "កុំព្យូទ័រដែលជួលនឹងត្រូវលុបសម្អាតនៅពេលការបង្វឹកបញ្ចប់ ដូច្នេះ AI របស់អ្នកត្រូវបានរក្សាទុកទៅ Hugging Face។",
  "Written as owner/name. It is kept private.": "សរសេរជា ម្ចាស់/ឈ្មោះ។ វាត្រូវបានរក្សាទុកជាឯកជន។",
  "Saving is not set up yet. Ask your admin to connect Hugging Face in Settings.":
    "ការរក្សាទុកមិនទាន់បានរៀបចំនៅឡើយទេ។ សូមស្នើអ្នកគ្រប់គ្រងរបស់អ្នកឱ្យភ្ជាប់ Hugging Face នៅក្នុងការកំណត់។",
  "Write where to save your trained AI, for example my-team/support-bot.":
    "សូមសរសេរកន្លែងរក្សាទុក AI ដែលបានបង្វឹករបស់អ្នក ឧទាហរណ៍ my-team/support-bot។",
  "Saved to": "រក្សាទុកនៅ",
  "Write it as owner/name, for example my-team/support-bot.": "សូមសរសេរជា ម្ចាស់/ឈ្មោះ ឧទាហរណ៍ my-team/support-bot។",

  // Cost bar
  Estimated: "ប៉ាន់ស្មាន",
  "about {m} min": "ប្រហែល {m} នាទី",
  "about {h} hr": "ប្រហែល {h} ម៉ោង",
  "about {h} hr {m} min": "ប្រហែល {h} ម៉ោង {m} នាទី",
  "Your remaining budget": "ថវិកាដែលនៅសល់របស់អ្នក",
  "Start training": "ចាប់ផ្តើមបង្វឹក",
  "Start training ({usd})": "ចាប់ផ្តើមបង្វឹក ({usd})",
  "Add your training file to see the price.": "បន្ថែមឯកសារបង្វឹករបស់អ្នក ដើម្បីមើលតម្លៃ។",
  "Working out the price…": "កំពុងគណនាតម្លៃ…",
  "Enter the most this training may spend, in dollars.": "សូមបញ្ចូលចំនួនច្រើនបំផុតដែលការបង្វឹកនេះអាចចំណាយ ជាដុល្លារ។",
  "This could cost up to {high}, more than the {left} left in your monthly budget. Try a smaller brain or a quicker setting, or ask your admin to raise your budget.":
    "វាអាចចំណាយរហូតដល់ {high} ដែលលើសពី {left} ដែលនៅសល់ក្នុងថវិកាប្រចាំខែរបស់អ្នក។ សូមសាកល្បងខួរក្បាលតូចជាង ឬការកំណត់រហ័សជាង ឬសុំឱ្យអ្នកគ្រប់គ្រងបង្កើនថវិការបស់អ្នក។",
  "This could cost up to {high}, more than your team allows for one training. Try a smaller brain or a quicker setting, or ask your admin.":
    "វាអាចចំណាយរហូតដល់ {high} ដែលលើសពីអ្វីដែលក្រុមរបស់អ្នកអនុញ្ញាតសម្រាប់ការបង្វឹកមួយ។ សូមសាកល្បងខួរក្បាលតូចជាង ឬការកំណត់រហ័សជាង ឬសួរអ្នកគ្រប់គ្រង។",
  "This could cost up to {high}, more than your {cap} limit. Set the limit to {suggest} or more, or try a smaller brain or a quicker setting. The limit should leave room for saving your AI at the end.":
    "វាអាចចំណាយរហូតដល់ {high} ដែលលើសពីដែនកំណត់ {cap} របស់អ្នក។ សូមកំណត់ដែនកំណត់ {suggest} ឬច្រើនជាងនេះ ឬសាកល្បងខួរក្បាលតូចជាង ឬការកំណត់រហ័សជាង។ ដែនកំណត់គួរទុកកន្លែងសម្រាប់រក្សាទុក AI របស់អ្នកនៅចុងបញ្ចប់។",
  "Show technical details": "បង្ហាញព័ត៌មានបច្ចេកទេស",
  "Hide technical details": "លាក់ព័ត៌មានបច្ចេកទេស",
  GPU: "GPU",
  "Price per hour": "តម្លៃក្នុងមួយម៉ោង",
  Hours: "ម៉ោង",
  "Worst case": "ករណីអាក្រក់បំផុត",

  // Confirm dialog
  "Start this training?": "ចាប់ផ្តើមការបង្វឹកនេះមែនទេ?",
  "My training": "ការបង្វឹករបស់ខ្ញុំ",
  Brain: "ខួរក្បាល",
  Effort: "កម្រិតខិតខំ",
  "Estimated cost": "តម្លៃប៉ាន់ស្មាន",
  "Your limit": "ដែនកំណត់របស់អ្នក",
  "It stops by itself if it ever reaches {cap}. The GPU is always switched off at the end, so nothing keeps charging.":
    "វានឹងឈប់ដោយខ្លួនឯង ប្រសិនបើវាដល់ {cap}។ GPU តែងតែត្រូវបានបិទនៅចុងបញ្ចប់ ដូច្នេះគ្មានអ្វីបន្តគិតថ្លៃទេ។",
  "Yes, start ({usd})": "បាទ/ចាស ចាប់ផ្តើម ({usd})",
  "That training file could not be found. It may have been deleted.": "រកមិនឃើញឯកសារបង្វឹកនោះទេ។ ប្រហែលជាវាត្រូវបានលុប។",
  "Advanced settings": "ការកំណត់កម្រិតខ្ពស់",
  "Allow cheaper interruptible computers": "អនុញ្ញាតឱ្យប្រើកុំព្យូទ័រថោកដែលអាចត្រូវបានយកមកវិញ",
  "Costs less. If the computer is taken back, training resumes automatically from a saved checkpoint.":
    "ចំណាយតិចជាង។ ប្រសិនបើកុំព្យូទ័រត្រូវបានយកមកវិញ ការបង្វឹកនឹងបន្តដោយស្វ័យប្រវត្តិពីចំណុចដែលបានរក្សាទុក។",
  "Saves about {usd}": "សន្សំបានប្រហែល {usd}",
};

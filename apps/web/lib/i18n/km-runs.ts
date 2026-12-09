// Khmer for the runs list and run page (M3). Merged into KM in ./km.ts; keyed by the English text.
export const KM_RUNS: Record<string, string> = {
  // Runs list
  "New training": "ការបង្វឹកថ្មី",
  "The list of trainings could not be loaded.": "មិនអាចផ្ទុកបញ្ជីការបង្វឹកបានទេ។",
  "{owner} · {model} · {when}": "{owner} · {model} · {when}",
  "{spent} of {cap}": "{spent} ក្នុងចំណោម {cap}",
  Progress: "វឌ្ឍនភាព",

  // Status badges and steps
  "Waiting to start": "កំពុងរង់ចាំចាប់ផ្តើម",
  Ready: "រួចរាល់",
  "Didn't finish": "មិនបានបញ្ចប់",
  Stopped: "បានបញ្ឈប់",
  Running: "កំពុងដំណើរការ",
  "Renting a GPU": "កំពុងជួល GPU",
  "Starting up": "កំពុងចាប់ផ្តើម",
  "Teaching your AI": "កំពុងបង្រៀន AI របស់អ្នក",
  "Checking quality": "កំពុងពិនិត្យគុណភាព",
  "Preparing downloads": "កំពុងរៀបចំឯកសារទាញយក",
  Saving: "កំពុងរក្សាទុក",
  "Finding the cheapest computer that fits your training.": "កំពុងស្វែងរកកុំព្យូទ័រថោកបំផុត ដែលសមនឹងការបង្វឹករបស់អ្នក។",
  "The computer is getting your AI and your examples ready.": "កុំព្យូទ័រកំពុងរៀបចំ AI និងឧទាហរណ៍របស់អ្នក។",
  "Your AI is learning from your examples.": "AI របស់អ្នកកំពុងរៀនពីឧទាហរណ៍របស់អ្នក។",
  "Testing how well your AI answers now.": "កំពុងសាកល្បងថា AI របស់អ្នកឆ្លើយបានល្អប៉ុណ្ណា។",
  "Packing your AI into files you can use.": "កំពុងវេចខ្ចប់ AI របស់អ្នកជាឯកសារដែលអ្នកអាចប្រើបាន។",
  "Saving your AI where you asked.": "កំពុងរក្សាទុក AI របស់អ្នក នៅកន្លែងដែលអ្នកបានស្នើ។",
  "All done. The computer has been switched off.": "រួចរាល់ទាំងអស់។ កុំព្យូទ័រត្រូវបានបិទហើយ។",
  Steps: "ជំហាន",

  // Time left
  "less than a minute left": "នៅសល់តិចជាងមួយនាទី",
  "about 1 minute left": "នៅសល់ប្រហែល ១ នាទី",
  "about {n} minutes left": "នៅសល់ប្រហែល {n} នាទី",
  "about 1 hour left": "នៅសល់ប្រហែល ១ ម៉ោង",
  "about {n} hours left": "នៅសល់ប្រហែល {n} ម៉ោង",

  // Run page while it runs
  "All runs": "ការបង្វឹកទាំងអស់",
  "This training could not be loaded.": "មិនអាចផ្ទុកការបង្វឹកនេះបានទេ។",
  "Can't reach the server right now. Trying again…": "មិនអាចភ្ជាប់ទៅម៉ាស៊ីនមេបានទេឥឡូវនេះ។ កំពុងព្យាយាមម្តងទៀត…",
  "Working out how long this takes…": "កំពុងគណនារយៈពេលដែលត្រូវការ…",
  "Almost there — finishing this step…": "ជិតរួចហើយ — កំពុងបញ្ចប់ជំហាននេះ…",
  "Spent so far": "បានចំណាយរហូតមកដល់ពេលនេះ",
  "{spent} of {cap} limit": "{spent} ក្នុងចំណោមដែនកំណត់ {cap}",
  "It stops by itself before going over the limit.": "វានឹងឈប់ដោយខ្លួនឯង មុនពេលលើសដែនកំណត់។",
  "Rented computer": "កុំព្យូទ័រដែលបានជួល",
  "{price} an hour": "{price} ក្នុងមួយម៉ោង",
  "Choosing the cheapest computer that fits…": "កំពុងជ្រើសរើសកុំព្យូទ័រថោកបំផុតដែលសម…",
  "You only pay while the computer is rented. You can stop at any time.":
    "អ្នកបង់ប្រាក់តែពេលកុំព្យូទ័រកំពុងជួលប៉ុណ្ណោះ។ អ្នកអាចបញ្ឈប់បានគ្រប់ពេល។",
  "Stop training": "បញ្ឈប់ការបង្វឹក",
  "Stop this training?": "បញ្ឈប់ការបង្វឹកនេះ?",
  "The rented computer will be switched off right away, so nothing more will be charged.":
    "កុំព្យូទ័រដែលបានជួលនឹងត្រូវបិទភ្លាមៗ ដូច្នេះនឹងមិនគិតថ្លៃបន្ថែមទៀតទេ។",
  "So far it has cost {spent}. Your AI will not be finished, and this can't be undone.":
    "រហូតមកដល់ពេលនេះ វាបានចំណាយ {spent}។ AI របស់អ្នកនឹងមិនត្រូវបានបញ្ចប់ទេ ហើយមិនអាចត្រឡប់វិញបានទេ។",
  "Keep training": "បន្តការបង្វឹក",
  "Stopping did not work. Please try again.": "ការបញ្ឈប់មិនបានសម្រេច។ សូមព្យាយាមម្តងទៀត។",

  // When it ends
  "Your AI is ready": "AI របស់អ្នករួចរាល់ហើយ",
  "It cost {spent} in total, and the rented computer has been switched off.":
    "វាចំណាយសរុប {spent} ហើយកុំព្យូទ័រដែលបានជួលត្រូវបានបិទហើយ។",
  "Saved to Hugging Face": "បានរក្សាទុកនៅ Hugging Face",
  "File for your own computer": "ឯកសារសម្រាប់កុំព្យូទ័ររបស់អ្នកផ្ទាល់",
  "Size not known yet": "មិនទាន់ដឹងទំហំនៅឡើយទេ",
  "This training didn't finish": "ការបង្វឹកនេះមិនបានបញ្ចប់ទេ",
  "Training stopped": "ការបង្វឹកត្រូវបានបញ្ឈប់",
  "It cost {spent}. The rented computer has been switched off, so nothing more will be charged.":
    "វាបានចំណាយ {spent}។ កុំព្យូទ័រដែលបានជួលត្រូវបានបិទហើយ ដូច្នេះនឹងមិនគិតថ្លៃបន្ថែមទៀតទេ។",
  "Start a new training": "ចាប់ផ្តើមការបង្វឹកថ្មី",

  // Technical details
  "Show technical details": "បង្ហាញព័ត៌មានបច្ចេកទេស",
  "Hide technical details": "លាក់ព័ត៌មានបច្ចេកទេស",
  Stage: "ដំណាក់កាល",
  Effort: "កម្រិតខិតខំ",
  Model: "ម៉ូដែល",
  "Training file": "ឯកសារបង្វឹក",
  GPU: "GPU",
  "Run ID": "លេខសម្គាល់ការបង្វឹក",
  "Learning curve": "ខ្សែកោងការរៀន",
  "The chart appears once training has made some progress.": "តារាងនឹងបង្ហាញ នៅពេលការបង្វឹកមានវឌ្ឍនភាពខ្លះ។",
  "Training loss chart: from {first} to {last}": "តារាង loss នៃការបង្វឹក៖ ពី {first} ទៅ {last}",
  "step {n}": "ជំហាន {n}",
  "Training loss (lower is better)": "Loss នៃការបង្វឹក (ទាបជាងគឺល្អជាង)",
  "Check loss": "Loss ពេលពិនិត្យ",
  "Error detail (admins only)": "ព័ត៌មានលម្អិតនៃកំហុស (សម្រាប់តែអ្នកគ្រប់គ្រង)",
  Log: "កំណត់ហេតុ",
  "No log lines yet.": "មិនទាន់មានកំណត់ហេតុនៅឡើយទេ។",

  // GPU demo mode (docker-compose.demo.yml)
  "Demo mode: no real GPU is rented and nothing is charged.": "របៀបសាកល្បង៖ មិនមានការជួល GPU ពិតប្រាកដ ហើយមិនគិតថ្លៃអ្វីទាំងអស់។",
  // Parts of a finished run that could not be made
  "Your AI was saved, but the file for running it on your own computer could not be made.":
    "AI របស់អ្នកត្រូវបានរក្សាទុកហើយ ប៉ុន្តែមិនអាចបង្កើតឯកសារសម្រាប់ដំណើរការវានៅលើកុំព្យូទ័ររបស់អ្នកបានទេ។",
  "The quality check could not run.": "មិនអាចធ្វើការពិនិត្យគុណភាពបានទេ។",
  "The before/after answers could not be made.": "មិនអាចបង្កើតចម្លើយមុន/ក្រោយបានទេ។",
  "One extra part could not be made.": "មិនអាចបង្កើតផ្នែកបន្ថែមមួយបានទេ។",
  "Reconnecting…": "កំពុងភ្ជាប់ឡើងវិញ…",

  // A training started from a project (M5), and what Autopilot chose (under "Show technical details")
  "Started from project": "បានចាប់ផ្ដើមពីគម្រោង",
  "What Autopilot chose": "អ្វីដែលអូតូផៃឡុតបានជ្រើសរើស",
  Method: "វិធីសាស្ត្រ",
  Passes: "ចំនួនជុំ",
  Rank: "Rank",
  "Sequence length": "ប្រវែងលំដាប់",
  "Changed to fit your budget:": "បានប្ដូរដើម្បីឱ្យសមនឹងថវិការបស់អ្នក៖",
};

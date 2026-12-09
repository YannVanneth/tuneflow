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
  "Switching computers": "កំពុងប្តូរកុំព្យូទ័រ",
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

  // Why a training failed (runs/errors.py; the list is in tests/fixtures/server-strings.json → run_failures)
  "The GPU ran out of memory": "GPU អស់អង្គចងចាំ",
  "This model and data needed more GPU memory than the rented machine had. Try again with a smaller model or the Quick effort, or raise the spending limit so a bigger GPU can be chosen.":
    "ម៉ូដែល និងទិន្នន័យនេះត្រូវការអង្គចងចាំ GPU ច្រើនជាងម៉ាស៊ីនដែលបានជួល។ សូមសាកម្តងទៀតជាមួយម៉ូដែលតូចជាង ឬកម្រិត “រហ័ស” ឬបង្កើនដែនកំណត់ចំណាយ ដើម្បីអាចជ្រើស GPU ធំជាង។",
  "The model needs access approval": "ម៉ូដែលនេះត្រូវការការអនុញ្ញាតឱ្យប្រើ",
  "This model's owner must approve access on Hugging Face first. Ask your admin to request access, or pick another model.":
    "ម្ចាស់ម៉ូដែលនេះត្រូវអនុញ្ញាតការប្រើនៅលើ Hugging Face ជាមុនសិន។ សូមស្នើអ្នកគ្រប់គ្រងឱ្យស្នើសុំការអនុញ្ញាត ឬជ្រើសម៉ូដែលផ្សេង។",
  "The model could not be found": "រកមិនឃើញម៉ូដែល",
  "The chosen model no longer exists on Hugging Face. Pick another model and try again.":
    "ម៉ូដែលដែលបានជ្រើសលែងមាននៅលើ Hugging Face ទៀតហើយ។ សូមជ្រើសម៉ូដែលផ្សេង ហើយសាកម្តងទៀត។",
  "Your data could not be downloaded": "មិនអាចទាញយកទិន្នន័យរបស់អ្នកបានទេ",
  "The rented GPU could not fetch your training file from this app. Check that the public address in Settings works (press Test), then try again.":
    "GPU ដែលបានជួលមិនអាចយកឯកសារបង្វឹករបស់អ្នកពីកម្មវិធីនេះបានទេ។ សូមពិនិត្យថាអាសយដ្ឋានសាធារណៈក្នុងការកំណត់ដំណើរការ (ចុច សាកល្បង) រួចសាកម្តងទៀត។",
  "There is a problem in your training file": "មានបញ្ហានៅក្នុងឯកសារបង្វឹករបស់អ្នក",
  "Some lines in the file are not in the expected format. Fix the file and upload it again.":
    "បន្ទាត់ខ្លះក្នុងឯកសារមិនមែនជាទម្រង់ដែលរំពឹងទុក។ សូមកែឯកសារ ហើយផ្ទុកវាឡើងម្តងទៀត។",
  "These settings can't be used together": "ការកំណត់ទាំងនេះមិនអាចប្រើជាមួយគ្នាបានទេ",
  "The chosen model and options don't work together. Try the default settings.":
    "ម៉ូដែល និងជម្រើសដែលបានជ្រើសមិនដំណើរការជាមួយគ្នាទេ។ សូមសាកការកំណត់លំនាំដើម។",
  "The model was trained but could not be saved": "ម៉ូដែលត្រូវបានបង្វឹកហើយ ប៉ុន្តែមិនអាចរក្សាទុកបានទេ",
  "Saving to one of your destinations failed. Check the connection in Settings, then try again.":
    "ការរក្សាទុកទៅកន្លែងមួយរបស់អ្នកមិនបានសម្រេច។ សូមពិនិត្យការតភ្ជាប់ក្នុងការកំណត់ រួចសាកម្តងទៀត។",
  "This training was stopped. Nothing more will be charged.": "ការបង្វឹកនេះត្រូវបានបញ្ឈប់។ នឹងមិនគិតប្រាក់បន្ថែមទៀតទេ។",
  "Something went wrong": "មានបញ្ហាអ្វីមួយកើតឡើង",
  "The training stopped unexpectedly. The GPU was shut down, so nothing more will be charged. Try again; if it keeps happening, ask your admin to look at the technical details.":
    "ការបង្វឹកបានឈប់ដោយមិនបានរំពឹងទុក។ GPU ត្រូវបានបិទ ដូច្នេះនឹងមិនគិតប្រាក់បន្ថែមទៀតទេ។ សូមសាកម្តងទៀត ប្រសិនបើនៅតែកើតឡើង សូមស្នើអ្នកគ្រប់គ្រងឱ្យមើលព័ត៌មានលម្អិតបច្ចេកទេស។",
  "Vast.ai is not connected": "Vast.ai មិនទាន់បានភ្ជាប់ទេ",
  "The Vast.ai key was not accepted": "សោ Vast.ai មិនត្រូវបានទទួលយកទេ",
  "Not enough Vast.ai credit": "ឥណទាន Vast.ai មិនគ្រប់គ្រាន់",
  "No suitable GPU is free right now": "ឥឡូវនេះគ្មាន GPU សមរម្យទំនេរទេ",
  "This training reached its spending limit": "ការបង្វឹកនេះបានដល់ដែនកំណត់ចំណាយរបស់វា",
  "The training was stopped and the GPU shut down when it reached the limit you set.":
    "ការបង្វឹកត្រូវបានបញ្ឈប់ ហើយ GPU ត្រូវបានបិទ នៅពេលវាដល់ដែនកំណត់ដែលអ្នកបានកំណត់។",
  "Your monthly budget is used up": "ថវិកាប្រចាំខែរបស់អ្នកត្រូវបានប្រើអស់ហើយ",
  "This training would go over your monthly budget. Ask your admin to raise it.":
    "ការបង្វឹកនេះនឹងលើសថវិកាប្រចាំខែរបស់អ្នក។ សូមស្នើអ្នកគ្រប់គ្រងឱ្យបង្កើនវា។",
  "The rented GPU stopped": "GPU ដែលបានជួលបានឈប់",
  "The machine shut down while training. You were only charged for the time it ran. Try again.":
    "ម៉ាស៊ីនបានបិទពេលកំពុងបង្វឹក។ អ្នកត្រូវបានគិតប្រាក់តែពេលវាដំណើរការប៉ុណ្ណោះ។ សូមសាកម្តងទៀត។",
  "The rented computer was taken back too many times": "កុំព្យូទ័រដែលបានជួលត្រូវបានយកមកវិញច្រើនដងពេក",
  "This training used cheaper interruptible computers, and they were taken back 3 times. Try again with regular computers, or try again later.":
    "ការបង្វឹកនេះបានប្រើកុំព្យូទ័រថោកដែលអាចត្រូវបានយកមកវិញ ហើយវាត្រូវបានយកមកវិញ ៣ ដង។ សូមសាកម្តងទៀតជាមួយកុំព្យូទ័រធម្មតា ឬសាកម្តងទៀតនៅពេលក្រោយ។",
  "The computer was taken back; continuing on another one (attempt {attempt} of {max})":
    "កុំព្យូទ័រត្រូវបានយកមកវិញ កំពុងបន្តនៅលើកុំព្យូទ័រផ្សេងទៀត (លើកទី {attempt} ក្នុងចំណោម {max})",
  "The GPU stopped responding": "GPU ឈប់ឆ្លើយតប",
  "We lost contact with the rented machine, so we shut it down to stop charges. Try again.":
    "យើងបាត់ទំនាក់ទំនងជាមួយម៉ាស៊ីនដែលបានជួល ដូច្នេះយើងបានបិទវា ដើម្បីបញ្ឈប់ការគិតប្រាក់។ សូមសាកម្តងទៀត។",
  "The GPU took too long to start": "GPU ចំណាយពេលយូរពេកដើម្បីចាប់ផ្តើម",
  "The rented machine did not start in time, so we shut it down. Try again; another machine will be chosen.":
    "ម៉ាស៊ីនដែលបានជួលមិនបានចាប់ផ្តើមទាន់ពេល ដូច្នេះយើងបានបិទវា។ សូមសាកម្តងទៀត ម៉ាស៊ីនផ្សេងនឹងត្រូវបានជ្រើស។",

  // Trainings list: status filter, paging, the budget explained once
  "Show trainings": "បង្ហាញការបង្វឹក",
  Failed: "បរាជ័យ",
  "Show more": "បង្ហាញបន្ថែម",
  "No trainings with this status.": "គ្មានការបង្វឹកដែលមានស្ថានភាពនេះទេ។",
  "Trainings start from a project. When one starts, you can follow it here.":
    "ការបង្វឹកចាប់ផ្តើមពីគម្រោងមួយ។ នៅពេលមួយចាប់ផ្តើម អ្នកអាចតាមដានវានៅទីនេះ។",
  "Your monthly budget: {budget}, {left} left · One training can spend up to {cap} (set by your admin)":
    "ថវិកាប្រចាំខែរបស់អ្នក៖ {budget} នៅសល់ {left} · ការបង្វឹកមួយអាចចំណាយរហូតដល់ {cap} (កំណត់ដោយអ្នកគ្រប់គ្រង)",

  // Run page: what next, trying again from the project
  "What next": "បន្ទាប់មកទៀត",
  "Saved to Hugging Face:": "បានរក្សាទុកទៅ Hugging Face៖",
  "Saved as a file for your own computer:": "បានរក្សាទុកជាឯកសារសម្រាប់កុំព្យូទ័ររបស់អ្នក៖",
  "Download it": "ទាញយកវា",
  "It was not saved anywhere outside this app. Add a saving step to the project to keep the next one.":
    "វាមិនត្រូវបានរក្សាទុកនៅកន្លែងណាក្រៅកម្មវិធីនេះទេ។ សូមបន្ថែមជំហានរក្សាទុកទៅគម្រោង ដើម្បីរក្សាការបង្វឹកលើកក្រោយ។",
  "Change the examples or the steps, then train again. You see the price first.":
    "ប្ដូរឧទាហរណ៍ ឬជំហាន រួចបង្វឹកម្តងទៀត។ អ្នកឃើញតម្លៃជាមុនសិន។",
  "Train again": "បង្វឹកម្តងទៀត",
  "Open the project to try again": "បើកគម្រោង ដើម្បីសាកម្តងទៀត",

  // Run it on my computer card
  "Run it on my computer": "ដំណើរការលើកុំព្យូទ័ររបស់ខ្ញុំ",
  "Your training saved a file that runs on your own computer. Download it, then open it with Ollama or LM Studio.":
    "ការបង្វឹករបស់អ្នកបានរក្សាទុកឯកសារដែលអាចដំណើរការលើកុំព្យូទ័រផ្ទាល់ខ្លួនរបស់អ្នក។ ទាញយកវា រួចបើកជាមួយ Ollama ឬ LM Studio។",
  "Open in Google Drive": "បើកក្នុង Google Drive",
  "Download file": "ទាញយកឯកសារ",
  "Hugging Face": "Hugging Face",
  "Google Drive": "Google Drive",
  "Save this Modelfile in the same folder as the downloaded file:":
    "រក្សាទុក Modelfile នេះនៅក្នុងថតដូចគ្នានឹងឯកសារដែលបានទាញយក៖",
  "Copy Modelfile": "ចម្លង Modelfile",
  "Then open your terminal in that folder and run:":
    "បន្ទាប់មកបើក terminal របស់អ្នកក្នុងថតនោះ ហើយដំណើរការ៖",
  "Copy Ollama commands": "ចម្លងពាក្យបញ្ជា Ollama",
  "Download the file and Modelfile into the same folder, then open your terminal there and run:":
    "ទាញយកឯកសារ និង Modelfile ចូលទៅក្នុងថតដូចគ្នា រួចបើក terminal នៅទីនោះ ហើយដំណើរការ៖",
  "Download the file from the link above.": "ទាញយកឯកសារពីតំណខាងលើ។",
  "Open LM Studio and go to My Models.": "បើក LM Studio ហើយចូលទៅ My Models។",
  "Import the downloaded file, then start chatting.": "នាំចូលឯកសារដែលបានទាញយក រួចចាប់ផ្តើមជជែក។",
};

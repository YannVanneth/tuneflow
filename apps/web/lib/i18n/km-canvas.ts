// Khmer for the canvas editor (M5). Merged into KM in ./km.ts; keyed by the English text.
export const KM_CANVAS: Record<string, string> = {
  // The canvas and its steps
  "Project canvas": "ផ្ទាំងគម្រោង",
  "Step settings": "ការកំណត់ជំហាន",
  "Working out the details…": "កំពុងគណនាព័ត៌មានលម្អិត…",
  "Ready to set up": "រួចរាល់ដើម្បីរៀបចំ",
  "Optional step": "ជំហានជម្រើស",
  "1 thing to fix": "មាន ១ ចំណុចត្រូវកែ",
  "{n} things to fix": "មាន {n} ចំណុចត្រូវកែ",
  Zoom: "ពង្រីក/បង្រួម",

  // Add a step
  "Add a step": "បន្ថែមជំហាន",
  "Already on your canvas. A project needs only one.": "មាននៅលើផ្ទាំងរួចហើយ។ គម្រោងមួយត្រូវការតែមួយប៉ុណ្ណោះ។",
  "Training data": "ទិន្នន័យបង្វឹក",
  Teaching: "ការបង្រៀន",
  "Budget & computer": "ថវិកា និងកុំព្យូទ័រ",
  Quality: "គុណភាព",
  Saving: "ការរក្សាទុក",

  // The side panel
  "Things to fix": "ចំណុចត្រូវកែ",
  "Fix these before you start. Most can be fixed for you.": "សូមកែចំណុចទាំងនេះមុនពេលចាប់ផ្ដើម។ ភាគច្រើនអាចកែឱ្យអ្នកដោយស្វ័យប្រវត្តិ។",
  "Fix it for me: {label}": "កែឱ្យខ្ញុំ៖ {label}",
  "Everything is ready": "អ្វីៗទាំងអស់រួចរាល់",
  "Every step is set up. Auto took care of the rest.": "ជំហាននីមួយៗត្រូវបានរៀបចំរួច។ ស្វ័យប្រវត្តិបានមើលការខុសត្រូវលើអ្វីដែលនៅសល់។",
  "Click a step to change it. Drag from the dot on its right to connect it to the next step.":
    "ចុចលើជំហានមួយដើម្បីកែវា។ អូសពីចំណុចនៅខាងស្ដាំរបស់វា ដើម្បីភ្ជាប់វាទៅជំហានបន្ទាប់។",
  "Click a step to see how it is set up.": "ចុចលើជំហានមួយដើម្បីមើលរបៀបដែលវាត្រូវបានរៀបចំ។",
  "Remove this step": "លុបជំហាននេះ",
  "This step has nothing to set. It just works.": "ជំហាននេះគ្មានអ្វីត្រូវកំណត់ទេ។ វាដំណើរការដោយខ្លួនឯង។",
  "For people who know the technical side. Auto is fine for most.":
    "សម្រាប់អ្នកដែលយល់ផ្នែកបច្ចេកទេស។ ស្វ័យប្រវត្តិល្អគ្រប់គ្រាន់សម្រាប់មនុស្សភាគច្រើន។",

  // Auto
  Auto: "ស្វ័យប្រវត្តិ",
  "Auto: {label}": "ស្វ័យប្រវត្តិ៖ {label}",
  "Auto chose:": "ស្វ័យប្រវត្តិបានជ្រើសរើស៖",
  "Autopilot fills this in when it works out the price.": "អូតូផៃឡុតនឹងបំពេញវា នៅពេលវាគណនាតម្លៃ។",
  "Autopilot picks what fits your data and budget.": "អូតូផៃឡុតជ្រើសរើសអ្វីដែលសមនឹងទិន្នន័យ និងថវិការបស់អ្នក។",
  "Autopilot picks the brain that fits your data and budget.": "អូតូផៃឡុតជ្រើសរើសខួរក្បាលដែលសមនឹងទិន្នន័យ និងថវិការបស់អ្នក។",

  // Brains and training files
  "Getting the brains…": "កំពុងយកបញ្ជីខួរក្បាល…",
  "Couldn't get the list of brains. Auto still works.": "មិនអាចយកបញ្ជីខួរក្បាលបានទេ។ ស្វ័យប្រវត្តិនៅតែដំណើរការ។",
  "Getting your training files…": "កំពុងយកឯកសារបង្វឹករបស់អ្នក…",
  "You don't have a training file yet.": "អ្នកមិនទាន់មានឯកសារបង្វឹកនៅឡើយទេ។",
  "Upload a file": "ផ្ទុកឯកសារឡើង",
  "Uploading… {pct}%": "កំពុងផ្ទុកឡើង… {pct}%",
  "Make one from my documents": "បង្កើតមួយពីឯកសាររបស់ខ្ញុំ",
  "That file couldn't be uploaded. Please try again.": "មិនអាចផ្ទុកឯកសារនោះឡើងបានទេ។ សូមព្យាយាមម្ដងទៀត។",

  // Typed-in amounts
  "Type an amount in dollars, like 5 or 12.50.": "សូមវាយចំនួនជាដុល្លារ ដូចជា 5 ឬ 12.50។",
  "Type a number, like 3.": "សូមវាយលេខមួយ ដូចជា 3។",
  "The smallest amount is ${min}.": "ចំនួនតិចបំផុតគឺ ${min}។",
  "Use a number from {min} to {max}.": "សូមប្រើលេខពី {min} ដល់ {max}។",

  // Node editor: tiles, "Add a step" panel, step details, canvas controls
  "Make examples from my documents (PDF, Word, Excel…)": "បង្កើតឧទាហរណ៍ពីឯកសាររបស់ខ្ញុំ (PDF, Word, Excel…)",
  "We read your files and write the training examples for you.": "យើងអានឯកសាររបស់អ្នក ហើយសរសេរឧទាហរណ៍បង្វឹកឱ្យអ្នក។",
  "Upload ready-made examples (.jsonl)": "ផ្ទុកឧទាហរណ៍ដែលរៀបចំរួចឡើង (.jsonl)",
  "It goes after {step}.": "វានឹងនៅបន្ទាប់ពី {step}។",
  "It goes after the last step.": "វានឹងនៅបន្ទាប់ពីជំហានចុងក្រោយ។",
  "Search steps": "ស្វែងរកជំហាន",
  "No step matches that.": "គ្មានជំហានណាត្រូវនឹងពាក្យនោះទេ។",
  "What goes in": "អ្វីដែលចូល",
  "Nothing. This is where your project starts.": "គ្មានទេ។ គម្រោងរបស់អ្នកចាប់ផ្ដើមនៅទីនេះ។",
  "What comes out": "អ្វីដែលចេញ",
  "Then it goes on to:": "បន្ទាប់មកវាបន្តទៅ៖",
  "This is the last step.": "នេះជាជំហានចុងក្រោយ។",
  "What Auto chose": "អ្វីដែលស្វ័យប្រវត្តិបានជ្រើសរើស",
  "Nothing here is left to Auto.": "គ្មានអ្វីនៅទីនេះទុកឱ្យស្វ័យប្រវត្តិទេ។",
  "Open {step}": "បើក {step}",
  "Open": "បើក",
  "Delete {step}": "លុប {step}",
  "Delete": "លុប",
  "Add a step after {step}": "បន្ថែមជំហានបន្ទាប់ពី {step}",
  "Zoom in": "ពង្រីក",
  "Zoom out": "បង្រួម",
  "Fit to view": "បង្ហាញទាំងអស់",
  "Line the steps up in order": "តម្រៀបជំហានតាមលំដាប់",
  "Tidy up": "រៀបចំឱ្យស្អាត",
  "Ready": "រួចរាល់",
  "New": "ថ្មី",
  "Changed": "បានប្ដូរ",
  "Removed": "បានដកចេញ",
  "Steps": "ជំហាន",
  "Done": "រួចរាល់",
};

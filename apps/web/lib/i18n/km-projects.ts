// Khmer for projects, templates, the cost bar and Start (M5). Merged into KM in ./km.ts; keyed by the English text.
export const KM_PROJECTS: Record<string, string> = {
  // Home and the projects list
  "Start a new project": "ចាប់ផ្ដើមគម្រោងថ្មី",
  "New project": "គម្រោងថ្មី",
  "Say what your AI should do": "ប្រាប់ថា AI របស់អ្នកគួរធ្វើអ្វី",
  "Pick a goal and every step is set up for you. You see the price in dollars before anything is spent.":
    "ជ្រើសរើសគោលដៅ ហើយជំហាននីមួយៗត្រូវបានរៀបចំឱ្យអ្នក។ អ្នកឃើញតម្លៃជាដុល្លារ មុនពេលចំណាយអ្វីទាំងអស់។",
  "Or use one simple form:": "ឬប្រើទម្រង់សាមញ្ញមួយ៖",
  "Your AI projects live here": "គម្រោង AI របស់អ្នកនៅទីនេះ",
  "See all of them": "មើលទាំងអស់",
  "Each project keeps its steps, its price and every training it has had.":
    "គម្រោងនីមួយៗរក្សាទុកជំហាន តម្លៃ និងការបង្វឹកទាំងអស់របស់វា។",
  "No projects yet": "មិនទាន់មានគម្រោងនៅឡើយ",
  "Tell us what you want your AI to do, and we set up every step for you. You see the price before anything is spent.":
    "ប្រាប់យើងថាអ្នកចង់ឱ្យ AI របស់អ្នកធ្វើអ្វី ហើយយើងរៀបចំជំហាននីមួយៗឱ្យអ្នក។ អ្នកឃើញតម្លៃ មុនពេលចំណាយអ្វីទាំងអស់។",
  "1 training": "ការបង្វឹក ១ ដង",
  "{n} trainings": "ការបង្វឹក {n} ដង",
  "Last training": "ការបង្វឹកចុងក្រោយ",
  "Delete {name}": "លុប {name}",
  "Delete this project?": "លុបគម្រោងនេះមែនទេ?",
  "“{name}” and its steps will be removed. Its trainings and saved AIs are kept.":
    "«{name}» និងជំហានរបស់វានឹងត្រូវលុបចោល។ ការបង្វឹក និង AI ដែលបានរក្សាទុករបស់វានៅដដែល។",
  "Delete project": "លុបគម្រោង",
  "All projects": "គម្រោងទាំងអស់",
  "The projects could not be loaded.": "មិនអាចផ្ទុកគម្រោងបានទេ។",
  "The goals could not be loaded.": "មិនអាចផ្ទុកគោលដៅបានទេ។",
  "This project could not be opened.": "មិនអាចបើកគម្រោងនេះបានទេ។",

  // New project: the goal picker
  "What do you want your AI to do?": "តើអ្នកចង់ឱ្យ AI របស់អ្នកធ្វើអ្វី?",
  "Pick the closest goal. Every step is set up for you, and you see the price before anything is spent.":
    "ជ្រើសរើសគោលដៅដែលជិតបំផុត។ ជំហាននីមួយៗត្រូវបានរៀបចំឱ្យអ្នក ហើយអ្នកឃើញតម្លៃ មុនពេលចំណាយអ្វីទាំងអស់។",
  "Project name": "ឈ្មោះគម្រោង",
  "Pick a goal first.": "សូមជ្រើសរើសគោលដៅជាមុនសិន។",
  "Create project": "បង្កើតគម្រោង",

  // Project page: saving
  Saved: "បានរក្សាទុក",
  "Saving…": "កំពុងរក្សាទុក…",
  "Couldn't save your changes.": "មិនអាចរក្សាទុកការកែប្រែរបស់អ្នកបានទេ។",
  "Couldn't save your changes. Please try again.": "មិនអាចរក្សាទុកការកែប្រែរបស់អ្នកបានទេ។ សូមព្យាយាមម្តងទៀត។",

  // Cost bar
  "Estimated cost:": "តម្លៃប៉ាន់ស្មាន៖",
  "Your remaining budget:": "ថវិកាដែលនៅសល់របស់អ្នក៖",
  "Working out the price…": "កំពុងគណនាតម្លៃ…",
  "Couldn't check the price right now": "មិនអាចពិនិត្យតម្លៃបានទេឥឡូវនេះ",
  "You can keep editing.": "អ្នកអាចបន្តកែប្រែបាន។",
  Retry: "ព្យាយាមម្តងទៀត",
  "Fix 1 thing before starting": "កែ ១ ចំណុច មុនពេលចាប់ផ្ដើម",
  "Fix {n} things before starting": "កែ {n} ចំណុច មុនពេលចាប់ផ្ដើម",
  "Show details": "បង្ហាញព័ត៌មានលម្អិត",
  "Hide details": "លាក់ព័ត៌មានលម្អិត",
  "Changed to fit your budget": "បានប្ដូរឱ្យសមនឹងថវិការបស់អ្នក",
  Computer: "កុំព្យូទ័រ",
  "Most likely": "ទំនងបំផុត",
  "At most": "យ៉ាងច្រើនបំផុត",
  "Start training (at most {usd})": "ចាប់ផ្ដើមបង្វឹក (យ៉ាងច្រើន {usd})",

  // Start dialog
  "Most it can cost": "តម្លៃខ្ពស់បំផុតដែលអាចចំណាយ",
  "at most {usd}": "យ៉ាងច្រើន {usd}",
  "Here in {product}": "នៅទីនេះក្នុង {product}",
  "A computer is rented only after you press Start. It is always switched off at the end, so nothing keeps charging.":
    "កុំព្យូទ័រត្រូវបានជួល តែបន្ទាប់ពីអ្នកចុច ចាប់ផ្ដើម ប៉ុណ្ណោះ។ វាតែងតែត្រូវបានបិទនៅចុងបញ្ចប់ ដូច្នេះគ្មានអ្វីបន្តគិតប្រាក់ទេ។",
  "Yes, start": "បាទ/ចាស ចាប់ផ្ដើម",
  "Yes, start (at most {usd})": "បាទ/ចាស ចាប់ផ្ដើម (យ៉ាងច្រើន {usd})",
};

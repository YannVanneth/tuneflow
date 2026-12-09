// Khmer for the example review screen (M4). Merged into KM in ./km.ts; keyed by the English text.
export const KM_REVIEW: Record<string, string> = {
  // Header and counts
  "Check your examples": "ពិនិត្យឧទាហរណ៍របស់អ្នក",
  "{examples} · {test} kept for testing · {flagged} need a look": "{examples} · {test} ទុកសម្រាប់សាកល្បង · {flagged} ត្រូវការពិនិត្យ",
  "1 example": "ឧទាហរណ៍ ១",
  "{n} examples": "ឧទាហរណ៍ {n}",
  "Use these examples to train": "ប្រើឧទាហរណ៍ទាំងនេះដើម្បីបង្វឹក",
  "You need at least {min} examples to train. You have {n}.": "អ្នកត្រូវការឧទាហរណ៍យ៉ាងតិច {min} ដើម្បីបង្វឹក។ អ្នកមាន {n}។",
  "Go back": "ត្រឡប់ក្រោយ",
  "Your examples aren't ready yet": "ឧទាហរណ៍របស់អ្នកមិនទាន់រួចរាល់នៅឡើយទេ",
  "Once they're written, you can check them here.": "នៅពេលសរសេររួច អ្នកអាចពិនិត្យវានៅទីនេះ។",
  "These examples could not be made": "មិនអាចបង្កើតឧទាហរណ៍ទាំងនេះបានទេ",
  "Something went wrong while making examples.": "មានបញ្ហាពេលកំពុងបង្កើតឧទាហរណ៍។",

  // Filter tabs and paging
  Show: "បង្ហាញ",
  All: "ទាំងអស់",
  "Need a look": "ត្រូវការពិនិត្យ",
  "Test questions": "សំណួរសាកល្បង",
  Liked: "ចូលចិត្ត",
  Disliked: "មិនចូលចិត្ត",
  "Click an example to change it. Everything saves as you go.": "ចុចលើឧទាហរណ៍ដើម្បីកែវា។ អ្វីៗទាំងអស់រក្សាទុកដោយស្វ័យប្រវត្តិ។",
  "{from}–{to} of {total}": "{from}–{to} ក្នុងចំណោម {total}",
  "Previous page": "ទំព័រមុន",
  "Next page": "ទំព័របន្ទាប់",
  Number: "លេខ",
  Conversation: "ការសន្ទនា",
  Notes: "កំណត់ចំណាំ",

  // Empty lists
  "Nothing needs a look": "គ្មានអ្វីត្រូវពិនិត្យទេ",
  "The checks found nothing to fix here.": "ការត្រួតពិនិត្យមិនបានរកឃើញអ្វីដែលត្រូវកែនៅទីនេះទេ។",
  "No examples left": "លែងមានឧទាហរណ៍ទៀតហើយ",
  "Every example was deleted.": "ឧទាហរណ៍ទាំងអស់ត្រូវបានលុប។",
  "No examples here yet": "មិនទាន់មានឧទាហរណ៍នៅទីនេះទេ",
  "Mark an example as a test question to keep it aside for comparing answers.": "សម្គាល់ឧទាហរណ៍ជាសំណួរសាកល្បង ដើម្បីទុកវាដាច់ដោយឡែកសម្រាប់ប្រៀបធៀបចម្លើយ។",
  "Use the thumbs on each example to sort them.": "ប្រើមេដៃលើឧទាហរណ៍នីមួយៗ ដើម្បីតម្រៀបវា។",

  // Who speaks
  Customer: "អតិថិជន",
  "Your AI": "AI របស់អ្នក",
  "Background note": "កំណត់ចំណាំផ្ទៃខាងក្រោយ",
  "{who} (turn {n})": "{who} (វេនទី {n})",

  // What the checks noticed
  "Maybe a repeat": "ប្រហែលជាស្ទួន",
  "Another example looks almost the same as this one.": "មានឧទាហរណ៍មួយទៀតមើលទៅស្ទើរតែដូចឧទាហរណ៍នេះ។",
  "Not found in your files": "រកមិនឃើញក្នុងឯកសាររបស់អ្នក",
  "The answer says things your files don't seem to say. Check it's true.": "ចម្លើយនេះនិយាយពីរឿងដែលឯកសាររបស់អ្នកហាក់ដូចជាមិនបាននិយាយ។ សូមពិនិត្យថាវាពិត។",
  "Very short": "ខ្លីណាស់",
  "This answer is very short. A fuller answer teaches your AI more.": "ចម្លើយនេះខ្លីណាស់។ ចម្លើយពេញលេញជាងនេះបង្រៀន AI របស់អ្នកបានច្រើនជាង។",
  "Very long": "វែងណាស់",
  "This example is very long. Shorter examples are easier to learn from.": "ឧទាហរណ៍នេះវែងណាស់។ ឧទាហរណ៍ខ្លីៗងាយរៀនជាង។",
  "Might contain personal details": "អាចមានព័ត៌មានផ្ទាល់ខ្លួន",
  "This may include a name, phone number or email. Remove it if it's private.": "នេះអាចមានឈ្មោះ លេខទូរសព្ទ ឬអ៊ីមែល។ សូមលុបវាចេញប្រសិនបើវាជារឿងឯកជន។",
  "Test question": "សំណួរសាកល្បង",
  Edited: "បានកែ",
  "Added by you": "បន្ថែមដោយអ្នក",
  New: "ថ្មី",
  "from {file}": "ពី {file}",

  // Row actions and editing
  "Good example": "ឧទាហរណ៍ល្អ",
  "Bad example": "ឧទាហរណ៍មិនល្អ",
  Delete: "លុប",
  "More like this": "បន្ថែមដូចនេះ",
  "Write {n} new examples in the same spirit. Costs about {cost}.": "សរសេរឧទាហរណ៍ថ្មី {n} ក្នុងន័យដូចគ្នា។ ចំណាយប្រហែល {cost}។",
  "Write {n} more": "សរសេរ {n} ទៀត",
  "Ctrl + Enter saves · Esc cancels": "Ctrl + Enter ដើម្បីរក្សាទុក · Esc ដើម្បីបោះបង់",
  "Every part needs some text. Delete the example if you don't want it.": "ផ្នែកនីមួយៗត្រូវមានអត្ថបទ។ សូមលុបឧទាហរណ៍នេះ ប្រសិនបើអ្នកមិនចង់បានវា។",
  "Example deleted.": "បានលុបឧទាហរណ៍។",
  Undo: "មិនធ្វើវិញ",
  "Added 1 new example below this one.": "បានបន្ថែមឧទាហរណ៍ថ្មី ១ នៅខាងក្រោមនេះ។",
  "Added {n} new examples below this one.": "បានបន្ថែមឧទាហរណ៍ថ្មី {n} នៅខាងក្រោមនេះ។",

  // Keyboard shortcuts
  "Keyboard shortcuts": "ផ្លូវកាត់ក្តារចុច",
  "Next / previous example": "ឧទាហរណ៍បន្ទាប់ / មុន",
  "Edit the example": "កែឧទាហរណ៍",
  "Delete the example": "លុបឧទាហរណ៍",
  "Save your changes": "រក្សាទុកការកែប្រែ",
  "Stop editing": "ឈប់កែ",
  "Show these shortcuts": "បង្ហាញផ្លូវកាត់ទាំងនេះ",

  // Plain errors
  "This page could not be loaded. Please try again.": "មិនអាចផ្ទុកទំព័រនេះបានទេ។ សូមព្យាយាមម្តងទៀត។",
  "The examples could not be loaded. Please try again.": "មិនអាចផ្ទុកឧទាហរណ៍បានទេ។ សូមព្យាយាមម្តងទៀត។",
  "Your change could not be saved. Please try again.": "មិនអាចរក្សាទុកការកែប្រែរបស់អ្នកបានទេ។ សូមព្យាយាមម្តងទៀត។",
  "That example could not be deleted. Please try again.": "មិនអាចលុបឧទាហរណ៍នោះបានទេ។ សូមព្យាយាមម្តងទៀត។",
  "New examples could not be made. Please try again.": "មិនអាចបង្កើតឧទាហរណ៍ថ្មីបានទេ។ សូមព្យាយាមម្តងទៀត។",
  "The training file could not be made. Please try again.": "មិនអាចបង្កើតឯកសារបង្វឹកបានទេ។ សូមព្យាយាមម្តងទៀត។",

  "Use in a new project": "ប្រើក្នុងគម្រោងថ្មី",
};

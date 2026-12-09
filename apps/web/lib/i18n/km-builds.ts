// Sentences the API sends about making examples (list: tests/fixtures/server-strings.json). A sentence with
// a {name} is a template: translate() in lib/i18n.tsx matches the filled-in sentence against these only.
export const KM_BUILD_SERVER: Record<string, string> = {
  "About {per_chunk} examples from each of {parts} parts of your files ({pages} pages in all).":
    "ឧទាហរណ៍ប្រហែល {per_chunk} ពីផ្នែកនីមួយៗក្នុងចំណោម {parts} ផ្នែកនៃឯកសាររបស់អ្នក (សរុប {pages} ទំព័រ)។",
  "Only {used} of the {total} parts are used, to make about the number of examples you asked for.":
    "ប្រើតែ {used} ក្នុងចំណោម {total} ផ្នែកប៉ុណ្ណោះ ដើម្បីបង្កើតឧទាហរណ៍ប្រហែលចំនួនដែលអ្នកបានស្នើ។",
  "Your files have enough text for about {n} examples. Add more files for more.":
    "ឯកសាររបស់អ្នកមានអត្ថបទគ្រប់គ្រាន់សម្រាប់ឧទាហរណ៍ប្រហែល {n}។ សូមបន្ថែមឯកសារ ដើម្បីបានច្រើនជាងនេះ។",
  "Your files are short, so they give only about {n} examples, just enough to train. Add more files for a better result.":
    "ឯកសាររបស់អ្នកខ្លី ដូច្នេះវាផ្តល់ឧទាហរណ៍បានតែប្រហែល {n} ប៉ុណ្ណោះ ដែលគ្រប់គ្រាន់សម្រាប់បង្វឹក។ សូមបន្ថែមឯកសារ ដើម្បីបានលទ្ធផលល្អជាងនេះ។",
  "Demo mode: a built-in demo AI writes the examples, so nothing is charged.":
    "របៀបសាកល្បង៖ AI សាកល្បងដែលមានស្រាប់សរសេរឧទាហរណ៍ ដូច្នេះមិនគិតថ្លៃអ្វីទេ។",
  "The price of the AI model {model} isn't known, so examples can't be made with it yet. Your admin can enter its price in Settings.":
    "មិនដឹងតម្លៃរបស់ម៉ូដែល AI {model} ទេ ដូច្នេះមិនទាន់អាចបង្កើតឧទាហរណ៍ជាមួយវាបានទេ។ អ្នកគ្រប់គ្រងអាចបញ្ចូលតម្លៃរបស់វានៅក្នុងការកំណត់។",
  "The AI model {model} writes the examples. It stops before the cost would go over ${usd}.":
    "ម៉ូដែល AI {model} សរសេរឧទាហរណ៍។ វាឈប់មុនពេលតម្លៃលើស ${usd}។",
  "This is more than the ${left} left in your monthly budget.": "នេះច្រើនជាង ${left} ដែលនៅសល់ក្នុងថវិកាប្រចាំខែរបស់អ្នក។",
  "Add some files with text first. Their text is still being read, or none could be found.":
    "សូមបន្ថែមឯកសារដែលមានអត្ថបទជាមុនសិន។ អត្ថបទរបស់វាកំពុងត្រូវបានអាន ឬរកមិនឃើញអត្ថបទទេ។",
  "Each example needs a question from the person followed by an answer, taking turns, and no message may be empty.":
    "ឧទាហរណ៍នីមួយៗត្រូវការសំណួរពីមនុស្ស បន្ទាប់មកចម្លើយ ឆ្លាស់គ្នា ហើយគ្មានសារណាមួយអាចទទេបានទេ។",
  "Examples are already being made, or were made, for this set. Start a new one to make more.":
    "ឧទាហរណ៍កំពុងត្រូវបានបង្កើត ឬបានបង្កើតរួចហើយសម្រាប់សំណុំនេះ។ សូមចាប់ផ្តើមសំណុំថ្មី ដើម្បីបង្កើតបន្ថែម។",
  "Files can't be added or removed while examples are being made or checked.":
    "មិនអាចបន្ថែម ឬដកឯកសារចេញបានទេ ខណៈពេលឧទាហរណ៍កំពុងត្រូវបានបង្កើត ឬពិនិត្យ។",
  "Only {n} examples are ready to use. Training needs at least {min}: keep more examples (thumbs-down examples and test questions are not used for training), or make more.":
    "មានតែឧទាហរណ៍ {n} ប៉ុណ្ណោះដែលរួចរាល់សម្រាប់ប្រើ។ ការបង្វឹកត្រូវការយ៉ាងតិច {min}៖ សូមរក្សាឧទាហរណ៍ឱ្យបានច្រើនជាងនេះ (ឧទាហរណ៍ដែលមិនចូលចិត្ត និងសំណួរសាកល្បង មិនត្រូវបានប្រើសម្រាប់ការបង្វឹកទេ) ឬបង្កើតបន្ថែម។",
  "That file could not be found. It may have been removed already.": "រកមិនឃើញឯកសារនោះទេ។ ប្រហែលជាវាត្រូវបានដកចេញរួចហើយ។",
  "That set of examples could not be found.": "រកមិនឃើញសំណុំឧទាហរណ៍នោះទេ។",
  "Examples are being made for this set right now. Wait until they are finished, then delete it.":
    "ឧទាហរណ៍កំពុងត្រូវបានបង្កើតសម្រាប់សំណុំនេះឥឡូវនេះ។ សូមរង់ចាំរហូតដល់វារួចរាល់ បន្ទាប់មកលុបវា។",
  "The app's background worker isn't reachable right now. Wait a minute and try again.":
    "មិនអាចទាក់ទងកម្មវិធីធ្វើការនៅពីក្រោយបានទេពេលនេះ។ សូមរង់ចាំមួយនាទី ហើយព្យាយាមម្តងទៀត។",
  "This works once the examples are made and ready to check.": "វាដំណើរការនៅពេលឧទាហរណ៍ត្រូវបានបង្កើត និងរួចរាល់សម្រាប់ពិនិត្យ។",
  "We couldn't find that example. It may have been deleted.": "យើងរកមិនឃើញឧទាហរណ៍នោះទេ។ ប្រហែលជាវាត្រូវបានលុប។",
};

// Khmer for making training examples (M4 builds page). Merged into KM in ./km.ts; keyed by the English text.
export const KM_BUILDS: Record<string, string> = {
  ...KM_BUILD_SERVER,
  // Sidebar, list and the link from the new-training page
  "Your data": "ទិន្នន័យរបស់អ្នក",
  "All your data": "ទិន្នន័យទាំងអស់របស់អ្នក",
  "Training examples made from your own documents. Check them, then use them to train.":
    "ឧទាហរណ៍បង្វឹកដែលបង្កើតពីឯកសាររបស់អ្នកផ្ទាល់។ ពិនិត្យវា រួចប្រើវាដើម្បីបង្វឹក។",
  "Make examples from files": "បង្កើតឧទាហរណ៍ពីឯកសារ",
  "Turn your documents into training examples": "បំប្លែងឯកសាររបស់អ្នកទៅជាឧទាហរណ៍បង្វឹក",
  "Drop in handbooks, FAQs or spreadsheets. An AI writes practice examples from them, and you see the price before anything is spent.":
    "ដាក់សៀវភៅណែនាំ សំណួរញឹកញាប់ ឬតារាងទិន្នន័យ។ AI សរសេរឧទាហរណ៍ហាត់រៀនពីវា ហើយអ្នកឃើញតម្លៃមុនពេលចំណាយអ្វីទាំងអស់។",
  "Your data could not be loaded. Please try again.": "មិនអាចផ្ទុកទិន្នន័យរបស់អ្នកបានទេ។ សូមព្យាយាមម្តងទៀត។",
  "1 file": "ឯកសារ ១",
  "{n} files": "ឯកសារ {n}",
  "{n} examples": "ឧទាហរណ៍ {n}",
  "{usd} spent": "បានចំណាយ {usd}",
  "No training file?": "គ្មានឯកសារបង្វឹក?",
  "Make one from your documents": "បង្កើតមួយពីឯកសាររបស់អ្នក",

  // Status words
  "Adding files": "កំពុងបន្ថែមឯកសារ",
  "Reading files": "កំពុងអានឯកសារ",
  "Ready to make examples": "រួចរាល់សម្រាប់បង្កើតឧទាហរណ៍",
  "Writing examples": "កំពុងសរសេរឧទាហរណ៍",
  "Ready to check": "រួចរាល់សម្រាប់ពិនិត្យ",
  "Didn't finish": "មិនបានបញ្ចប់",

  // New: goal and name
  "Make training examples from your files": "បង្កើតឧទាហរណ៍បង្វឹកពីឯកសាររបស់អ្នក",
  "Pick what your AI should learn, add your documents, and see the price before anything is spent.":
    "ជ្រើសរើសអ្វីដែល AI របស់អ្នកគួររៀន បន្ថែមឯកសារ ហើយមើលតម្លៃមុនពេលចំណាយអ្វីទាំងអស់។",
  "What should your AI learn to do?": "តើ AI របស់អ្នកគួររៀនធ្វើអ្វី?",
  "This decides what kind of examples are written from your files.": "ចំណុចនេះកំណត់ប្រភេទឧទាហរណ៍ដែលត្រូវសរសេរពីឯកសាររបស់អ្នក។",
  "Answer questions about my documents": "ឆ្លើយសំណួរអំពីឯកសាររបស់ខ្ញុំ",
  "Questions people might ask, answered from your files.": "សំណួរដែលមនុស្សអាចសួរ ឆ្លើយដោយផ្អែកលើឯកសាររបស់អ្នក។",
  "Talk in my brand's style": "និយាយតាមរចនាប័ទ្មម៉ាករបស់ខ្ញុំ",
  "Replies and short texts written the way your files are written.": "ការឆ្លើយតប និងអត្ថបទខ្លីៗ សរសេរតាមរបៀបដែលឯកសាររបស់អ្នកសរសេរ។",
  "Customer support": "សេវាជំនួយអតិថិជន",
  "Conversations between a customer and a helpful support person.": "ការសន្ទនារវាងអតិថិជន និងបុគ្គលិកជំនួយដែលចិត្តល្អ។",
  "Sort or pull out information": "តម្រៀប ឬទាញយកព័ត៌មាន",
  "Examples of picking out details or putting text in a category.": "ឧទាហរណ៍នៃការរើសយកព័ត៌មានលម្អិត ឬដាក់អត្ថបទក្នុងប្រភេទមួយ។",
  "Give it a name": "ដាក់ឈ្មោះ",
  "Something you'll recognise later, like the name of your shop or handbook.":
    "ឈ្មោះដែលអ្នកនឹងចាំបានពេលក្រោយ ដូចជាឈ្មោះហាង ឬសៀវភៅណែនាំរបស់អ្នក។",
  "e.g. Support handbook": "ឧ. សៀវភៅណែនាំសេវាជំនួយ",
  "Pick one of the {n} goals above to continue.": "ជ្រើសរើសគោលដៅមួយក្នុងចំណោម {n} ខាងលើ ដើម្បីបន្ត។",
  "Next: add your files": "បន្ទាប់៖ បន្ថែមឯកសាររបស់អ្នក",

  // Files
  "Add your files": "បន្ថែមឯកសាររបស់អ្នក",
  "The documents your AI should learn from: handbooks, FAQs, policies, notes, spreadsheets.":
    "ឯកសារដែល AI របស់អ្នកគួររៀន៖ សៀវភៅណែនាំ សំណួរញឹកញាប់ គោលការណ៍ កំណត់ត្រា តារាងទិន្នន័យ។",
  "These are the files your examples are made from.": "ទាំងនេះជាឯកសារដែលឧទាហរណ៍របស់អ្នកត្រូវបានបង្កើតឡើង។",
  "Drag your documents here, as many as you like": "អូសឯកសាររបស់អ្នកមកទីនេះ ច្រើនប៉ុន្មានក៏បាន",
  "Drop more files here": "ទម្លាក់ឯកសារបន្ថែមនៅទីនេះ",
  "PDF, Word, Excel, CSV, text or web pages. Up to 50 MB each.": "PDF, Word, Excel, CSV, អត្ថបទ ឬទំព័រវេប។ រហូតដល់ ៥០ MB ក្នុងមួយឯកសារ។",
  "Choose files": "ជ្រើសរើសឯកសារ",
  "Your files": "ឯកសាររបស់អ្នក",
  "Uploading… {p}%": "កំពុងផ្ទុកឡើង… {p}%",
  "Reading…": "កំពុងអាន…",
  Ready: "រួចរាល់",
  "Ready · 1 page": "រួចរាល់ · ១ ទំព័រ",
  "Ready · {n} pages": "រួចរាល់ · {n} ទំព័រ",
  "Couldn't read it": "មិនអាចអានបាន",
  "Couldn't add it": "មិនអាចបន្ថែមបាន",
  "Remove {name}": "ដក {name} ចេញ",
  "That file could not be added. Please try again.": "មិនអាចបន្ថែមឯកសារនោះបានទេ។ សូមព្យាយាមម្តងទៀត។",
  "That file could not be removed. Please try again.": "មិនអាចដកឯកសារនោះចេញបានទេ។ សូមព្យាយាមម្តងទៀត។",
  "Add a web page": "បន្ថែមទំព័រវេប",
  "Add page": "បន្ថែមទំព័រ",
  "We read the text of the page, like a help centre or an FAQ.": "យើងអានអត្ថបទនៃទំព័រ ដូចជាមជ្ឈមណ្ឌលជំនួយ ឬសំណួរញឹកញាប់។",
  "That doesn't look like a web address. It should look like https://example.com/page.":
    "នោះមិនដូចអាសយដ្ឋានវេបទេ។ វាគួរមានទម្រង់ដូច https://example.com/page។",
  "That web page could not be added. Please try again.": "មិនអាចបន្ថែមទំព័រវេបនោះបានទេ។ សូមព្យាយាមម្តងទៀត។",
  "This kind of file can't be read. Use PDF, Word (.docx), Excel (.xlsx), CSV, text or web pages.":
    "មិនអាចអានឯកសារប្រភេទនេះបានទេ។ សូមប្រើ PDF, Word (.docx), Excel (.xlsx), CSV, អត្ថបទ ឬទំព័រវេប។",
  "This file is too big. Files can be up to 50 MB.": "ឯកសារនេះធំពេក។ ឯកសារអាចមានទំហំរហូតដល់ ៥០ MB។",
  "No text could be found in this file.": "រកមិនឃើញអត្ថបទនៅក្នុងឯកសារនេះទេ។",
  "This PDF looks like scanned pictures of pages, so its text can't be read yet. Try a PDF with real text.":
    "PDF នេះហាក់ដូចជារូបភាពស្កេននៃទំព័រ ដូច្នេះមិនទាន់អាចអានអត្ថបទបានទេ។ សូមសាកល្បង PDF ដែលមានអត្ថបទពិត។",
  "This file is protected with a password. Remove the password and upload it again.":
    "ឯកសារនេះត្រូវបានការពារដោយពាក្យសម្ងាត់។ សូមដកពាក្យសម្ងាត់ចេញ ហើយផ្ទុកឡើងម្តងទៀត។",
  "That web page could not be opened. Check the address and try again.": "មិនអាចបើកទំព័រវេបនោះបានទេ។ សូមពិនិត្យអាសយដ្ឋាន ហើយព្យាយាមម្តងទៀត។",
  "That address points inside your own network, so it can't be used.": "អាសយដ្ឋាននោះចង្អុលទៅក្នុងបណ្តាញរបស់អ្នកផ្ទាល់ ដូច្នេះមិនអាចប្រើបានទេ។",

  // Price
  "See the price": "មើលតម្លៃ",
  "An AI reads your files and writes practice examples. You see the price before anything is spent.":
    "AI អានឯកសាររបស់អ្នក ហើយសរសេរឧទាហរណ៍ហាត់រៀន។ អ្នកឃើញតម្លៃមុនពេលចំណាយអ្វីទាំងអស់។",
  "We'll create about {n} examples from {pages} pages": "យើងនឹងបង្កើតឧទាហរណ៍ប្រហែល {n} ពី {pages} ទំព័រ",
  "We'll create about {n} examples from your files": "យើងនឹងបង្កើតឧទាហរណ៍ប្រហែល {n} ពីឯកសាររបស់អ្នក",
  "about {usd}": "ប្រហែល {usd}",
  "about {n}": "ប្រហែល {n}",
  "less than a minute": "តិចជាងមួយនាទី",
  "about 1 minute": "ប្រហែល ១ នាទី",
  "about {n} minutes": "ប្រហែល {n} នាទី",
  "about 1 hour": "ប្រហែល ១ ម៉ោង",
  "about {n} hours": "ប្រហែល {n} ម៉ោង",
  "Your remaining budget": "ថវិកាដែលនៅសល់របស់អ្នក",
  "How many examples": "ចំនួនឧទាហរណ៍",
  "Fewer, cheaper": "តិចជាង ថោកជាង",
  "More, better coverage": "ច្រើនជាង គ្របដណ្តប់បានល្អជាង",
  "Add at least one file or web page to see the price.": "បន្ថែមឯកសារ ឬទំព័រវេបយ៉ាងតិចមួយ ដើម្បីមើលតម្លៃ។",
  "Your files are still being read. The price shows when they're done.": "ឯកសាររបស់អ្នកកំពុងត្រូវបានអាន។ តម្លៃនឹងបង្ហាញនៅពេលរួចរាល់។",
  "None of your files could be read. Add another file to see the price.": "មិនអាចអានឯកសាររបស់អ្នកណាមួយបានទេ។ សូមបន្ថែមឯកសារផ្សេង ដើម្បីមើលតម្លៃ។",
  "Working out the price…": "កំពុងគណនាតម្លៃ…",
  "The price can't be worked out yet.": "មិនទាន់អាចគណនាតម្លៃបានទេ។",
  "The price could not be worked out. Please try again.": "មិនអាចគណនាតម្លៃបានទេ។ សូមព្យាយាមម្តងទៀត។",
  "This could cost up to {high}, more than the {left} left in your monthly budget. Try fewer examples, or ask your admin to raise your budget.":
    "វាអាចចំណាយរហូតដល់ {high} ច្រើនជាង {left} ដែលនៅសល់ក្នុងថវិកាប្រចាំខែរបស់អ្នក។ សូមសាកល្បងឧទាហរណ៍តិចជាងនេះ ឬសុំឱ្យអ្នកគ្រប់គ្រងបង្កើនថវិការបស់អ្នក។",
  "About 10 examples from each part of your files.": "ឧទាហរណ៍ប្រហែល ១០ ពីផ្នែកនីមួយៗនៃឯកសាររបស់អ្នក។",
  "20 examples are kept aside to compare answers before and after training.": "ឧទាហរណ៍ ២០ ត្រូវបានទុកដោយឡែក ដើម្បីប្រៀបធៀបចម្លើយមុន និងក្រោយការបង្វឹក។",
  "Show technical details": "បង្ហាញព័ត៌មានបច្ចេកទេស",
  "Hide technical details": "លាក់ព័ត៌មានបច្ចេកទេស",
  "AI model": "ម៉ូដែល AI",
  "Worst case": "ករណីអាក្រក់បំផុត",
  Minutes: "នាទី",
  "You only pay for what is made. It stops before going over your budget.": "អ្នកបង់តែអ្វីដែលបានបង្កើតប៉ុណ្ណោះ។ វាឈប់មុនពេលលើសថវិការបស់អ្នក។",
  "Make examples": "បង្កើតឧទាហរណ៍",
  "Make examples ({usd})": "បង្កើតឧទាហរណ៍ ({usd})",
  "Make about {n} examples?": "បង្កើតឧទាហរណ៍ប្រហែល {n}?",
  "This costs about {usd} (at most {high}) and takes {time}. It comes out of your monthly budget, and stops before going over it.":
    "វាចំណាយប្រហែល {usd} (ច្រើនបំផុត {high}) ហើយចំណាយពេល{time}។ វាកាត់ចេញពីថវិកាប្រចាំខែរបស់អ្នក ហើយឈប់មុនពេលលើសវា។",
  "Making examples could not start. Please try again.": "មិនអាចចាប់ផ្តើមបង្កើតឧទាហរណ៍បានទេ។ សូមព្យាយាមម្តងទៀត។",

  // Progress and result
  "Make your examples": "បង្កើតឧទាហរណ៍របស់អ្នក",
  "An AI reads your files and writes practice examples for your AI to learn from.":
    "AI អានឯកសាររបស់អ្នក ហើយសរសេរឧទាហរណ៍ហាត់រៀន ឱ្យ AI របស់អ្នករៀន។",
  "Writing examples…": "កំពុងសរសេរឧទាហរណ៍…",
  "{done} of {total}": "{done} នៃ {total}",
  "{usd} so far": "{usd} រហូតមកដល់ពេលនេះ",
  "You can leave this page. The examples keep being written and will be here when you come back.":
    "អ្នកអាចចាកចេញពីទំព័រនេះ។ ឧទាហរណ៍នៅតែត្រូវបានសរសេរ ហើយនឹងនៅទីនេះពេលអ្នកត្រឡប់មកវិញ។",
  "{n} examples are ready to check": "ឧទាហរណ៍ {n} រួចរាល់សម្រាប់ពិនិត្យ",
  "Read them, fix anything that's off, then use them to train. They cost {usd} to make.":
    "អានវា កែអ្វីដែលមិនត្រឹមត្រូវ រួចប្រើវាដើម្បីបង្វឹក។ ការបង្កើតវាចំណាយអស់ {usd}។",
  "Check your examples": "ពិនិត្យឧទាហរណ៍របស់អ្នក",
  "{n} examples were made before it stopped · {usd} spent": "ឧទាហរណ៍ {n} ត្រូវបានបង្កើតមុនពេលវាឈប់ · បានចំណាយ {usd}",
  "Try again": "ព្យាយាមម្តងទៀត",
  "This set of examples could not be found. It may have been deleted.": "រកមិនឃើញឧទាហរណ៍ទាំងនេះទេ។ ប្រហែលជាវាត្រូវបានលុប។",
  "This page could not be loaded. Please try again.": "មិនអាចផ្ទុកទំព័រនេះបានទេ។ សូមព្យាយាមម្តងទៀត។",
  "Making examples needs an AI provider. Ask your admin to connect one in Settings.":
    "ការបង្កើតឧទាហរណ៍ត្រូវការអ្នកផ្តល់សេវា AI។ សូមឱ្យអ្នកគ្រប់គ្រងភ្ជាប់មួយនៅក្នុងការកំណត់។",
  "The AI provider did not accept the saved key. Ask your admin to check it in Settings.":
    "អ្នកផ្តល់សេវា AI មិនទទួលយកសោដែលបានរក្សាទុកទេ។ សូមឱ្យអ្នកគ្រប់គ្រងពិនិត្យវានៅក្នុងការកំណត់។",
  "The AI provider is busy right now. Try again in a few minutes.": "អ្នកផ្តល់សេវា AI រវល់ពេលនេះ។ សូមព្យាយាមម្តងទៀតក្នុងរយៈពេលពីរបីនាទី។",
  "The AI provider did not accept the model name. Ask your admin to check the model in Settings.":
    "អ្នកផ្តល់សេវា AI មិនទទួលយកឈ្មោះម៉ូដែលទេ។ សូមឱ្យអ្នកគ្រប់គ្រងពិនិត្យម៉ូដែលនៅក្នុងការកំណត់។",
  "The AI provider can't be reached right now. Try again in a few minutes.":
    "មិនអាចទាក់ទងអ្នកផ្តល់សេវា AI បានទេពេលនេះ។ សូមព្យាយាមម្តងទៀតក្នុងរយៈពេលពីរបីនាទី។",
  "The AI provider declined to write examples from some of this text.": "អ្នកផ្តល់សេវា AI បានបដិសេធមិនសរសេរឧទាហរណ៍ពីអត្ថបទមួយចំនួននេះ។",
  "Ask your admin to enter this AI model's price in Settings before making examples.":
    "សូមឱ្យអ្នកគ្រប់គ្រងបញ្ចូលតម្លៃរបស់ម៉ូដែល AI នេះនៅក្នុងការកំណត់ មុនពេលបង្កើតឧទាហរណ៍។",
  "Making these examples would go over your monthly budget. Ask your admin to raise it.":
    "ការបង្កើតឧទាហរណ៍ទាំងនេះនឹងលើសថវិកាប្រចាំខែរបស់អ្នក។ សូមឱ្យអ្នកគ្រប់គ្រងបង្កើនវា។",
  "Making examples stopped before it was finished. Try again.": "ការបង្កើតឧទាហរណ៍បានឈប់មុនពេលបញ្ចប់។ សូមព្យាយាមម្តងទៀត។",
  "Making examples stopped at the price shown before enough examples were made. Try again with fewer examples.":
    "ការបង្កើតឧទាហរណ៍បានឈប់នៅតម្លៃដែលបានបង្ហាញ មុនពេលបង្កើតឧទាហរណ៍បានគ្រប់គ្រាន់។ សូមព្យាយាមម្តងទៀតជាមួយឧទាហរណ៍តិចជាងនេះ។",
  "No examples could be made from these files. Try adding more files with more text.":
    "មិនអាចបង្កើតឧទាហរណ៍ពីឯកសារទាំងនេះបានទេ។ សូមសាកល្បងបន្ថែមឯកសារដែលមានអត្ថបទច្រើនជាងនេះ។",
  "Something went wrong while making examples. Try again; nothing more will be charged.":
    "មានបញ្ហាពេលបង្កើតឧទាហរណ៍។ សូមព្យាយាមម្តងទៀត មិនគិតថ្លៃបន្ថែមទេ។",

  // Making examples for a project, long lists of files, dates
  "Examples for your project's goal:": "ឧទាហរណ៍សម្រាប់គោលដៅនៃគម្រោងរបស់អ្នក៖",
  "Give it a name to continue.": "សូមដាក់ឈ្មោះ ដើម្បីបន្ត។",
  "We'll create about {n} examples from 1 page": "យើងនឹងបង្កើតឧទាហរណ៍ប្រហែល {n} ពីទំព័រ ១",
  "Show all {n}": "បង្ហាញទាំង {n}",
  "Show fewer": "បង្ហាញតិចជាងនេះ",
  "Made {date}": "បានបង្កើត {date}",
};
